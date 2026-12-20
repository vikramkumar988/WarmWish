"""Privacy, authorization, and static route/import isolation tests (P4-10)."""

from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

import app
from handlers import draw as draw_handler
from handlers import reveal as reveal_handler
from services import assignments_store, database, refs
from services.constants import GROUP_STATUS_OPEN, MEMBER_STATUS_WITHDRAWN
from services.context import build_context
from tests.conftest import ORGANIZER_SUB, make_event, make_group, make_member

GROUP_ID = "9f3a1c2b7d4e8a10"

_ALLOWED_ROUTES: frozenset[str] = frozenset(
    {
        "POST /groups",
        "GET /groups",
        "GET /groups/{id}",
        "DELETE /groups/{id}",
        "PUT /groups/{id}/settings",
        "POST /groups/{id}/invite",
        "POST /groups/{id}/join",
        "GET /groups/{id}/members",
        "GET /groups/{id}/me",
        "PUT /groups/{id}/wishlist",
        "PUT /groups/{id}/delivery-preferences",
        "PUT /groups/{id}/gift-progress",
        "PUT /groups/{id}/exclusions",
        "PUT /groups/{id}/wish",
        "GET /groups/{id}/wishes",
        "GET /groups/{id}/kindness",
        "PUT /groups/{id}/kindness",
        "POST /groups/{id}/kindness",
        "POST /groups/{id}/draw",
        "GET /groups/{id}/integrity",
        "GET /groups/{id}/reveal",
        "POST /groups/{id}/withdraw",
        "GET /groups/{id}/rescue-tasks",
        "POST /groups/{id}/rescue-tasks/{taskId}/resolve",
        "POST /groups/{id}/complete",
    }
)

_ALLOWED_ASSIGNMENTS_STORE_IMPORTERS: frozenset[str] = frozenset(
    {
        "handlers/draw.py",
        "handlers/reveal.py",
        "handlers/gift_progress.py",
        "handlers/withdraw.py",
        "handlers/delete_group.py",
        "services/draw_service.py",
    }
)


def test_route_table_contains_no_list_assignments_route():
    assert set(app.ROUTES.keys()) == _ALLOWED_ROUTES
    for route_key, target in app.ROUTES.items():
        assert "assignments" not in route_key.lower()
        assert "list_assignments" not in target.lower()


def test_only_approved_handlers_import_assignments_store():
    backend_dir = Path(__file__).resolve().parents[2]
    importers: set[str] = set()
    for folder in ("handlers", "services"):
        for path in (backend_dir / folder).glob("*.py"):
            rel = f"{folder}/{path.name}"
            if rel == "services/assignments_store.py":
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module == "services":
                    if any(alias.name == "assignments_store" for alias in node.names):
                        importers.add(rel)
                elif isinstance(node, ast.ImportFrom) and node.module == "services.assignments_store":
                    importers.add(rel)
                elif isinstance(node, ast.Import):
                    if any(alias.name == "services.assignments_store" for alias in node.names):
                        importers.add(rel)
    assert importers <= _ALLOWED_ASSIGNMENTS_STORE_IMPORTERS
    progress = (backend_dir / "handlers/gift_progress.py").read_text(encoding="utf-8")
    progress_calls = {
        node.attr for node in ast.walk(ast.parse(progress))
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
        and node.value.id == "assignments_store"
    }
    assert progress_calls == {"get_own"}
    deletion = (backend_dir / "handlers/delete_group.py").read_text(encoding="utf-8")
    calls = {
        node.attr for node in ast.walk(ast.parse(deletion))
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
        and node.value.id == "assignments_store"
    }
    assert calls == {"query_all_keys_for_group"}


