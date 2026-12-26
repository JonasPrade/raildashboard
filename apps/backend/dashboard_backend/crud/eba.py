"""Assignment of EBA procedures to projects (feature-eba-verfahren.md, stage 2).

An agent proposes (unconfirmed), a person confirms. Only confirmed assignments
are shown on a project page.
"""

from __future__ import annotations

from typing import Literal

from sqlalchemy import or_
from sqlalchemy.orm import Session, selectinload

from dashboard_backend.crud._importer_common import ensure_projects_exist, project_name_map
from dashboard_backend.crud.projects.projects import subtree_ids
from dashboard_backend.models import eba

View = Literal["all", "suggested", "open", "assigned", "no_project"]


class ProcedureNotFoundError(Exception):
    pass


class ConfirmedLinkError(Exception):
    """An agent tried to change what a person has confirmed."""


def get_procedure(db: Session, vorhaben_id: str) -> eba.EbaProcedure:
    row = db.query(eba.EbaProcedure).filter(eba.EbaProcedure.vorhaben_id == vorhaben_id).first()
    if row is None:
        raise ProcedureNotFoundError(f"Verfahren {vorhaben_id} gibt es nicht.")
    return row


def serialize(db: Session, rows: list[eba.EbaProcedure]) -> list[dict]:
    names = project_name_map(db, [link.project_id for row in rows for link in row.projects])
    result = []
    for row in rows:
        data = {column.name: getattr(row, column.name) for column in eba.EbaProcedure.__table__.columns}
        data["projects"] = [
            {
                "project_id": link.project_id,
                "project_name": names.get(link.project_id),
                "suggested_by": link.suggested_by,
                "confirmed": link.confirmed,
                "is_partial": link.is_partial,
            }
            for link in sorted(row.projects, key=lambda x: x.project_id)
        ]
        result.append(data)
    return result


def list_procedures(
    db: Session,
    *,
    view: View = "all",
    search: str | None = None,
    project_id: int | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict:
    """``suggested``: has an unconfirmed assignment. ``open``: nothing assigned
    and not marked „kein Projekt". Newest publication first."""
    p, link = eba.EbaProcedure, eba.EbaProcedureProject
    query = db.query(p)
    if view == "suggested":
        query = query.filter(p.projects.any(link.confirmed.is_(False)))
    elif view == "open":
        query = query.filter(~p.projects.any(), p.no_project.is_(False))
    elif view == "assigned":
        query = query.filter(p.projects.any(link.confirmed.is_(True)))
    elif view == "no_project":
        query = query.filter(p.no_project.is_(True))
    if project_id is not None:
        query = query.filter(p.projects.any(link.project_id == project_id))
    if search and search.strip():
        escaped = search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        like = f"%{escaped}%"
        query = query.filter(
            or_(*(c.ilike(like, escape="\\") for c in (p.title, p.place, p.line, p.vorhaben_id)))
        )
    total = query.count()
    rows = (
        query.options(selectinload(p.projects))
        .order_by(p.published_date.desc(), p.vorhaben_id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return {"total": total, "procedures": serialize(db, rows)}


def _find_link(procedure: eba.EbaProcedure, project_id: int) -> eba.EbaProcedureProject | None:
    return next((x for x in procedure.projects if x.project_id == project_id), None)


def set_link(
    db: Session,
    vorhaben_id: str,
    project_id: int,
    *,
    source: Literal["ui", "mcp"],
    confirmed: bool | None = None,
    is_partial: bool | None = None,
) -> dict:
    """Create the assignment or change it. ``None`` leaves a value as it is."""
    procedure = get_procedure(db, vorhaben_id)
    ensure_projects_exist(db, [project_id])
    row = _find_link(procedure, project_id)
    if row is None:
        row = eba.EbaProcedureProject(project_id=project_id, suggested_by=source, confirmed=False, is_partial=False)
        procedure.projects.append(row)
    elif source == "mcp" and row.confirmed:
        raise ConfirmedLinkError("Diese Zuordnung ist von einem Menschen bestätigt und bleibt, wie sie ist.")
    if confirmed is not None:
        row.confirmed = confirmed
    if is_partial is not None:
        row.is_partial = is_partial
    procedure.no_project = False
    db.commit()
    return serialize(db, [procedure])[0]


def delete_link(db: Session, vorhaben_id: str, project_id: int, *, source: Literal["ui", "mcp"]) -> dict:
    procedure = get_procedure(db, vorhaben_id)
    row = _find_link(procedure, project_id)
    if row is not None:
        if source == "mcp" and row.confirmed:
            raise ConfirmedLinkError("Eine bestätigte Zuordnung entfernt nur ein Mensch.")
        procedure.projects.remove(row)
        db.commit()
    return serialize(db, [procedure])[0]


def set_no_project(db: Session, vorhaben_id: str, no_project: bool, *, source: Literal["ui", "mcp"]) -> dict:
    """„Kein Projekt" drops every assignment of the procedure."""
    procedure = get_procedure(db, vorhaben_id)
    if no_project:
        if source == "mcp" and any(x.confirmed for x in procedure.projects):
            raise ConfirmedLinkError("Das Verfahren hat eine bestätigte Zuordnung.")
        procedure.projects.clear()
    procedure.no_project = no_project
    db.commit()
    return serialize(db, [procedure])[0]


def list_for_project(db: Session, project_id: int) -> list[dict]:
    """Confirmed procedures of the project and its sub-projects (parent projects
    always aggregate, docs/architecture.md). Public."""
    ids = subtree_ids(db, project_id)
    link = eba.EbaProcedureProject
    rows = (
        db.query(link)
        .filter(link.project_id.in_(ids), link.confirmed.is_(True))
        .all()
    )
    names = project_name_map(db, [r.project_id for r in rows])
    by_procedure: dict[int, list] = {}
    for row in rows:
        by_procedure.setdefault(row.procedure_id, []).append(row)
    result = []
    for links in by_procedure.values():
        procedure = links[0].procedure
        own = next((x for x in links if x.project_id == project_id), None)
        result.append(
            {
                "vorhaben_id": procedure.vorhaben_id,
                "title": procedure.title,
                "url": procedure.url,
                "status_raw": procedure.status_raw,
                "outcome": procedure.outcome,
                "objection_deadline": procedure.objection_deadline,
                "published_date": procedure.published_date,
                "is_plan_change": procedure.is_plan_change,
                "is_partial": own.is_partial if own else False,
                # Empty when assigned to the project itself.
                "subprojects": [] if own else sorted(names[x.project_id] or "" for x in links),
            }
        )
    result.sort(key=lambda r: (r["published_date"] is not None, r["published_date"], r["vorhaben_id"]), reverse=True)
    return result
