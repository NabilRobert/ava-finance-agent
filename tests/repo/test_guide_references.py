"""The guide's code references still point at code that exists (code rule 23).

The guide (docs/guide.md and docs/guide/*.md) names code as `path: name`, such as
`src/ava/request/gates.py: admit` or `lib/money.ts: loadingAmount`, sometimes with several names
(`gates.py: admit, stored_key`) or a member (`recording.py: Recorder.step`). The path may
be cut short to its last parts; it must end the path of at least one file in the repo, and
each name must be defined in one of those files. A rename or a move that leaves the guide
behind fails here, and the failure lists every stale reference.

KNOWN_STALE holds the references already stale when this test came in. They are the guide's
to fix (docs/ is outside the tests' refactor); the list only shrinks, and a fixed one fails
`test_each_known_stale_reference_is_still_stale` until its line is deleted.
"""

import ast
import re
from collections.abc import Iterator
from functools import cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GUIDES = [ROOT / "docs" / "guide.md", *sorted((ROOT / "docs" / "guide").glob("*.md"))]
# Where referenced code lives; build output, dependencies and caches are left out.
CODE_FOLDERS = (
    "src",
    "web/src",
    "web/scripts",
    "web/tests",
    "web/e2e",
    "tests/support",
    "ops",
    "transform",
    "scripts",
)
CODE_SUFFIXES = (".py", ".ts", ".vue", ".sql", ".yaml", ".yml", ".sh", ".js")
# Found stale at 21ab711, when this test was added: names renamed, moved or gone.
KNOWN_STALE = frozenset(
    {
        "docs/guide.md: `warehouse.py: apply_deletions`",
        "docs/guide/asset-kinds.md: `ava/holdings/kind_choice.py: settle_kind`",
        "docs/guide/asset-kinds.md: `ava/api/holdings.py: _worth_json`",
        "docs/guide/asset-kinds.md: `holding_deletion.py: delete_holdings_now`",
        "docs/guide/telegram.md: `draft_edits.py: _changed`",
        "docs/guide/telegram.md: `people.py: ask_to_join`",
        "docs/guide/whatsapp.md: `whatsapp_connect.py: is_on_another_account`",
    }
)
# `path: name, name`: a code file's path, a colon, then one or more names.
REFERENCE = re.compile(
    r"`(?P<path>[\w./-]+(?:" + "|".join(re.escape(suffix) for suffix in CODE_SUFFIXES) + r"))"
    r":\s*(?P<names>[\w.]+(?:\(\))?(?:,\s*[\w.]+(?:\(\))?)*)`"
)


def references_in(guide: Path) -> Iterator[tuple[str, str]]:
    """Every (path, name) the guide names, one per name."""
    for match in REFERENCE.finditer(guide.read_text()):
        for name in match["names"].split(","):
            yield match["path"], name.strip().removesuffix("()")


@cache
def code_files() -> dict[Path, tuple[str, ...]]:
    """Every code file, with its path's parts from the repo's root."""
    found: dict[Path, tuple[str, ...]] = {}
    for folder in CODE_FOLDERS:
        for path in (ROOT / folder).rglob("*"):
            if path.suffix in CODE_SUFFIXES:
                found[path] = path.relative_to(ROOT).parts
    return found


def files_ending_in(short_path: str) -> list[Path]:
    """The repo's code files whose path ends in these parts (`render/view.py`)."""
    wanted = Path(short_path).parts
    return [path for path, parts in code_files().items() if parts[-len(wanted) :] == wanted]


@cache
def python_names(path: Path) -> frozenset[str]:
    """Every name the module defines, at any depth, and `Class.member` for class members."""
    module = ast.parse(path.read_text())
    names = set(_assigned_names(module.body))
    for node in ast.walk(module):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            names.add(node.name)
        if isinstance(node, ast.ClassDef):
            names.update(f"{node.name}.{member}" for member in _assigned_names(node.body))
    return frozenset(names)


def _assigned_names(body: list[ast.stmt]) -> Iterator[str]:
    """The names a block of statements defines: functions, assignments and type aliases."""
    for statement in body:
        if isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            yield statement.name
        elif isinstance(statement, ast.Assign):
            yield from (target.id for target in statement.targets if isinstance(target, ast.Name))
        elif isinstance(statement, ast.AnnAssign | ast.TypeAlias):
            target = statement.target if isinstance(statement, ast.AnnAssign) else statement.name
            if isinstance(target, ast.Name):
                yield target.id


def is_defined_in(path: Path, name: str) -> bool:
    if path.suffix == ".py":
        if name in python_names(path):
            return True
        # A column of a table (`ledger_entries.source`): the table is defined, the column named.
        head, _, tail = name.partition(".")
        return bool(tail) and head in python_names(path) and f'"{tail}"' in path.read_text()
    # TypeScript, Vue, SQL, YAML and shell: the name stands as a whole word in the file.
    return re.search(rf"(?<![\w.]){re.escape(name)}\b", path.read_text()) is not None


@cache
def stale_references() -> frozenset[str]:
    """Each reference whose file or name is gone, as `guide: `path: name``."""
    stale: set[str] = set()
    for guide in GUIDES:
        for short_path, name in references_in(guide):
            if not any(is_defined_in(path, name) for path in files_ending_in(short_path)):
                stale.add(f"{guide.relative_to(ROOT)}: `{short_path}: {name}`")
    return frozenset(stale)


def test_the_guide_names_code_references_to_check() -> None:
    assert sum(1 for guide in GUIDES for _ in references_in(guide)) > 100


def test_every_code_reference_in_the_guide_exists() -> None:
    assert sorted(stale_references() - KNOWN_STALE) == []


def test_each_known_stale_reference_is_still_stale() -> None:
    """A fixed one is deleted from KNOWN_STALE, so the list only shrinks."""
    assert sorted(KNOWN_STALE - stale_references()) == []
