from pathlib import Path
from urllib.parse import urlparse

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
LOCAL_DATABASE_HOSTS = {"localhost", "127.0.0.1", "::1"}


def normalize_database_url(url: str) -> str:
    """Accept Render's postgres:// and postgresql:// URLs for the psycopg driver."""
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://") :]
    scheme, separator, rest = url.partition("://")
    if separator and scheme == "postgresql":
        return "postgresql+psycopg://" + rest
    return url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(ENV_FILE), extra="ignore")

    database_url: str = "postgresql+psycopg://smartroster:smartroster@localhost:5433/smartroster"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    app_env: str = "development"

    @model_validator(mode="after")
    def guard_database(self) -> "Settings":
        self.database_url = normalize_database_url(self.database_url)
        host = (urlparse(self.database_url).hostname or "").lower()
        if self.app_env.strip().lower() == "production" and host in LOCAL_DATABASE_HOSTS:
            raise ValueError("APP_ENV=production cannot use a local database URL.")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


settings = Settings()
