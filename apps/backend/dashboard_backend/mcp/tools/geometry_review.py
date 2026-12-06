"""MCP App "Geometrie-Prüfung" (stage 1): map view, proposals, apply on click.

The tools carry ``_meta.ui.resourceUri`` (MCP Apps, ``io.modelcontextprotocol/ui``):
a client with Apps renders ``geometry_review.html`` with a map and the findings of
``check_geometry``. ``geometry_propose`` computes a correction with the same logic
as route_project_geometry / edit_project_geometry but only stores it
(``services/geometry_proposals.py``); ``geometry_apply`` writes it once the human
clicks „Übernehmen“ in the view. See docs/features/feature-mcp-app-geometrie.md.

The server is stateless, so ``client_supports_apps`` is False on the legacy path
even for clients that render Apps: every tool therefore always returns
``structuredContent``; the capability only picks the text (short summary with
Apps, the full findings list without).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

from mcp.server.apps import Apps, ResourceCsp, client_supports_apps
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import CallToolResult, TextContent
from shapely.geometry import LineString
from sqlalchemy import select
from sqlalchemy.orm import Session

from dashboard_backend.crud.projects.projects import extract_features
from dashboard_backend.mcp.context import (
    McpPrincipal,
    get_principal,
    require,
    route_service,
    tool_session,
)
from dashboard_backend.mcp.tools.data_quality import (
    _StationResolver,
    _check_project,
    _resolve_group,
    group_projects_to_check,
)
from dashboard_backend.mcp.tools.geometry import (
    _LINE_TYPES,
    _POINT_TYPES,
    Coordinate,
    TrackClass,
    _bbox,
    _ensure_owns_geometry,
    _geometry_summary,
    _round_coords,
    _vertex_count,
    _write_geometry,
    compute_edit_features,
    compute_route_features,
    prepare_edit,
)
from dashboard_backend.mcp.tools.projects import READ_ONLY, WRITE, _project_or_error
from dashboard_backend.models.geometry_proposal import KIND_EDIT, KIND_ROUTE
from dashboard_backend.models.projects.project import Project
from dashboard_backend.services import geometry_proposals
from dashboard_backend.services.geo_length import compute_geojson_length_km
from dashboard_backend.services.geometry_check import (
    DEFAULT_GAP_TOLERANCE_KM,
    DEFAULT_STATION_DISTANCE_KM,
)
from dashboard_backend.services.routing_networks import feature_class, feature_origin

RESOURCE_URI = "ui://raildashboard/geometry-review.html"
HTML_PATH = Path(__file__).resolve().parent.parent / "apps" / "geometry_review.html"
# Vertices per geometry in a response; above it the view gets a simplified copy.
MAX_VERTICES = 4000
MAX_GROUP_PROJECTS = 200
_INITIAL_TOLERANCE_DEG = 1e-5  # ≈ 1 m
_MAX_SIMPLIFY_ROUNDS = 40

_APPLY_HINT = (
    "Rücknahme über das Änderungsprotokoll (revert_project_change) oder im Projektverlauf."
)
_FIX_HINT = (
    "Korrigieren: mit geometry_propose einen Vorschlag anlegen, den der Mensch in der "
    "Ansicht übernimmt; ohne Ansicht (Client ohne MCP Apps) direkt mit "
    "route_project_geometry bzw. edit_project_geometry (erst ohne apply prüfen), die "
    "Länge danach mit compute_project_length(apply=true)."
)


# --- helpers -----------------------------------------------------------------


def _supports_apps(ctx: Context) -> bool:
    """Whether the client declared MCP Apps for this request. Never raises: on the
    stateless legacy path the capabilities are unknown and this is False."""
    try:
        return bool(client_supports_apps(ctx))
    except Exception:  # noqa: BLE001 - only picks a text variant
        return False


def _result(text: str, structured: dict[str, Any]) -> CallToolResult:
    return CallToolResult(
        content=[TextContent(type="text", text=text)], structured_content=structured
    )


def _can_edit(principal: McpPrincipal) -> bool:
    return "project.edit" in principal.permissions


def _xy(position: Any) -> list[float]:
    return [float(position[0]), float(position[1])]


def _clean_geometry(geometry: dict[str, Any]) -> dict[str, Any] | None:
    """2D copy of a Point/MultiPoint/LineString/MultiLineString; None for anything else."""
    kind = geometry.get("type")
    coords = geometry.get("coordinates")
    try:
        if kind == "Point":
            clean: Any = _xy(coords)
        elif kind in {"MultiPoint", "LineString"}:
            clean = [_xy(p) for p in coords]
        elif kind == "MultiLineString":
            clean = [[_xy(p) for p in part] for part in coords]
        else:
            return None
    except (TypeError, ValueError, IndexError):
        return None
    return {"type": kind, "coordinates": clean}


def _display_features(features: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Features for the map: 2D geometry and the properties the view needs, with
    ``index`` = position in the stored list (as in get_project_geometry)."""
    out = []
    for index, feature in enumerate(features):
        geometry = _clean_geometry(feature.get("geometry") or {})
        if geometry is None:
            continue
        properties: dict[str, Any] = {"index": index}
        if geometry["type"] in _LINE_TYPES:
            properties["origin"] = feature_origin(feature)
            properties["railway_class"] = feature_class(feature)
            properties["length_km"] = compute_geojson_length_km(json.dumps(geometry))
        else:
            source = feature.get("properties") or {}
            for key in ("name", "op_id", "feature_type"):
                if source.get(key) is not None:
                    properties[key] = source[key]
        out.append({"type": "Feature", "geometry": geometry, "properties": properties})
    return out


