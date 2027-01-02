from typing import Annotated

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

_PLACEHOLDER_SECRETS = {
    "change-me-to-a-secure-random-key",
    "secret",
    "changeme",
    "",
}
_PLACEHOLDER_DB_PASSWORDS = {
    "change-me-db-password",
    "password",
    "changeme",
    "",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="", extra="ignore")

    app_name: str = "SupportRAG AI"
    app_version: str = "1.0.0"
    debug: bool = False

    # Server
    host: str = "127.0.0.1"
    port: int = 8000

    # Security
    secret_key: str = "change-me-to-a-secure-random-key"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 30

    # Rate limiting (per client IP, per minute)
    rate_limit_login_per_minute: int = 10
    rate_limit_chat_per_minute: int = 30

    # File uploads & policies
    upload_dir: str = "./uploads"
    policies_dir: str = "./policies"
    policy_sync_interval_seconds: float = 2.0

    # Database
    database_url_override: str = Field(default="", validation_alias="DATABASE_URL")
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "supportrag"
    postgres_user: str = "supportrag_user"
    postgres_password: str = "change-me-db-password"

    # ChromaDB
    chroma_host: str = "localhost"
    chroma_port: int = 8001

    # LLM
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"

    # CORS
    backend_cors_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    @field_validator("backend_cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: list[str] | str) -> list[str]:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @model_validator(mode="after")
    def validate_production_secrets(self) -> "Settings":
        if not self.debug:
            if self.secret_key in _PLACEHOLDER_SECRETS or len(self.secret_key) < 32:
                import warnings

                warnings.warn(
                    "SECRET_KEY is using a weak or placeholder value. "
                    "Set a strong random SECRET_KEY (>=32 chars) in environment before production use.",
                    stacklevel=2,
                )
            if (
                not self.database_url_override.startswith("sqlite")
                and self.postgres_password in _PLACEHOLDER_DB_PASSWORDS
            ):
                import warnings

                warnings.warn(
                    "POSTGRES_PASSWORD is using a placeholder value. "
                    "Set a strong POSTGRES_PASSWORD in environment before production use.",
                    stacklevel=2,
                )
        return self

    @property
    def database_url(self) -> str:
        if self.database_url_override:
            return self.database_url_override
        return (
            f"postgresql+psycopg2://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


settings = Settings()