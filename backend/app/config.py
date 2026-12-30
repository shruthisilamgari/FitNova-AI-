"""Settings come from environment variables or .env. No secret is ever sent to the browser."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    app_env: str = "development"  # development | production
    app_url: str = "http://localhost:8010"
    database_url: str = "postgresql+psycopg://fitnova@127.0.0.1:5439/fitnova"
    secret_key: str = ""  # required in production; also derives the journal encryption key
    log_level: str = "INFO"

    # AI: providers are tried in this order; those without configuration are skipped.
    ai_provider_order: str = "gemini,groq,openrouter,ollama"
    ai_timeout_seconds: float = 120
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.8-flash"
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-20b"
    openrouter_api_key: str = ""
    openrouter_model: str = "openrouter/auto"
    openrouter_vision_model: str = ""
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = ""
    ollama_vision_model: str = ""

    # Uploads
    upload_store: str = "disk"  # disk | database (for hosts without a permanent disk, such as Vercel)
    upload_dir: Path = ROOT / "var" / "uploads"
    daily_upload_bytes: int = 1_220_000_000  # 1.22 GB per user per day

    # Exercise videos live in frontend/videos. To keep them elsewhere, give the https address of the folder that holds them.
    video_base_url: str = ""

    # Email (guardian consent and password reset)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""

    # Payments
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_price_advanced: str = ""
    stripe_price_premium: str = ""

    # Web Push
    vapid_public_key: str = ""
    vapid_private_key: str = ""
    vapid_subject: str = ""
    cron_secret: str = ""

    # Wearables: Google Health API (Fitbit and other sources linked to a Google account)
    google_health_client_id: str = ""
    google_health_client_secret: str = ""

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def email_configured(self) -> bool:
        return bool(self.smtp_host and self.smtp_from)

    @property
    def effective_secret(self) -> str:
        if self.secret_key:
            return self.secret_key
        if self.is_production:
            raise RuntimeError("SECRET_KEY must be set when APP_ENV=production")
        return "fitnova-development-only-secret"


@lru_cache
def get_settings() -> Settings:
    return Settings()
