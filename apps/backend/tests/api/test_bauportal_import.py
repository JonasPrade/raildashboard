"""Tests for the /api/v1/import/bauportal endpoints.

Per project convention the CRUD layer (and the Celery task) is monkeypatched,
so these tests never touch the live network. The routine-job behaviour of the
fetch (lock, retries, run record) is covered in test_routine_jobs.py.
"""

from __future__ import annotations

import dashboard_backend.api.v1.endpoints.bauportal_import as bauportal_route
from dashboard_backend.crud.bauportal import ProjectNotFoundError
from dashboard_backend.schemas.users import UserRole
from tests.api.conftest import basic_auth_header


def _entry(entry_id: int = 1, **overrides) -> dict:
    entry = {
        "id": entry_id,
        "bauportal_id": 12082,
        "parent_bauportal_id": None,
        "shorttitle": "740 Meter-Netz – Röblingen am See Bahnhof",
        "status_raw": "Projekt in der Bauphase",
        "mapped_phase": "BAU",
        "projecttime_raw": "2024 – 2026",
        "url": "https://example.org/x",
        "lat": 51.4,
        "lng": 11.6,
        "fetched_at": None,
        "suggested_project_id": 5,
        "suggested_project_name": "Röblingen",
        "project_id": None,
        "project_name": None,
        "confirmed": False,
    }
    entry.update(overrides)
    return entry


# --- auth --------------------------------------------------------------------


def test_entries_requires_auth(client):
    assert client.get("/api/v1/import/bauportal/entries").status_code == 401


def test_fetch_forbidden_for_viewer(client, create_user):
    create_user("viewer-bp", "pass123", UserRole.viewer)
    resp = client.post(
        "/api/v1/import/bauportal/fetch",
        headers=basic_auth_header("viewer-bp", "pass123"),
    )
    assert resp.status_code == 403


# --- fetch -------------------------------------------------------------------


def test_fetch_queues_the_task(client, create_user, monkeypatch):
    create_user("editor-bp", "pass123", UserRole.editor)
    import dashboard_backend.tasks.bauportal as bauportal_tasks

    calls = []

    class FakeTask:
        id = "task-bp-1"

    def _delay(**kwargs):
        calls.append(kwargs)
        return FakeTask()

    monkeypatch.setattr(bauportal_tasks.refresh_bauportal, "delay", _delay)
    resp = client.post(
        "/api/v1/import/bauportal/fetch",
        headers=basic_auth_header("editor-bp", "pass123"),
    )
    assert resp.status_code == 202
    assert resp.json() == {"task_id": "task-bp-1"}
    assert calls[0]["user_id"] is not None
    assert calls[0]["lock_token"]


# --- list --------------------------------------------------------------------


def test_list_entries(client, create_user, monkeypatch):
    create_user("editor-bp3", "pass123", UserRole.editor)
    monkeypatch.setattr(
        bauportal_route.bauportal_crud,
        "list_entries",
        lambda db, only_unconfirmed=False: [_entry(1), _entry(2, project_id=9, project_name="X")],
    )
    resp = client.get(
        "/api/v1/import/bauportal/entries",
        headers=basic_auth_header("editor-bp3", "pass123"),
    )
    assert resp.status_code == 200
    body = resp.json()
    assert len(body) == 2
    assert body[0]["mapped_phase"] == "BAU"


# --- update / confirm --------------------------------------------------------


def test_update_assign_and_confirm(client, create_user, monkeypatch):
    create_user("editor-bp4", "pass123", UserRole.editor)
    captured = {}

    def _update(db, entry_id, payload):
        captured["entry_id"] = entry_id
        captured["payload"] = payload
        return _entry(entry_id, project_id=5, project_name="Röblingen", confirmed=True)

    monkeypatch.setattr(bauportal_route.bauportal_crud, "update_entry", _update)
    resp = client.patch(
        "/api/v1/import/bauportal/entries/1",
        json={"project_id": 5, "confirmed": True},
        headers=basic_auth_header("editor-bp4", "pass123"),
    )
    assert resp.status_code == 200
    assert captured["entry_id"] == 1
    assert captured["payload"] == {"project_id": 5, "confirmed": True}
    assert resp.json()["project_id"] == 5
    assert resp.json()["confirmed"] is True


def test_update_unknown_project_404(client, create_user, monkeypatch):
    create_user("editor-bp5", "pass123", UserRole.editor)

    def _update(db, entry_id, payload):
        raise ProjectNotFoundError("Project 999 not found")

    monkeypatch.setattr(bauportal_route.bauportal_crud, "update_entry", _update)
    resp = client.patch(
        "/api/v1/import/bauportal/entries/1",
        json={"project_id": 999},
        headers=basic_auth_header("editor-bp5", "pass123"),
    )
    assert resp.status_code == 404


def test_update_missing_entry_404(client, create_user, monkeypatch):
    create_user("editor-bp6", "pass123", UserRole.editor)
    monkeypatch.setattr(
        bauportal_route.bauportal_crud, "update_entry", lambda db, e, p: None
    )
    resp = client.patch(
        "/api/v1/import/bauportal/entries/999",
        json={"project_id": None},
        headers=basic_auth_header("editor-bp6", "pass123"),
    )
    assert resp.status_code == 404


