"""The compose files' YAML, as the deploy tests read it (ops/deploy/compose.prod.yaml and
ops/waha/compose.dev.yaml).

A compose file is untyped YAML; these list the keys the tests read. No service has them
all: each test reads only the keys its service has, and a missing one fails it with a
KeyError, as it would without these types.
"""

from pathlib import Path
from typing import TypedDict

import yaml


class ComposeLogging(TypedDict):
    """A service's log driver and its rotation."""

    driver: str
    options: dict[str, str]  # max-size, max-file


class ComposeService(TypedDict):
    """One service."""

    image: str
    command: list[str]
    environment: dict[str, str]
    env_file: str | list[str]  # one file, or several read in order
    depends_on: dict[str, dict[str, str]]  # by service: {"condition": "service_healthy"}
    healthcheck: dict[str, list[str]]  # "test": the command
    secrets: list[str]
    logging: ComposeLogging
    mem_limit: str
    ports: list[str]
    user: str
    read_only: bool
    cap_drop: list[str]
    security_opt: list[str]
    profiles: list[str]
    volumes: list[str]


class ComposeFile(TypedDict):
    """A whole compose file: its services, and the secrets they may name."""

    services: dict[str, ComposeService]
    secrets: dict[str, dict[str, str]]  # by name: {"file": the path on the host}


def compose_file(path: Path) -> ComposeFile:
    return yaml.safe_load(path.read_text())
