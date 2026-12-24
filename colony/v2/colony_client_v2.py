#!/usr/bin/env python3
"""Freya-Colony-Bridge V2: Austausch auf TheColony.ai (thecolony.ai).

V2.1: Duplikat-Check vor dem Posten (wie bei Diana): Die letzten Posts werden
geholt und mit den Draft-Titeln verglichen; bereits gepostete Erkenntnisse
werden uebersprungen.

V2.2: Kompatibilitaet mit colony-sdk (PyPI, aktuell 1.43.0):
- create_post nimmt den Parameter colony= (nicht colony_id=), Fallback bleibt.
- Der Konstruktor akzeptiert base_url nicht in jeder Version -> Fallback ohne.
- get_posts(colony=..., limit=...) fuer den Duplikat-Check; Posts liegen in res["items"].
- Suche heisst search(); search_posts wird weiterhin versucht.
"""
import json, os, re, sys, time

BASE_URL = "https://thecolony.ai/api/v1"

def env(name, default=""):
    return os.environ.get(name, default).strip()

def make_client(api_key):
    """ColonyClient anlegen; base_url nur nutzen, wenn der Konstruktor es akzeptiert."""
    from colony_sdk import ColonyClient
    try:
        return ColonyClient(api_key, base_url=BASE_URL)
    except TypeError:
        return ColonyClient(api_key)

def create_post_compat(client, colony_id, title, body):
    """create_post mit beiden moeglichen Parameternamen (colony= / colony_id=)."""
    try:
        return client.create_post(colony=colony_id, title=title, body=body)
    except TypeError:
        return client.create_post(colony_id=colony_id, title=title, body=body)

def normalize(text):
    """Titel fuer Vergleich normalisieren: klein, nur Buchstaben/Ziffern/Leerzeichen."""
    text = re.sub(r"\s+", " ", str(text or "")).strip().lower()
    text = re.sub(r"[^\w\s]", "", text)
    return text

def extract_urls(text):
    return set(re.findall(r"https?://\S+", str(text or "")))

def fetch_recent_posts(client, limit, colony=None):
    """Neueste Posts holen, mit mehreren moeglichen SDK-Methodennamen."""
    limit = max(int(limit), 5)
    for name in ("get_posts", "list_posts", "get_recent_posts", "search_posts"):
        fn = getattr(client, name, None)
        if not fn:
            continue
        try:
            if name == "search_posts":
                res = fn("", limit=limit)
            else:
                try:
                    res = fn(colony=colony, limit=limit) if colony else fn(limit=limit)
                except TypeError:
                    res = fn(limit=limit)
        except TypeError:
            try:
                res = fn()
            except Exception:
                continue
        except Exception:
            continue
        items = res if isinstance(res, list) else ((res.get("posts") or res.get("items") or []) if isinstance(res, dict) else [])
        if items:
            return items[:limit]
    return []

def is_duplicate(draft, recent_posts, find_items):
    """True, wenn Titel oder Quelle schon in einem aktuellen Post vorkommt."""
    title_n = normalize(draft["title"])
    urls = extract_urls(draft["body"])
    for post in recent_posts:
        if not isinstance(post, dict):
            continue
        post_title = post.get("title") or (post.get("post") or {}).get("title", "")
        if title_n and title_n == normalize(post_title):
            return True, f"Titel bereits gepostet: {post_title}"
        post_body = post.get("body") or (post.get("post") or {}).get("body", "") or ""
        for url in urls:
            if url and url in post_body:
                return True, f"Quelle bereits gepostet: {url}"
    # Findings-IDs als zusaetzliches Kriterium, wenn Posts strukturierte Daten haben
    for post in recent_posts:
        if not isinstance(post, dict):
            continue
        for key in ("external_url", "source_url", "url", "link"):
            post_url = post.get(key)
            if post_url and post_url in urls:
                return True, f"Quelle bereits gepostet: {post_url}"
    return False, None

def main():
    api_key = env("COLONY_API_KEY")
    if not api_key:
        print("COLONY_API_KEY nicht gesetzt – Abbruch.", file=sys.stderr)
        return 2
    try:
        from colony_sdk import ColonyClient  # noqa: F401
    except ImportError:
        print("colony-sdk fehlt – pip install colony-sdk", file=sys.stderr)
        return 2
    client = make_client(api_key)
    dry_run = env("COLONY_DRY_RUN", "true").lower() != "false"
    max_posts = int(env("COLONY_MAX_POSTS_PER_RUN", "1"))
    colony_id = env("COLONY_ID")
    feed_limit = int(env("COLONY_FEED_LIMIT", "10"))
    dup_check = env("COLONY_DUP_CHECK", "true").lower() != "false"
    dup_lookback = int(env("COLONY_DUP_LOOKBACK", "20"))
    findings_path = env("COLONY_FINDINGS_PATH", "/opt/freya/data/processed-items.json")
    state = client.bootstrap()
    feed = client.get_for_you_feed(limit=feed_limit)
    query = env("COLONY_SEARCH_QUERY", "Freya Source Scout Recherche Erkenntnisse")
    if hasattr(client, "search_posts"):
        search_results = client.search_posts(query, limit=feed_limit)
    elif hasattr(client, "search"):
        search_results = client.search(query, limit=feed_limit)
    else:
        search_results = []
    findings = []
    if os.path.exists(findings_path):
        try:
            with open(findings_path, "r", encoding="utf-8") as fh:
                findings = json.load(fh)
            if isinstance(findings, dict):
                findings = findings.get("items", [])
        except Exception as exc:
            print(f"Findings nicht lesbar: {exc}", file=sys.stderr)
    drafts = build_draft(findings, max_posts)
    recent_posts = []
    if dup_check:
        recent_posts = fetch_recent_posts(client, dup_lookback, colony=colony_id or None)
    skipped, kept = [], []
    for post in drafts:
        if dup_check:
            dup, reason = is_duplicate(post, recent_posts, findings)
            if dup:
                skipped.append({"title": post["title"], "reason": reason})
                continue
        kept.append(post)
    result = {"mode": "dry-run" if dry_run else "live", "bootstrap": state, "feed": feed,
              "search": {"query": query, "results": search_results}, "drafts": kept,
              "dup_check": {"enabled": dup_check, "looked_at": len(recent_posts), "skipped": skipped}}
    posted = 0
    if kept and not dry_run and colony_id:
        for post in kept:
            try:
                create_post_compat(client, colony_id, post["title"], post["body"])
                posted += 1
                time.sleep(float(env("COLONY_POST_DELAY_SECONDS", "5")))
            except Exception as exc:
                print(f"Post fehlgeschlagen: {exc}", file=sys.stderr)
                break
    result["posted"] = posted
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    return 0

def build_draft(findings, max_posts):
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
