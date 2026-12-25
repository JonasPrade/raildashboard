"""Nightly read of the EBA procedures (feature-eba-verfahren.md, stage 1).

The pages in ``tests/fixtures/eba`` are trimmed copies of the portal as of
2026-12-25.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path

import httpx
import pytest

import dashboard_backend.tasks.eba as eba_tasks
from dashboard_backend.models import eba
from dashboard_backend.models.routine_job_run import RoutineJobRun
from dashboard_backend.schemas.users import UserRole
from dashboard_backend.services import eba_portal
from tests.api.conftest import basic_auth_header
from tests.api.test_routine_jobs import _TaskSession

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "eba"


def _fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


class Portal:
    """Mocked portal; tests change ``list_page`` and ``pages`` between runs."""

    def __init__(self) -> None:
        self.list_page = _fixture("list.html")
        self.pages = {
            name: _fixture(f"{name}.html")
            for name in (
                "vorhaben_V-E100837",
                "beteiligung_V-E100837",
                "vorhaben_V-E101886",
                "vorhaben_V-E100969",
            )
        }
        self.requests: list[str] = []
        self.waits: list[float] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        self.requests.append(url)
        if "VorhabenSuche" in url:
            return httpx.Response(200, text=self.list_page)
        kind = "beteiligung" if "Beteiligung.html" in url else "vorhaben"
        page = self.pages.get(f"{kind}_{request.url.params['id']}")
        return httpx.Response(200, text=page) if page else httpx.Response(404)


@pytest.fixture
def portal(monkeypatch):
    portal = Portal()
    monkeypatch.setattr(eba_tasks, "_transport", httpx.MockTransport(portal))
    monkeypatch.setattr(eba_tasks, "_sleep", portal.waits.append)
    return portal


@pytest.fixture
def task_db(db_session, monkeypatch):
    # The same stand-in as for the other task tests: keeps the test transaction.
    monkeypatch.setattr(eba_tasks, "SessionLocal", lambda: _TaskSession(db_session))
    return db_session


def _run(db):
    result = eba_tasks.refresh_eba.apply(kwargs={"user_id": None})
    db.expire_all()
    return result


def _events(db):
    return [
        (e.procedure.vorhaben_id, e.kind, e.old_value, e.new_value)
        for e in db.query(eba.EbaProcedureEvent).order_by(eba.EbaProcedureEvent.id)
    ]


def _procedure(db, vorhaben_id):
    return db.query(eba.EbaProcedure).filter_by(vorhaben_id=vorhaben_id).one()


def test_list_parser_reads_every_entry():
    entries = {e.vorhaben_id: e for e in eba_portal.parse_list(_fixture("list.html"))}
    assert len(entries) == 5
    entry = entries["V-E100837"]
    assert entry.status == eba.EBA_STATUS_PARTICIPATION
    assert entry.published_date == date(2026, 11, 9)
    assert entry.title.startswith("ABS Lübeck - Schwerin")


def test_list_parser_rejects_an_incomplete_list():
    with pytest.raises(eba_portal.PortalFormatError):
        eba_portal.parse_list(_fixture("list.html").replace("5 Ergebnisse", "6 Ergebnisse"))


def test_detail_parsers():
    page = eba_portal.parse_procedure_page(_fixture("vorhaben_V-E100837.html"), "V-E100837")
    assert page.participation_id == "B-E100837-01"
    assert page.line.startswith("1122 Lübeck Hbf")
    [notice] = page.documents
    assert (notice.kind, notice.filename) == ("bekanntmachung", "Bekanntmachung_ABS_PFA 3.pdf")
    assert notice.size_bytes == int(230.1 * 1024)

    participation = eba_portal.parse_participation_page(_fixture("beteiligung_V-E100837.html"), "V-E100837")
    assert participation.objection_deadline == date(2027, 1, 11)
    assert [d.kind for d in participation.documents] == ["plan_feststellung"]


def test_first_run_is_a_baseline_without_events(task_db, portal):
    result = _run(task_db).get()

    assert (result["created"], result["read"], result["pages"]) == (5, 1, 2)
    assert _events(task_db) == []
    procedure = _procedure(task_db, "V-E100837")
    assert procedure.objection_deadline == date(2027, 1, 11)
    assert len(procedure.documents) == 2
    # 30 s between two requests
    assert portal.waits == [30, 30]


def test_an_unchanged_portal_creates_no_events(task_db, portal):
    _run(task_db)
    _run(task_db)
    assert _events(task_db) == []


def test_status_change_reads_the_page_and_logs_the_decision(task_db, portal):
    portal.list_page = portal.list_page.replace(">abgeschlossen<", ">laufend<")
    _run(task_db)
    portal.list_page = _fixture("list.html")
    portal.requests.clear()

    _run(task_db)

    changes = _events(task_db)
    assert ("V-E101886", "STATUS_CHANGED", "laufend", "abgeschlossen") in changes
    assert ("V-E101886", "DECISION", None, "BESCHLUSS") in changes
    assert ("V-E100969", "DECISION", None, "ABGELEHNT") in changes
    # no „document added" without an earlier reading to compare with
    assert not [c for c in changes if c[1] == "DOCUMENT_ADDED"]


def test_deadline_and_vanished_document(task_db, portal):
    _run(task_db)
    task_db.query(eba.EbaProcedure).update({"detail_checked_at": datetime.utcnow() - timedelta(days=1)})
    task_db.commit()
    portal.pages["beteiligung_V-E100837"] = (
        portal.pages["beteiligung_V-E100837"].replace("11.01.2027", "25.01.2027").replace("/download/", "/gone/")
    )

    _run(task_db)

    assert _events(task_db) == [
        ("V-E100837", "DOCUMENT_REMOVED", "ABS_Lübeck-Schwerin_PFA3.zip", None),
        ("V-E100837", "DEADLINE_CHANGED", "2027-01-11", "2027-01-25"),
    ]


def test_an_unreadable_participation_page_keeps_its_documents(task_db, portal):
    _run(task_db)
    task_db.query(eba.EbaProcedure).update({"detail_checked_at": datetime.utcnow() - timedelta(days=1)})
    task_db.commit()
    del portal.pages["beteiligung_V-E100837"]

    result = _run(task_db).get()

    assert result["page_errors"] == 1
    assert _events(task_db) == []


def test_a_shortened_list_is_an_error_and_marks_nothing(task_db, portal):
    _run(task_db)
    page = _fixture("list.html")
    first = page.index('<li class="fpp-result">')
    second = page.index('<li class="fpp-result">', first + 1)
    portal.list_page = page[:second].replace("5 Ergebnisse", "1 Ergebnisse") + "</ul></div></body></html>"

    assert _run(task_db).failed()

    run = task_db.query(RoutineJobRun).order_by(RoutineJobRun.id.desc()).first()
    assert run.status == "error"
    assert task_db.query(eba.EbaProcedure).filter(eba.EbaProcedure.missing_since.isnot(None)).count() == 0
    assert _events(task_db) == []


def test_a_vanished_procedure_is_logged_once(task_db, portal):
    _run(task_db)
    page = _fixture("list.html")
    start = page.rindex('<li class="fpp-result">')
    end = page.index("</li>", start) + 5
    portal.list_page = (page[:start] + page[end:]).replace("5 Ergebnisse", "4 Ergebnisse")

    _run(task_db)
    _run(task_db)

    assert [(c[0], c[1]) for c in _events(task_db)] == [("V-E100969", "PROCEDURE_REMOVED")]


def test_endpoints_need_the_permission_and_list_changes(task_db, portal, client, create_user):
    create_user("editor-eba", "pass123", UserRole.editor)
    editor_auth = basic_auth_header("editor-eba", "pass123")
    portal.list_page = portal.list_page.replace(">abgeschlossen<", ">laufend<")
    _run(task_db)
    portal.list_page = _fixture("list.html")
    _run(task_db)

    assert client.get("/api/v1/eba/changes").status_code == 401
    changes = client.get("/api/v1/eba/changes", headers=editor_auth).json()
    assert changes[0]["procedure"]["vorhaben_id"] in {"V-E101886", "V-E100969"}
    [open_one] = client.get("/api/v1/eba/participations", headers=editor_auth).json()
    assert open_one["objection_deadline"] == "2027-01-11"
