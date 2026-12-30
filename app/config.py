"""Configuration centrale, lue depuis le fichier .env."""
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    ollama_url: str = "http://localhost:11434"
    llm_model: str = "qwen3:8b"
    embed_model: str = "qwen3-embedding:0.6b"
    qdrant_url: str = "http://localhost:6333"
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_password: SecretStr
    litellm_url: str = "http://localhost:4000"
    litellm_master_key: SecretStr      # obligatoire
    langsmith_tracing: bool = False
    api_key: SecretStr | None = None   # clé d'accès à l'API


settings = Settings()
