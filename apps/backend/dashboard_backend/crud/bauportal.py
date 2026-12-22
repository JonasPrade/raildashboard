"""DB access for the DB-Bauportal importer (#47).

Thin layer over the fetch/match task and the ``bauportal_status`` raw table.
Confirming a match sets ``project_id`` and immediately re-materialises the
affected project(s) so the derived BAUPORTAL observation appears without waiting
for the 24-h lazy resync.
"""

from __future__ import annotations

import json

from sqlalchemy.orm import Session

from dashboard_backend.crud._importer_common import (
    ProjectNotFoundError,
    ensure_projects_exist,
    project_name_map,
    recompute_for,
)
from dashboard_backend.models.projects.bauportal_status import BauportalStatus
from dashboard_backend.services.bauportal_matching import (
    BauportalMatcher,
    Match,
    candidate_projects,
)
from dashboard_backend.services.progress_materialization import (
    bauportal_status_to_main_phase,
)

__all__ = ["ProjectNotFoundError"]  # re-export: endpoints catch it from here

def _matches(db: Session, rows: list[BauportalStatus]) -> dict[int, Match]:
    """Live suggestions for the rows that still wait for a decision.

    Computed on read so that a new or renamed project shows up at once, not
    after the next nightly fetch.
    """

    open_rows = [r for r in rows if not r.confirmed and r.project_id is None]
    if not open_rows:
        return {}
    matcher = BauportalMatcher(candidate_projects(db))
    return {r.id: matcher.match(r.shorttitle) for r in open_rows}


def _serialize(db: Session, rows: list[BauportalStatus]) -> list[dict]:
    matches = _matches(db, rows)
    ids = [r.project_id for r in rows] + [r.suggested_project_id for r in rows]
    for match in matches.values():
        ids.extend(match.project_ids)
    names = project_name_map(db, ids)
    return [_entry_dict(r, names, matches.get(r.id)) for r in rows]


def _entry_dict(r: BauportalStatus, names: dict[int, str], match: Match | None = None) -> dict:
    suggested = match.sure_project_id if match else r.suggested_project_id
    phase = bauportal_status_to_main_phase(r.status_raw)
    return {
        "id": r.id,
        "bauportal_id": r.bauportal_id,
        "parent_bauportal_id": r.parent_bauportal_id,
        "shorttitle": r.shorttitle,
        "status_raw": r.status_raw,
        "mapped_phase": phase.value if phase is not None else None,
        "projecttime_raw": r.projecttime_raw,
        "url": r.url,
        "lat": r.lat,
        "lng": r.lng,
        "fetched_at": r.fetched_at,
        "status_changed_at": r.status_changed_at,
        "last_seen_at": r.last_seen_at,
        "suggested_project_id": suggested,
        "suggested_project_name": names.get(suggested),
        "match_kind": match.kind if match else None,
        "candidates": [
            {"id": pid, "name": names[pid]}
            for pid in (match.project_ids if match else [])
            if pid in names
        ],
        "no_project": r.no_project,
        "project_id": r.project_id,
        "project_name": names.get(r.project_id),
        "confirmed": r.confirmed,
    }


def list_entries(
    db: Session,
    *,
    only_unconfirmed: bool = False,
    search: str | None = None,
    project_id: int | None = None,
    only_without_project: bool = False,
) -> list[dict]:
    """List Bauportal entries with resolved suggestion / match names.

    Unconfirmed entries sort first (they need attention), then by title.
    ``search`` matches the short title case-insensitively.
    """

    query = db.query(BauportalStatus)
    if only_unconfirmed:
        query = query.filter(BauportalStatus.confirmed.is_(False))
    if search and search.strip():
        escaped = search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        query = query.filter(BauportalStatus.shorttitle.ilike(f"%{escaped}%", escape="\\"))
    if project_id is not None:
        query = query.filter(BauportalStatus.project_id == project_id)
    if only_without_project:
        query = query.filter(BauportalStatus.project_id.is_(None))
    rows = query.order_by(
        BauportalStatus.confirmed,  # unconfirmed (False) first
        BauportalStatus.shorttitle,
    ).all()

    return _serialize(db, rows)


