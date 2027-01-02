package de.sourcescout.util;

import org.springframework.http.client.JdkClientHttpRequestFactory;
import org.springframework.web.client.RestClient;

import java.net.http.HttpClient;
import java.time.Duration;

public final class HttpClientFactory {

    private HttpClientFactory() {
    }

    public static RestClient restClient(Duration connectTimeout, Duration readTimeout) {
        return restClient(connectTimeout, readTimeout, HttpClient.Redirect.NORMAL);
    }

    /** Folgt keinen Umleitungen: Eine Umleitung auf eine Login-Seite darf nicht wie ein Erfolg aussehen. */
    public static RestClient restClientWithoutRedirects(Duration connectTimeout, Duration readTimeout) {
        return restClient(connectTimeout, readTimeout, HttpClient.Redirect.NEVER);
    }

    private static RestClient restClient(Duration connectTimeout, Duration readTimeout,
                                         HttpClient.Redirect redirect) {
        HttpClient httpClient = HttpClient.newBuilder()
                .connectTimeout(connectTimeout)
                .followRedirects(redirect)
                .build();
        JdkClientHttpRequestFactory factory = new JdkClientHttpRequestFactory(httpClient);
        factory.setReadTimeout(readTimeout);
        return RestClient.builder().requestFactory(factory).build();
    }
}
