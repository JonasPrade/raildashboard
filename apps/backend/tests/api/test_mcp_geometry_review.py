"""MCP App "Geometrie-Prüfung": view payloads, proposal store (propose / apply /
discard), permissions, response size and the Apps protocol contract
(docs/features/feature-mcp-app-geometrie.md). Routing is the conftest stub."""

from __future__ import annotations

import json
import math
from datetime import timedelta

import pytest

from dashboard_backend.mcp.tools import geometry_review
from dashboard_backend.models.change_tracking import ChangeLog
from dashboard_backend.models.geometry_proposal import GeometryProposal
from dashboard_backend.models.projects.project import Project
from dashboard_backend.models.projects.project_group import ProjectGroup
from dashboard_backend.models.railway_infrastructure.operational_point import OperationalPoint
from dashboard_backend.models.routes import Route
from dashboard_backend.schemas.users import UserRole
from dashboard_backend.services import geometry_proposals
from tests.api.test_mcp_server import (  # noqa: F401 - fixtures
    HEADERS,
    _call,
    _key_for,
    _post,
    _role_user,
    admin_token,
    mcp_client,
)

RESOURCE_URI = "ui://raildashboard/geometry-review.html"
APPS_EXTENSION = {"io.modelcontextprotocol/ui": {"mimeTypes": ["text/html;profile=mcp-app"]}}

EXISTING_LINE = json.dumps(
    {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "LineString", "coordinates": [[8.0, 50.0], [8.0, 50.5]]},
                "properties": {},
            },
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [8.0, 50.0]},
                "properties": {"name": "Alt", "op_id": "XALT", "feature_type": "operational_point"},
            },
        ],
    }
)


def _seed(db):
    project = Project(name="ABS Test", is_draft=False, geojson_representation=EXISTING_LINE)
    koeln = OperationalPoint(op_id="KK", name="Köln Hbf", type="station", latitude=50.94, longitude=6.96)
    dortmund = OperationalPoint(
        op_id="EDO", name="Dortmund Hbf", type="station", latitude=51.52, longitude=7.46
    )
    db.add_all([project, koeln, dortmund])
    db.commit()
    return project, koeln, dortmund


def _structured(result):
    assert result["isError"] is False, result
    return result["structuredContent"]


def _error_text(result):
    assert result["isError"] is True, result
    return result["content"][0]["text"]


def _propose_route(client, token, project, koeln, dortmund):
    return _call(
        client,
        token,
        "geometry_propose",
        {"project_id": project.id, "waypoints": [koeln.id, dortmund.id], "mode": "replace"},
    )


def _changelogs(db, project):
    return db.query(ChangeLog).filter_by(project_id=project.id).count()


# --- views -------------------------------------------------------------------


def test_show_project_view(mcp_client, admin_token, db_session):
    project, _, _ = _seed(db_session)
    result = _call(mcp_client, admin_token, "show_geometry_review", {"project_id": project.id})
    view = _structured(result)
    assert view["view"] == "project"
    assert view["can_edit"] is True
    assert view["project"]["id"] == project.id
    assert view["project"]["editable"] is True
    assert view["project"]["aggregated_from_subprojects"] is False
    assert 55 < view["project"]["length_km"] < 56
    assert view["project"]["line_km_by_origin"] == {"unknown": pytest.approx(55.6, abs=0.1)}
    assert view["bbox"] == [8.0, 50.0, 8.0, 50.5]
    assert view["simplified"] is False and view["vertices"] == 3 == view["vertices_original"]
    line, point = view["geojson"]["features"]
    assert line["properties"]["index"] == 0 and line["properties"]["origin"] == "unknown"
    assert line["properties"]["railway_class"] == "none"
    assert point["properties"] == {
        "index": 1,
        "name": "Alt",
        "op_id": "XALT",
        "feature_type": "operational_point",
    }
    assert {f["check"] for f in view["findings"]} >= {"length_missing"}
    # Without Apps the text lists the findings and how to fix them.
    text = result["content"][0]["text"]
    assert "length_missing" in text and "route_project_geometry" in text

    same = _structured(
        _call(mcp_client, admin_token, "geometry_review_get", {"project_id": project.id})
    )
    assert same["project"] == view["project"]


def test_show_needs_exactly_one_target(mcp_client, admin_token, db_session):
    assert "Genau eines" in _error_text(_call(mcp_client, admin_token, "show_geometry_review"))


