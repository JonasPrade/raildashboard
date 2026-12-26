"""EBA approval procedures: read them, read the changes and propose the project
they belong to. A person confirms in the admin page; fetching from the portal
stays a routine job. Same right as REST (``progress.edit``).
"""

from __future__ import annotations

from datetime import date
from typing import Any

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from dashboard_backend.crud import eba as eba_crud
from dashboard_backend.crud._importer_common import ProjectNotFoundError
from dashboard_backend.crud.projects.archive import archived_warnings
from dashboard_backend.mcp.context import get_principal, require, tool_session
from dashboard_backend.mcp.tools.projects import READ_ONLY, WRITE
from dashboard_backend.models import eba

PERMISSION = "progress.edit"

_COMPACT = (
    "vorhaben_id",
    "title",
    "place",
    "line",
    "status_raw",
    "outcome",
    "objection_deadline",
    "published_date",
    "is_plan_change",
    "no_project",
    "projects",
)


def _plain(value: Any) -> Any:
    return value.isoformat() if isinstance(value, date) else value


def _json(data: dict, keys=None) -> dict:
    return {k: _plain(data[k]) for k in (keys or data)}


def list_eba_procedures(
    view: eba_crud.View = "all",
    search: str | None = None,
    project_id: int | None = None,
    limit: int = 100,
    offset: int = 0,
    *,
    ctx: Context,
) -> dict[str, Any]:
    """Approval procedures of the Eisenbahn-Bundesamt (requires
    ``progress.edit``), newest first: vorhaben_id, title, place, line, status,
    outcome (BESCHLUSS, PLANGENEHMIGUNG, PLANVERZICHT, ABGELEHNT or null),
    objection_deadline and the assigned projects.
    view: open (nothing assigned yet), suggested (waits for confirmation),
    assigned (confirmed), no_project, all. search: part of title, place, line or
    vorhaben_id. Paged with limit/offset; ``total`` counts all matches."""
    require(get_principal(ctx), PERMISSION)
    with tool_session(ctx) as db:
        result = eba_crud.list_procedures(
            db, view=view, search=search, project_id=project_id,
            limit=max(1, min(limit, 500)), offset=max(offset, 0),
        )
    return {"total": result["total"], "procedures": [_json(p, _COMPACT) for p in result["procedures"]]}


def get_eba_procedure(vorhaben_id: str, *, ctx: Context) -> dict[str, Any]:
    """One procedure in full (requires ``progress.edit``): description, line,
    authority, link to the portal, assignments, documents (kind, file name,
    URL, size, ``missing_since`` once offline) and its change log. Line and
    documents are empty until the nightly job has read the procedure's page."""
    require(get_principal(ctx), PERMISSION)
    with tool_session(ctx) as db:
        try:
            row = eba_crud.get_procedure(db, vorhaben_id)
        except eba_crud.ProcedureNotFoundError as exc:
            raise ToolError(str(exc)) from exc
        out = _json(eba_crud.serialize(db, [row])[0])
        for key in ("first_seen_at", "last_seen_at", "missing_since", "detail_checked_at"):
            out[key] = getattr(row, key).isoformat() if getattr(row, key) else None
        out["documents"] = [
            {
                "kind": d.kind, "filename": d.filename, "url": d.url, "size_bytes": d.size_bytes,
                "missing_since": d.missing_since.isoformat() if d.missing_since else None,
            }
            for d in row.documents
        ]
        out["events"] = [
            {"kind": e.kind, "old_value": e.old_value, "new_value": e.new_value, "detected_at": e.detected_at.isoformat()}
            for e in sorted(row.events, key=lambda e: e.id, reverse=True)
        ]
        return out


def list_eba_changes(
    since: date | None = None,
    only_assigned: bool = False,
    limit: int = 200,
    *,
    ctx: Context,
) -> dict[str, Any]:
    """What changed at the portal, latest first (requires ``progress.edit``):
    new procedure, status, objection deadline, decision, file added or gone.
    since: only changes detected from that day on. only_assigned: only
    procedures with a confirmed project (e.g. for a newsletter)."""
    require(get_principal(ctx), PERMISSION)
    with tool_session(ctx) as db:
        query = db.query(eba.EbaProcedureEvent)
        if since is not None:
            query = query.filter(eba.EbaProcedureEvent.detected_at >= since)
        if only_assigned:
            query = query.filter(
                eba.EbaProcedureEvent.procedure.has(
                    eba.EbaProcedure.projects.any(eba.EbaProcedureProject.confirmed.is_(True))
                )
            )
        rows = (
            query.order_by(eba.EbaProcedureEvent.detected_at.desc(), eba.EbaProcedureEvent.id.desc())
            .limit(max(1, min(limit, 1000)))
            .all()
        )
        procedures = {
            p["vorhaben_id"]: p for p in eba_crud.serialize(db, list({r.procedure.id: r.procedure for r in rows}.values()))
        }
        return {
            "changes": [
                {
                    "kind": r.kind,
                    "old_value": r.old_value,
                    "new_value": r.new_value,
                    "detected_at": r.detected_at.isoformat(),
                    "vorhaben_id": r.procedure.vorhaben_id,
                    "title": r.procedure.title,
                    "url": r.procedure.url,
                    "projects": procedures[r.procedure.vorhaben_id]["projects"],
                }
                for r in rows
            ]
        }


def propose_eba_assignment(
    vorhaben_id: str,
    project_id: int | None = None,
    is_partial: bool | None = None,
    remove: bool = False,
    no_project: bool | None = None,
    *,
    ctx: Context,
) -> dict[str, Any]:
    """Propose which project a procedure belongs to (requires
    ``progress.edit``). The proposal stays unconfirmed until a person confirms
    it in Admin → EBA-Verfahren; confirmed assignments cannot be changed here.
    - project_id: propose this project (the matching PFA sub-project if there
      is one); is_partial=true when the procedure covers only a part of it
    - project_id with remove=true: withdraw a proposal
    - no_project=true: no project of ours belongs to this procedure (single
      level crossing, bridge …); false takes that back"""
    require(get_principal(ctx), PERMISSION)
    if (project_id is None) == (no_project is None):
        raise ToolError("Genau eines angeben: project_id oder no_project.")
    with tool_session(ctx) as db:
        try:
            if no_project is not None:
                result = eba_crud.set_no_project(db, vorhaben_id, no_project, source="mcp")
            elif remove:
                result = eba_crud.delete_link(db, vorhaben_id, project_id, source="mcp")
            else:
                result = eba_crud.set_link(db, vorhaben_id, project_id, source="mcp", is_partial=is_partial)
        except (eba_crud.ProcedureNotFoundError, eba_crud.ConfirmedLinkError, ProjectNotFoundError) as exc:
            raise ToolError(str(exc)) from exc
        out = _json(result, _COMPACT)
        if project_id is not None and not remove:
            warnings = archived_warnings(db, [project_id])
            if warnings:
                out["warnings"] = warnings
        return out


def register(server: MCPServer) -> None:
    for fn in (list_eba_procedures, get_eba_procedure, list_eba_changes):
        server.add_tool(fn, annotations=READ_ONLY)
    server.add_tool(propose_eba_assignment, annotations=WRITE)
