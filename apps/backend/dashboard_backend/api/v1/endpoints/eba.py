"""EBA approval procedures (feature-eba-verfahren.md), mounted under ``/eba``.

All actions require ``progress.edit``: the change log, the open participations
and the manual start of the nightly read.
"""

from __future__ import annotations

from datetime import date

from fastapi import Depends, HTTPException, Query
from sqlalchemy.orm import Session

from dashboard_backend.core.security import require_permission
from dashboard_backend.database import get_db
from dashboard_backend.models import eba
from dashboard_backend.models.routine_job_run import JOB_EBA
from dashboard_backend.models.users import User
from dashboard_backend.routing.auth_router import AuthRouter
from dashboard_backend.schemas.eba import EbaEventSchema, EbaProcedureSchema
from dashboard_backend.schemas.tasks import TaskLaunchResponse
from dashboard_backend.services import job_lock, routine_jobs

router = AuthRouter()

_require_edit = Depends(require_permission("progress.edit"))


@router.post(
    "/fetch",
    response_model=TaskLaunchResponse,
    status_code=202,
    responses={409: {"description": "Ein Abruf läuft bereits."}},
)
def fetch_eba(current_user: User = Depends(require_permission("progress.edit"))):
    """Queue a read of beteiligung.bund.de (Celery); takes up to half an hour."""
    try:
        task_id = routine_jobs.launch(JOB_EBA, user_id=current_user.id)
    except job_lock.JobAlreadyRunning as exc:
        raise HTTPException(status_code=409, detail=routine_jobs.already_running_detail(exc)) from exc
    return TaskLaunchResponse(task_id=task_id)


@router.get("/changes", response_model=list[EbaEventSchema], dependencies=[_require_edit])
def list_eba_changes(
    since: date | None = Query(None, description="Nur Änderungen ab diesem Tag"),
    limit: int = Query(200, ge=1, le=1000),
    db: Session = Depends(get_db),
):
    """Latest changes first."""
    query = db.query(eba.EbaProcedureEvent)
    if since is not None:
        query = query.filter(eba.EbaProcedureEvent.detected_at >= since)
    return query.order_by(eba.EbaProcedureEvent.detected_at.desc(), eba.EbaProcedureEvent.id.desc()).limit(limit).all()


@router.get("/participations", response_model=list[EbaProcedureSchema], dependencies=[_require_edit])
def list_eba_participations(db: Session = Depends(get_db)):
    """Procedures that accept objections now, the earliest deadline first."""
    rows = (
        db.query(eba.EbaProcedure)
        .filter(
            eba.EbaProcedure.status_raw == eba.EBA_STATUS_PARTICIPATION,
            eba.EbaProcedure.missing_since.is_(None),
        )
        .all()
    )
    return sorted(rows, key=lambda p: (p.objection_deadline or date.max, p.vorhaben_id))