def test_show_group_view(mcp_client, admin_token, db_session):
    group = ProjectGroup(name="Testgruppe", short_name="TG", color="#000000")
    # A two-point line without stored length: chords + length_missing.
    sketched = Project(name="Skizze", is_draft=False, geojson_representation=EXISTING_LINE)
    empty = Project(name="Leer", is_draft=False)
    draft = Project(name="Entwurf", is_draft=True)
    for p in (sketched, empty, draft):
        p.project_groups = [group]
    db_session.add_all([group, sketched, empty, draft])
    db_session.commit()

    result = _call(mcp_client, admin_token, "show_geometry_review", {"project_group": "TG"})
    view = _structured(result)
    assert view["view"] == "group"
    assert view["project_group"] == {"id": group.id, "short_name": "TG", "name": "Testgruppe"}
    assert view["checked"] == 2
    assert view["counts"] == {"no_geometry": 1, "chords": 1, "length_missing": 1}
    assert view["truncated"] is False
    # Most findings first.
    assert [(p["name"], p["findings_count"]) for p in view["projects"]] == [
        ("Skizze", 2),
        ("Leer", 1),
    ]
    assert view["projects"][1]["checks"] == ["no_geometry"]
    assert "geojson" not in view
    assert "Leer" in result["content"][0]["text"]


def test_large_geometry_is_simplified_in_the_response_only(mcp_client, admin_token, db_session):
    coords = [[8.0 + i * 1e-4, 50.0 + 0.01 * math.sin(i / 10)] for i in range(5000)]
    geojson = json.dumps(
        {"type": "FeatureCollection", "features": [
            {"type": "Feature", "geometry": {"type": "LineString", "coordinates": coords},
             "properties": {"geometry_source": "manual"}}
        ]}
    )
    project = Project(name="Lang", is_draft=False, geojson_representation=geojson)
    db_session.add(project)
    db_session.commit()

    view = _structured(
        _call(mcp_client, admin_token, "show_geometry_review", {"project_id": project.id})
    )
    assert view["simplified"] is True
    assert view["vertices_original"] == 5000
    assert view["vertices"] <= 4000
    line = view["geojson"]["features"][0]
    assert len(line["geometry"]["coordinates"]) == view["vertices"]
    assert line["geometry"]["coordinates"][0] == [8.0, 50.0]
    db_session.refresh(project)
    assert project.geojson_representation == geojson


# --- propose / apply / discard ----------------------------------------------


def test_propose_route_does_not_write(mcp_client, admin_token, db_session, routing_stub):
    project, koeln, dortmund = _seed(db_session)
    result = _propose_route(mcp_client, admin_token, project, koeln, dortmund)
    view = _structured(result)
    assert view["view"] == "proposal"
    proposal = view["proposal"]
    assert len(proposal["proposal_id"]) == 32
    assert proposal["kind"] == "route"
    assert proposal["expires_at"].endswith("Z")
    assert 55 < proposal["length_before_km"] < 56
    assert proposal["length_after_km"] is not None and proposal["length_after_km"] < 100
    assert proposal["deviation"] is not None
    assert proposal["geojson"]["features"][0]["properties"]["origin"] == "routing_existing"
    # Current geometry stays in the payload; the bbox covers both.
    assert view["project"]["id"] == project.id
    assert view["bbox"] == [7.0, 50.0, 8.0, 51.5]
    # The proposal id is for the view, not for the model's text.
    assert proposal["proposal_id"] not in result["content"][0]["text"]

    db_session.refresh(project)
    assert project.geojson_representation == EXISTING_LINE
    assert _changelogs(db_session, project) == 0
    assert db_session.query(Route).filter_by(project_id=project.id).count() == 0
    assert db_session.get(GeometryProposal, proposal["proposal_id"]) is not None


def test_propose_edit_does_not_write(mcp_client, admin_token, db_session):
    project, _, _ = _seed(db_session)
    view = _structured(
        _call(
            mcp_client,
            admin_token,
            "geometry_propose",
            {"project_id": project.id, "remove_feature_indices": [1], "add_operational_points": ["KK"]},
        )
    )
    proposal = view["proposal"]
    assert proposal["kind"] == "edit"
    assert proposal["deviation"] is None
    assert [f["properties"].get("op_id") for f in proposal["geojson"]["features"]] == [None, "KK"]
    db_session.refresh(project)
    assert project.geojson_representation == EXISTING_LINE
    assert _changelogs(db_session, project) == 0


