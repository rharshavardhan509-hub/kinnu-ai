from __future__ import annotations
import re
from datetime import datetime, timezone
from typing import Iterable
from .database import connect
from .config import settings
from .ai import ollama_chat

STOP = {"the","and","for","that","this","with","from","your","about","what","when","where","have","will","does","into","want","would","could","should","there","their","them","then","than","just","very","also"}


def _tokens(text: str) -> set[str]:
    return {x for x in re.findall(r"[a-zA-Z0-9_]{3,}", text.lower()) if x not in STOP}


def remember(user_id: int, content: str, importance: int = 5, category: str = "general", source: str = "manual") -> int:
    content = content.strip()
    if not content:
        return 0
    importance = max(1, min(10, int(importance)))
    with connect() as db:
        exact = db.execute("SELECT id FROM memories WHERE user_id=? AND lower(content)=lower(?)", (user_id, content)).fetchone()
        if exact:
            db.execute("UPDATE memories SET importance=max(importance,?), last_used=CURRENT_TIMESTAMP WHERE id=?", (importance, exact["id"]))
            return int(exact["id"])
        cur = db.execute(
            "INSERT INTO memories(user_id,content,importance,category,source,last_used) VALUES (?,?,?,?,?,CURRENT_TIMESTAMP)",
            (user_id, content, importance, category[:40], source[:40]),
        )
        return int(cur.lastrowid)


def recall(user_id: int, query: str, limit: int | None = None) -> list[str]:
    limit = limit or settings.max_memory_items
    q = _tokens(query)
    with connect() as db:
        rows = db.execute(
            "SELECT id,content,importance,last_used FROM memories WHERE user_id=? ORDER BY importance DESC, COALESCE(last_used,created_at) DESC LIMIT ?",
            (user_id, max(limit * 3, 50)),
        ).fetchall()
    scored = []
    for r in rows:
        overlap = len(q & _tokens(r["content"]))
        score = overlap * 10 + int(r["importance"] or 1)
        scored.append((score, r))
    scored.sort(key=lambda x: x[0], reverse=True)
    selected = scored[:limit]
    ids = [int(r["id"]) for _, r in selected]
    if ids:
        with connect() as db:
            db.executemany("UPDATE memories SET last_used=CURRENT_TIMESTAMP WHERE id=? AND user_id=?", [(i, user_id) for i in ids])
    return [r["content"] for _, r in selected]


def extract_memories(user_id: int, user_text: str, assistant_text: str) -> list[str]:
    if not settings.auto_memory_extraction:
        return []
    prompt = f"""You maintain long-term memory for a personal AI. Extract ONLY durable facts that the user explicitly stated about themselves, their preferences, ongoing projects, goals, or stable instructions. Do not infer sensitive traits. Do not store passwords, secrets, authentication codes, financial account numbers, or private keys. Return one short memory per line, or NONE.\n\nUSER: {user_text}\n\nASSISTANT: {assistant_text[-4000:]}"""
    try:
        raw = ollama_chat([{"role":"system","content":"Return only concise memory lines."},{"role":"user","content":prompt}])
    except Exception:
        return []
    memories = []
    for line in raw.splitlines():
        line = re.sub(r"^[-*\d.)\s]+", "", line).strip()
        if line and line.upper() != "NONE" and len(line) <= 500:
            if any(x in line.lower() for x in ("password", "private key", "api key", "otp", "verification code")):
                continue
            remember(user_id, line, importance=6, category="learned", source="conversation")
            memories.append(line)
    return memories
