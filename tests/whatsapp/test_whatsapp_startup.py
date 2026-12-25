"""Starting the WhatsApp service (`ava-whatsapp run`): the HTTP clients' own logs are kept
to warnings, since WAHA's request URLs carry the chat's LID or phone number."""

import logging
from collections.abc import Iterator

import pytest
from fastapi import FastAPI

from ava.telemetry import ENDPOINT_ENV
from whatsapp import app
from whatsapp.app import HTTP_CLIENT_LOGGERS
from whatsapp.settings import CheckedSettings

from ..support.whatsapp_fixtures import settings_environment


@pytest.fixture
def started(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[FastAPI]]:
    """`run` with the server and the app stubbed out: what it would have served. The loggers
    are put back afterwards, so other tests see their usual levels."""
    for name, value in settings_environment().items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv(ENDPOINT_ENV, raising=False)
    stub, served = FastAPI(), list[FastAPI]()

    def create_stub(_settings: CheckedSettings) -> FastAPI:
        return stub

    def serve(whatsapp: FastAPI, **_options: object) -> None:  # host, port, access_log
        served.append(whatsapp)

    monkeypatch.setattr(app, "create_whatsapp_app", create_stub)
    monkeypatch.setattr(app.uvicorn, "run", serve)
    loggers = [logging.getLogger(name) for name in HTTP_CLIENT_LOGGERS]
    levels = [logger.level for logger in loggers]
    for logger in loggers:
        logger.setLevel(logging.INFO)  # as if something had turned INFO on
    app.run()
    yield served
    for logger, level in zip(loggers, levels, strict=True):
        logger.setLevel(level)


@pytest.mark.parametrize("name", HTTP_CLIENT_LOGGERS)
def test_after_startup_the_http_clients_log_warnings_only(
    started: list[FastAPI], name: str
) -> None:
    assert len(started) == 1  # the service did start
    assert logging.getLogger(name).getEffectiveLevel() == logging.WARNING
