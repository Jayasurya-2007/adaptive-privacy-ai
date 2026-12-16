from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    app_name: str = "Adaptive Privacy-Aware AI Assistant"
    environment: str = "development"
    database_url: str = f"sqlite:///{(BASE_DIR / 'storage' / 'adaptive_privacy.db').as_posix()}"
    jwt_secret_key: str = ""
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 120
    aes_master_key: str = ""
    upload_dir: str = str(BASE_DIR / "storage" / "uploads")
    faiss_dir: str = str(BASE_DIR / "storage" / "faiss_index")
    max_upload_mb: int = 15
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2:1b"
    embedding_model: str = "all-MiniLM-L6-v2"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    tesseract_cmd: str = ""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
