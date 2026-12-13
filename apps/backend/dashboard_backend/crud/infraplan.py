"""Reads of the confirmed Infraplan years and the KPIs.

See docs/features/feature-infraplan-import.md ("Kosten", "Anzeige",
"Kennzahlen"). Writing years lives in ``crud/infraplan_import.py``.
"""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from dashboard_backend.models.infraplan import (
    InfraplanEntry,
    InfraplanEntryProject,
    InfraplanKpi,
    InfraplanKpiValue,
    InfraplanReport,
)
from dashboard_backend.crud.projects.projects import subtree_ids
from dashboard_backend.models.projects.project import Project
from dashboard_backend.services.infraplan_kpis import DEFAULT_KPIS
from dashboard_backend.tasks.infraplan import SECTION_TITLES


class InfraplanKpiError(ValueError):
    """Invalid KPI input; the message is user-facing (German)."""


class InfraplanKpiNotFoundError(InfraplanKpiError):
    """The KPI to change does not exist."""


def _float(value: Decimal | None) -> float | None:
    return None if value is None else float(value)


def _resolve_cost(entry: InfraplanEntry, by_id: dict[int, InfraplanEntry]) -> InfraplanEntry | None:
    """The entry that carries the cost of ``entry`` (references followed)."""
    seen: set[int] = set()
    current: InfraplanEntry | None = entry
    while current is not None and current.cost_mio is None and current.cost_ref_entry_id:
        if current.id in seen:
            return None
        seen.add(current.id)
        current = by_id.get(current.cost_ref_entry_id)
    if current is None or current.cost_mio is None:
        return None
    return current


def _load_refs(db: Session, entries: list[InfraplanEntry]) -> dict[int, InfraplanEntry]:
    """The entries plus every entry their cost references reach."""
    by_id = {e.id: e for e in entries}
    pending = {e.cost_ref_entry_id for e in entries if e.cost_ref_entry_id} - set(by_id)
    while pending:
        loaded = db.query(InfraplanEntry).filter(InfraplanEntry.id.in_(pending)).all()
        for entry in loaded:
            by_id[entry.id] = entry
        pending = {e.cost_ref_entry_id for e in loaded if e.cost_ref_entry_id} - set(by_id)
    return by_id


def entry_dict(entry: InfraplanEntry, year: int, by_id: dict[int, InfraplanEntry]) -> dict[str, Any]:
    carrier = _resolve_cost(entry, by_id)
    return {
        "id": entry.id,
        "report_year": year,
        "section": entry.section,
        "section_title": SECTION_TITLES.get(entry.section, entry.section),
        "lfd_nr": entry.lfd_nr,
        "page": entry.page,
        "project_numbers": entry.project_numbers or [],
        "primary_number": entry.primary_number,
        "bezeichnung": entry.bezeichnung,
        "massnahme": entry.massnahme,
        "laender": entry.laender,
        "state_raw": entry.state_raw,
        "lph_from": entry.lph_from,
        "lph_to": entry.lph_to,
        "under_construction": bool(entry.under_construction),
        "baurecht": bool(entry.baurecht),
        "ibn_raw": entry.ibn_raw,
        "ibn_year": entry.ibn_year,
        "ibn_qualifier": entry.ibn_qualifier,
        "cost_mio": _float(entry.cost_mio),
        "cost_kind": entry.cost_kind,
        "cost_ref_raw": entry.cost_ref_raw,
        "cost_ref_entry_id": entry.cost_ref_entry_id,
        "resolved_cost_mio": _float(carrier.cost_mio) if carrier is not None else None,
        "parl_raw": entry.parl_raw,
        "parl_state": entry.parl_state,
        "footnotes": entry.footnotes or {},
    }


# --- Per project -----------------------------------------------------------------


def _linked(db: Session, project_ids: list[int]):
    return (
        db.query(InfraplanEntry, InfraplanReport, InfraplanEntryProject)
        .join(InfraplanEntryProject, InfraplanEntryProject.entry_id == InfraplanEntry.id)
        .join(InfraplanReport, InfraplanReport.id == InfraplanEntry.report_id)
        .filter(InfraplanEntryProject.project_id.in_(project_ids))
        .order_by(InfraplanReport.year.desc(), InfraplanEntry.section, InfraplanEntry.lfd_nr)
        .all()
    )


