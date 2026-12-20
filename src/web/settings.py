"""The web back end's settings, from the environment or .env. Secrets never have defaults."""

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class MissingWebSettingError(RuntimeError):
    pass


class WebSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # The bot's token checks Telegram's login signature (D21); it never leaves the server.
    telegram_bot_token: str | None = Field(default=None, validation_alias="TELEGRAM_BOT_TOKEN")
    # For the login widget and invite links (t.me/<username>?start=join_...).
    telegram_bot_username: str | None = Field(
        default=None, validation_alias="TELEGRAM_BOT_USERNAME"
    )
    # The only account that may open the admin console (D23); never in the repo.
    admin_telegram_id: int | None = Field(default=None, validation_alias="AVA_ADMIN_TELEGRAM_ID")
    ava_url: str = Field(default="http://127.0.0.1:8000", validation_alias="AVA_URL")
    caller_key: str | None = Field(default=None, validation_alias="AVA_CALLER_KEY")
    admin_key: str | None = Field(default=None, validation_alias="AVA_ADMIN_KEY")
    # Signs the session cookie; `openssl rand -base64 32`.
    session_secret: str | None = Field(default=None, validation_alias="WEB_SESSION_SECRET")
    # Off only for local development over plain http.
    cookie_secure: bool = Field(default=True, validation_alias="WEB_COOKIE_SECURE")
    # The built Vue app (`npm run build` in web/); not served when the folder is missing.
    static_dir: Path = Field(default=Path("web/dist"), validation_alias="WEB_STATIC_DIR")
    # agent-observability's viewer, for the admin dashboard's trace links (D33); the same
    # address the pipeline's watcher reads.
    traces_url: str | None = Field(default=None, validation_alias="AVA_TRACES_QUERY_URL")
    # Who may name the visitor in X-Forwarded-For: the proxy in front (Caddy). On the server
    # Caddy arrives through Docker's published port, from the bridge, so compose sets the
    # bridge's range. Anyone else's X-Forwarded-For is ignored, so it can't be forged.
    trusted_proxies: str = Field(default="127.0.0.1", validation_alias="WEB_TRUSTED_PROXIES")
    # Cloudflare Turnstile in front of email codes (D74): the site key is public (the page's
    # widget), the secret is not. Local runs use Cloudflare's published test keys.
    turnstile_site_key: str | None = Field(default=None, validation_alias="TURNSTILE_SITE_KEY")
    turnstile_secret_key: str | None = Field(default=None, validation_alias="TURNSTILE_SECRET_KEY")
    # Whether the page offers email sign-in (D82): off until a sending domain exists, so the
    # page shows only Telegram and the /web link. It also needs the Turnstile site key.
    email_signin_on: bool = Field(default=False, validation_alias="EMAIL_SIGNIN_ON")

    def require(self, value: str | None, name: str) -> str:
        if not value:
            raise MissingWebSettingError(
                f"{name} is not set: add it to .env (see .env.example) and start the web again"
            )
        return value
