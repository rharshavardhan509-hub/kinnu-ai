from pathlib import Path
import asyncio
import os
import secrets
from urllib.parse import urlparse
from fastapi import Depends, FastAPI, File, HTTPException, UploadFile, Request
from fastapi.responses import FileResponse, Response
from starlette.middleware.base import BaseHTTPMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from fastapi.security import OAuth2PasswordRequestForm
from .auth import authenticate, create_user, current_user, make_token
from .config import settings
from .database import connect, init_db
from .ai import chat, ollama_vision, fetch_url
from .documents import extract_text
from .image_gen import generate_image
from .knowledge import refresh_all, recent_knowledge
from .memory import recall, remember, extract_memories
from .security import ensure_secret_file, rate_limit

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
app = FastAPI(title="Kinnu Personal AI", version="4.0.0")

class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

app.add_middleware(SecurityHeadersMiddleware)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class Signup(BaseModel):
    username: str = Field(min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=128)

class ChatIn(BaseModel):
    conversation_id: int | None = None
    message: str = Field(min_length=1, max_length=12000)
    web_search: bool = True

class MemoryIn(BaseModel):
    content: str = Field(min_length=1, max_length=3000)

class SourceIn(BaseModel):
    url: str = Field(min_length=8, max_length=500)
    title: str = Field(min_length=1, max_length=200)

class URLIn(BaseModel):
    url: str = Field(min_length=8, max_length=2000)
    onion: bool = False

class ImagePrompt(BaseModel):
    prompt: str = Field(min_length=3, max_length=4000)


async def knowledge_loop():
    while True:
        try:
            await asyncio.to_thread(refresh_all)
        except Exception:
            pass
        await asyncio.sleep(max(1, settings.knowledge_refresh_hours) * 3600)

@app.on_event("startup")
async def startup():
    ensure_secret_file()
    init_db()
    asyncio.create_task(knowledge_loop())

@app.get("/")
def home():
    return FileResponse(STATIC_DIR / "index.html", media_type="text/html")

@app.get("/manifest.webmanifest")
def manifest():
    return FileResponse(STATIC_DIR / "manifest.webmanifest", media_type="application/manifest+json")

@app.get("/sw.js")
def service_worker():
    return FileResponse(STATIC_DIR / "sw.js", media_type="application/javascript")

@app.get("/healthz")
def healthz():
    return {"ok": True, "app": "Kinnu", "version": app.version}

@app.post("/api/auth/signup")
def signup(data: Signup):
    try:
        uid = create_user(data.username, data.password)
    except Exception:
        raise HTTPException(status_code=409, detail="Username already exists")
    return {"access_token": make_token(uid), "token_type": "bearer"}

@app.post("/api/auth/login")
def login(form: OAuth2PasswordRequestForm = Depends()):
    row = authenticate(form.username, form.password)
    if not row:
        raise HTTPException(status_code=401, detail="Incorrect username or password", headers={"WWW-Authenticate": "Bearer"})
    return {"access_token": make_token(int(row["id"])), "token_type": "bearer"}

@app.get("/api/me")
def me(user=Depends(current_user)):
    return {"id": user["id"], "username": user["username"]}

@app.get("/api/settings")
def get_settings(user=Depends(current_user)):
    with connect() as db:
        r = db.execute("SELECT web_enabled,auto_refresh,voice_enabled,memory_enabled FROM user_settings WHERE user_id=?", (user["id"],)).fetchone()
    return {k: bool(r[k]) for k in r.keys()} if r else {"web_enabled": True, "auto_refresh": True, "voice_enabled": True, "memory_enabled": True}

@app.post("/api/settings")
async def set_settings(payload: dict, user=Depends(current_user)):
    allowed = {k: int(bool(payload.get(k, True))) for k in ("web_enabled", "auto_refresh", "voice_enabled", "memory_enabled")}
    with connect() as db:
        db.execute("INSERT OR REPLACE INTO user_settings(user_id,web_enabled,auto_refresh,voice_enabled,memory_enabled) VALUES (?,?,?,?,?)", (user["id"], allowed["web_enabled"], allowed["auto_refresh"], allowed["voice_enabled"], allowed["memory_enabled"]))
    return allowed

@app.get("/api/conversations")
def conversations(user=Depends(current_user)):
    with connect() as db:
        rows = db.execute("SELECT id,title,created_at,updated_at FROM conversations WHERE user_id=? ORDER BY updated_at DESC", (user["id"],)).fetchall()
    return [dict(r) for r in rows]

