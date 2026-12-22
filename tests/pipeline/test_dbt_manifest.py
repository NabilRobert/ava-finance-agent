"""dbt's manifest, which Dagster reads the models from, is written again when it's missing
or older than any model, macro, test or seed (orchestration/assets.py)."""

import os
from pathlib import Path

from pipeline.orchestration.assets import manifest_is_stale


def _project(tmp_path: Path) -> tuple[Path, Path]:
    project = tmp_path / "transform"
    (project / "models").mkdir(parents=True)
    (project / "models" / "mart.sql").write_text("select 1")
    (project / "dbt_project.yml").write_text("name: x")
    manifest = project / "target" / "manifest.json"
    manifest.parent.mkdir()
    manifest.write_text("{}")
    return project, manifest


def _make_older(path: Path, seconds: int = 60) -> None:
    then = path.stat().st_mtime - seconds
    os.utime(path, (then, then))


def test_a_missing_manifest_is_stale(tmp_path: Path) -> None:
    project, manifest = _project(tmp_path)
    manifest.unlink()
    assert manifest_is_stale(manifest, project)


def test_a_manifest_newer_than_every_source_is_current(tmp_path: Path) -> None:
    project, manifest = _project(tmp_path)
    for source in (project / "models" / "mart.sql", project / "dbt_project.yml"):
        _make_older(source)
    assert not manifest_is_stale(manifest, project)


def test_an_edited_model_makes_the_manifest_stale(tmp_path: Path) -> None:
    project, manifest = _project(tmp_path)
    _make_older(project / "dbt_project.yml")
    _make_older(manifest, seconds=30)  # the model was edited after the last parse
    assert manifest_is_stale(manifest, project)


def test_an_edited_project_file_makes_the_manifest_stale(tmp_path: Path) -> None:
    project, manifest = _project(tmp_path)
    _make_older(project / "models" / "mart.sql")
    _make_older(manifest, seconds=30)
    assert manifest_is_stale(manifest, project)
