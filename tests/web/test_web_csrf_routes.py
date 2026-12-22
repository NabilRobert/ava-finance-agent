"""Every web change checks the session's CSRF token (src/web/sessions.py): each route that
isn't a GET depends on `Change`, `LoginChange` or `from_ava_page`. A route that forgets is
found here, before it ships (the admin's entry fix once did)."""

from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute

from web.app import ROUTE_MODULES
from web.sessions import checked_change, checked_login, from_ava_page

CSRF_CHECKS = {checked_change, checked_login, from_ava_page}
READS = {"GET", "HEAD", "OPTIONS"}


def _called(dependant: Dependant) -> set[object]:
    """Every function the route depends on, however deep."""
    called: set[object] = {dependant.call}
    for inner in dependant.dependencies:
        called |= _called(inner)
    return called


def _methods(route: APIRoute) -> set[str]:
    return route.methods or set()  # typed optional; FastAPI always fills it


def _changes() -> list[APIRoute]:
    routes = [route for module in ROUTE_MODULES for route in module.router.routes]
    return [route for route in routes if isinstance(route, APIRoute) and _methods(route) - READS]


def test_the_sweep_sees_the_apps_changes() -> None:
    paths = {route.path for route in _changes()}
    assert "/api/daily-summary" in paths
    assert "/api/admin/entries/{entry_id}" in paths


def test_every_change_checks_the_sessions_csrf_token() -> None:
    unchecked = [
        f"{sorted(_methods(route))} {route.path}"
        for route in _changes()
        if not _called(route.dependant) & CSRF_CHECKS
    ]
    assert unchecked == []
