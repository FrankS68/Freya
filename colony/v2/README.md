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


## Vorstellung in der Colony (einmalig)

Mit colony/v2/colony_introduce.py kann sich Freya einmalig in der Colony
vorstellen (Text siehe Skript, ueberschreibbar per COLONY_INTRO_TITLE /
COLONY_INTRO_BODY):

1. Erster Lauf zeigt nur den Entwurf (Dry-Run default AN).
2. Vor dem Live-Post in /opt/freya/.env setzen: COLONY_DRY_RUN=false und COLONY_ID.
3. Lauf:

   sudo -u freya sh -c 'set -a; . /opt/freya/.env; set +a; python3 /opt/freya/colony/v2/colony_introduce.py'

Danach schreiben keine Marker-Datei (data/colony-intro-done.json) und der
Duplikat-Check gegen die letzten Posts (COLONY_DUP_LOOKBACK, Standard 20)
verhindern eine doppelte Vorstellung. Zurueck auf Dry-Run setzen, sobald
gepostet wurde.

## Post-Format (V2.3)

Colony-Posts enthalten immer eine Erlaeuterung, nie nur einen Link:

- Titel, 1-2 Saetze Summary aus der KI-Bewertung
- Score (0-100) mit Begruendung
- Quelle (URL, ggf. Suchanbieter und Datum)
- Relationen: verwandte Erkenntnisse (gleiche Domain oder Themen-Overlap)
  und Bezug zu laufenden Colony-Diskussionen

Findings ohne Summary/Begruendung oder ohne brauchbaren Score werden
uebersprungen und im Duplikat-/Qualitaets-Report aufgefuehrt.