def test_reveal_ignores_tampered_query_body_and_path_params_and_scopes_organizer(aws_tables):
    make_group(group_id=GROUP_ID, status=GROUP_STATUS_OPEN, put_item=True)
    subs = [ORGANIZER_SUB, "u1", "u2"]
    for idx, sub in enumerate(subs):
        make_member(
            group_id=GROUP_ID,
            user_sub=sub,
            display_name=f"Person {idx}",
            wishlist=[f"item-{idx}"],
            put_item=True,
        )

    draw_handler.handle_draw(
        build_context(make_event("POST /groups/{id}/draw", sub=ORGANIZER_SUB, path_params={"id": GROUP_ID}))
    )

    u1_own = assignments_store.get_own(GROUP_ID, "u1", consistent=True)
    u1_rec_name = database.get_member(GROUP_ID, u1_own["recipientSub"])["displayName"]

    # Member u1 tries to impersonate u2 or organizer via query, body, and extra pathParameters.
    tampered_event = make_event(
        "GET /groups/{id}/reveal",
        sub="u1",
        path_params={"id": GROUP_ID, "sub": "u2", "giverSub": ORGANIZER_SUB},
        query={"sub": "u2", "giverSub": ORGANIZER_SUB, "memberRef": refs.member_ref(GROUP_ID, "u2")},
        body={"sub": "u2", "userSub": ORGANIZER_SUB},
    )
    resp = reveal_handler.handle_reveal(build_context(tampered_event))
    data = json.loads(resp["body"])["data"]
    assert data["recipient"]["displayName"] == u1_rec_name

    # Organizer reveal returns only the organizer's own recipient.
    org_own = assignments_store.get_own(GROUP_ID, ORGANIZER_SUB, consistent=True)
    org_rec_name = database.get_member(GROUP_ID, org_own["recipientSub"])["displayName"]
    org_resp = reveal_handler.handle_reveal(
        build_context(make_event("GET /groups/{id}/reveal", sub=ORGANIZER_SUB, path_params={"id": GROUP_ID}))
    )
    org_data = json.loads(org_resp["body"])["data"]
    assert org_data["recipient"]["displayName"] == org_rec_name


@pytest.mark.parametrize(
    ("route_key", "extra_params"),
    [
        ("POST /groups/{id}/draw", {}),
        ("GET /groups/{id}/integrity", {}),
        ("GET /groups/{id}/reveal", {}),
        ("POST /groups/{id}/withdraw", {}),
        ("GET /groups/{id}/rescue-tasks", {}),
        ("POST /groups/{id}/rescue-tasks/{taskId}/resolve", {"taskId": "t_1"}),
        ("POST /groups/{id}/complete", {}),
    ],
)
def test_part4_routes_enforce_401_404_and_403_via_lambda_handler(aws_tables, route_key, extra_params):
    make_group(group_id=GROUP_ID, status=GROUP_STATUS_OPEN, put_item=True)
    make_member(group_id=GROUP_ID, user_sub=ORGANIZER_SUB, put_item=True)
    make_member(group_id=GROUP_ID, user_sub="member-active", put_item=True)
    make_member(
        group_id=GROUP_ID,
        user_sub="member-withdrawn",
        member_status=MEMBER_STATUS_WITHDRAWN,
        put_item=True,
    )

    params = {"id": GROUP_ID, **extra_params}

    # Missing JWT -> 401
    unauth = app.lambda_handler(make_event(route_key, sub=None, path_params=params), None)
    assert unauth["statusCode"] == 401

    # Outsider -> 404
    outsider = app.lambda_handler(make_event(route_key, sub="outsider", path_params=params), None)
    assert outsider["statusCode"] == 404

    # Withdrawn member -> 404
    withdrawn = app.lambda_handler(
        make_event(route_key, sub="member-withdrawn", path_params=params), None
    )
    assert withdrawn["statusCode"] == 404

    # Non-organizer on organizer-only routes -> 403
    if route_key in {
        "POST /groups/{id}/draw",
        "GET /groups/{id}/rescue-tasks",
        "POST /groups/{id}/rescue-tasks/{taskId}/resolve",
        "POST /groups/{id}/complete",
    }:
        forbidden = app.lambda_handler(
            make_event(route_key, sub="member-active", path_params=params), None
        )
        assert forbidden["statusCode"] == 403
