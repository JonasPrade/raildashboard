from __future__ import annotations


import pytest

from dashboard_backend.crud import api_keys as api_keys_crud
from dashboard_backend.schemas.users import UserRole
from dashboard_backend.services.exceptions import RoutingUpstreamError
from tests.api.conftest import basic_auth_header


PROJECT_ID = 999  # arbitrary integer; project row does not need to exist for route storage

def _make_feature(cache_key: str = "testhash001", distance_m: float = 1200.5) -> dict:
    return {
        "type": "Feature",
        "geometry": {
            "type": "LineString",
            "coordinates": [[7.0, 51.0], [7.5, 51.5]],
        },
        "properties": {
            "distance_m": distance_m,
            "duration_ms": 480000,
            "profile": "rail_default",
            "graph_version": "test-graph",
            "bbox": [7.0, 51.0, 7.5, 51.5],
            "details": {},
            "cache_key": cache_key,
        },
    }


VALID_FEATURE = _make_feature()

CALCULATE_PAYLOAD = {
    "waypoints": [
        {"lat": 51.0, "lon": 7.0},
        {"lat": 51.5, "lon": 7.5},
    ],
    "profile": "rail_default",
    "options": {},
}


# ---------------------------------------------------------------------------
# Confirm route  POST /projects/{id}/routes
# ---------------------------------------------------------------------------

def test_create_route_requires_auth(client, routing_stub):
    response = client.post(
        f"/api/v1/projects/{PROJECT_ID}/routes",
        json={"feature": VALID_FEATURE},
    )
    assert response.status_code == 401
    assert routing_stub.calls == 0


def test_create_route_forbidden_for_viewer(client, create_user, routing_stub):
    create_user("viewer-r", "secret123", UserRole.viewer)
    response = client.post(
        f"/api/v1/projects/{PROJECT_ID}/routes",
        json={"feature": VALID_FEATURE},
        headers=basic_auth_header("viewer-r", "secret123"),
    )
    assert response.status_code == 403


def test_create_route_api_key_needs_project_edit_scope(client, create_user, db_session, routing_stub):
    admin = create_user("admin-r", "secret123", UserRole.admin)
    _, read_only = api_keys_crud.create_api_key(db_session, admin, "ro", ["mcp.access"])
    _, editing = api_keys_crud.create_api_key(db_session, admin, "rw", ["mcp.access", "project.edit"])

    def confirm(token):
        return client.post(
            f"/api/v1/projects/{PROJECT_ID}/routes",
            json={"feature": VALID_FEATURE},
            headers={"Authorization": f"Bearer {token}"},
        )

    assert confirm(read_only).status_code == 403
    assert confirm(editing).status_code == 201


def test_create_route_success(client, create_user, routing_stub):
    create_user("planner", "secret123", UserRole.editor)
    headers = basic_auth_header("planner", "secret123")

    response = client.post(
        f"/api/v1/projects/{PROJECT_ID}/routes",
        json={"feature": VALID_FEATURE},
        headers=headers,
    )
    assert response.status_code == 201
    data = response.json()
    assert data["project_id"] == PROJECT_ID
    assert data["distance_m"] == pytest.approx(1200.5)
    assert data["duration_ms"] == 480000
    assert data["geom_geojson"]["type"] == "LineString"
    # Confirm does NOT call the routing service
    assert routing_stub.calls == 0

    # Second call with a different feature → second route stored for same project
    response2 = client.post(
        f"/api/v1/projects/{PROJECT_ID}/routes",
        json={"feature": _make_feature(cache_key="testhash002", distance_m=2500.0)},
        headers=headers,
    )
    assert response2.status_code == 201
    assert response2.json()["project_id"] == PROJECT_ID
    assert routing_stub.calls == 0


def test_list_routes_returns_routes(client, create_user, routing_stub):
    create_user("planner", "secret123", UserRole.editor)
    headers = basic_auth_header("planner", "secret123")

    post_response = client.post(
        f"/api/v1/projects/{PROJECT_ID}/routes",
        json={"feature": VALID_FEATURE},
        headers=headers,
    )
    assert post_response.status_code == 201

    list_response = client.get(f"/api/v1/projects/{PROJECT_ID}/routes")
    assert list_response.status_code == 200
    payload = list_response.json()
    assert isinstance(payload, list)
    assert len(payload) == 1
    assert payload[0]["project_id"] == PROJECT_ID


# ---------------------------------------------------------------------------
# Calculate route  POST /routes/calculate
# ---------------------------------------------------------------------------

def test_calculate_route_returns_422_when_no_path(client, create_user, routing_stub):
    create_user("planner", "secret123", UserRole.editor)
    headers = basic_auth_header("planner", "secret123")
    routing_stub.next_response = {"paths": []}

    response = client.post(
        "/api/v1/routes/calculate",
        json=CALCULATE_PAYLOAD,
        headers=headers,
    )
    assert response.status_code == 422
    assert "routing service returned no paths" in response.json()["detail"]


