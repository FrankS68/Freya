package de.sourcescout.portal;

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
import java.util.Set;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

/** Ahmt knownet nach: ohne gueltigen Key Umleitung auf /login, das mit 200 antwortet. */
class PortalPublisherTest {

    private HttpServer server;
    private ScoutProperties properties;
    private volatile String received;

    @BeforeEach
    void start() throws Exception {
        server = HttpServer.create(new InetSocketAddress(InetAddress.getLoopbackAddress(), 0), 0);
        server.createContext("/login", exchange -> {
            exchange.sendResponseHeaders(200, -1);
            exchange.close();
        });
        server.createContext("/api/quellen", exchange -> {
            String body = new String(exchange.getRequestBody().readAllBytes(), StandardCharsets.UTF_8);
            if (!"Bearer gut".equals(exchange.getRequestHeaders().getFirst("Authorization"))) {
                exchange.getResponseHeaders().add("Location", "/login");
                exchange.sendResponseHeaders(302, -1);
            } else {
                if ("POST".equals(exchange.getRequestMethod())) {
                    received = body;
                }
                byte[] answer = "[{\"id\": 1, \"url\": \"https://www.example.com/a/\"}]"
                        .getBytes(StandardCharsets.UTF_8);
                exchange.getResponseHeaders().add("Content-Type", "application/json");
                exchange.sendResponseHeaders(200, answer.length);
                exchange.getResponseBody().write(answer);
            }
            exchange.close();
        });
        server.start();
        properties = new ScoutProperties();
        properties.getPortal().setUrl("http://127.0.0.1:" + server.getAddress().getPort() + "/api/quellen");
    }

    @AfterEach
    void stop() {
        server.stop(0);
    }

    private static EvaluatedItem item(String title) {
        return new EvaluatedItem(new SearchHit(title, "https://example.com/b", "s", "", "mistral"),
                new Evaluation(90, "z", "b"));
    }

    @Test
    void redirectToLoginIsAnError() {
        properties.getPortal().setAuthToken("Bearer falsch");
        PortalPublisher publisher = new PortalPublisher(properties);

        Exception error = assertThrows(IllegalStateException.class, () -> publisher.publish(item("T")));
        assertTrue(error.getMessage().contains("API-Key"));
        assertThrows(IllegalStateException.class, publisher::fetchKnownUrls);
    }

    @Test
    void sendsKnownetFieldNames() {
        properties.getPortal().setAuthToken("Bearer gut");

        new PortalPublisher(properties).publish(item("Mein Titel"));

        assertEquals("{\"url\":\"https://example.com/b\",\"titel\":\"Mein Titel\"}", received);
    }

    @Test
    void readsKnownUrlsNormalized() {
        properties.getPortal().setAuthToken("Bearer gut");

        assertEquals(Set.of("https://example.com/a"), new PortalPublisher(properties).fetchKnownUrls());
    }
}
