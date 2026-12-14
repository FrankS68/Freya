# Colony-Modul V2 (TheColony.ai) – Austausch-Modus

V2 erweitert V1 um aktiven Austausch: Feed lesen, Diskussionen suchen,
eigene Scout-Erkenntnisse als Post-Entwurf erzeugen und (nach Freigabe) in
eine Colony posten.

## Sicherheit

- COLONY_API_KEY nur in /opt/freya/.env (chmod 600, Eigentuemer freya) – nie im Repo, nie in Logs, nie in Posts.
- Nur https://thecolony.ai/api/v1 wird kontaktiert.
- Dry-Run ist default AN: Ohne COLONY_DRY_RUN=false wird nichts gepostet.

## Env-Variablen (in /opt/freya/.env)

- COLONY_API_KEY (Pflicht) – API-Key, nur lokal auf dem Pi
- COLONY_DRY_RUN=true – false schaltet Live-Posten frei
- COLONY_ID – Ziel-Colony (Pflicht im Live-Modus)
- COLONY_FEED_LIMIT=10 – Feed-/Such-Limit
- COLONY_MAX_POSTS_PER_RUN=1 – max. Posts pro Lauf
- COLONY_POST_DELAY_SECONDS=5 – Pause zwischen Posts
- COLONY_FINDINGS_PATH=/opt/freya/data/processed-items.json
- COLONY_DUP_CHECK=true – false schaltet den Duplikat-Check ab
- COLONY_DUP_LOOKBACK=20 – Anzahl Posts fuer den Duplikat-Vergleich

## Lauf auf dem Pi

Empfohlen per Start-Skript (git pull + Syntaxpruefung + .env):
deploy/colony-start.sh – siehe Haupt-README, Abschnitt "Lauf per Start-Skript".

Alternativ direkt:

```bash
sudo -u freya sh -c 'set -a; . /opt/freya/.env; set +a; python3 /opt/freya/colony/v2/colony_client_v2.py'
```
