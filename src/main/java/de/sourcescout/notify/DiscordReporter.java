package de.sourcescout.notify;

import com.fasterxml.jackson.databind.JsonNode;
import de.sourcescout.config.ScoutProperties;
import de.sourcescout.core.EvaluatedItem;
import de.sourcescout.util.HttpClientFactory;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;

import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/**
 * Meldet neue Quellen und Fehler eines Laufs als Discord-Direktnachricht. Ohne Token oder Nutzer-ID
 * inaktiv. Laeuft alles normal und gibt es nichts Neues, kommt keine Nachricht.
 */
@Component
public class DiscordReporter {

    private static final Logger log = LoggerFactory.getLogger(DiscordReporter.class);
    private static final int MAX_MESSAGE = 1900; // Discord erlaubt 2000 Zeichen
    private static final int SUPPRESS_EMBEDS = 4;

    private final ScoutProperties.Discord config;
    private final RestClient restClient;
    private List<String> lastErrors = List.of();

    public DiscordReporter(ScoutProperties properties) {
        this.config = properties.getDiscord();
        this.restClient = HttpClientFactory.restClient(Duration.ofSeconds(10), Duration.ofSeconds(30));
    }

    /** Derselbe Fehler wird nicht bei jedem Lauf neu gemeldet, erst wieder nach einem fehlerfreien Lauf. */
    public void reportRun(List<EvaluatedItem> published, List<String> errors) {
        if (isBlank(config.getBotToken()) || isBlank(config.getUserId())) {
            return;
        }
        List<String> distinct = errors.stream().map(DiscordReporter::clean).distinct().toList();
        boolean newErrors = !distinct.isEmpty() && !distinct.equals(lastErrors);
        List<String> lines = new ArrayList<>();
        if (!published.isEmpty()) {
            lines.add(published.size() == 1 ? "Eine neue Quelle in knownet:"
                    : published.size() + " neue Quellen in knownet:");
            for (EvaluatedItem item : published) {
                lines.add("- " + shorten(item.hit().title(), 150) + " (Score " + item.relevance() + ") <"
                        + item.hit().url() + ">");
            }
        }
        if (newErrors) {
            lines.add("Fehler im Lauf:");
            distinct.forEach(error -> lines.add("- " + error));
        }
        try {
            if (!lines.isEmpty()) {
                send(lines);
            }
            lastErrors = distinct;
        } catch (Exception ex) {
            log.warn("Discord-Meldung fehlgeschlagen: {}", ex.getMessage());
        }
    }

    private void send(List<String> lines) {
        JsonNode channel = post("/users/@me/channels", Map.of("recipient_id", config.getUserId().trim()));
        String path = "/channels/" + channel.path("id").asText() + "/messages";
        StringBuilder message = new StringBuilder();
        for (String line : lines) {
            String part = shorten(line, MAX_MESSAGE);
            if (!message.isEmpty() && message.length() + 1 + part.length() > MAX_MESSAGE) {
                postMessage(path, message.toString());
                message.setLength(0);
            }
            message.append(message.isEmpty() ? "" : "\n").append(part);
        }
        postMessage(path, message.toString());
    }

    private void postMessage(String path, String content) {
        // Titel stammen aus dem Internet: keine Erwaehnungen ausloesen, keine Vorschau laden
        post(path, Map.of("content", content, "flags", SUPPRESS_EMBEDS,
                "allowed_mentions", Map.of("parse", List.of())));
    }

    private JsonNode post(String path, Map<String, Object> body) {
        JsonNode response = restClient.post()
                .uri(config.getApiUrl() + path)
                .header("Authorization", "Bot " + config.getBotToken().trim())
                .header("User-Agent", "DiscordBot (https://discord.com, 1.0)")
                .contentType(MediaType.APPLICATION_JSON)
                .body(body)
                .retrieve()
                .body(JsonNode.class);
        if (response == null) {
            throw new IllegalStateException("leere Antwort von Discord");
        }
        return response;
    }

    private static String clean(String error) {
        String text = error == null ? "unbekannter Fehler" : error;
        return shorten(text.replaceAll("(?i)([?&](?:api_?)?key=)[^&\\s\"]+", "$1***"), 300);
    }

    private static String shorten(String text, int max) {
        String line = text == null ? "" : text.replaceAll("\\s+", " ").trim();
        return line.length() <= max ? line : line.substring(0, max - 1) + "…";
    }

    private static boolean isBlank(String value) {
        return value == null || value.isBlank();
    }
}
