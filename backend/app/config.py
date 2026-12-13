from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "CareerMate AI"
    database_url: str = "sqlite:///./careermate.db"
    secret_key: str = "dev-careermate-secret-key-change-in-production"
    token_encryption_key: str = ""
    access_token_expire_minutes: int = 60 * 24

    frontend_url: str = "http://localhost:5173"
    backend_url: str = "http://localhost:8000"

    # Backend-only AI configuration
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    # Security, Admin & Abuse Protection
    admin_emails: str = ""
    turnstile_site_key: str = ""
    turnstile_secret_key: str = ""
    require_captcha_on_try: bool = False
    dev_mode_reset_preview: bool = True
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = ""

    # Observability (optional Sentry / OTel)
    sentry_dsn: str = ""
    log_level: str = "INFO"

    # Official Notion OAuth configuration
    notion_client_id: str = ""
    notion_client_secret: str = ""
    notion_redirect_uri: str = "http://localhost:8000/api/notion/oauth/callback"
    notion_api_version: str = "2022-06-28"
    notion_oauth_authorize_url: str = "https://api.notion.com/v1/oauth/authorize"
    notion_oauth_token_url: str = "https://api.notion.com/v1/oauth/token"
    notion_api_base_url: str = "https://api.notion.com/v1"


@lru_cache
def get_settings() -> Settings:
    return Settings()
