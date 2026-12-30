"""The web back end's settings, from the environment or .env. Secrets never have defaults."""

from pathlib import Path
from typing import Self

from pydantic import AliasChoices, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from ava.plans.start_date import PlansStartOn
from ava.support_email import SupportEmail

# Cloudflare's published Turnstile test secrets (developers.cloudflare.com/turnstile, "Testing"):
# always pass, always fail, and "token already spent". Fine on a laptop; on the server the
# first would let every bot through, so the web refuses to start with any of them.
CLOUDFLARE_TEST_SECRETS = frozenset(
    {
        "1x0000000000000000000000000000000AA",
        "2x0000000000000000000000000000000AA",
        "3x0000000000000000000000000000000AA",
    }
)
TEST_TURNSTILE_ON_SERVER = (
    "TURNSTILE_SECRET_KEY is one of Cloudflare's test secrets, which pass every check, and "
    "WEB_COOKIE_SECURE is on, as on the server: put the real Turnstile pair from Cloudflare's "
    "dashboard in .env, or remove both Turnstile keys while email sign-in is off. For local "
    "runs over plain http, set WEB_COOKIE_SECURE=false."
)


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
    # Whether an email on no account may open one here (D94). Off by default and absent from
    # the server's files until WhatsApp is live and the sign-up was tested by hand. It needs
    # EMAIL_SIGNIN_ON too, and Ava reads the same WEB_SIGNUP_ON and refuses on its own.
    web_signup_on: bool = Field(default=False, validation_alias="WEB_SIGNUP_ON")
    # Whether the page offers "Laporkan / Usulkan" and the admin's inbox (D98); Ava, the bot
    # and WhatsApp read the same REPORTS_ON. Off until agreement v8 is live.
    reports_on: bool = Field(default=False, validation_alias="REPORTS_ON")
    # The email pages give people who need help, from the agreement's contact (support_email.py).
    support_email: SupportEmail = Field(default=None, validation_alias="AVA_OPERATOR_CONTACT")
    # The day plans start (D129, D135): from then the menu offers Paket. Ava reads the same
    # setting and decides each person's own day; this side only shows or hides the page.
    plans_start_on: PlansStartOn = Field(
        default=None, validation_alias=AliasChoices("AVA_PLANS_START_ON", "PLANS_START_ON")
    )

    @model_validator(mode="after")
    def refuse_test_turnstile_on_server(self) -> Self:
        """A loud start-up failure beats a silent pass: the dev .env's test keys copied to the
        server would let every Turnstile check through, unseen until bots arrive."""
        if self.cookie_secure and self.turnstile_secret_key in CLOUDFLARE_TEST_SECRETS:
            raise ValueError(TEST_TURNSTILE_ON_SERVER)
        return self

    def require(self, value: str | None, name: str) -> str:
        if not value:
            raise MissingWebSettingError(
                f"{name} is not set: add it to .env (see .env.example) and start the web again"
            )
        return value