def get_entry(db: Session, entry_id: int) -> dict | None:
    """One entry with the stored raw API record (``raw_json`` parsed)."""

    row = db.query(BauportalStatus).filter(BauportalStatus.id == entry_id).first()
    if row is None:
        return None
    entry = _serialize(db, [row])[0]
    try:
        entry["raw_json"] = json.loads(row.raw_json) if row.raw_json else None
    except ValueError:
        entry["raw_json"] = row.raw_json
    return entry


def update_entry(db: Session, entry_id: int, payload: dict) -> dict | None:
    """Set the assigned project, the confirm flag or "no project" for one entry.

    ``project_id`` (may be ``None`` to clear), ``confirmed`` and ``no_project``
    are all optional. Marking "no project" drops the assignment; assigning a
    project drops the mark. Clearing the project also drops the confirm flag (nothing to
    confirm). Re-materialises the previously- and newly-linked projects so
    derived BAUPORTAL observations stay in sync. Returns the updated entry dict,
    ``None`` if the entry is missing, and raises :class:`ProjectNotFoundError`
    for an unknown ``project_id``.
    """

    row = db.query(BauportalStatus).filter(BauportalStatus.id == entry_id).first()
    if row is None:
        return None

    old_project_id = row.project_id

    if payload.get("no_project") is not None:
        row.no_project = bool(payload["no_project"])
        if row.no_project:
            row.project_id = None
            row.confirmed = False

    if "project_id" in payload:
        project_id = payload["project_id"]
        if project_id is not None:
            ensure_projects_exist(db, [project_id])
        row.project_id = project_id
        if project_id is not None:
            row.no_project = False
        if project_id is None:
            row.confirmed = False

    if "confirmed" in payload:
        # Can only confirm a row that actually has an assigned project.
        row.confirmed = bool(payload["confirmed"]) and row.project_id is not None

    db.commit()

    recompute_for(db, [old_project_id, row.project_id])

    return _serialize(db, [row])[0]


def _open_rows(db: Session, entry_ids: list[int] | None) -> list[BauportalStatus]:
    query = db.query(BauportalStatus).filter(
        BauportalStatus.confirmed.is_(False), BauportalStatus.no_project.is_(False)
    )
    if entry_ids is not None:
        query = query.filter(BauportalStatus.id.in_(entry_ids))
    return query.all()


def confirm_all(db: Session, entry_ids: list[int] | None = None) -> int:
    """Confirm assigned entries and clear matches in one step.

    An open entry qualifies if a project is assigned or the matcher is sure
    about one (which is then assigned). ``entry_ids`` restricts the step to what
    the caller has seen; ``None`` takes every qualifying entry. Re-materialises
    each affected project once and returns the number of confirmed entries.
    """

    rows = _open_rows(db, entry_ids)
    matches = _matches(db, rows)
    affected: set[int] = set()
    confirmed = 0
    for row in rows:
        if row.project_id is None:
            match = matches.get(row.id)
            row.project_id = match.sure_project_id if match else None
        if row.project_id is None:
            continue
        row.confirmed = True
        confirmed += 1
        affected.add(row.project_id)
    db.commit()

    recompute_for(db, affected)
    return confirmed


def dismiss(db: Session, entry_ids: list[int]) -> int:
    """Mark the listed open entries as "no project" in one step.

    Entries with an assigned project are left alone. Returns the number marked.
    """

    rows = [r for r in _open_rows(db, entry_ids) if r.project_id is None]
    for row in rows:
        row.no_project = True
    db.commit()
    return len(rows)


def list_confirmed_for_project(db: Session, project_id: int) -> list[dict]:
    """Confirmed Bauportal entries of one project (public read, #287).

    Unconfirmed suggestions never appear; the title sort keeps the order stable.
    """

    rows = (
        db.query(BauportalStatus)
        .filter(
            BauportalStatus.project_id == project_id,
            BauportalStatus.confirmed.is_(True),
        )
        .order_by(BauportalStatus.shorttitle, BauportalStatus.id)
        .all()
    )
    result = []
    for r in rows:
        phase = bauportal_status_to_main_phase(r.status_raw)
        result.append(
            {
                "id": r.id,
                "bauportal_id": r.bauportal_id,
                "shorttitle": r.shorttitle,
                "status_raw": r.status_raw,
                "mapped_phase": phase.value if phase is not None else None,
                "projecttime_raw": r.projecttime_raw,
                "url": r.url,
                "fetched_at": r.fetched_at,
                "status_changed_at": r.status_changed_at,
                "last_seen_at": r.last_seen_at,
            }
        )
    return result