def test_calculate_route_returns_502_on_upstream_error(client, create_user, routing_stub):
    create_user("planner", "secret123", UserRole.editor)
    headers = basic_auth_header("planner", "secret123")
    routing_stub.next_exception = RoutingUpstreamError("upstream boom")

    response = client.post(
        "/api/v1/routes/calculate",
        json=CALCULATE_PAYLOAD,
        headers=headers,
    )
    assert response.status_code == 502
    assert response.json()["detail"] == "upstream boom"


def test_calculate_route_with_networks_and_deviation(client, create_user, routing_stub, db_session):
    from dashboard_backend.models.projects.project import Project

    project = Project(
        name="NBS",
        is_draft=False,
        geojson_representation=(
            '{"type":"FeatureCollection","features":[{"type":"Feature","properties":{},'
            '"geometry":{"type":"LineString","coordinates":[[7.0,51.0],[7.5,51.5]]}}]}'
        ),
    )
    db_session.add(project)
    db_session.commit()
    create_user("planner", "secret123", UserRole.editor)
    response = client.post(
        "/api/v1/routes/calculate",
        json={
            **CALCULATE_PAYLOAD,
            "networks": {"construction": True},
            "compare_project_id": project.id,
        },
        headers=basic_auth_header("planner", "secret123"),
    )
    assert response.status_code == 200
    properties = response.json()["properties"]
    assert properties["profile"] == "rail_flex"
    assert properties["networks"] == {
        "construction": True,
        "proposed": False,
        "track_classes": ["rail"],
        "bridge_gaps": False,
    }
    assert {"if": "railway_status == PROPOSED", "multiply_by": "0"} in routing_stub.last_request[
        "custom_model"
    ]["priority"]
    # The stub's route is the stored line itself.
    assert properties["deviation"]["route_within_corridor_share"] == 1.0
    assert properties["sections"][0]["track_status"] == "existing"


def test_calculate_route_ignores_unknown_network(client, create_user, routing_stub):
    create_user("planner", "secret123", UserRole.editor)
    response = client.post(
        "/api/v1/routes/calculate",
        json={**CALCULATE_PAYLOAD, "networks": {"subway": True}},
        headers=basic_auth_header("planner", "secret123"),
    )
    # Unknown switches are ignored by the schema and never reach the router.
    assert response.status_code == 200
    assert routing_stub.last_request == {"profile": "rail_default", "custom_model": None}


def test_calculate_route_with_track_classes(client, create_user, routing_stub):
    create_user("planner", "secret123", UserRole.editor)
    response = client.post(
        "/api/v1/routes/calculate",
        json={**CALCULATE_PAYLOAD, "networks": {"track_classes": ["subway", "tram"]}},
        headers=basic_auth_header("planner", "secret123"),
    )
    assert response.status_code == 200
    assert routing_stub.last_request["profile"] == "rail_flex"
    assert response.json()["properties"]["networks"]["track_classes"] == ["subway", "tram"]


def test_calculate_route_rejects_rail_with_other_class(client, create_user, routing_stub):
    create_user("planner", "secret123", UserRole.editor)
    for networks in (
        {"track_classes": ["rail", "tram"]},
        {"track_classes": ["unknown"]},
        {"track_classes": []},
    ):
        response = client.post(
            "/api/v1/routes/calculate",
            json={**CALCULATE_PAYLOAD, "networks": networks},
            headers=basic_auth_header("planner", "secret123"),
        )
        assert response.status_code == 422, networks


# ---------------------------------------------------------------------------
# Input limits  POST /routes/calculate
# ---------------------------------------------------------------------------

def test_calculate_route_rejects_unknown_options(client, create_user, routing_stub):
    create_user("planner", "secret123", UserRole.editor)
    headers = basic_auth_header("planner", "secret123")

    response = client.post(
        "/api/v1/routes/calculate",
        json={**CALCULATE_PAYLOAD, "options": {"algorithm": "alternative_route"}},
        headers=headers,
    )
    assert response.status_code == 422
    assert routing_stub.calls == 0


def test_calculate_route_accepts_allowed_options(client, create_user, routing_stub):
    create_user("planner", "secret123", UserRole.editor)
    headers = basic_auth_header("planner", "secret123")
    routing_stub.next_response = {"paths": []}

    response = client.post(
        "/api/v1/routes/calculate",
        json={**CALCULATE_PAYLOAD, "options": {"instructions": False}},
        headers=headers,
    )
    assert response.status_code == 422  # passes validation, stub returns no path
    assert "routing service returned no paths" in response.json()["detail"]


def test_calculate_route_rejects_too_many_waypoints(client, create_user, routing_stub):
    from dashboard_backend.schemas.routes import MAX_ROUTE_WAYPOINTS

    create_user("planner", "secret123", UserRole.editor)
    headers = basic_auth_header("planner", "secret123")
    waypoints = [{"lat": 51.0 + i * 0.001, "lon": 7.0} for i in range(MAX_ROUTE_WAYPOINTS + 1)]

    response = client.post(
        "/api/v1/routes/calculate",
        json={**CALCULATE_PAYLOAD, "waypoints": waypoints},
        headers=headers,
    )
    assert response.status_code == 422
    assert routing_stub.calls == 0
