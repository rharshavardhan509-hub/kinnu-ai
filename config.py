from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    secret_key: str = ""
    db_path: str = "./data/kinnu.db"
    storage_dir: str = "./storage"

    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.2:3b"
    ollama_vision_model: str = "qwen2.5vl:3b"

    web_search: bool = True
    web_timeout_seconds: int = 15
    max_upload_mb: int = 25

    knowledge_refresh_hours: int = 24
    knowledge_max_items_per_source: int = 20

    # Optional image generation provider.
    openai_api_key: str = ""
    openai_image_model: str = "gpt-image-1"

    # Optional Tor SOCKS5 proxy for user-supplied onion URLs.
    tor_proxy: str = ""

    token_expire_minutes: int = 60 * 24
    max_memory_items: int = 1000
    auto_memory_extraction: bool = True
    rate_limit_per_minute: int = 60
    bind_host: str = "127.0.0.1"


settings = Settings()


def effective_secret_key() -> str:
    import secrets as _secrets
    from pathlib import Path
    if settings.secret_key:
        return settings.secret_key
    path = Path("./data/.kinnu_secret")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        value = path.read_text(encoding="utf-8").strip()
        if value:
            return value
    value = _secrets.token_urlsafe(64)
    path.write_text(value, encoding="utf-8")
    try:
        path.chmod(0o600)
    except OSError:
        pass
    return value
