"""Nightly read of the EBA approval procedures (feature-eba-verfahren.md).

One request for the list, then the pages of at most ``MAX_PAGES_PER_RUN``
procedures, ``REQUEST_DELAY_SECONDS`` apart as the portal's robots.txt
asks. Every run leaves a row in ``routine_job_run`` (job ``eba``).
"""

from __future__ import annotations

import logging
import time
from datetime import datetime

import httpx

from dashboard_backend.celery_app import celery_app
from dashboard_backend.database import Session as SessionLocal
from dashboard_backend.models import eba as models
from dashboard_backend.models.routine_job_run import (
    JOB_EBA,
    RUN_STATUS_ERROR,
    RUN_STATUS_RUNNING,
    RUN_STATUS_SUCCESS,
    RoutineJobRun,
)
from dashboard_backend.services import eba_archive, eba_portal, eba_sync, job_lock
from dashboard_backend.services.routine_jobs import retry_note, retry_or_fail, will_retry

logger = logging.getLogger(__name__)

REQUEST_DELAY_SECONDS = 30
MAX_PAGES_PER_RUN = 50
USER_AGENT = "Schienendashboard/1.0"

# Test seams: an ``httpx.MockTransport`` replaces the network, ``_sleep`` the wait.
_transport: httpx.BaseTransport | None = None
_sleep = time.sleep


class _Portal:
    """GET with the pause between two requests."""

    def __init__(self, client: httpx.Client) -> None:
        self._client = client
        self.requests = 0

    def get(self, url: str) -> str:
        if self.requests:
            _sleep(REQUEST_DELAY_SECONDS)
        self.requests += 1
        response = self._client.get(url)
        response.raise_for_status()
        return response.text


def _is_page_error(exc: Exception) -> bool:
    """A problem with this one page, not with the portal."""
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code < 500
    return isinstance(exc, eba_portal.PortalFormatError)


def import_eba(db) -> dict:
    with httpx.Client(
        timeout=120.0, headers={"User-Agent": USER_AGENT}, follow_redirects=True, transport=_transport
    ) as client:
        portal = _Portal(client)
        stats = eba_sync.apply_list(db, eba_portal.parse_list(portal.get(eba_portal.LIST_URL)))

        pages = read = errors = 0
        queue = eba_sync.procedures_to_read(db)
        for procedure in queue:
            # A procedure with open participation takes two pages.
            needed = 2 if procedure.status_raw == models.EBA_STATUS_PARTICIPATION else 1
            if pages + needed > MAX_PAGES_PER_RUN:
                break
            vorhaben_id = procedure.vorhaben_id
            try:
                pages += 1
                page = eba_portal.parse_procedure_page(portal.get(procedure.url), vorhaben_id)
            except Exception as exc:
                if not _is_page_error(exc):
                    raise
                logger.warning("EBA %s: procedure page not read: %s", vorhaben_id, exc)
                errors += 1
                continue

            participation = None
            if page.participation_id and pages < MAX_PAGES_PER_RUN:
                try:
                    pages += 1
                    participation = eba_portal.parse_participation_page(
                        portal.get(eba_portal.participation_url(vorhaben_id, page.participation_id)), vorhaben_id
                    )
                except Exception as exc:
                    if not _is_page_error(exc):
                        raise
                    logger.warning("EBA %s: participation page not read: %s", vorhaben_id, exc)
                    errors += 1
            eba_sync.apply_detail(db, procedure, page, participation)
            read += 1

    # Every single page failing means the layout changed, not one bad page.
    if errors and not read:
        raise eba_portal.PortalFormatError(f"Keine der {errors} Einzelseiten war lesbar.")
    return {**stats, "read": read, "pages": pages, "page_errors": errors, "pending": len(queue) - read}


@celery_app.task(bind=True, soft_time_limit=3000, time_limit=3300)
def refresh_eba(self, user_id: int | None = None, lock_token: str | None = None, run_id: int | None = None) -> dict:
    """``user_id = None`` is a scheduled run. Lock and retries as in
    ``tasks/bauportal.refresh_bauportal``."""
    db = SessionLocal()
    try:
        run = db.get(RoutineJobRun, run_id) if run_id else None
        if run is None:
            run = RoutineJobRun(
                job=JOB_EBA, status=RUN_STATUS_RUNNING, started_at=datetime.utcnow(), triggered_by_user_id=user_id
            )
            db.add(run)
            db.commit()
        run_id = run.id

        try:
            stats = import_eba(db)
        except Exception as exc:  # noqa: BLE001 — the run row records the failure
            db.rollback()
            run = db.get(RoutineJobRun, run_id)
            if will_retry(self, exc):
                run.error = retry_note(self, exc)
            else:
                run.status = RUN_STATUS_ERROR
                run.error = str(exc)[:2000] or type(exc).__name__
                run.finished_at = datetime.utcnow()
            db.commit()
            retry_or_fail(
                self,
                exc,
                job=JOB_EBA,
                lock_token=lock_token,
                kwargs={"user_id": user_id, "lock_token": lock_token, "run_id": run_id},
            )

        run = db.get(RoutineJobRun, run_id)
        run.status = RUN_STATUS_SUCCESS
        run.error = None
        run.stats = stats
        run.finished_at = datetime.utcnow()
        db.commit()
        job_lock.release(JOB_EBA, lock_token)
        if eba_archive.enabled():
            from dashboard_backend.tasks.eba_archive import archive_eba_notices

            archive_eba_notices.delay()
        logger.info("EBA run %s: %s", run_id, stats)
        return {"run_id": run_id, **stats}
    finally:
        db.close()
