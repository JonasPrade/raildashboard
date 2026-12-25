"""Assignment of EBA procedures to projects (feature-eba-verfahren.md, stage 2)."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from dashboard_backend.models import eba
from dashboard_backend.models.projects.project import Project
from dashboard_backend.schemas.users import UserRole
from dashboard_backend.services import eba_sync
from tests.api.conftest import basic_auth_header
from tests.api.test_mcp_server import (  # noqa: F401 - fixtures
    _call,
    _key_for,
    _payload,
    _role_user,
    admin_token,
    mcp_client,
)


def _seed(db):
    parent = Project(name="ABS Lübeck - Schwerin")
    db.add(parent)
    db.flush()
    child = Project(name="PFA 3", superior_project_id=parent.id)
    db.add(child)
    db.add(
        eba.EbaProcedure(
            vorhaben_id="V-E100837", title="ABS Lübeck - Schwerin PFA 3", url="https://example.org/v",
            status_raw=eba.EBA_STATUS_RUNNING, published_date=date(2026, 11, 9),
        )
    )
    db.commit()
    return parent.id, child.id


def _editor(create_user):
    create_user("editor-eba2", "pass123", UserRole.editor)
    return basic_auth_header("editor-eba2", "pass123")


def test_only_confirmed_assignments_reach_the_project_and_its_parent(client, create_user, db_session):
    parent_id, child_id = _seed(db_session)
    auth = _editor(create_user)
    url = f"/api/v1/eba/procedures/V-E100837/projects/{child_id}"
    assert client.put(url, json={}).status_code == 401

    assert client.put(url, json={}, headers=auth).json()["projects"][0]["confirmed"] is False
    assert client.get(f"/api/v1/projects/{parent_id}/eba").json() == []

    client.put(url, json={"confirmed": True}, headers=auth)
    [shown] = client.get(f"/api/v1/projects/{parent_id}/eba").json()
    assert (shown["vorhaben_id"], shown["subprojects"]) == ("V-E100837", ["PFA 3"])
    [own] = client.get(f"/api/v1/projects/{child_id}/eba").json()
    assert own["subprojects"] == []

    def total(view):
        return client.get(f"/api/v1/eba/procedures?view={view}", headers=auth).json()["total"]

    assert (total("assigned"), total("open"), total("suggested")) == (1, 0, 0)

    client.patch("/api/v1/eba/procedures/V-E100837", json={"no_project": True}, headers=auth)
    assert (total("no_project"), total("assigned")) == (1, 0)


def test_unknown_procedure_or_project_is_404(client, create_user, db_session):
    _seed(db_session)
    auth = _editor(create_user)
    assert client.put("/api/v1/eba/procedures/V-E1/projects/1", json={}, headers=auth).status_code == 404
    assert client.put("/api/v1/eba/procedures/V-E100837/projects/999999", json={}, headers=auth).status_code == 404


def test_mcp_proposes_but_never_touches_a_confirmed_assignment(mcp_client, admin_token, db_session):
    parent_id, child_id = _seed(db_session)

    def propose(**args):
        return _call(mcp_client, admin_token, "propose_eba_assignment", {"vorhaben_id": "V-E100837", **args})

    result = _payload(propose(project_id=child_id, is_partial=True))
    assert result["projects"][0] == {
        "project_id": child_id, "project_name": "PFA 3", "suggested_by": "mcp",
        "confirmed": False, "is_partial": True,
    }
    listed = _payload(_call(mcp_client, admin_token, "list_eba_procedures", {"view": "suggested"}))
    assert listed["total"] == 1

    link = db_session.query(eba.EbaProcedureProject).one()
    link.confirmed = True
    db_session.commit()
    for args in ({"project_id": child_id, "remove": True}, {"no_project": True}):
        assert "bestätigt" in str(propose(**args))
    assert db_session.query(eba.EbaProcedureProject).one().confirmed is True


def test_assigned_procedures_are_read_again_after_a_week(db_session):
    parent_id, _ = _seed(db_session)
    procedure = db_session.query(eba.EbaProcedure).one()
    assert eba_sync.procedures_to_read(db_session) == []

    procedure.projects.append(eba.EbaProcedureProject(project_id=parent_id, suggested_by="ui"))
    db_session.commit()
    assert eba_sync.procedures_to_read(db_session) == [procedure]

    procedure.detail_checked_at = datetime.utcnow() - timedelta(days=2)
    assert eba_sync.procedures_to_read(db_session) == []
    procedure.detail_checked_at = datetime.utcnow() - timedelta(days=8)
    assert eba_sync.procedures_to_read(db_session) == [procedure]
    procedure.status_raw = eba.EBA_STATUS_CLOSED
    assert eba_sync.procedures_to_read(db_session) == []
