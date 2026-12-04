"""Runs a real Ava for the benchmark: `ava index-help`, then `ava serve`, as subprocesses.

They run in the folder holding .env, so Ava itself reads SUMOPOD_API_KEY for embeddings;
every other setting comes from the environment the benchmark hands them, whose AVA_ names
win over .env.
"""

import asyncio
import socket
import subprocess
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import httpx

AVA = str(Path(sys.executable).parent / "ava")  # the venv's own `ava` command
HOST = "127.0.0.1"
START_TIMEOUT_SECONDS = 60.0
POLL_SECONDS = 0.5


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind((HOST, 0))
        return int(probe.getsockname()[1])


async def _wait_until_up(base_url: str) -> None:
    deadline = asyncio.get_running_loop().time() + START_TIMEOUT_SECONDS
    async with httpx.AsyncClient(base_url=base_url) as client:
        while asyncio.get_running_loop().time() < deadline:
            try:
                if (await client.get("/openapi.json")).status_code == httpx.codes.OK:
                    return
            except httpx.TransportError:
                pass
            await asyncio.sleep(POLL_SECONDS)
    raise TimeoutError(f"Ava didn't start on {base_url} within {START_TIMEOUT_SECONDS:.0f} s")


@asynccontextmanager
async def ava_server(environment: dict[str, str], env_dir: Path) -> AsyncIterator[str]:
    """Indexes the help, starts Ava, yields its base URL, and stops it afterwards."""
    subprocess.run([AVA, "index-help"], env=environment, cwd=env_dir, check=True)  # noqa: S603
    port = _free_port()
    server = subprocess.Popen(  # noqa: S603 -- the venv's own command, fixed arguments
        [AVA, "serve", "--host", HOST, "--port", str(port)], env=environment, cwd=env_dir
    )
    try:
        base_url = f"http://{HOST}:{port}"
        await _wait_until_up(base_url)
        yield base_url
    finally:
        server.terminate()
        server.wait(timeout=30)
