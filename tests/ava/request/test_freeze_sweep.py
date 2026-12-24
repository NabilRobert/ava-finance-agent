"""The Freeze sweep (D102): every route that checks a person through `refusal_of` says what it
does with their data, and only the known corrections may leave a frozen person through.

A new route that changes something is refused while frozen unless it's added here on
purpose: reading is "read", and a change is "record" unless it corrects or deletes what the
person already has. Routes behind admit() always record (request/gates.py).
"""

import ast
from dataclasses import dataclass
from pathlib import Path

API = Path(__file__).parents[3] / "src" / "ava" / "api"
ROUTE_METHODS = ("get", "post", "put", "patch", "delete")

# The person's rights while frozen: changing or deleting what they have, their settings,
# a report to the operator, and unlinking a chat. Everything else that changes is refused.
CORRECTIONS = {
    ("POST", "/v1/people/{user_id}/assets"),  # switching assets on or off
    ("PATCH", "/v1/categories/{category_id}"),
    ("DELETE", "/v1/categories/{category_id}"),
    ("DELETE", "/v1/entries/drafts/{draft_id}"),
    ("POST", "/v1/people/{user_id}/holdings/deletion"),
    ("DELETE", "/v1/people/{user_id}/holdings/deletion"),
    ("POST", "/v1/people/{user_id}/reports"),
    ("DELETE", "/v1/holdings/drafts/{draft_id}"),
    ("PATCH", "/v1/entries/{entry_id}"),
    ("DELETE", "/v1/entries/{entry_id}"),
    ("DELETE", "/v1/attachments/{attachment_id}"),
    ("PATCH", "/v1/people/{user_id}/sheet"),  # the sheet's settings, its disconnect
    ("POST", "/v1/people/{user_id}/whatsapp/codes"),  # connecting a chat records nothing
}


@dataclass(frozen=True)
class GuardCall:
    where: str  # file:line, for the failure message
    route: tuple[str, str] | None  # (method, path); None inside a helper
    use: str | None  # the literal use passed; None when it isn't a literal


def _route_of(function: ast.AsyncFunctionDef | ast.FunctionDef) -> tuple[str, str] | None:
    for decorator in function.decorator_list:
        if not (isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute)):
            continue
        if decorator.func.attr in ROUTE_METHODS and decorator.args:
            path = decorator.args[0]
            if isinstance(path, ast.Constant) and isinstance(path.value, str):
                return decorator.func.attr.upper(), path.value
    return None


def _use_of(call: ast.Call) -> str | None:
    last = call.args[-1] if len(call.args) == 3 else None
    return last.value if isinstance(last, ast.Constant) and isinstance(last.value, str) else None


def _is_guard(call: ast.Call) -> bool:
    return isinstance(call.func, ast.Name) and call.func.id == "refusal_of"


def _guard_calls() -> list[GuardCall]:
    found: list[GuardCall] = []
    for source in sorted(API.glob("*.py")):
        tree = ast.parse(source.read_text(encoding="utf-8"))
        for function in tree.body:
            if not isinstance(function, ast.AsyncFunctionDef | ast.FunctionDef):
                continue
            route = _route_of(function)
            for node in ast.walk(function):
                if isinstance(node, ast.Call) and _is_guard(node):
                    where = f"{source.name}:{node.lineno}"
                    found.append(GuardCall(where, route, _use_of(node)))
    return found


def test_the_sweep_finds_the_guarded_routes() -> None:
    assert len(_guard_calls()) > 40  # the sweep reads what it should: ~45 calls in 2026-12


def test_every_guard_names_its_use() -> None:
    unnamed = [
        call.where for call in _guard_calls() if call.use not in ("read", "correct", "record")
    ]
    assert unnamed == []


def test_reads_read_and_only_the_known_corrections_correct() -> None:
    wrong: list[str] = []
    for call in _guard_calls():
        if call.route is None:
            expected = "record"  # a helper serves changes; record unless listed as a route
        elif call.route[0] == "GET":
            expected = "read"
        elif call.route in CORRECTIONS:
            expected = "correct"
        else:
            expected = "record"
        if call.use != expected:
            wrong.append(f"{call.where} {call.route}: {call.use}, expected {expected}")
    assert wrong == []


def test_every_listed_correction_is_still_a_route() -> None:
    routes = {call.route for call in _guard_calls()}
    assert CORRECTIONS - routes == set()
