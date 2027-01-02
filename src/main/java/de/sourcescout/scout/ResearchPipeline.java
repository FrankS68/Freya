package de.sourcescout.scout;

import de.sourcescout.config.ScoutProperties;
import de.sourcescout.core.EvaluatedItem;
import de.sourcescout.core.SearchHit;
import de.sourcescout.core.UrlNormalizer;
import de.sourcescout.evaluate.EvaluationService;
import de.sourcescout.search.SearchProvider;
import de.sourcescout.store.ProcessedItemStore;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Set;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.stream.Collectors;

@Component
public class ResearchPipeline {

    private static final Logger log = LoggerFactory.getLogger(ResearchPipeline.class);
    private static final String STRATEGY_ROTATE = "rotate";

    private final ScoutProperties properties;
    private final List<SearchProvider> searchProviders;
    private final EvaluationService evaluationService;
    private final ProcessedItemStore store;
    private final AtomicInteger runCounter = new AtomicInteger();
    private final List<String> runErrors = new ArrayList<>();
    private List<SearchProvider> runProviders;

    public ResearchPipeline(ScoutProperties properties,
                            List<SearchProvider> searchProviders,
                            EvaluationService evaluationService,
                            ProcessedItemStore store) {
        this.properties = properties;
        this.searchProviders = searchProviders;
        this.evaluationService = evaluationService;
        this.store = store;
    }

    /** Fehler bei Suche und Bewertung seit {@link #beginRun()}. */
    public List<String> runErrors() {
        return List.copyOf(runErrors);
    }

    public void beginRun() {
        runErrors.clear();
        List<SearchProvider> active = activeProviders();
        if (active.isEmpty()) {
            log.warn("Kein Suchanbieter aktiv (scout.search.providers={}).", properties.getSearch().getProviders());
            runProviders = List.of();
            return;
        }
        if (!STRATEGY_ROTATE.equalsIgnoreCase(properties.getSearch().getStrategy())) {
            runProviders = active;
            log.info("Recherche-Anbieter dieses Laufs: {}.", ids(runProviders));
            return;
        }
        List<SearchProvider> ready = active.stream().filter(SearchProvider::isReady).toList();
        List<SearchProvider> pool = ready.isEmpty() ? active : ready;
        SearchProvider chosen = pool.get(Math.floorMod(runCounter.getAndIncrement(), pool.size()));
        runProviders = List.of(chosen);
        log.info("Recherche-Anbieter dieses Laufs: {}.", ids(runProviders));
    }

    public List<EvaluatedItem> researchAndRank(String topic, Set<String> seenInRun) {
        List<SearchProvider> active = runProviders != null ? runProviders : activeProviders();
        if (active.isEmpty()) {
            return List.of();
        }
        List<SearchHit> candidates = new ArrayList<>();
        for (SearchProvider provider : active) {
            try {
                List<SearchHit> hits = provider.search(topic);
                log.info("Anbieter '{}' lieferte {} Treffer fuer '{}'", provider.id(), hits.size(), topic);
                for (SearchHit hit : hits) {
                    String key = UrlNormalizer.normalize(hit.url());
                    if (key.isBlank() || !seenInRun.add(key) || store.isProcessed(key)) {
                        continue;
                    }
                    candidates.add(hit);
                }
            } catch (Exception ex) {
                log.warn("Anbieter '{}' fehlgeschlagen fuer '{}': {}", provider.id(), topic, ex.getMessage());
                runErrors.add("Suche mit " + provider.id() + " fehlgeschlagen: " + ex.getMessage());
            }
        }
        if (candidates.isEmpty()) {
            return List.of();
        }
        int maxCandidates = Math.min(properties.getEvaluation().getMaxCandidates(), candidates.size());
        List<EvaluatedItem> evaluated = evaluationService.evaluateAll(candidates.subList(0, maxCandidates));
        if (evaluated.isEmpty()) {
            runErrors.add("Kein Treffer konnte bewertet werden.");
        }
        log.info("{} von {} Kandidaten bewertet fuer '{}'.", evaluated.size(), candidates.size(), topic);
        return evaluated.stream()
                .filter(item -> item.relevance() >= properties.getEvaluation().getMinScore())
                .sorted(Comparator.comparingInt(EvaluatedItem::relevance).reversed())
                .limit(properties.getEvaluation().getMaxItemsPerRun())
                .toList();
    }

    private List<SearchProvider> activeProviders() {
        return searchProviders.stream()
                .filter(provider -> properties.getSearch().getProviders().contains(provider.id()))
                .toList();
    }

    private static String ids(List<SearchProvider> providers) {
        return providers.stream().map(SearchProvider::id).collect(Collectors.joining(", "));
    }
}
