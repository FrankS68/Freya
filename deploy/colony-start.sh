#!/bin/bash
# Colony-Bridge starten: git pull, Syntaxpruefung, dann Lauf.
# Aufruf z. B. per Cron (Benutzer freya):
#   30 19 * * * /opt/freya/deploy/colony-start.sh >> /opt/freya/data/colony-cron.log 2>&1
set -u

REPO_DIR="${REPO_DIR:-/opt/freya}"
ENV_FILE="${ENV_FILE:-$REPO_DIR/.env}"
SCRIPT="$REPO_DIR/colony/v2/colony_client_v2.py"

cd "$REPO_DIR" || exit 1

echo "=== Colony-Start $(date -Is) ==="

# 1) Repo aktualisieren; bei Fehler mit altem Stand weiterlaufen
if git pull --ff-only; then
  echo "Repo aktuell."
else
  echo "WARNUNG: git pull fehlgeschlagen - Lauf mit vorhandenem Stand." >&2
fi

# 2) Syntaxpruefung: kaputtes Skript nie ausfuehren
if ! python3 -m py_compile "$SCRIPT"; then
  echo "FEHLER: Syntaxpruefung fehlgeschlagen - kein Lauf." >&2
  exit 2
fi

# 3) Env laden (COLONY_API_KEY, COLONY_DRY_RUN, COLONY_ID, ...)
if [ -r "$ENV_FILE" ]; then
  set -a
  . "$ENV_FILE"
  set +a
else
  echo "WARNUNG: $ENV_FILE nicht lesbar - COLONY_API_KEY fehlt vermutlich." >&2
fi

# 4) Lauf
exec python3 "$SCRIPT"
