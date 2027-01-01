"""The Freeze sweep (D102): every route that checks a person through `refusal_of` says what it
does with their data, and only the known corrections may leave a frozen person through.

A new route that changes something is refused while frozen unless it's added here on
purpose: reading is "read", and a change is "record" unless it corrects or deletes what the
person already has, or is part of paying ("pay": refused by a Freeze, open while frozen for
not paying, D160). Routes behind admit() always record (request/gates.py).

The routes come from Ava's own routers (api/app.py: ROUTERS), so paths built from
constants read as served. The uses come from the code: the guard's third argument, given by
position, as a literal or a local name set to one (or to one of two, for a route with two
uses), or a helper's `use` parameter, which every caller passes by keyword.
"""

import ast
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from fastapi.routing import APIRoute

from ava.api.app import ROUTERS

API = Path(__file__).parents[3] / "src" / "ava" / "api"
USE_PARAMETER = "use"

type Route = tuple[str, str]  # (method, path)
type Function = ast.AsyncFunctionDef | ast.FunctionDef
type ServedMap = dict[tuple[str, str], list[Route]]

# The person's rights while frozen: changing or deleting what they have, their settings,
# a report to the operator, and unlinking a chat. Everything else that changes is refused.
# The assets switch is a correction both ways: on records nothing and sends nothing out,
# and it can cancel a pending holdings deletion. The sheet's "on" is a TWO_USES "record"
# instead, because it starts writes to Google, the use a Freeze pauses (D102).
CORRECTIONS: set[Route] = {
    ("POST", "/v1/people/{user_id}/assets"),  # switching assets on or off
    ("PATCH", "/v1/categories/{category_id}"),
    ("DELETE", "/v1/categories/{category_id}"),
    ("DELETE", "/v1/entries/drafts/{draft_id}"),
    ("POST", "/v1/people/{user_id}/holdings/deletion"),
    ("DELETE", "/v1/people/{user_id}/holdings/deletion"),
    ("PATCH", "/v1/people/{user_id}/holdings/kinds/{kind_id}"),
    ("DELETE", "/v1/people/{user_id}/holdings/kinds/{kind_id}"),
    ("PUT", "/v1/people/{user_id}/holdings/kinds/fixed/{kind}"),
    ("POST", "/v1/people/{user_id}/reports"),
    ("DELETE", "/v1/holdings/drafts/{draft_id}"),
    ("PATCH", "/v1/people/{user_id}/holdings/{holding_id}"),
    ("PATCH", "/v1/people/{user_id}/holdings/{holding_id}/amounts/{amount_id}"),
    ("DELETE", "/v1/people/{user_id}/holdings/{holding_id}/amounts/{amount_id}"),
    ("POST", "/v1/people/{user_id}/holdings/{holding_id}/close"),
    ("PATCH", "/v1/entries/{entry_id}"),
    ("DELETE", "/v1/entries/{entry_id}"),
    ("POST", "/v1/entries/{entry_id}/loan-preview"),  # shown before either; saves nothing (D162)
    ("DELETE", "/v1/attachments/{attachment_id}"),
    ("PATCH", "/v1/people/{user_id}/sheet"),  # the sheet's settings, its disconnect
    ("DELETE", "/v1/people/{user_id}/plan-request"),  # cancelling an unpaid sign-up (D132)
    ("DELETE", "/v1/people/{user_id}/contact-number"),  # taking back what they gave (D153)
    ("POST", "/v1/people/{user_id}/whatsapp/codes"),  # connecting a chat records nothing
    ("POST", "/v1/people/{user_id}/bell/seen"),  # clearing the bell keeps nothing new (D142)
    ("POST", "/v1/plan/reminder-seen"),  # closing the pop-up keeps nothing new (bug 272)
}
# Routes with two uses, one a Freeze refuses and one it allows: a switch whose "on" records
# and whose "off" withdraws a use, and a number whose first is new and whose change corrects.
TWO_USES: set[Route] = {
    ("POST", "/v1/people/{user_id}/sheet/choice"),
    ("POST", "/v1/people/{user_id}/sheet/entries"),
}
# Paying: signing up, sending a proof, typing the code (D160), and the number given for it,
# whose change corrects (the agreement: changed at any time, D153).
PAYING: set[Route] = {
    ("POST", "/v1/people/{user_id}/plan-request"),
    ("POST", "/v1/people/{user_id}/plan-request/proofs"),
    ("POST", "/v1/people/{user_id}/plan-request/activation"),
}
# A first username is for paying too, as a sign-up needs one (bug 268).
PAY_OR_CORRECT: set[Route] = {
    ("PUT", "/v1/people/{user_id}/contact-number"),
    ("POST", "/v1/people/{user_id}/username"),
}
# Helpers that show what admit() just saved: a read, as the save itself was gated.
READS_AFTER_SAVE = {("holding_edits", "_saved")}


