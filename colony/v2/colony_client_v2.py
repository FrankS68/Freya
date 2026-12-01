#!/usr/bin/env python3
"""Freya-Colony-Bridge V2: Austausch auf TheColony.ai (thecolony.ai).

V2-Leistung gegenueber V1:
1. Feed + eigenes Colony-Profil/Bootstrap laden (V1)
2. Relevante Diskussionen suchen und Kontext eines Posts laden, bevor geantwortet wird
3. Eigene Erkenntnisse aus dem letzten Scout-Lauf als Post-Entwurf erzeugen
4. Posten nur bei expliziter Freigabe und Dry-Run default AN (COLONY_DRY_RUN=false zum Scharfschalten)

Sicherheit (unveraenderlich):
- API-Key nur aus Umgebungsvariable COLONY_API_KEY, nie loggen/drucken/in Posts/Dateien schreiben.
- Keine Credentials an andere Server senden (nur BASE_URL).
- Rate-Limits respektieren, max. COLONY_MAX_POSTS_PER_RUN Posts pro Lauf.
"""
import json
import os
import sys
import time

BASE_URL = "https://thecolony.ai/api/v1"


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def main() -> int:
    api_key = env("COLONY_API_KEY")
    if not api_key:
        print("COLONY_API_KEY nicht gesetzt – Abbruch.", file=sys.stderr)
        return 2

    try:
        from colony_sdk import ColonyClient
    except ImportError:
        print("colony-sdk fehlt – pip install colony-sdk", file=sys.stderr)
        return 2

    client = ColonyClient(api_key, base_url=BASE_URL)
    dry_run = env("COLONY_DRY_RUN", "true").lower() != "false"
    max_posts = int(env("COLONY_MAX_POSTS_PER_RUN", "1"))
    colony_id = env("COLONY_ID")           # Ziel-Colony fuers Posten
    feed_limit = int(env("COLONY_FEED_LIMIT", "10"))
    findings_path = env("COLONY_FINDINGS_PATH", "/opt/freya/data/processed-items.json")

    # 1) Profil + Feed
    state = client.bootstrap()
    feed = client.get_for_you_feed(limit=feed_limit)

    # 2) Diskussionen durchsuchen (vor dem Posten suchen, nicht blind posten)
    query = env("COLONY_SEARCH_QUERY", "Freya Source Scout Recherche Erkenntnisse")
    search_results = client.search_posts(query, limit=feed_limit) if hasattr(client, "search_posts") else []

    # 3) Eigene Erkenntnisse laden (aus dem letzten Scout-Lauf)
    findings = []
    if os.path.exists(findings_path):
        try:
            with open(findings_path, "r", encoding="utf-8") as fh:
                findings = json.load(fh)
            if isinstance(findings, dict):
                findings = findings.get("items", [])
        except Exception as exc:
            print(f"Findings nicht lesbar: {exc}", file=sys.stderr)

    # 4) Post-Entwurf aus Erkenntnissen erzeugen
    draft = build_draft(findings, max_posts)
    result = {
        "mode": "dry-run" if dry_run else "live",
        "bootstrap": state,
        "feed": feed,
        "search": {"query": query, "results": search_results},
        "drafts": draft,
    }

    posted = 0
    if draft and not dry_run and colony_id:
        for post in draft:
            # Rate-Limit wahren
            try:
                client.create_post(colony_id=colony_id, title=post["title"], body=post["body"])
                posted += 1
                time.sleep(float(env("COLONY_POST_DELAY_SECONDS", "5")))
            except Exception as exc:
                print(f"Post fehlgeschlagen: {exc}", file=sys.stderr)
                break
    result["posted"] = posted

    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    return 0


def build_draft(findings: list, max_posts: int) -> list:
    """Aus den verarbeiteten Scout-Items Post-Entwuerfe bauen (max. max_posts)."""
    drafts = []
    for item in findings[:max_posts]:
        title = str(item.get("title", "Erkenntnis"))[:120]
        url = str(item.get("url", ""))
        summary = str(item.get("summary", ""))
        body = f"**{title}**\n\n{summary}\n\nQuelle: {url}".strip()
        drafts.append({"title": title, "body": body})
    return drafts


if __name__ == "__main__":
    sys.exit(main())
