"""Downloads for the archive of EBA documents (feature-eba-verfahren.md, stage 4).

``archive_eba_notices`` follows the nightly read and stores notices and
decisions of confirmed procedures; ``archive_eba_plans`` splits the plan
documents of one procedure when a person asks. Downloads keep the 30 s pause
of the portal's robots.txt. Failures are written to ``eba_document``.
"""

from __future__ import annotations

import logging
import tempfile
import time
from pathlib import Path

import httpx

from dashboard_backend.celery_app import celery_app
from dashboard_backend.database import Session as SessionLocal
from dashboard_backend.models import eba
from dashboard_backend.services import eba_archive
from dashboard_backend.tasks.eba import REQUEST_DELAY_SECONDS, USER_AGENT

logger = logging.getLogger(__name__)

MAX_NOTICES_PER_RUN = 40

# Test seams, as in tasks/eba.py.
_transport: httpx.BaseTransport | None = None
_sleep = time.sleep


def _client() -> httpx.Client:
    return httpx.Client(
        timeout=600.0, headers={"User-Agent": USER_AGENT}, follow_redirects=False, transport=_transport
    )


def _fetch_and_store(db, client, doc: eba.EbaDocument, store) -> bool:
    """Download ``doc`` to a temporary file and hand it to ``store``."""
    document_id = doc.id
    try:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "download"
            eba_archive.download(client, doc.url, path)
            store(path)
    except Exception as exc:  # noqa: BLE001 — recorded on the document
        db.rollback()
        logger.warning("EBA archive, document %s: %s", document_id, exc)
        db.get(eba.EbaDocument, document_id).archive_error = str(exc)[:2000] or type(exc).__name__
        db.commit()
        return False
    db.get(eba.EbaDocument, document_id).archive_error = None
    db.commit()
    return True


def store_notices(db) -> int:
    f, link = eba.EbaArchiveFile, eba.EbaProcedureProject
    archived = {(row.procedure_id, row.source_url) for row in db.query(f.procedure_id, f.source_url)}
    procedures = db.query(eba.EbaProcedure).filter(eba.EbaProcedure.projects.any(link.confirmed.is_(True))).all()
    wanted = [
        doc
        for procedure in procedures
        for doc in eba_archive.unique_documents(procedure.documents)
        if eba_archive.is_notice(doc) and (doc.procedure_id, doc.url) not in archived
    ]
    # Never tried first, so one broken link does not use up every night's share.
    wanted.sort(key=lambda d: (d.archive_error is not None, d.id))
    stored = 0
    with _client() as client:
        for index, doc in enumerate(wanted[:MAX_NOTICES_PER_RUN]):
            if index:
                _sleep(REQUEST_DELAY_SECONDS)
            stored += _fetch_and_store(db, client, doc, lambda path, d=doc: eba_archive.store_original(db, d, path))
    return stored


def store_plans(db, vorhaben_id: str, members: list[str] | None) -> int:
    procedure = db.query(eba.EbaProcedure).filter(eba.EbaProcedure.vorhaben_id == vorhaben_id).one()
    documents = [
        d
        for d in eba_archive.unique_documents(procedure.documents)
        if eba_archive.is_plan_document(d) and eba_archive.needs_download(db, d, members)
    ]
    stored = 0
    with _client() as client:
        for index, doc in enumerate(documents):
            if index:
                _sleep(REQUEST_DELAY_SECONDS)
            stored += _fetch_and_store(
                db, client, doc,
                lambda path, d=doc: eba_archive.store_plan_document(db, d, path, members),
            )
    return stored


@celery_app.task(soft_time_limit=3000, time_limit=3300)
def archive_eba_notices() -> dict:
    with SessionLocal() as db:
        return {"documents": store_notices(db)}


@celery_app.task(soft_time_limit=3000, time_limit=3300)
def archive_eba_plans(vorhaben_id: str, members: list[str] | None = None) -> dict:
    with SessionLocal() as db:
        return {"documents": store_plans(db, vorhaben_id, members)}
