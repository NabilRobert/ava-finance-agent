"""No float anywhere money, a price or a rate is worked out for holdings (AS10; assets
phase 3: "a float anywhere money or a rate is worked out: 0"). Read from the source, so a
float can't slip in unnoticed through a path the other tests don't run."""

import ast
from pathlib import Path

import ava

MONEY_MODULES = (
    "holdings/asset_units.py",
    "holdings/price_sources.py",
    "holdings/price_fetch.py",
    "holdings/worth.py",
    "holdings/worth_store.py",
)


def _floats_in(path: Path) -> list[str]:
    found: list[str] = []
    for node in ast.walk(ast.parse(path.read_text(), filename=str(path))):
        if isinstance(node, ast.Constant) and isinstance(node.value, float):
            found.append(f"{path.name}:{node.lineno} the float {node.value!r}")
        if isinstance(node, ast.Name) and node.id == "float":
            found.append(f"{path.name}:{node.lineno} float")
    return found


def test_the_holdings_money_code_has_no_floats() -> None:
    package = Path(ava.__file__).parent
    found = [finding for name in MONEY_MODULES for finding in _floats_in(package / name)]
    assert found == []
