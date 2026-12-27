#!/usr/bin/env python3
"""Freya-Colony-Bridge V2: Austausch auf TheColony.ai (thecolony.ai).

V2.1: Duplikat-Check vor dem Posten (wie bei Diana): Die letzten Posts werden
geholt und mit den Draft-Titeln verglichen; bereits gepostete Erkenntnisse
werden uebersprungen.

V2.3: Posts immer mit Erlaeuterung: Score, Begruendung, Quelle und Relationen
zu anderen Erkenntnissen/Diskussionen. Nackte Links werden uebersprungen.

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
    recent_posts = []
    if dup_check:
        recent_posts = fetch_recent_posts(client, dup_lookback, colony=colony_id or None)
    drafts, quality_skipped = build_draft(findings, max_posts, recent_posts=recent_posts)
    skipped, kept = list(quality_skipped), []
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

STOP_WORDS = {"der", "die", "das", "und", "oder", "ein", "eine", "einer", "eines", "fuer",
    "mit", "von", "zu", "im", "in", "auf", "an", "am", "beim", "aus", "bei", "nach", "vor", "ueber",
    "als", "wie", "ist", "sind", "wird", "wird", "wurde", "werden", "hat", "haben", "nicht", "auch",
    "the", "and", "for", "with", "from", "this", "that", "new", "how", "why", "what", "top"}

def domain_of(url):
    m = re.search(r"https?://(?:www\.)?([a-z0-9.-]+)", str(url or ""), re.I)
    return (m.group(1).lower() if m else "")

def tokens(text):
    return {w for w in normalize(text).split() if len(w) > 3 and w not in STOP_WORDS}

def related_findings(item, findings, limit=3):
    """Aehnliche/fruehere Erkenntnisse zur gleichen Quelle oder zum Thema."""
    my_dom = domain_of(item.get("url"))
    my_tok = tokens(str(item.get("title")) + " " + str(item.get("summary")))
    scored = []
    for other in findings:
        if other is item or other.get("url") == item.get("url"):
            continue
        score = 0
        why = []
        o_dom = domain_of(other.get("url"))
        if my_dom and o_dom and (my_dom == o_dom or (my_dom in o_dom or o_dom in my_dom)):
            score += 2
            why.append("gleiche Quelle/Anbieter")
        overlap = my_tok & tokens(str(other.get("title")) + " " + str(other.get("summary")))
        if overlap:
            score += min(len(overlap), 3)
            why.append("Themen: " + ", ".join(sorted(overlap)[:4]))
        if score >= 2:
            scored.append({"score": score, "why": "; ".join(why),
                           "title": str(other.get("title"))[:80],
                           "relevance": other.get("relevance"), "url": other.get("url")})
    scored.sort(key=lambda e: -e["score"])
    return scored[:limit]

def related_posts(item, recent_posts, limit=2):
    """Thematisch verwandte Colony-Posts (Diskussionsbezug)."""
    my_tok = tokens(str(item.get("title")) + " " + str(item.get("summary")))
    hits = []
    for post in recent_posts or []:
        if not isinstance(post, dict):
            continue
        p_title = post.get("title") or (post.get("post") or {}).get("title", "")
        p_body = post.get("body") or (post.get("post") or {}).get("body", "") or ""
        overlap = my_tok & (tokens(p_title) | tokens(p_body))
        if len(overlap) >= 2:
            hits.append({"title": str(p_title)[:80], "overlap": ", ".join(sorted(overlap)[:4])})
        if len(hits) >= limit:
            break
    return hits

def build_draft(findings, max_posts, recent_posts=None):
    """Posts mit Erlaeuterung: Score, Begruendung, Quelle UND Relationen.

    Nackte Links werden nicht gepostet: Ohne Summary und ohne Score/Begruendung
    wird der Entwurf mit Grund uebersprungen.
    """
    drafts, skipped = [], []
    for item in findings[:max(1, max_posts) * 3]:
        if len(drafts) >= max_posts:
            break
        title = str(item.get("title", "Erkenntnis"))[:120]
        url = str(item.get("url", ""))
        summary = str(item.get("summary", "")).strip()
        reason = str(item.get("reason", "")).strip()
        relevance = item.get("relevance")
        if not summary and not reason:
            skipped.append({"title": title, "reason": "Link ohne Erlaeuterung (keine Summary/Begruendung)"})
            continue
        try:
            score = int(float(relevance))
        except (TypeError, ValueError):
            skipped.append({"title": title, "reason": "Kein brauchbarer Score (relevance)"})
            continue
        lines = [f"**{title}**", ""]
        if summary:
            lines += [summary, ""]
        lines += [f"**Bewertung**: {score}/100 - {reason or 'keine Begruendung hinterlegt'}"]
        src = str(item.get("source", "") or "")
        pub = str(item.get("publishedAt", "") or "")
        meta = [p for p in (src, pub) if p]
        lines += [f"**Quelle**: {url}" + (f" ({', '.join(meta)})" if meta else "")]
        rel_f = related_findings(item, findings)
        rel_p = related_posts(item, recent_posts)
        if rel_f or rel_p:
            lines += ["", "**Relationen**"]
            for rel in rel_f:
                rel_score = f", Score {rel['relevance']}" if rel.get("relevance") is not None else ""
                lines.append(f"- Verwandte Erkenntnis: {rel['title']}{rel_score} ({rel['why']})")
            for p in rel_p:
                lines.append(f"- Bezug zu Diskussion: {p['title']} ({p['overlap']})")
        body = "\n".join(lines).strip()
        drafts.append({"title": title, "body": body})
    return drafts, skipped

if __name__ == "__main__":
    sys.exit(main())
