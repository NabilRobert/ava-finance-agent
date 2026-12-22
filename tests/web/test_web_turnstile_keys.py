"""The web won't start on the server with Cloudflare's test Turnstile secret, which passes
every check: a dev .env copied to the server must fail loudly, not let bots through."""

import pytest
from pydantic import ValidationError

from web.settings import CLOUDFLARE_TEST_SECRETS, WebSettings

ALWAYS_PASSING = min(CLOUDFLARE_TEST_SECRETS)  # "1x…AA": passes every check
REAL_LOOKING = "0x4AAAAAAA-not-a-real-secret"


def _settings(*, is_cookie_secure: bool, secret: str | None) -> WebSettings:
    values: dict[str, object] = {"WEB_COOKIE_SECURE": is_cookie_secure}
    if secret is not None:
        values["TURNSTILE_SECRET_KEY"] = secret
    return WebSettings.model_validate(values)


def test_the_test_secret_on_a_server_stops_the_start_with_what_to_set() -> None:
    with pytest.raises(ValidationError, match="real Turnstile pair"):
        _settings(is_cookie_secure=True, secret=ALWAYS_PASSING)


def test_the_test_secret_is_fine_for_local_runs_over_http() -> None:
    assert (
        _settings(is_cookie_secure=False, secret=ALWAYS_PASSING).turnstile_secret_key
        == ALWAYS_PASSING
    )


def test_a_real_secret_on_a_server_starts() -> None:
    assert (
        _settings(is_cookie_secure=True, secret=REAL_LOOKING).turnstile_secret_key == REAL_LOOKING
    )


def test_no_secret_on_a_server_starts_with_email_sign_in_unusable() -> None:
    assert _settings(is_cookie_secure=True, secret=None).cookie_secure is True
