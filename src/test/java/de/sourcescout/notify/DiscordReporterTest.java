package de.sourcescout.notify;

import com.sun.net.httpserver.HttpServer;
import de.sourcescout.config.ScoutProperties;
import de.sourcescout.core.EvaluatedItem;
import de.sourcescout.core.Evaluation;
import de.sourcescout.core.SearchHit;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.concurrent.CopyOnWriteArrayList;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

class DiscordReporterTest {

    private static final EvaluatedItem ITEM = new EvaluatedItem(
            new SearchHit("Titel", "https://example.com/b", "s", "", "mistral"), new Evaluation(90, "z", "b"));

    private final List<String> messages = new CopyOnWriteArrayList<>();
    private HttpServer server;
    private ScoutProperties properties;

    @BeforeEach
    void start() throws Exception {
        server = HttpServer.create(new InetSocketAddress(InetAddress.getLoopbackAddress(), 0), 0);
        server.createContext("/", exchange -> {
            String body = new String(exchange.getRequestBody().readAllBytes(), StandardCharsets.UTF_8);
            if (exchange.getRequestURI().getPath().equals("/channels/7/messages")) {
                messages.add(body);
            }
            byte[] answer = "{\"id\": \"7\"}".getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().add("Content-Type", "application/json");
            exchange.sendResponseHeaders(200, answer.length);
            exchange.getResponseBody().write(answer);
            exchange.close();
        });
        server.start();
        properties = new ScoutProperties();
        properties.getDiscord().setApiUrl("http://127.0.0.1:" + server.getAddress().getPort());
        properties.getDiscord().setBotToken("t");
        properties.getDiscord().setUserId("1");
    }

    @AfterEach
    void stop() {
        server.stop(0);
    }

    @Test
    void reportsNewSourcesInOneMessage() {
        new DiscordReporter(properties).reportRun(List.of(ITEM, ITEM), List.of());

        assertEquals(1, messages.size());
        assertTrue(messages.get(0).contains("2 neue Quellen"));
        assertTrue(messages.get(0).contains("<https://example.com/b>"));
    }

    @Test
    void staysSilentWithoutNewsOrToken() {
        new DiscordReporter(properties).reportRun(List.of(), List.of());
        properties.getDiscord().setBotToken("");
        new DiscordReporter(properties).reportRun(List.of(ITEM), List.of("Fehler"));

        assertTrue(messages.isEmpty());
    }

    @Test
    void repeatsAnErrorOnlyAfterACleanRun() {
        DiscordReporter reporter = new DiscordReporter(properties);
        reporter.reportRun(List.of(), List.of("kaputt", "kaputt"));
        reporter.reportRun(List.of(), List.of("kaputt"));
        assertEquals(1, messages.size());

        reporter.reportRun(List.of(), List.of());
        reporter.reportRun(List.of(), List.of("kaputt"));
        assertEquals(2, messages.size());
    }

    @Test
    void hidesApiKeysInErrors() {
        new DiscordReporter(properties).reportRun(List.of(), List.of("I/O error https://x.example/y?key=geheim&a=1"));

        assertFalse(messages.get(0).contains("geheim"));
    }

    @Test
    void splitsLongMessages() {
        new DiscordReporter(properties).reportRun(List.of(),
                java.util.stream.IntStream.range(0, 10).mapToObj(i -> i + "x".repeat(290)).toList());

        assertEquals(2, messages.size());
    }
}