def test_propose_rejects_mixed_or_empty_arguments(mcp_client, admin_token, db_session):
    project, koeln, dortmund = _seed(db_session)
    mixed = _call(
        mcp_client,
        admin_token,
        "geometry_propose",
        {"project_id": project.id, "waypoints": [koeln.id, dortmund.id], "replace": True},
    )
    assert "nicht beides" in _error_text(mixed)
    empty = _call(mcp_client, admin_token, "geometry_propose", {"project_id": project.id})
    assert "Keine Änderung" in _error_text(empty)


def test_apply_writes_changelog_route_and_deletes_proposal(
    mcp_client, admin_token, db_session, routing_stub
):
    project, koeln, dortmund = _seed(db_session)
    proposal_id = _structured(_propose_route(mcp_client, admin_token, project, koeln, dortmund))[
        "proposal"
    ]["proposal_id"]

    result = _structured(
        _call(mcp_client, admin_token, "geometry_apply", {"proposal_id": proposal_id})
    )
    assert result["applied"] is True
    assert result["project_id"] == project.id and result["proposal_id"] == proposal_id
    assert result["length_differs"] is True
    assert "revert_project_change" in result["hint"]
    assert result["review"]["view"] == "project"

    db_session.refresh(project)
    features = json.loads(project.geojson_representation)["features"]
    assert [f["geometry"]["coordinates"] for f in features] == [[[7.0, 51.0], [7.5, 51.5]]]
    assert _changelogs(db_session, project) == 1
    assert db_session.query(Route).filter_by(project_id=project.id).count() == 1
    db_session.expire_all()
    assert db_session.get(GeometryProposal, proposal_id) is None

    again = _call(mcp_client, admin_token, "geometry_apply", {"proposal_id": proposal_id})
    assert "nicht gefunden oder abgelaufen" in _error_text(again)
    assert _changelogs(db_session, project) == 1


def test_apply_edit_proposal(mcp_client, admin_token, db_session):
    project, _, _ = _seed(db_session)
    proposal_id = _structured(
        _call(
            mcp_client,
            admin_token,
            "geometry_propose",
            {"project_id": project.id, "remove_feature_indices": [1]},
        )
    )["proposal"]["proposal_id"]
    _structured(_call(mcp_client, admin_token, "geometry_apply", {"proposal_id": proposal_id}))
    db_session.refresh(project)
    assert len(json.loads(project.geojson_representation)["features"]) == 1
    assert _changelogs(db_session, project) == 1
    assert db_session.query(Route).filter_by(project_id=project.id).count() == 0


def test_expired_proposal_is_refused(mcp_client, admin_token, db_session, monkeypatch):
    project, _, _ = _seed(db_session)
    proposal_id = _structured(
        _call(
            mcp_client,
            admin_token,
            "geometry_propose",
            {"project_id": project.id, "replace": True},
        )
    )["proposal"]["proposal_id"]
    real_now = geometry_proposals._now
    monkeypatch.setattr(geometry_proposals, "_now", lambda: real_now() + timedelta(minutes=16))

    result = _call(mcp_client, admin_token, "geometry_apply", {"proposal_id": proposal_id})
    assert "nicht gefunden oder abgelaufen" in _error_text(result)
    db_session.refresh(project)
    assert project.geojson_representation == EXISTING_LINE
    assert _changelogs(db_session, project) == 0

    # The next proposal purges it.
    _structured(
        _call(mcp_client, admin_token, "geometry_propose", {"project_id": project.id, "replace": True})
    )
    db_session.expire_all()
    assert db_session.get(GeometryProposal, proposal_id) is None


def test_changed_geometry_is_a_conflict(mcp_client, admin_token, db_session):
    project, _, _ = _seed(db_session)
    proposal_id = _structured(
        _call(mcp_client, admin_token, "geometry_propose", {"project_id": project.id, "replace": True})
    )["proposal"]["proposal_id"]
    changed = json.dumps(
        {"type": "FeatureCollection", "features": [
            {"type": "Feature", "geometry": {"type": "Point", "coordinates": [9.0, 51.0]},
             "properties": {}}
        ]}
    )
    project.geojson_representation = changed
    db_session.commit()

    result = _call(mcp_client, admin_token, "geometry_apply", {"proposal_id": proposal_id})
    assert "inzwischen geändert" in _error_text(result)
    db_session.refresh(project)
    assert project.geojson_representation == changed
    assert _changelogs(db_session, project) == 0
    db_session.expire_all()
    assert db_session.get(GeometryProposal, proposal_id) is None