@app.post("/api/chat")
def chat_endpoint(data: ChatIn, request: Request, user=Depends(current_user)):
    rate_limit(request)
    uid = int(user["id"])
    with connect() as db:
        conv_id = data.conversation_id
        user_settings = db.execute("SELECT web_enabled, memory_enabled FROM user_settings WHERE user_id=?", (uid,)).fetchone()
        if conv_id is not None:
            own = db.execute("SELECT id FROM conversations WHERE id=? AND user_id=?", (conv_id, uid)).fetchone()
            if not own:
                raise HTTPException(status_code=404, detail="Conversation not found")
        else:
            cur = db.execute("INSERT INTO conversations(user_id,title) VALUES (?,?)", (uid, data.message[:60].strip() or "New conversation"))
            conv_id = int(cur.lastrowid)
        rows = db.execute("SELECT role,content FROM messages WHERE conversation_id=? ORDER BY id", (conv_id,)).fetchall()
        mem_rows = db.execute("SELECT content FROM memories WHERE user_id=? ORDER BY importance DESC, COALESCE(last_used,created_at) DESC LIMIT ?", (uid, settings.max_memory_items)).fetchall()
        history = [{"role": r["role"], "content": r["content"]} for r in rows if r["role"] in ("user", "assistant")]
        memory_enabled = bool(user_settings["memory_enabled"]) if user_settings else True
        web_enabled = bool(user_settings["web_enabled"]) if user_settings else True
        memories = recall(uid, data.message, settings.max_memory_items) if (mem_rows and memory_enabled) else []
    answer, sources = chat(data.message, memories, history, recent_knowledge(), bool(data.web_search and web_enabled))
    with connect() as db:
        db.execute("INSERT INTO messages(conversation_id,role,content) VALUES (?,?,?)", (conv_id, "user", data.message))
        db.execute("INSERT INTO messages(conversation_id,role,content) VALUES (?,?,?)", (conv_id, "assistant", answer))
        db.execute("UPDATE conversations SET updated_at=CURRENT_TIMESTAMP WHERE id=?", (conv_id,))
    if memory_enabled:
        extract_memories(uid, data.message, answer)
    return {"conversation_id": conv_id, "answer": answer, "sources": sources}

@app.get("/api/conversations/{conversation_id}")
def conversation(conversation_id: int, user=Depends(current_user)):
    with connect() as db:
        row = db.execute("SELECT * FROM conversations WHERE id=? AND user_id=?", (conversation_id, user["id"])).fetchone()
        if not row: raise HTTPException(status_code=404, detail="Conversation not found")
        msgs = db.execute("SELECT id,role,content,created_at FROM messages WHERE conversation_id=? ORDER BY id", (conversation_id,)).fetchall()
    return {"id": row["id"], "title": row["title"], "messages": [dict(x) for x in msgs]}

@app.delete("/api/conversations/{conversation_id}")
def delete_conversation(conversation_id: int, user=Depends(current_user)):
    with connect() as db: db.execute("DELETE FROM conversations WHERE id=? AND user_id=?", (conversation_id, user["id"]))
    return {"ok": True}

@app.get("/api/memory")
def memory(user=Depends(current_user)):
    with connect() as db: rows = db.execute("SELECT id,content,importance,category,source,created_at,last_used FROM memories WHERE user_id=? ORDER BY importance DESC, id DESC", (user["id"],)).fetchall()
    return [dict(r) for r in rows]

@app.post("/api/memory")
def add_memory(data: MemoryIn, user=Depends(current_user)):
    with connect() as db: remember(int(user["id"]), data.content, importance=7, category="manual", source="user")
    return {"ok": True}

@app.delete("/api/memory/{memory_id}")
def delete_memory(memory_id: int, user=Depends(current_user)):
    with connect() as db: db.execute("DELETE FROM memories WHERE id=? AND user_id=?", (memory_id, user["id"]))
    return {"ok": True}

@app.get("/api/knowledge")
def knowledge(user=Depends(current_user)):
    with connect() as db:
        rows = db.execute("SELECT id,title,url,enabled,last_checked,status FROM knowledge_sources WHERE owner_user_id IS NULL OR owner_user_id=? ORDER BY title", (user["id"],)).fetchall()
    return [dict(r) for r in rows]

@app.post("/api/knowledge/source")
def add_source(data: SourceIn, user=Depends(current_user)):
    with connect() as db:
        db.execute("INSERT OR IGNORE INTO knowledge_sources(url,title,owner_user_id) VALUES (?,?,?)", (data.url, data.title, user["id"]))
    return {"ok": True}

