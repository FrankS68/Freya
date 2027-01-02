package de.sourcescout.portal;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import de.sourcescout.config.ScoutProperties;
import de.sourcescout.core.EvaluatedItem;
import de.sourcescout.core.UrlNormalizer;
import de.sourcescout.util.HttpClientFactory;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatusCode;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;

import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Set;

/**
 * Legt Quellen in knownet an (POST /api/quellen). Nur eine 2xx-Antwort zaehlt als Erfolg: Ohne gueltigen
 * API-Key leitet knownet auf /login um, und die Login-Seite antwortet mit 200.
 */
@Component
public class PortalPublisher {

    private static final ObjectMapper MAPPER = new ObjectMapper();

    private final ScoutProperties properties;
    private final RestClient restClient;

    public PortalPublisher(ScoutProperties properties) {
        this.properties = properties;
        ScoutProperties.Portal config = properties.getPortal();
        this.restClient = HttpClientFactory.restClientWithoutRedirects(
                config.getConnectTimeout(), config.getReadTimeout());
    }

    public boolean isConfigured() {
        String url = properties.getPortal().getUrl();
        return url != null && !url.isBlank();
    }

    /** Normalisierte URLs aller Quellen, die das Portal schon kennt (auch von anderen Agentinnen). */
    public Set<String> fetchKnownUrls() {
        ResponseEntity<String> response = request(HttpMethod.GET).retrieve().toEntity(String.class);
        requireSuccess(response.getStatusCode());
        JsonNode root;
        try {
            root = MAPPER.readTree(response.getBody() == null ? "" : response.getBody());
        } catch (Exception ex) {
            root = null;
        }
        if (root == null || !root.isArray()) {
            throw new IllegalStateException("Portal liefert keine Quellenliste. Stimmt PORTAL_API_URL?");
        }
        Set<String> urls = new HashSet<>();
        for (JsonNode source : root) {
            String url = UrlNormalizer.normalize(source.path("url").asText(""));
            if (!url.isBlank()) {
                urls.add(url);
            }
        }
        return urls;
    }

    public void publish(EvaluatedItem item) {
        ResponseEntity<Void> response = request(HttpMethod.valueOf(properties.getPortal().getMethod().toUpperCase()))
                .contentType(MediaType.APPLICATION_JSON)
                .body(payload(item))
                .retrieve()
                .toBodilessEntity();
        requireSuccess(response.getStatusCode());
    }

    private static Map<String, Object> payload(EvaluatedItem item) {
        String title = item.hit().title();
        Map<String, Object> payload = new LinkedHashMap<>();
        payload.put("url", item.hit().url());
        payload.put("titel", title == null || title.isBlank() ? item.hit().url() : title);
        return payload;
    }

    private RestClient.RequestBodySpec request(HttpMethod method) {
        ScoutProperties.Portal config = properties.getPortal();
        if (!isConfigured()) {
            throw new IllegalStateException("Portal-API ist nicht konfiguriert (scout.portal.url).");
        }
        RestClient.RequestBodySpec request = restClient.method(method).uri(config.getUrl());
        if (config.getAuthToken() != null && !config.getAuthToken().isBlank()) {
            request.header(config.getAuthHeaderName(), config.getAuthToken());
        }
        if (config.getHeaders() != null) {
            config.getHeaders().forEach((name, value) -> request.header(name, value));
        }
        return request.accept(MediaType.APPLICATION_JSON);
    }

    private static void requireSuccess(HttpStatusCode status) {
        if (status.is3xxRedirection()) {
            throw new IllegalStateException("Portal leitet um (HTTP " + status.value()
                    + "), vermutlich zum Login. Ist der API-Key in PORTAL_API_TOKEN gueltig?");
        }
        if (!status.is2xxSuccessful()) {
            throw new IllegalStateException("Portal antwortet mit HTTP " + status.value() + ".");
        }
    }
}