def test_unknown_and_foreign_proposals_look_the_same(
    mcp_client, admin_token, create_user, db_session
):
    project, _, _ = _seed(db_session)
    proposal_id = _structured(
        _call(mcp_client, admin_token, "geometry_propose", {"project_id": project.id, "replace": True})
    )["proposal"]["proposal_id"]
    other = _key_for(db_session, create_user("admin2", "adminpass", UserRole.admin))

    unknown = _error_text(_call(mcp_client, admin_token, "geometry_apply", {"proposal_id": "0" * 32}))
    foreign = _error_text(_call(mcp_client, other, "geometry_apply", {"proposal_id": proposal_id}))
    assert unknown == foreign
    assert "nicht gefunden oder abgelaufen" in foreign
    assert _structured(
        _call(mcp_client, other, "geometry_discard", {"proposal_id": proposal_id})
    ) == {"discarded": False, "proposal_id": proposal_id}
    db_session.refresh(project)
    assert project.geojson_representation == EXISTING_LINE
    assert _changelogs(db_session, project) == 0
    db_session.expire_all()
    assert db_session.get(GeometryProposal, proposal_id) is not None


def test_discard(mcp_client, admin_token, db_session):
    project, _, _ = _seed(db_session)
    proposal_id = _structured(
        _call(mcp_client, admin_token, "geometry_propose", {"project_id": project.id, "replace": True})
    )["proposal"]["proposal_id"]
    assert _structured(
        _call(mcp_client, admin_token, "geometry_discard", {"proposal_id": proposal_id})
    ) == {"discarded": True, "proposal_id": proposal_id}
    assert _structured(
        _call(mcp_client, admin_token, "geometry_discard", {"proposal_id": proposal_id})
    ) == {"discarded": False, "proposal_id": proposal_id}
    applied = _call(mcp_client, admin_token, "geometry_apply", {"proposal_id": proposal_id})
    assert "nicht gefunden" in _error_text(applied)
    db_session.refresh(project)
    assert project.geojson_representation == EXISTING_LINE


@pytest.mark.parametrize("kind", ["role_without_edit", "read_only_key"])
def test_without_project_edit_nothing_can_be_proposed_or_applied(
    kind, mcp_client, admin_token, create_user, db_session, routing_stub
):
    project, koeln, dortmund = _seed(db_session)
    proposal_id = _structured(
        _call(mcp_client, admin_token, "geometry_propose", {"project_id": project.id, "replace": True})
    )["proposal"]["proposal_id"]
    if kind == "role_without_edit":
        token = _key_for(db_session, _role_user(db_session, "leser", ["mcp.access"]))
    else:
        admin = create_user("admin3", "adminpass", UserRole.admin)
        token = _key_for(db_session, admin, scopes=["mcp.access"])

    view = _structured(
        _call(mcp_client, token, "show_geometry_review", {"project_id": project.id})
    )
    assert view["can_edit"] is False
    proposed = _propose_route(mcp_client, token, project, koeln, dortmund)
    assert "project.edit" in _error_text(proposed)
    assert routing_stub.calls == 0
    for name in ("geometry_apply", "geometry_discard"):
        refused = _call(mcp_client, token, name, {"proposal_id": proposal_id})
        assert "project.edit" in _error_text(refused)
    db_session.refresh(project)
    assert project.geojson_representation == EXISTING_LINE


def test_read_only_key_of_the_proposer_cannot_apply(mcp_client, create_user, db_session):
    """The right is checked again on apply: the same user's read-only key fails."""
    admin = create_user("admin", "adminpass", UserRole.admin)
    writer = _key_for(db_session, admin)
    reader = _key_for(db_session, admin, scopes=["mcp.access"])
    project, _, _ = _seed(db_session)
    proposal_id = _structured(
        _call(mcp_client, writer, "geometry_propose", {"project_id": project.id, "replace": True})
    )["proposal"]["proposal_id"]
    assert "project.edit" in _error_text(
        _call(mcp_client, reader, "geometry_apply", {"proposal_id": proposal_id})
    )
    db_session.refresh(project)
    assert project.geojson_representation == EXISTING_LINE