def cost_forecast(
    rows: list[tuple[InfraplanEntry, int]], by_id: dict[int, InfraplanEntry], *, from_subprojects: bool
) -> dict[str, Any] | None:
    """Sum over the cost carriers of the newest year in ``rows`` — collective
    GWU and references count once (deduplicated by carrying entry)."""
    if not rows:
        return None
    year = max(y for _, y in rows)
    carriers: dict[int, InfraplanEntry] = {}
    for entry, entry_year in rows:
        if entry_year != year:
            continue
        carrier = _resolve_cost(entry, by_id)
        if carrier is not None:
            carriers[carrier.id] = carrier
    if not carriers:
        return None
    kinds = {c.cost_kind or "GWU" for c in carriers.values()}
    is_gvfg = kinds == {"GESAMTKOSTEN"}
    cost_kind = "GEMISCHT" if len(kinds) > 1 else next(iter(kinds))
    if is_gvfg:
        label = f"Gesamtkosten (Länderangabe, Infraplan {year})"
    elif cost_kind == "GEMISCHT":
        label = f"Gesamtkostenprognose (GWU und Länderangaben, Infraplan {year})"
    else:
        label = f"Gesamtkostenprognose (GWU, Infraplan {year})"
    footnotes: dict[str, str] = {}
    for entry, entry_year in rows:
        if entry_year == year:
            footnotes.update(entry.footnotes or {})
    return {
        "year": year,
        "total_mio": round(float(sum(c.cost_mio for c in carriers.values())), 2),
        "label": label,
        "from_subprojects": from_subprojects,
        "is_gvfg": is_gvfg,
        "cost_kind": cost_kind,
        "entry_ids": sorted(carriers),
        "footnotes": footnotes,
    }


def _subproject_coverage(
    db: Session,
    project_id: int,
    sub: list[tuple[InfraplanEntry, InfraplanReport, Any]],
    by_id: dict[int, InfraplanEntry],
    year: int,
) -> dict[str, Any]:
    """How many direct (non-archived) subprojects the summed forecast covers.

    A subproject counts when any project of its subtree is linked to an entry of
    ``year`` that carries a cost. Fewer than all → the sum is a lower bound
    ("mindestens"); the parent still shows it (principle: parents aggregate)."""
    with_cost = {
        link.project_id
        for entry, report, link in sub
        if report.year == year and _resolve_cost(entry, by_id) is not None
    }
    children = [
        pid
        for (pid,) in db.query(Project.id).filter(
            Project.superior_project_id == project_id, Project.is_archived.is_(False)
        )
    ]
    covered = sum(1 for child in children if with_cost.intersection(subtree_ids(db, child)))
    return {
        "subprojects_with_cost": covered,
        "subprojects_total": len(children),
        "is_partial": covered < len(children),
    }


def project_infraplan(db: Session, project_id: int) -> dict[str, Any]:
    """Entries of all years linked to the project, the newest year overall,
    whether the project dropped out of it, and the cost forecast (own rows,
    else the sum over the subproject tree)."""
    latest = db.query(func.max(InfraplanReport.year)).scalar()
    own = _linked(db, [project_id])
    by_id = _load_refs(db, [entry for entry, _r, _l in own])
    names = dict(db.query(Project.id, Project.name).filter(Project.id == project_id))
    entries = [
        {
            **entry_dict(entry, report.year, by_id),
            "project_id": link.project_id,
            "project_name": names.get(link.project_id),
            "assignment_source": link.assignment_source,
            "assignment_note": link.note,
        }
        for entry, report, link in own
    ]
    years = {report.year for _e, report, _l in own}

    forecast = cost_forecast([(e, r.year) for e, r, _l in own], by_id, from_subprojects=False)
    if forecast is None:
        descendants = [pid for pid in subtree_ids(db, project_id) if pid != project_id]
        if descendants:
            sub = _linked(db, descendants)
            sub_by_id = _load_refs(db, [entry for entry, _r, _l in sub])
            # An entry linked to several subprojects is one row.
            unique = {entry.id: (entry, report.year) for entry, report, _l in sub}
            forecast = cost_forecast(list(unique.values()), sub_by_id, from_subprojects=True)
            if forecast is not None:
                forecast.update(_subproject_coverage(db, project_id, sub, sub_by_id, forecast["year"]))
    return {
        "entries": entries,
        "latest_year": latest,
        "missing_in_latest": bool(years) and latest is not None and latest not in years,
        "cost_forecast": forecast,
    }