@app.post("/api/knowledge/refresh")
def refresh(user=Depends(current_user)):
    return refresh_all()

@app.get("/api/knowledge/items")
def knowledge_items(user=Depends(current_user)):
    with connect() as db:
        rows = db.execute("SELECT title,url,summary,published_at,fetched_at FROM knowledge_items ORDER BY fetched_at DESC LIMIT 50").fetchall()
    return [dict(x) for x in rows]

@app.get("/api/files")
def list_files(user=Depends(current_user)):
    with connect() as db:
        rows = db.execute("SELECT id,filename,content_type,created_at FROM user_files WHERE user_id=? ORDER BY id DESC", (user["id"],)).fetchall()
    return [dict(x) for x in rows]

@app.post("/api/files")
async def upload_file(file: UploadFile = File(...), user=Depends(current_user)):
    if not file.filename: raise HTTPException(status_code=400, detail="Missing filename")
    data = await file.read()
    if len(data) > settings.max_upload_mb * 1024 * 1024: raise HTTPException(status_code=413, detail="File too large")
    safe = Path(file.filename).name
    uid_dir = Path(settings.storage_dir) / str(user["id"])
    uid_dir.mkdir(parents=True, exist_ok=True)
    target = uid_dir / f"{secrets.token_hex(8)}_{safe}"
    target.write_bytes(data)
    text = extract_text(safe, data)
    with connect() as db:
        cur = db.execute("INSERT INTO user_files(user_id,filename,stored_path,content_type,extracted_text) VALUES (?,?,?,?,?)", (user["id"], safe, str(target), file.content_type, text))
        fid = int(cur.lastrowid)
    return {"id": fid, "filename": safe, "extracted_chars": len(text), "preview": text[:5000]}

@app.post("/api/files/{file_id}/analyze")
def analyze_file(file_id: int, user=Depends(current_user)):
    with connect() as db:
        row = db.execute("SELECT filename,stored_path,extracted_text FROM user_files WHERE id=? AND user_id=?", (file_id, user["id"])).fetchone()
    if not row: raise HTTPException(status_code=404, detail="File not found")
    prompt = f"Analyze this user's document. Explain the main points, important facts, structure, possible errors, and useful conclusions.\n\nDOCUMENT:\n{row['extracted_text'][:80000]}"
    from .ai import ollama_chat
    answer = ollama_chat([{"role":"system","content":SYSTEM_PROMPT if False else "You are Kinnu, analyze documents carefully and distinguish extracted text from inferred conclusions."},{"role":"user","content":prompt}])
    return {"filename": row["filename"], "analysis": answer}

@app.post("/api/images/analyze")
async def analyze_image(file: UploadFile = File(...), prompt: str = "Describe this image in detail and identify useful text, objects, layout, and visual information.", user=Depends(current_user)):
    data = await file.read()
    if len(data) > settings.max_upload_mb * 1024 * 1024: raise HTTPException(status_code=413, detail="Image too large")
    answer = ollama_vision(data, prompt)
    return {"filename": file.filename, "analysis": answer}

@app.post("/api/images/generate")
def images_generate(data: ImagePrompt, user=Depends(current_user)):
    img = generate_image(data.prompt)
    return Response(content=img, media_type="image/png")

@app.post("/api/url/read")
def url_read(data: URLIn, user=Depends(current_user)):
    parsed = urlparse(data.url)
    if parsed.scheme not in {"http", "https"}:
        raise HTTPException(status_code=400, detail="Only http/https URLs are supported")
    if data.onion and not data.url.endswith(".onion"):
        raise HTTPException(status_code=400, detail="Onion mode is only for .onion URLs")
    if data.onion and not settings.tor_proxy:
        raise HTTPException(status_code=503, detail="Onion research is not configured. The local Tor proxy must be configured by the owner.")
    return fetch_url(data.url, onion=data.onion)

@app.get("/api/status")
def status_info(user=Depends(current_user)):
    status = {"ollama": False, "vision": False, "image_generation": bool(settings.openai_api_key), "web_search": settings.web_search, "onion_proxy": bool(settings.tor_proxy)}
    try:
        import httpx
        with httpx.Client(timeout=2) as c:
            r = c.get(settings.ollama_url.rstrip("/") + "/api/tags")
            status["ollama"] = r.is_success
    except Exception:
        pass
    return status
