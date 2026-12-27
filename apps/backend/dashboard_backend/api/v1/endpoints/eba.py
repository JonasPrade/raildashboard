"""EBA approval procedures (feature-eba-verfahren.md), mounted under ``/eba``.

All actions require ``progress.edit``: the change log, the open participations,
the assignment to projects and the manual start of the nightly read. The public
read per project is ``GET /projects/{id}/eba``.
"""

from __future__ import annotations

import tempfile
from datetime import date
from pathlib import Path

from fastapi import Depends, HTTPException, Query
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask
from sqlalchemy.orm import Session

from dashboard_backend.core.security import require_permission
from dashboard_backend.crud import eba as eba_crud
from dashboard_backend.crud._importer_common import ProjectNotFoundError
from dashboard_backend.database import get_db
from dashboard_backend.models import eba
from dashboard_backend.models.routine_job_run import JOB_EBA
from dashboard_backend.models.users import User
from dashboard_backend.routing.auth_router import AuthRouter
from dashboard_backend.schemas.eba import (
    EbaAssignableSchema,
    EbaEventSchema,
    EbaLinkInput,
    EbaProcedureInput,
    EbaProcedureListSchema,
    EbaProcedureSchema,
)
from dashboard_backend.schemas.tasks import TaskLaunchResponse
from dashboard_backend.services import eba_archive, job_lock, routine_jobs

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


_NOT_FOUND = (eba_crud.ProcedureNotFoundError, ProjectNotFoundError)


@router.get("/procedures", response_model=EbaProcedureListSchema, dependencies=[_require_edit])
def list_eba_procedures(
    view: eba_crud.View = Query("all"),
    search: str | None = Query(None),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    """Procedures with their assignments, newest first."""
    return eba_crud.list_procedures(db, view=view, search=search, limit=limit, offset=offset)


@router.put(
    "/procedures/{vorhaben_id}/projects/{project_id}",
    response_model=EbaAssignableSchema,
    dependencies=[_require_edit],
)
def put_eba_link(vorhaben_id: str, project_id: int, body: EbaLinkInput, db: Session = Depends(get_db)):
    """Assign a project, confirm the assignment or mark it as partial."""
    try:
        return eba_crud.set_link(
            db, vorhaben_id, project_id, source="ui", confirmed=body.confirmed, is_partial=body.is_partial
        )
    except _NOT_FOUND as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete(
    "/procedures/{vorhaben_id}/projects/{project_id}",
    response_model=EbaAssignableSchema,
    dependencies=[_require_edit],
)
def delete_eba_link(vorhaben_id: str, project_id: int, db: Session = Depends(get_db)):
    try:
        return eba_crud.delete_link(db, vorhaben_id, project_id, source="ui")
    except _NOT_FOUND as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.patch("/procedures/{vorhaben_id}", response_model=EbaAssignableSchema, dependencies=[_require_edit])
def patch_eba_procedure(vorhaben_id: str, body: EbaProcedureInput, db: Session = Depends(get_db)):
    """Mark „kein Projekt" (drops the assignments) or take it back."""
    try:
        return eba_crud.set_no_project(db, vorhaben_id, body.no_project, source="ui")
    except _NOT_FOUND as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get(
    "/procedures/{vorhaben_id}/archive",
    response_class=FileResponse,
    responses={404: {"description": "Nichts archiviert."}},
    dependencies=[_require_edit],
)
def download_eba_archive(vorhaben_id: str, db: Session = Depends(get_db)):
    """Everything archived for a procedure as one ZIP."""
    try:
        procedure = eba_crud.get_procedure(db, vorhaben_id)
    except eba_crud.ProcedureNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    handle = tempfile.NamedTemporaryFile(suffix=".zip", delete=False)
    handle.close()
    target = Path(handle.name)
    if not eba_archive.build_download(db, procedure, target):
        target.unlink()
        raise HTTPException(status_code=404, detail="Zu diesem Verfahren ist nichts archiviert.")
    return FileResponse(
        target,
        media_type="application/zip",
        filename=f"eba-{procedure.vorhaben_id}.zip",
        background=BackgroundTask(target.unlink),
    )


@router.delete(
    "/archive/{file_id}",
    status_code=204,
    responses={404: {"description": "Diese Datei gibt es nicht."}},
    dependencies=[_require_edit],
)
def delete_eba_archive_file(file_id: int, db: Session = Depends(get_db)):
    """Remove one archived file; it is not fetched again."""
    try:
        eba_archive.delete_file(db, file_id)
    except eba_archive.ArchiveError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
