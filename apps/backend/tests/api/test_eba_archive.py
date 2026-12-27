"""Archive of EBA documents (feature-eba-verfahren.md, stage 4)."""

from __future__ import annotations

import io
import zipfile
from datetime import date

import httpx
import pymupdf
import pytest

from dashboard_backend.core.config import settings
from dashboard_backend.mcp.tools import eba as eba_tools
from dashboard_backend.models import eba
from dashboard_backend.models.projects.project import Project
from dashboard_backend.schemas.users import UserRole
from dashboard_backend.services import eba_archive
from dashboard_backend.tasks import eba_archive as tasks
from tests.api.conftest import basic_auth_header
from tests.api.test_mcp_server import _call, _payload, admin_token, mcp_client  # noqa: F401
from tests.api.test_routine_jobs import _TaskSession

BASE = "https://beteiligung.bund.de/download/p/V-E1"


def _jpeg() -> bytes:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 300, 200), False)
    pix.set_rect(pix.irect, (20, 120, 60))
    return pix.tobytes("jpg")


def _report() -> bytes:
    """A text page, a page with a figure and a large plan."""
    doc = pymupdf.open()
    page = doc.new_page()
    for line in range(8):
        page.insert_text((72, 72 + 14 * line), "Erneuerung der Eisenbahnüberführung am Schlosspark.")
    page = doc.new_page()
    page.insert_text((72, 72), "Ansicht von Süden " * 3)
    page.insert_image(pymupdf.Rect(72, 100, 372, 300), stream=_jpeg())
    plan = doc.new_page(width=2384, height=1684)
    plan.insert_text((100, 100), "Lageplan 1:500")
    return doc.tobytes()


def _zip() -> bytes:
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr("01_Erläuterungsbericht.pdf", _report())
        archive.writestr("../../02_Lageplan.pdf", _report())
    return data.getvalue()


@pytest.fixture
def archive_on(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "eba_archive_dir", str(tmp_path))
    monkeypatch.setattr(settings, "eba_archive_max_gb", 1.0)
    files = {f"{BASE}/bekanntmachung/b.pdf": _report(), f"{BASE}/planunterlagen/p.zip": _zip()}
    monkeypatch.setattr(
        tasks, "_transport",
        httpx.MockTransport(lambda r: httpx.Response(200, content=files[str(r.url)]) if str(r.url) in files
                            else httpx.Response(404)),
    )
    monkeypatch.setattr(tasks, "_sleep", lambda _s: None)
    return tmp_path


def _seed(db) -> eba.EbaProcedure:
    project = Project(name="EÜ Am Schlosspark")
    db.add(project)
    db.flush()
    procedure = eba.EbaProcedure(
        vorhaben_id="V-E1", title="EÜ", url="https://example.org", status_raw=eba.EBA_STATUS_RUNNING,
        published_date=date(2026, 12, 1),
        projects=[eba.EbaProcedureProject(project_id=project.id, suggested_by="ui", confirmed=True)],
        documents=[
            eba.EbaDocument(kind="bekanntmachung", filename="b.pdf", url=f"{BASE}/bekanntmachung/b.pdf"),
            eba.EbaDocument(kind="planunterlagen", filename="p.zip", url=f"{BASE}/planunterlagen/p.zip"),
        ],
    )
    db.add(procedure)
    db.commit()
    return procedure


def test_notice_is_kept_as_published_and_only_once(db_session, archive_on):
    _seed(db_session)
    assert tasks.store_notices(_TaskSession(db_session)) == 1
    assert tasks.store_notices(_TaskSession(db_session)) == 0
    [row] = db_session.query(eba.EbaArchiveFile).all()
    assert row.mode == eba.ARCHIVE_ORIGINAL
    assert (archive_on / row.folder / "original.pdf").stat().st_size == row.size_bytes


def test_archive_off_stores_nothing(db_session, archive_on, monkeypatch):
    _seed(db_session)
    monkeypatch.setattr(settings, "eba_archive_max_gb", 0.0)
    assert tasks.store_notices(_TaskSession(db_session)) == 0
    assert not list(archive_on.iterdir())


