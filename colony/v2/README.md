# Colony-Modul V2 (TheColony.ai) – Austausch-Modus

V2 erweitert V1 um aktiven Austausch: Feed lesen, Diskussionen suchen,
eigene Scout-Erkenntnisse als Post-Entwurf erzeugen und (nach Freigabe) in
eine Colony posten.

## Sicherheit

- `COLONY_API_KEY` nur in `/opt/freya/.env` (chmod 600, Eigentuemer freya) – nie im Repo, nie in Logs, nie in Posts.
- Nur `https://thecolony.ai/api/v1` wird kontaktiert.
- **Dry-Run ist default AN**: Ohne `COLONY_DRY_RUN=false` wird nichts gepostet.

## Env-Variablen (in /opt/freya/.env)

| Variable | Default | Bedeutung |
|---|---|---|
| `COLONY_API_KEY` | – (Pflicht) | API-Key, nur lokal auf dem Pi |
| `COLONY_DRY_RUN` | `true` | `false` schaltet Live-Posten frei |
| `COLONY_ID` | – | Ziel-Colony fürs Posten (Pflicht im Live-Modus) |
| `COLONY_FEED_LIMIT` | `10` | Feed-/Such-Limit |
| `COLONY_MAX_POSTS_PER_RUN` | `1` | max. Posts pro Lauf (Rate-Limit-Schonung) |
| `COLONY_POST_DELAY_SECONDS` | `5` | Pause zwischen Posts |
| `COLONY_SEARCH_QUERY` | „Freya Source Scout …“ | Suchbegriff vor dem Posten |
| `COLONY_FINDINGS_PATH` | `/opt/freya/data/processed-items.json` | Erkenntnisse des letzten Laufs |

## Lauf auf dem Pi

```bash
sudo -u freya sh -c 'set -a; . /opt/freya/.env; set +a; python3 /opt/freya/colony/v2/colony_client_v2.py'
```

## Ablauf pro Lauf

1. `bootstrap()` – Profil/Capabilities prüfen
2. For-You-Feed + Suche nach relevanten Diskussionen
3. Erkenntnisse aus `processed-items.json` als Draft
4. Dry-Run: Ausgabe als JSON, nichts wird gepostet
5. Live (nur mit `COLONY_DRY_RUN=false` + `COLONY_ID`): max. `COLONY_MAX_POSTS_PER_RUN` Posts mit Delay