@dataclass(frozen=True)
class GuardCall:
    where: str  # file:line, for the failure message
    routes: tuple[Route, ...]  # the routes served; empty for a helper's own guard
    helper: tuple[str, str] | None  # (module, function) when a helper calls a helper
    uses: frozenset[str]  # the literal uses passed; empty when the sweep can't tell


def _served_routes() -> ServedMap:
    """(module, function) -> the routes it serves, from the routers Ava includes."""
    served: dict[tuple[str, str], list[Route]] = defaultdict(list)
    for router in ROUTERS:
        for route in router.routes:
            if not isinstance(route, APIRoute):
                continue
            module = route.endpoint.__module__.rsplit(".", 1)[-1]
            for method in sorted(route.methods or ()):
                served[(module, route.endpoint.__name__)].append((method, route.path))
    return served


def _literals(node: ast.expr | None) -> frozenset[str]:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return frozenset({node.value})
    if isinstance(node, ast.IfExp):
        return _literals(node.body) | _literals(node.orelse)
    return frozenset()


def _assigned(function: Function, name: str) -> frozenset[str]:
    """The literals a local name is set to inside the function."""
    for node in ast.walk(function):
        if isinstance(node, ast.AnnAssign | ast.Assign):
            targets = [node.target] if isinstance(node, ast.AnnAssign) else node.targets
            if any(isinstance(target, ast.Name) and target.id == name for target in targets):
                return _literals(node.value)
    return frozenset()


def _calls_of(function: Function, name: str) -> list[ast.Call]:
    return [
        node
        for node in ast.walk(function)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == name
    ]


def _keyword_use(call: ast.Call) -> frozenset[str]:
    for keyword in call.keywords:
        if keyword.arg == USE_PARAMETER:
            return _literals(keyword.value)
    return frozenset()


def _functions(tree: ast.Module) -> list[Function]:
    return [node for node in tree.body if isinstance(node, ast.AsyncFunctionDef | ast.FunctionDef)]


def _helper_callers(
    tree: ast.Module, module: str, helper: str, served: ServedMap
) -> list[GuardCall]:
    found: list[GuardCall] = []
    for function in _functions(tree):
        routes = tuple(served.get((module, function.name), []))
        for call in _calls_of(function, helper):
            where = f"{module}.py:{call.lineno} via {helper}"
            caller = None if routes else (module, function.name)
            found.append(GuardCall(where, routes, caller, _keyword_use(call)))
    return found


def _calls_in(tree: ast.Module, module: str, served: ServedMap) -> list[GuardCall]:
    found: list[GuardCall] = []
    for function in _functions(tree):
        routes = tuple(served.get((module, function.name), []))
        for call in _calls_of(function, "refusal_of"):
            use = call.args[2] if len(call.args) == 3 else None
            if isinstance(use, ast.Name) and use.id == USE_PARAMETER and not routes:
                found.extend(_helper_callers(tree, module, function.name, served))
                continue
            uses = _assigned(function, use.id) if isinstance(use, ast.Name) else _literals(use)
            found.append(GuardCall(f"{module}.py:{call.lineno}", routes, None, uses))
    return found


def _guard_calls() -> list[GuardCall]:
    served = _served_routes()
    found: list[GuardCall] = []
    for source in sorted(API.glob("*.py")):
        tree = ast.parse(source.read_text(encoding="utf-8"))
        found.extend(_calls_in(tree, source.stem, served))
    return found


def _expected(route: Route) -> frozenset[str]:
    if route[0] == "GET":
        return frozenset({"read"})
    if route in TWO_USES:
        return frozenset({"record", "correct"})
    if route in PAYING:
        return frozenset({"pay"})
    if route in PAY_OR_CORRECT:
        return frozenset({"pay", "correct"})
    return frozenset({"correct" if route in CORRECTIONS else "record"})


def _problems(call: GuardCall) -> list[str]:
    if call.helper is not None:
        expected = frozenset({"read" if call.helper in READS_AFTER_SAVE else "record"})
        return [] if call.uses == expected else [f"{call.where}: {sorted(call.uses)}"]
    if not call.routes:
        is_recording = call.uses == frozenset({"record"})  # a helper's own guard serves changes
        return [] if is_recording else [f"{call.where}: {sorted(call.uses)}"]
    return [
        f"{call.where} {route}: {sorted(call.uses)}, expected {sorted(_expected(route))}"
        for route in call.routes
        if call.uses != _expected(route)
    ]


def test_the_sweep_finds_the_guarded_routes() -> None:
    assert len(_guard_calls()) > 40  # the sweep reads what it should: ~50 calls in 2026-12


def test_every_guard_names_its_use() -> None:
    unnamed = [call.where for call in _guard_calls() if not call.uses]
    assert unnamed == []


def test_reads_read_and_only_the_known_corrections_correct() -> None:
    wrong = [problem for call in _guard_calls() for problem in _problems(call)]
    assert wrong == []


def test_every_listed_correction_and_two_use_route_is_still_a_route() -> None:
    routes = {route for call in _guard_calls() for route in call.routes}
    assert (CORRECTIONS | TWO_USES | PAYING | PAY_OR_CORRECT) - routes == set()
