import hashlib
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
import httpx
from bs4 import BeautifulSoup
from .config import settings
from .database import connect


def _fingerprint(url: str, title: str, content: str) -> str:
    return hashlib.sha256(f"{url}\n{title}\n{content}".encode("utf-8", errors="ignore")).hexdigest()


def _fetch(url: str) -> str:
    with httpx.Client(timeout=settings.web_timeout_seconds, follow_redirects=True, headers={"User-Agent": "Kinnu-Knowledge/2.0"}) as c:
        r = c.get(url)
        r.raise_for_status()
        return r.text


def parse_feed(text: str) -> list[dict[str, str]]:
    soup = BeautifulSoup(text, "xml")
    items = []
    for item in soup.find_all(["item", "entry"]):
        title = item.find("title")
        link = item.find("link")
        desc = item.find(["description", "summary", "content"])
        published = item.find(["pubDate", "published", "updated"])
        url = ""
        if link:
            url = link.get("href") or link.get_text(strip=True)
        body = desc.get_text(" ", strip=True) if desc else ""
        items.append({"title": title.get_text(" ", strip=True) if title else url, "url": url, "summary": body[:4000], "published_at": published.get_text(" ", strip=True) if published else ""})
    return items


def parse_html(text: str, base_url: str) -> list[dict[str, str]]:
    soup = BeautifulSoup(text, "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else base_url
    for t in soup(["script", "style", "noscript"]):
        t.decompose()
    content = soup.get_text(" ", strip=True)
    return [{"title": title[:300], "url": base_url, "summary": content[:4000], "published_at": ""}]


def refresh_source(source_id: int) -> int:
    with connect() as db:
        src = db.execute("SELECT * FROM knowledge_sources WHERE id=? AND enabled=1", (source_id,)).fetchone()
    if not src:
        return 0
    raw = _fetch(src["url"])
    items = parse_feed(raw) or parse_html(raw, src["url"])
    count = 0
    with connect() as db:
        for item in items[:settings.knowledge_max_items_per_source]:
            if not item.get("url"):
                item["url"] = src["url"]
            fp = _fingerprint(item["url"], item["title"], item.get("summary", ""))
            cur = db.execute(
                "INSERT OR IGNORE INTO knowledge_items(source_id,url,title,summary,content,fingerprint,published_at) VALUES (?,?,?,?,?,?,?)",
                (source_id, item["url"], item["title"], item.get("summary", ""), item.get("summary", ""), fp, item.get("published_at", "")),
            )
            count += 1 if cur.rowcount == 1 else 0
        db.execute("UPDATE knowledge_sources SET last_checked=CURRENT_TIMESTAMP,status='ok' WHERE id=?", (source_id,))
    return int(count)


def refresh_all() -> dict[str, int]:
    with connect() as db:
        rows = db.execute("SELECT id,title FROM knowledge_sources WHERE enabled=1").fetchall()
    result = {}
    for r in rows:
        try:
            result[r["title"]] = refresh_source(int(r["id"]))
        except Exception as exc:
            with connect() as db:
                db.execute("UPDATE knowledge_sources SET last_checked=CURRENT_TIMESTAMP,status=? WHERE id=?", (f"error: {type(exc).__name__}", r["id"]))
            result[r["title"]] = -1
    return result


def recent_knowledge(limit: int = 12) -> list[dict[str, str]]:
    with connect() as db:
        rows = db.execute("SELECT title,url,summary,published_at FROM knowledge_items ORDER BY fetched_at DESC LIMIT ?", (limit,)).fetchall()
    return [dict(x) for x in rows]
