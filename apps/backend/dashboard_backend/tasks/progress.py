"""Celery task for the planning state (Planungsstand).

``recompute_all_progress_task`` — the full resync over every project. Started
daily by the scheduler (03:10, ``user_id = None``) and by hand from the admin
page „Planungsstand · Konflikte“. ``auto_recompute_progress_task`` is the same
run, queued after a deploy and after a change to an input of the derivation
(``services/auto_recompute.py``).

Every run leaves a row in ``routine_job_run`` (job ``progress_recompute``),
also when it fails. The caller holds the job lock and passes its token; the
task releases it. No retries: a failed recompute is no network problem.
See docs/features/feature-routine-abrufe.md.
"""

from __future__ import annotations

from datetime import datetime

from dashboard_backend.celery_app import celery_app
from dashboard_backend.crud.projects.progress import recompute_all_progress
from dashboard_backend.database import Session
from dashboard_backend.models.routine_job_run import (
    JOB_PROGRESS_RECOMPUTE,
    RUN_STATUS_ERROR,
    RUN_STATUS_RUNNING,
    RUN_STATUS_SUCCESS,
    RoutineJobRun,
)
from dashboard_backend.services import auto_recompute, job_lock


@celery_app.task(bind=True)
def recompute_all_progress_task(
    self, user_id: int | None = None, lock_token: str | None = None
) -> dict:
    """Resync derived observations, headline and dates of all projects."""
    return _run(self, user_id, lock_token)


@celery_app.task(bind=True, max_retries=None)
def auto_recompute_progress_task(self) -> dict:
    """The run queued by ``services.auto_recompute`` after a change or a deploy.
    Waits while another recompute holds the job lock: that one may have read the
    data before the change."""
    try:
        token = job_lock.acquire(JOB_PROGRESS_RECOMPUTE)
    except job_lock.JobAlreadyRunning:
        raise self.retry(countdown=auto_recompute.DELAY_SECONDS)
    auto_recompute.clear_pending()
    return _run(self, None, token)


def _run(task, user_id: int | None, lock_token: str | None) -> dict:
    def report(done: int, total: int) -> None:
        task.update_state(
            state="PROGRESS",
            meta={
                "step": "recompute",
                "step_label": f"{done} von {total} Projekten neu berechnet …",
                "current_page": done,
                "total_pages": total,
            },
        )

    db = Session()
    db.info[auto_recompute.SKIP] = True
    try:
        run = RoutineJobRun(
            job=JOB_PROGRESS_RECOMPUTE,
            status=RUN_STATUS_RUNNING,
            started_at=datetime.utcnow(),
            triggered_by_user_id=user_id,
        )
        db.add(run)
        db.commit()
        run_id = run.id
        try:
            result = recompute_all_progress(db, on_batch=report)
        except Exception as exc:  # noqa: BLE001 — the run row records the failure
            db.rollback()
            run = db.get(RoutineJobRun, run_id)
            run.status = RUN_STATUS_ERROR
            run.error = str(exc)[:2000] or type(exc).__name__
            run.finished_at = datetime.utcnow()
            db.commit()
            raise
        run = db.get(RoutineJobRun, run_id)
        run.status = RUN_STATUS_SUCCESS
        run.stats = result
        run.finished_at = datetime.utcnow()
        db.commit()
        return result
    finally:
        job_lock.release(JOB_PROGRESS_RECOMPUTE, lock_token)
        db.close()