def _simplify_line(coords: list[list[float]], tolerance: float) -> list[list[float]]:
    if len(coords) <= 2:
        return coords
    simplified = LineString(coords).simplify(tolerance, preserve_topology=False)
    result = [[x, y] for x, y, *_ in simplified.coords]
    return result if len(result) >= 2 else [coords[0], coords[-1]]


def _simplify_feature(feature: dict[str, Any], tolerance: float) -> dict[str, Any]:
    geometry = feature["geometry"]
    if geometry["type"] == "LineString":
        coords: Any = _simplify_line(geometry["coordinates"], tolerance)
    elif geometry["type"] == "MultiLineString":
        coords = [_simplify_line(part, tolerance) for part in geometry["coordinates"]]
    else:
        return feature
    return {**feature, "geometry": {"type": geometry["type"], "coordinates": coords}}


def _count(features: list[dict[str, Any]]) -> int:
    return sum(_vertex_count(f["geometry"]) for f in features)


def _display_collection(features: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
    """FeatureCollection for the view, at most MAX_VERTICES vertices (Douglas-Peucker
    with a growing tolerance), coordinates rounded to ~1 m. Works on copies: the
    stored features are never changed."""
    display = _display_features(features)
    original = _count(display)
    vertices = original
    if original > MAX_VERTICES:
        tolerance = _INITIAL_TOLERANCE_DEG
        candidate = display
        for _ in range(_MAX_SIMPLIFY_ROUNDS):
            candidate = [_simplify_feature(f, tolerance) for f in display]
            vertices = _count(candidate)
            if vertices <= MAX_VERTICES:
                break
            tolerance *= 2
        display = candidate
    for feature in display:
        feature["geometry"] = {
            "type": feature["geometry"]["type"],
            "coordinates": _round_coords(feature["geometry"]["coordinates"]),
        }
    size = {"simplified": vertices < original, "vertices": vertices, "vertices_original": original}
    return {"type": "FeatureCollection", "features": display}, size


def _union_bbox(*boxes: list[float] | None) -> list[float] | None:
    present = [b for b in boxes if b]
    if not present:
        return None
    return [
        min(b[0] for b in present),
        min(b[1] for b in present),
        max(b[2] for b in present),
        max(b[3] for b in present),
    ]


def _project_view(db: Session, project: Project, can_edit: bool) -> dict[str, Any]:
    check = _check_project(
        db, project, _StationResolver(db), DEFAULT_GAP_TOLERANCE_KM, DEFAULT_STATION_DISTANCE_KM
    )
    features = extract_features(project.geojson_representation)
    summary = _geometry_summary(features)
    collection, size = _display_collection(features)
    aggregated = check["aggregated_from_subprojects"]
    return {
        "view": "project",
        "can_edit": can_edit,
        "project": {
            "id": project.id,
            "name": project.name,
            "editable": not aggregated,
            "aggregated_from_subprojects": aggregated,
            "stored_length_km": project.length,
            "length_km": summary["length_km"],
            "line_km_by_origin": summary["line_km_by_origin"],
            "line_km_by_class": summary["line_km_by_class"],
        },
        "findings": check["findings"],
        "unresolved_places": check["unresolved_places"],
        "geojson": collection,
        "bbox": summary["bbox"],
        **size,
    }


def _findings_text(view: dict[str, Any]) -> str:
    project = view["project"]
    findings = view["findings"]
    lines = [
        f"Projekt {project['id']} „{project['name']}“: "
        f"{len(findings)} Befund{'' if len(findings) == 1 else 'e'}"
        f"{' (Geometrie aus Unterprojekten zusammengesetzt)' if project['aggregated_from_subprojects'] else ''}."
    ]
    lines.extend(f"- {f['check']}: {f['message']}" for f in findings)
    if view["unresolved_places"]:
        lines.append(
            "Orte im Namen ohne Betriebsstelle: " + ", ".join(view["unresolved_places"]) + "."
        )
    lines.append(
        f"Länge laut Geometrie {project['length_km']} km, gespeichert {project['stored_length_km']} km."
    )
    return "\n".join(lines)


def _project_text(view: dict[str, Any], apps: bool) -> str:
    if apps:
        project = view["project"]
        checks = ", ".join(f["check"] for f in view["findings"]) or "keine"
        return (
            f"Ansicht geöffnet: Projekt {project['id']} „{project['name']}“, "
            f"{len(view['findings'])} Befunde: {checks}."
        )
    return f"{_findings_text(view)}\n{_FIX_HINT}"


def _group_view(db: Session, project_group: str, can_edit: bool) -> dict[str, Any]:
    group = _resolve_group(db, project_group)
    resolver = _StationResolver(db)
    results = [
        _check_project(db, p, resolver, DEFAULT_GAP_TOLERANCE_KM, DEFAULT_STATION_DISTANCE_KM)
        for p in group_projects_to_check(db, group)
    ]
    counts: dict[str, int] = {}
    for result in results:
        for finding in result["findings"]:
            counts[finding["check"]] = counts.get(finding["check"], 0) + 1
    rows = sorted(
        (
            {
                "id": r["id"],
                "name": r["name"],
                "findings_count": len(r["findings"]),
                "checks": [f["check"] for f in r["findings"]],
            }
            for r in results
        ),
        key=lambda row: (-row["findings_count"], row["name"] or "", row["id"]),
    )
    return {
        "view": "group",
        "can_edit": can_edit,
        "project_group": {"id": group.id, "short_name": group.short_name, "name": group.name},
        "checked": len(results),
        "counts": counts,
        "projects": rows[:MAX_GROUP_PROJECTS],
        "truncated": len(rows) > MAX_GROUP_PROJECTS,
    }


def _group_text(view: dict[str, Any], apps: bool) -> str:
    group = view["project_group"]
    label = group["short_name"] or group["name"]
    flagged = [p for p in view["projects"] if p["findings_count"]]
    if apps:
        return (
            f"Ansicht geöffnet: Gruppe {label}, {len(flagged)} von {view['checked']} "
            "Projekten mit Befunden."
        )
    lines = [
        f"Gruppe {label}: {view['checked']} Projekte geprüft, {len(flagged)} mit Befunden"
        f"{' (Liste gekürzt)' if view['truncated'] else ''}.",
    ]
    if view["counts"]:
        lines.append(
            "Befunde je Art: " + ", ".join(f"{k} {v}" for k, v in sorted(view["counts"].items()))
        )
    lines.extend(
        f"- {p['id']} „{p['name']}“: {', '.join(p['checks'])}" for p in flagged
    )
    lines.append("Einzelheiten je Projekt mit show_geometry_review(project_id) oder check_geometry.")
    lines.append(_FIX_HINT)
    return "\n".join(lines)


def _iso_utc(value: Any) -> str:
    return value.replace(microsecond=0).isoformat() + "Z"


# --- tools -------------------------------------------------------------------


def show_geometry_review(
    project_id: int | None = None,
    project_group: str | None = None,
    *,
    ctx: Context,
) -> CallToolResult:
    """Open the geometry review ("Geometrie-Prüfung") for one project (project_id) or
    a project group (project_group: id, short name or name). Read-only.

    In clients with MCP Apps (Claude Web/Desktop) this shows a map of the geometry,
    coloured by origin, next to the findings of check_geometry (chords, gaps,
    far_from_start/far_from_end, length_mismatch/length_missing, overlaps, …); for
    a group, a table of its projects with their findings. Without Apps the text
    answer lists the findings. To correct a geometry, use geometry_propose: the
    human sees old against new in the view and only their click on „Übernehmen“
    writes it. Without Apps, use route_project_geometry / edit_project_geometry
    with apply instead."""
    principal = get_principal(ctx)
    if (project_id is None) == (project_group is None):
        raise ToolError("Genau eines angeben: project_id oder project_group.")
    apps = _supports_apps(ctx)
    with tool_session(ctx) as db:
        if project_id is not None:
            view = _project_view(db, _project_or_error(db, project_id), _can_edit(principal))
            return _result(_project_text(view, apps), view)
        view = _group_view(db, project_group, _can_edit(principal))
        return _result(_group_text(view, apps), view)


def geometry_review_get(project_id: int, *, ctx: Context) -> CallToolResult:
    """Load the geometry review of one project into the open view (used by the
    view when the human picks a project of a group). Read-only."""
    principal = get_principal(ctx)
    apps = _supports_apps(ctx)
    with tool_session(ctx) as db:
        view = _project_view(db, _project_or_error(db, project_id), _can_edit(principal))
        return _result(_project_text(view, apps), view)


def geometry_propose(
    project_id: int,
    waypoints: list[int | str | Coordinate] | None = None,
    mode: Literal["append", "replace"] = "append",
    add_stations: bool = False,
    use_construction: bool = False,
    use_proposed: bool = False,
    track_classes: list[TrackClass] | None = None,
    bridge_gaps: bool = False,
    add_features: list[dict[str, Any]] | None = None,
    add_operational_points: list[int | str] | None = None,
    remove_feature_indices: list[int] | None = None,
    replace: bool = False,
    *,
    ctx: Context,
) -> CallToolResult:
    """Propose a geometry correction for the human to review in the geometry view
    (requires ``project.edit``). Nothing is written: the view shows the current
    geometry grey and the proposal in colour, and only the human's click on
    „Übernehmen“ writes it (with changelog). A proposal expires after 15 minutes
    and fails if the geometry changes meanwhile.

    Either route (waypoints, with mode, add_stations, use_construction,
    use_proposed, track_classes, bridge_gaps — exactly as route_project_geometry)
    or edit by hand (add_features, add_operational_points, remove_feature_indices,
    replace — exactly as edit_project_geometry), not both. The result reports
    length before/after, ``deviation`` from the current lines (routing) and
    warnings. Only for clients with MCP Apps; without Apps nobody can click
    „Übernehmen“ — use route_project_geometry / edit_project_geometry with apply
    instead."""
    principal = get_principal(ctx)
    require(principal, "project.edit")
    editing = bool(add_features or add_operational_points or remove_feature_indices or replace)
    if waypoints is not None and editing:
        raise ToolError(
            "Entweder routen (waypoints) oder von Hand bearbeiten (add_features, "
            "add_operational_points, remove_feature_indices, replace) — nicht beides."
        )
    if waypoints is None and not editing:
        raise ToolError(
            "Keine Änderung übergeben: waypoints zum Routen oder add_features, "
            "add_operational_points, remove_feature_indices bzw. replace zum Bearbeiten."
        )
    if waypoints is not None and len(waypoints) < 2:
        raise ToolError("Mindestens zwei Wegpunkte (Start und Ziel) angeben.")
    edit = (
        prepare_edit(add_features, add_operational_points, remove_feature_indices, replace)
        if editing
        else None
    )
    apps = _supports_apps(ctx)

    with tool_session(ctx) as db:
        project = _project_or_error(db, project_id)
        _ensure_owns_geometry(db, project)
        current = extract_features(project.geojson_representation)

        route_feature = None
        route_info = None
        deviation = None
        if edit is None:
            computed = compute_route_features(
                db,
                route_service(ctx),
                project,
                waypoints,
                mode=mode,
                add_stations=add_stations,
                use_construction=use_construction,
                use_proposed=use_proposed,
                track_classes=track_classes,
                bridge_gaps=bridge_gaps,
            )
            features = computed.features
            route_feature = computed.route_feature
            route_info = computed.route_info
            deviation = computed.deviation
            warnings: list[str] = []
            if route_info["foreign_waypoints"]:
                warnings.append(
                    "Wegpunkte liegen an Gleisen einer anderen Gleisart (foreign_waypoints) — "
                    "Route prüfen."
                )
        else:
            features = compute_edit_features(db, project, edit)
            warnings = list(edit.warnings)
        if features == current:
            warnings.append("Der Vorschlag ändert die Geometrie nicht.")

        length_before = _geometry_summary(current)["length_km"]
        length_after = _geometry_summary(features)["length_km"]
        proposal = geometry_proposals.create_proposal(
            db,
            project_id=project.id,
            user_id=principal.user_id,
            api_key_id=principal.api_key_id,
            base_features=current,
            features=features,
            kind=KIND_EDIT if edit is not None else KIND_ROUTE,
            route_feature=route_feature,
            summary={
                "length_before_km": length_before,
                "length_after_km": length_after,
                "deviation": deviation,
                "warnings": warnings,
                "route": route_info,
            },
        )
        proposal_id = proposal.id
        kind = proposal.kind
        expires_at = _iso_utc(proposal.expires_at)

        view = _project_view(db, project, can_edit=True)
        collection, size = _display_collection(features)
        view["view"] = "proposal"
        view["proposal"] = {
            "proposal_id": proposal_id,
            "project_id": project.id,
            "kind": kind,
            "expires_at": expires_at,
            "length_before_km": length_before,
            "length_after_km": length_after,
            "deviation": deviation,
            "warnings": warnings,
            "geojson": collection,
            **size,
        }
        view["bbox"] = _union_bbox(view["bbox"], _bbox(features))

    # The proposal id stays out of the text: applying is the human's click in the view.
    head = (
        f"Vorschlag für Projekt {view['project']['id']} „{view['project']['name']}“ angelegt "
        f"({'Routing' if kind == KIND_ROUTE else 'Bearbeitung'}, gültig bis {expires_at}): "
        f"Länge {length_before} → {length_after} km."
    )
    if apps:
        text = f"{head} Der Mensch prüft ihn in der Ansicht und übernimmt ihn dort."
    else:
        details = [head]
        if route_info is not None:
            details.append(
                f"Route {route_info['distance_km']} km über "
                f"{len(route_info['waypoints'])} Wegpunkte."
            )
        if deviation is not None:
            details.append(f"Abweichung von der bisherigen Geometrie: {json.dumps(deviation)}")
        details.extend(f"Warnung: {w}" for w in warnings)
        details.append(
            "Geschrieben wird erst, wenn der Mensch in der Ansicht „Übernehmen“ klickt. "
            "Dieser Client zeigt keine Ansicht (MCP Apps): stattdessen "
            "route_project_geometry bzw. edit_project_geometry mit apply verwenden."
        )
        text = "\n".join(details)
    return _result(text, view)


def geometry_apply(proposal_id: str, *, ctx: Context) -> CallToolResult:
    """Write a proposal from geometry_propose — called by the geometry view when the
    human clicks „Übernehmen“ (requires ``project.edit``). Fails without writing
    when the proposal is unknown, expired, another user's, or the geometry changed
    since it was proposed. Single use; written with changelog."""
    principal = get_principal(ctx)
    require(principal, "project.edit")
    with tool_session(ctx) as db:
        try:
            proposal = geometry_proposals.load_for_user(db, proposal_id, principal.user_id)
            project_id = proposal.project_id
            kind = proposal.kind
            features = proposal.features
            route_feature = proposal.route_feature
            # Serialize applies on the same project (another proposal on the same base
            # would otherwise pass the hash check before this one commits).
            db.execute(select(Project.id).where(Project.id == project_id).with_for_update())
            project = _project_or_error(db, project_id)
            _ensure_owns_geometry(db, project)
            geometry_proposals.check_base(
                db, proposal, extract_features(project.geojson_representation)
            )
            geometry_proposals.claim(db, proposal_id, principal.user_id)
        except (
            geometry_proposals.ProposalNotFoundError,
            geometry_proposals.ProposalConflictError,
        ) as exc:
            raise ToolError(str(exc)) from exc

        # _write_geometry commits the claim together with the geometry.
        project = _write_geometry(db, ctx, project, features)
        if kind == KIND_ROUTE and route_feature:
            try:
                route_service(ctx).confirm_and_store(db, project.id, route_feature)
            except ValueError as exc:  # pragma: no cover - stored from calculate_only
                raise ToolError(f"Route konnte nicht gespeichert werden: {exc}") from exc
        db.commit()  # the claim, when the geometry was unchanged and nothing committed

        length_km = _geometry_summary(features)["length_km"]
        stored = project.length
        review = _project_view(db, project, _can_edit(principal))
        result = {
            "applied": True,
            "project_id": project.id,
            "proposal_id": proposal_id,
            "length_km": length_km,
            "stored_length_km": stored,
            "length_differs": length_km is not None and length_km != stored,
            "hint": _APPLY_HINT,
            "review": review,
        }
    text = (
        f"Vorschlag übernommen: Geometrie von Projekt {result['project_id']} geschrieben "
        f"(Länge laut Geometrie {length_km} km, gespeichert {stored} km). {_APPLY_HINT}"
    )
    return _result(text, result)


def geometry_discard(proposal_id: str, *, ctx: Context) -> CallToolResult:
    """Discard a proposal from geometry_propose — called by the geometry view when
    the human clicks „Verwerfen“ (requires ``project.edit``). Nothing is written;
    an unknown or expired id reports ``discarded: false``."""
    principal = get_principal(ctx)
    require(principal, "project.edit")
    with tool_session(ctx) as db:
        discarded = geometry_proposals.discard(db, proposal_id, principal.user_id)
    text = "Vorschlag verworfen." if discarded else "Kein offener Vorschlag mit dieser id."
    return _result(text, {"discarded": discarded, "proposal_id": proposal_id})


# --- registration ------------------------------------------------------------


def build_apps() -> Apps:
    """A fresh Apps extension with the view and its tools (one per server instance)."""
    apps = Apps()
    apps.add_html_resource(
        RESOURCE_URI,
        HTML_PATH.read_text(encoding="utf-8"),
        name="geometry-review",
        title="Geometrie-Prüfung",
        description="Karte und Befunde einer Projektgeometrie; Vorschläge übernehmen oder verwerfen.",
        # Everything is inline and all data comes over the host bridge.
        csp=ResourceCsp(connect_domains=[], resource_domains=[]),
        prefers_border=True,
    )
    model_and_app = ["model", "app"]
    app_only = ["app"]
    apps.tool(resource_uri=RESOURCE_URI, visibility=model_and_app, annotations=READ_ONLY)(
        show_geometry_review
    )
    apps.tool(resource_uri=RESOURCE_URI, visibility=app_only, annotations=READ_ONLY)(
        geometry_review_get
    )
    # WRITE like route/edit_project_geometry: geometry_propose stores only a proposal,
    # geometry_apply's write is in the changelog and revertible.
    apps.tool(resource_uri=RESOURCE_URI, visibility=model_and_app, annotations=WRITE)(
        geometry_propose
    )
    apps.tool(resource_uri=RESOURCE_URI, visibility=app_only, annotations=WRITE)(geometry_apply)
    apps.tool(resource_uri=RESOURCE_URI, visibility=app_only, annotations=WRITE)(
        geometry_discard
    )
    return apps
