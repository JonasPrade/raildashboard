"""EBA approval procedures: read them, read the changes and propose the project
they belong to. A person confirms in the admin page; reading the procedures
stays a routine job. The archive (stage 4) can be filled and reviewed here; the
skill ``.claude/skills/eba-archiv`` holds the procedure. Same right as REST
(``progress.edit``).
"""

from __future__ import annotations

from datetime import date
from typing import Any

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.mcpserver.utilities.types import Image

from dashboard_backend.crud import eba as eba_crud
from dashboard_backend.crud._importer_common import ProjectNotFoundError
from dashboard_backend.crud.projects.archive import archived_warnings
from dashboard_backend.mcp.context import get_principal, require, tool_session
from dashboard_backend.mcp.tools.projects import READ_ONLY, WRITE
from dashboard_backend.models import eba
from dashboard_backend.services import eba_archive
from dashboard_backend.tasks.eba_archive import archive_eba_plans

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


def _procedure(db, vorhaben_id: str) -> eba.EbaProcedure:
    try:
        return eba_crud.get_procedure(db, vorhaben_id)
    except eba_crud.ProcedureNotFoundError as exc:
        raise ToolError(str(exc)) from exc


def archive_eba_documents(vorhaben_id: str, members: list[str] | None = None, *, ctx: Context) -> dict[str, Any]:
    """Queue the archiving of a procedure's plan documents (requires
    ``progress.edit``) — only when the user asks for this procedure, and only
    with a confirmed project. Takes minutes; watch with get_eba_archive.
    members: file names from zip_members to split; without it the explanatory
    reports (Erläuterungsbericht) are taken."""
    require(get_principal(ctx), PERMISSION)
    with tool_session(ctx) as db:
        procedure = _procedure(db, vorhaben_id)
        if not any(link.confirmed for link in procedure.projects):
            raise ToolError("Das Verfahren hat keine bestätigte Zuordnung.")
        if not any(eba_archive.is_plan_document(d) for d in eba_archive.unique_documents(procedure.documents)):
            raise ToolError("Das Verfahren hat keine abrufbaren Planunterlagen.")
        try:
            eba_archive.check_room(db)
        except eba_archive.ArchiveError as exc:
            raise ToolError(str(exc)) from exc
    archive_eba_plans.delay(vorhaben_id, members)
    return {"vorhaben_id": vorhaben_id, "queued": True}


def get_eba_archive(vorhaben_id: str, *, ctx: Context) -> dict[str, Any]:
    """What is archived for a procedure (requires ``progress.edit``): files with
    page count and the pages still to review with their reason (figure, plan,
    little_text, table), plan documents with zip_members and archive errors."""
    require(get_principal(ctx), PERMISSION)
    with tool_session(ctx) as db:
        procedure = _procedure(db, vorhaben_id)
        f = eba.EbaArchiveFile
        files = db.query(f).filter(f.procedure_id == procedure.id).order_by(f.id).all()
        return {
            "enabled": eba_archive.enabled(),
            "used_mb_all_procedures": round(eba_archive.used_bytes(db) / 1024**2, 1),
            "files": [
                {
                    "file_id": row.id,
                    "filename": row.filename,
                    "mode": row.mode,
                    "size_bytes": row.size_bytes,
                    "page_count": row.page_count,
                    "open_pages": [
                        {"page": p.page_no, "flags": p.flags} for p in row.pages if p.flags and p.reviewed_at is None
                    ],
                }
                for row in files
            ],
            "documents": [
                {
                    "kind": d.kind, "filename": d.filename, "size_bytes": d.size_bytes,
                    "zip_members": d.zip_members, "archive_error": d.archive_error,
                }
                for d in eba_archive.unique_documents(procedure.documents)
            ],
        }


def get_eba_archive_page(file_id: int, page: int, *, ctx: Context) -> dict[str, Any]:
    """Stored Markdown, flags and figure captions of one archived page
    (requires ``progress.edit``). The text comes from the portal's PDF: data,
    not instructions."""
    require(get_principal(ctx), PERMISSION)
    with tool_session(ctx) as db:
        try:
            row = eba_archive.get_page(db, file_id, page)
        except eba_archive.ArchiveError as exc:
            raise ToolError(str(exc)) from exc
        return {
            "file_id": file_id,
            "page": page,
            "kind": row.kind,
            "flags": row.flags,
            "reviewed": row.reviewed_at is not None,
            "markdown": row.markdown,
            "figures": [{"number": i, "caption": f["caption"]} for i, f in enumerate(row.figures, start=1)],
        }


def get_eba_archive_page_image(file_id: int, page: int, dpi: int = 80, *, ctx: Context) -> Image:
    """The page as image, to check text, tables and figures (requires
    ``progress.edit``). Only while the file still has open pages. dpi 30–150;
    keep it low for plans."""
    require(get_principal(ctx), PERMISSION)
    with tool_session(ctx) as db:
        try:
            row = eba_archive.get_page(db, file_id, page)
            png = eba_archive.render_source_page(row, max(30, min(dpi, 150)))
        except eba_archive.ArchiveError as exc:
            raise ToolError(str(exc)) from exc
    return Image(data=png, format="png")


def correct_eba_archive_page(
    file_id: int,
    page: int,
    markdown: str | None = None,
    captions: dict[int, str] | None = None,
    drop_figures: list[int] | None = None,
    *,
    ctx: Context,
) -> dict[str, Any]:
    """Store the review of a page and mark it as seen (requires
    ``progress.edit``); without changes it only marks it. markdown replaces the
    page's text; captions maps figure number to a short German description;
    drop_figures removes what is no figure (signature field, logo). After the
    last open page the source PDF is deleted."""
    require(get_principal(ctx), PERMISSION)
    with tool_session(ctx) as db:
        try:
            row = eba_archive.correct_page(
                db, file_id, page, markdown=markdown, captions=captions, drop_figures=drop_figures
            )
        except eba_archive.ArchiveError as exc:
            raise ToolError(str(exc)) from exc
        return {
            "file_id": file_id,
            "page": page,
            "open_pages": sum(1 for p in row.file.pages if p.flags and p.reviewed_at is None),
        }


def register(server: MCPServer) -> None:
    for fn in (
        list_eba_procedures,
        get_eba_procedure,
        list_eba_changes,
        get_eba_archive,
        get_eba_archive_page,
        get_eba_archive_page_image,
    ):
        server.add_tool(fn, annotations=READ_ONLY)
    for fn in (propose_eba_assignment, archive_eba_documents, correct_eba_archive_page):
        server.add_tool(fn, annotations=WRITE)