def test_plan_document_is_split_reviewed_and_the_source_deleted(db_session, archive_on):
    procedure = _seed(db_session)
    assert tasks.store_plans(_TaskSession(db_session), "V-E1", None) == 1  # only the report
    [row] = db_session.query(eba.EbaArchiveFile).all()
    text, figure, plan = row.pages
    assert "Schlosspark" in text.markdown and text.flags == []
    assert "figure" in figure.flags and (archive_on / row.folder / figure.figures[0]["file"]).exists()
    assert plan.kind == eba.PAGE_PLAN and (archive_on / row.folder / "p0003-plan.pdf").exists()
    source = archive_on / row.folder / "source.pdf"
    assert source.exists()
    assert eba_archive.render_source_page(figure, 40).startswith(b"\x89PNG")

    eba_archive.correct_page(db_session, row.id, 2, captions={1: "Foto der Brücke"})
    assert source.exists()
    eba_archive.correct_page(db_session, row.id, 3)
    assert not source.exists() and row.has_source is False

    target = archive_on / "out.zip"
    assert eba_archive.build_download(db_session, procedure, target) == 1
    with zipfile.ZipFile(target) as result:
        [md] = [n for n in result.namelist() if n.endswith("text.md")]
        assert "![Foto der Brücke](p0002-1.jpg)" in result.read(md).decode()


def test_chosen_members_and_no_paths_from_the_zip(db_session, archive_on):
    _seed(db_session)
    assert tasks.store_plans(_TaskSession(db_session), "V-E1", ["../../02_Lageplan.pdf"]) == 1
    [row] = db_session.query(eba.EbaArchiveFile).all()
    assert row.filename == "02_Lageplan.pdf" and row.folder.startswith("V-E1/")
    assert not list(archive_on.parent.glob("*.pdf"))


def test_failed_download_is_recorded(db_session, archive_on):
    procedure = _seed(db_session)
    procedure.documents[0].url = f"{BASE}/bekanntmachung/weg.pdf"
    db_session.commit()
    assert tasks.store_notices(_TaskSession(db_session)) == 0
    assert "404" in procedure.documents[0].archive_error


def test_download_needs_the_right(client, create_user, db_session, archive_on):
    _seed(db_session)
    url = "/api/v1/eba/procedures/V-E1/archive"
    assert client.get(url).status_code == 401
    create_user("editor-arch", "pass123", UserRole.editor)
    auth = basic_auth_header("editor-arch", "pass123")
    assert client.get(url, headers=auth).status_code == 404
    tasks.store_notices(_TaskSession(db_session))
    response = client.get(url, headers=auth)
    assert response.status_code == 200 and response.content[:2] == b"PK"


def test_mcp_review(db_session, mcp_client, admin_token, archive_on, monkeypatch):
    _seed(db_session)
    queued = []
    monkeypatch.setattr(eba_tools.archive_eba_plans, "delay", lambda *args: queued.append(args))

    def call(name, **args):
        return _call(mcp_client, admin_token, name, args)

    assert _payload(call("archive_eba_documents", vorhaben_id="V-E1"))["queued"]
    assert queued == [("V-E1", None)]
    tasks.store_plans(_TaskSession(db_session), "V-E1", None)
    [file] = _payload(call("get_eba_archive", vorhaben_id="V-E1"))["files"]
    assert [p["page"] for p in file["open_pages"]] == [2, 3]
    image = call("get_eba_archive_page_image", file_id=file["file_id"], page=2)
    assert image["content"][0]["type"] == "image"
    corrected = call("correct_eba_archive_page", file_id=file["file_id"], page=2, captions={"1": "Brücke"})
    assert _payload(corrected)["open_pages"] == 1
    page = _payload(call("get_eba_archive_page", file_id=file["file_id"], page=2))
    assert page["reviewed"] and page["figures"] == [{"number": 1, "caption": "Brücke"}]


def test_deleted_file_is_gone_and_not_fetched_again(client, create_user, db_session, archive_on):
    _seed(db_session)
    tasks.store_notices(_TaskSession(db_session))
    [row] = db_session.query(eba.EbaArchiveFile).all()
    create_user("editor-del", "pass123", UserRole.editor)
    auth = basic_auth_header("editor-del", "pass123")
    assert client.delete(f"/api/v1/eba/archive/{row.id}", headers=auth).status_code == 204
    assert not (archive_on / row.folder).exists()
    assert tasks.store_notices(_TaskSession(db_session)) == 0
    assert client.get("/api/v1/eba/procedures/V-E1/archive", headers=auth).status_code == 404
