"""The order of the image's build steps (Dockerfile). Docker repeats a step when a file copied
before it changes, so a file copied too early makes a release store every library again
(about 1 GB compressed in each image) though none of them changed."""

from pathlib import Path

DOCKERFILE = Path(__file__).resolve().parents[2] / "Dockerfile"
LIBRARY_INSTALL = "RUN uv sync --locked --no-dev --no-install-project"
FILES_THAT_DECIDE_THE_LIBRARIES = {"pyproject.toml", "uv.lock"}


def _files_copied_before_the_libraries() -> set[str]:
    """Files from the repo only: `COPY --from` takes a pinned image's file instead."""
    pipeline_stage = DOCKERFILE.read_text().split(" AS pipeline\n")[1]
    steps_before = pipeline_stage.split(LIBRARY_INSTALL)[0].splitlines()
    copied: set[str] = set()
    for step in steps_before:
        if step.startswith("COPY ") and "--from=" not in step:
            copied.update(step.split()[1:-1])
    return copied


def test_only_a_library_change_installs_the_libraries_again() -> None:
    assert LIBRARY_INSTALL in DOCKERFILE.read_text()
    assert _files_copied_before_the_libraries() == FILES_THAT_DECIDE_THE_LIBRARIES