# --- Public year lists ---------------------------------------------------------------


def public_reports(db: Session) -> list[dict[str, Any]]:
    counts = dict(
        db.query(InfraplanEntry.report_id, func.count(InfraplanEntry.id)).group_by(InfraplanEntry.report_id)
    )
    return [
        {
            "year": r.year,
            "title": r.title,
            "published_on": r.published_on,
            "entry_count": counts.get(r.id, 0),
        }
        for r in db.query(InfraplanReport).order_by(InfraplanReport.year.desc())
    ]


def report_entries(db: Session, report: InfraplanReport) -> list[dict[str, Any]]:
    entries = (
        db.query(InfraplanEntry)
        .filter(InfraplanEntry.report_id == report.id)
        .order_by(InfraplanEntry.section, InfraplanEntry.lfd_nr)
        .all()
    )
    by_id = _load_refs(db, entries)
    links: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for entry_id, project_id, name in (
        db.query(InfraplanEntryProject.entry_id, Project.id, Project.name)
        .join(Project, Project.id == InfraplanEntryProject.project_id)
        .filter(InfraplanEntryProject.entry_id.in_([e.id for e in entries]))
        .order_by(Project.name)
    ):
        links[entry_id].append({"id": project_id, "name": name})
    return [{**entry_dict(e, report.year, by_id), "projects": links.get(e.id, [])} for e in entries]


# --- KPIs ------------------------------------------------------------------------------


def ensure_default_kpis(db: Session) -> int:
    """Create the KPI definitions of the Infraplan 2026 that are missing
    (idempotent; existing definitions are never changed). Returns the count."""
    existing = {key for (key,) in db.query(InfraplanKpi.key)}
    created = 0
    for order, kpi in enumerate(DEFAULT_KPIS):
        if kpi["key"] in existing:
            continue
        db.add(InfraplanKpi(sort_order=order * 10, **kpi))
        created += 1
    if created:
        db.flush()
    return created


def list_kpis(db: Session) -> list[InfraplanKpi]:
    if ensure_default_kpis(db):
        db.commit()
    return db.query(InfraplanKpi).order_by(InfraplanKpi.sort_order, InfraplanKpi.id).all()


def update_kpi(db: Session, key: str, changes: dict[str, Any]) -> InfraplanKpi:
    """Change the admin settings of one KPI (only the keys in ``changes``)."""
    ensure_default_kpis(db)
    kpi = db.query(InfraplanKpi).filter(InfraplanKpi.key == key).one_or_none()
    if kpi is None:
        raise InfraplanKpiNotFoundError(f"Die Kennzahl {key} gibt es nicht.")
    for field in ("name", "sort_order", "zoomed_axis"):
        if field in changes and changes[field] is None:
            raise InfraplanKpiError(f"{field} darf nicht leer sein.")
    for field in ("unit", "description", "total_series", "companion_key", "companion_label"):
        if isinstance(changes.get(field), str):
            changes[field] = changes[field].strip() or None
    companion = changes.get("companion_key")
    if companion is not None:
        if companion == key:
            raise InfraplanKpiError("Eine Kennzahl kann nicht ihre eigene Begleitkennzahl sein.")
        if db.query(InfraplanKpi.id).filter(InfraplanKpi.key == companion).first() is None:
            raise InfraplanKpiError(f"Die Begleitkennzahl {companion} gibt es nicht.")
    for field, value in changes.items():
        setattr(kpi, field, value)
    db.commit()
    db.refresh(kpi)
    return kpi


def kpi_values(db: Session, report: InfraplanReport) -> list[dict[str, Any]]:
    rows = (
        db.query(InfraplanKpiValue, InfraplanKpi.key)
        .join(InfraplanKpi, InfraplanKpi.id == InfraplanKpiValue.kpi_id)
        .filter(InfraplanKpiValue.report_id == report.id)
        .order_by(InfraplanKpi.sort_order, InfraplanKpiValue.year, InfraplanKpiValue.value_kind)
        .all()
    )
    return [
        {
            "id": v.id,
            "kpi_key": key,
            "report_year": report.year,
            "year": v.year,
            "value_kind": v.value_kind,
            "series": v.series,
            "value": float(v.value),
            "source_page": v.source_page,
            "status": v.status,
            "entered_by_snapshot": v.entered_by_snapshot,
        }
        for v, key in rows
    ]