def test_aggregated_parent_is_refused(mcp_client, admin_token, db_session):
    project, _, _ = _seed(db_session)
    db_session.add(Project(name="Etappe", is_draft=False, superior_project_id=project.id))
    project.geojson_from_subprojects = True
    db_session.commit()

    view = _structured(
        _call(mcp_client, admin_token, "show_geometry_review", {"project_id": project.id})
    )
    assert view["project"]["editable"] is False
    assert view["project"]["aggregated_from_subprojects"] is True
    refused = _call(
        mcp_client, admin_token, "geometry_propose", {"project_id": project.id, "replace": True}
    )
    assert "geojson_from_subprojects" in _error_text(refused)
    assert db_session.query(GeometryProposal).count() == 0


# --- protocol contract -------------------------------------------------------


def test_tools_carry_ui_meta(mcp_client, admin_token):
    tools = {t["name"]: t for t in _post(mcp_client, admin_token, "tools/list").json()["result"]["tools"]}
    for name in (
        "show_geometry_review",
        "geometry_review_get",
        "geometry_propose",
        "geometry_apply",
        "geometry_discard",
    ):
        assert tools[name]["_meta"]["ui"]["resourceUri"] == RESOURCE_URI
    for name in ("geometry_review_get", "geometry_apply", "geometry_discard"):
        assert tools[name]["_meta"]["ui"]["visibility"] == ["app"]
    for name in ("show_geometry_review", "geometry_propose"):
        assert tools[name]["_meta"]["ui"]["visibility"] == ["model", "app"]
    assert tools["show_geometry_review"]["annotations"]["readOnlyHint"] is True
    assert tools["geometry_review_get"]["annotations"]["readOnlyHint"] is True
    for name in ("geometry_propose", "geometry_apply", "geometry_discard"):
        assert tools[name]["annotations"]["readOnlyHint"] is False
        assert tools[name]["annotations"]["destructiveHint"] is False
    assert "ctx" not in tools["geometry_propose"]["inputSchema"]["properties"]


def test_ui_resource_is_listed_and_served(mcp_client, admin_token):
    resources = _post(mcp_client, admin_token, "resources/list").json()["result"]["resources"]
    assert RESOURCE_URI in {r["uri"] for r in resources}

    read = _post(mcp_client, admin_token, "resources/read", {"uri": RESOURCE_URI}).json()
    (content,) = read["result"]["contents"]
    assert content["mimeType"] == "text/html;profile=mcp-app"
    assert content["text"].lstrip().lower().startswith("<!doctype html")
    csp = content["_meta"]["ui"]["csp"]
    assert csp["connectDomains"] == []
    assert csp["resourceDomains"] == []


def test_apps_client_gets_the_short_text(mcp_client, admin_token, db_session):
    """A client that declares MCP Apps in the per-request envelope (protocol
    2026-07-28) gets a short summary; the legacy path gets the full list."""
    project, _, _ = _seed(db_session)
    version = "2026-07-28"
    headers = {
        **HEADERS,
        "Authorization": f"Bearer {admin_token}",
        "MCP-Protocol-Version": version,
        "Mcp-Method": "tools/call",
        "Mcp-Name": "show_geometry_review",
    }
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {
            "name": "show_geometry_review",
            "arguments": {"project_id": project.id},
            "_meta": {
                "io.modelcontextprotocol/protocolVersion": version,
                "io.modelcontextprotocol/clientCapabilities": {"extensions": APPS_EXTENSION},
            },
        },
    }
    response = mcp_client.post("/mcp", headers=headers, json=body)
    assert response.status_code == 200, response.text
    result = response.json()["result"]
    assert result["structuredContent"]["view"] == "project"
    assert result["content"][0]["text"].startswith("Ansicht geöffnet: Projekt")

    legacy = _call(mcp_client, admin_token, "show_geometry_review", {"project_id": project.id})
    assert not legacy["content"][0]["text"].startswith("Ansicht geöffnet")
    assert legacy["structuredContent"]["view"] == "project"


def test_supports_apps_never_raises():
    class Broken:
        @property
        def client_capabilities(self):
            raise RuntimeError("no session")

    assert geometry_review._supports_apps(Broken()) is False