def test_confirm_all(client, create_user, monkeypatch):
    create_user("editor-bp7", "pass123", UserRole.editor)
    monkeypatch.setattr(bauportal_route.bauportal_crud, "confirm_all", lambda db, ids=None: 14)
    resp = client.post(
        "/api/v1/import/bauportal/confirm-all",
        headers=basic_auth_header("editor-bp7", "pass123"),
    )
    assert resp.status_code == 200
    assert resp.json() == {"confirmed": 14}


# --- suggestions, bulk steps and "no project" ----------------------------------


def _open(db, bauportal_id: int, title: str, **kwargs):
    from dashboard_backend.models.projects.bauportal_status import BauportalStatus

    row = BauportalStatus(
        bauportal_id=bauportal_id,
        shorttitle=title,
        status_raw="Projekt in der Bauphase",
        **kwargs,
    )
    db.add(row)
    db.commit()
    return row


def test_bulk_steps_touch_only_what_the_matcher_allows(client, db_session, create_user):
    from dashboard_backend.models.projects.project import Project

    create_user("editor-bp8", "pass123", UserRole.editor)
    auth = basic_auth_header("editor-bp8", "pass123")
    station = Project(name="Bahnhof Fangschleuse")
    line = Project(name="ABS Berlin – Dresden")
    db_session.add_all([station, line])
    db_session.commit()
    sure = _open(db_session, 9001, "Fangschleuse Bahnhof")
    none = _open(db_session, 9002, "Elsterberg Durchlass")
    chosen = _open(db_session, 9003, "Zeitz ESTW", project_id=line.id)
    base = "/api/v1/import/bauportal"

    entries = {e["id"]: e for e in client.get(f"{base}/entries", headers=auth).json()}
    assert entries[sure.id]["match_kind"] == "sicher"
    assert entries[sure.id]["suggested_project_id"] == station.id
    assert entries[sure.id]["project_id"] is None
    assert entries[none.id]["match_kind"] == "keins"
    assert entries[chosen.id]["match_kind"] is None

    ids = [sure.id, none.id, chosen.id]
    res = client.post(f"{base}/dismiss", json={"entry_ids": [none.id, chosen.id]}, headers=auth)
    assert res.json() == {"dismissed": 1}  # an assigned entry is never dismissed
    res = client.post(f"{base}/confirm-all", json={"entry_ids": ids}, headers=auth)
    assert res.json() == {"confirmed": 2}

    entries = {e["id"]: e for e in client.get(f"{base}/entries", headers=auth).json()}
    assert entries[sure.id]["project_id"] == station.id and entries[sure.id]["confirmed"]
    assert entries[none.id]["no_project"] and not entries[none.id]["confirmed"]

    res = client.patch(f"{base}/entries/{none.id}", json={"project_id": line.id}, headers=auth)
    assert res.json()["no_project"] is False
    res = client.patch(f"{base}/entries/{none.id}", json={"no_project": True}, headers=auth)
    assert res.json()["project_id"] is None and res.json()["no_project"] is True


# --- public project read (#287) ------------------------------------------------


def _row(db, bauportal_id: int, project_id, *, confirmed: bool, url="https://example.org/p"):
    from dashboard_backend.models.projects.bauportal_status import BauportalStatus

    db.add(
        BauportalStatus(
            bauportal_id=bauportal_id,
            shorttitle=f"Projekt {bauportal_id}",
            status_raw="Projekt in der Bauphase",
            projecttime_raw="2024 – 2026",
            url=url,
            project_id=project_id,
            confirmed=confirmed,
        )
    )
    db.commit()


def test_project_bauportal_public_returns_only_confirmed(client, db_session):
    from tests.api.test_infraplan_review import project

    p = project(db_session, "Bauportal-Projekt")
    other = project(db_session, "Anderes Projekt")
    _row(db_session, 1, p.id, confirmed=True)
    _row(db_session, 2, p.id, confirmed=True, url=None)
    _row(db_session, 3, p.id, confirmed=False)  # suggestion only
    _row(db_session, 4, other.id, confirmed=True)  # other project
    _row(db_session, 5, None, confirmed=False)

    resp = client.get(f"/api/v1/projects/{p.id}/bauportal")  # no auth header
    assert resp.status_code == 200
    body = resp.json()
    assert [e["bauportal_id"] for e in body] == [1, 2]
    assert body[0]["mapped_phase"] == "BAU"
    assert body[0]["url"] == "https://example.org/p"
    assert body[0]["projecttime_raw"] == "2024 – 2026"
    assert body[0]["fetched_at"] is not None
    assert body[1]["url"] is None


def test_project_bauportal_empty_and_unknown_project(client, db_session):
    from tests.api.test_infraplan_review import project

    p = project(db_session, "Ohne Bauportal")
    assert client.get(f"/api/v1/projects/{p.id}/bauportal").json() == []
    assert client.get("/api/v1/projects/999999/bauportal").status_code == 404