def set_kpi_values(
    db: Session,
    report: InfraplanReport,
    values: list[dict[str, Any]],
    definitions: list[dict[str, Any]],
    *,
    status: str,
    username: str | None,
) -> dict[str, int]:
    """Create/correct definitions, then upsert values by (KPI, year, kind,
    series); a value of None removes the slot. All or nothing.

    ``status``: GEPRUEFT for the manual form, UNGEPRUEFT for the MCP path —
    an AI-read value is public only after the year is approved."""
    ensure_default_kpis(db)
    kpis = {k.key: k for k in db.query(InfraplanKpi)}
    unknown = sorted({v["kpi_key"] for v in values} - set(kpis) - {d["key"] for d in definitions})
    if unknown:
        raise InfraplanKpiError(
            f"Unbekannte Kennzahl(en): {', '.join(unknown)}. Neue Kennzahlen bitte mit "
            "stabilem key unter definitions anlegen."
        )
    stats = {"written": 0, "removed": 0, "definitions_created": 0}
    for data in definitions:
        kpi = kpis.get(data["key"])
        if kpi is None:
            kpi = InfraplanKpi(sort_order=1000 + len(kpis), **data)
            db.add(kpi)
            kpis[kpi.key] = kpi
            stats["definitions_created"] += 1
        else:
            for field in ("name", "unit", "kind", "category", "description"):
                if data.get(field) is not None:
                    setattr(kpi, field, data[field])
    db.flush()

    existing = {
        (v.kpi_id, v.year, v.value_kind, v.series): v
        for v in db.query(InfraplanKpiValue).filter(InfraplanKpiValue.report_id == report.id)
    }
    for data in values:
        series = (data.get("series") or "").strip() or None
        slot = (kpis[data["kpi_key"]].id, data["year"], data["value_kind"], series)
        current = existing.get(slot)
        if data.get("value") is None:
            if current is not None:
                db.delete(current)
                existing.pop(slot)
                stats["removed"] += 1
            continue
        if current is None:
            current = InfraplanKpiValue(
                report_id=report.id,
                kpi_id=slot[0],
                year=slot[1],
                value_kind=slot[2],
                series=series,
            )
            db.add(current)
            existing[slot] = current
        current.value = Decimal(str(data["value"]))
        current.source_page = data.get("source_page")
        current.status = status
        current.entered_by_snapshot = username
        stats["written"] += 1
    db.commit()
    return stats


def approve_kpi_values(db: Session, report: InfraplanReport) -> int:
    count = (
        db.query(InfraplanKpiValue)
        .filter(InfraplanKpiValue.report_id == report.id, InfraplanKpiValue.status != "GEPRUEFT")
        .update({InfraplanKpiValue.status: "GEPRUEFT"}, synchronize_session=False)
    )
    db.commit()
    return count


def public_kpis(db: Session) -> list[dict[str, Any]]:
    """Every KPI with its checked values of all years (a target of each year
    stays its own series, so target shifts stay visible)."""
    values: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for v, year in (
        db.query(InfraplanKpiValue, InfraplanReport.year)
        .join(InfraplanReport, InfraplanReport.id == InfraplanKpiValue.report_id)
        .filter(InfraplanKpiValue.status == "GEPRUEFT")
        .order_by(InfraplanReport.year, InfraplanKpiValue.year)
    ):
        values[v.kpi_id].append(
            {
                "report_year": year,
                "year": v.year,
                "value_kind": v.value_kind,
                "series": v.series,
                "value": float(v.value),
            }
        )
    return [
        {
            "id": k.id,
            "key": k.key,
            "name": k.name,
            "unit": k.unit,
            "kind": k.kind,
            "category": k.category,
            "description": k.description,
            "sort_order": k.sort_order,
            "chart_layout": k.chart_layout,
            "total_series": k.total_series,
            "companion_key": k.companion_key,
            "companion_label": k.companion_label,
            "zoomed_axis": k.zoomed_axis,
            "values": values.get(k.id, []),
        }
        for k in list_kpis(db)
    ]
