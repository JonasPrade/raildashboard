"""Apply what the portal shows to the database and log the changes.

Two steps (feature-eba-verfahren.md, „Nächtlicher Abruf"): ``apply_list`` for
the one list request, ``apply_detail`` for the pages of a single procedure. The
first run over an empty table is the baseline and writes no events.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from dashboard_backend.models import eba
from dashboard_backend.services import eba_portal

# A list that lost more than this share of the known procedures is not trusted.
MAX_SHRINK = 0.2

# A procedure with open participation is read once per night.
PARTICIPATION_REREAD = timedelta(hours=20)
# Files can vanish without a new date in the list, so assigned procedures that
# are not closed are read again once a week.
ASSIGNED_REREAD = timedelta(days=7)

_PLAN_CHANGE = re.compile(r"planänderung|planergänzung|änderungsbescheid", re.I)


def _event(db: Session, procedure: eba.EbaProcedure, kind: str, old=None, new=None) -> None:
    db.add(
        eba.EbaProcedureEvent(
            procedure=procedure,
            kind=kind,
            old_value=None if old is None else str(old),
            new_value=None if new is None else str(new),
        )
    )


def apply_list(db: Session, entries: list[eba_portal.ListEntry]) -> dict:
    existing = {p.vorhaben_id: p for p in db.query(eba.EbaProcedure).all()}
    baseline = not existing
    present = sum(1 for p in existing.values() if p.missing_since is None)
    if len(entries) < present * (1 - MAX_SHRINK):
        raise eba_portal.PortalFormatError(
            f"Liste nennt nur {len(entries)} Verfahren, bisher {present} — nichts übernommen."
        )

    now = datetime.utcnow()
    created = changed = 0
    for entry in entries:
        procedure = existing.get(entry.vorhaben_id)
        if procedure is None:
            procedure = eba.EbaProcedure(
                vorhaben_id=entry.vorhaben_id,
                url=eba_portal.procedure_url(entry.vorhaben_id),
                detail_due=not baseline,
            )
            db.add(procedure)
            created += 1
            if not baseline:
                _event(db, procedure, eba.EVENT_NEW_PROCEDURE, new=entry.status)
        else:
            if procedure.missing_since is not None:
                procedure.missing_since = None
                procedure.detail_due = True
                _event(db, procedure, eba.EVENT_PROCEDURE_RETURNED, new=entry.status)
            if procedure.status_raw != entry.status:
                kind = (
                    eba.EVENT_PARTICIPATION_OPENED
                    if entry.status == eba.EBA_STATUS_PARTICIPATION
                    else eba.EVENT_STATUS_CHANGED
                )
                _event(db, procedure, kind, old=procedure.status_raw, new=entry.status)
                procedure.detail_due = True
                changed += 1
            if procedure.portal_updated_date != entry.updated_date:
                procedure.detail_due = True
        procedure.title = entry.title
        procedure.place = entry.place
        procedure.description = entry.description
        procedure.status_raw = entry.status
        procedure.published_date = entry.published_date
        procedure.portal_updated_date = entry.updated_date
        procedure.is_plan_change = procedure.is_plan_change or bool(_PLAN_CHANGE.search(entry.title))
        procedure.last_seen_at = now

    seen = {entry.vorhaben_id for entry in entries}
    removed = 0
    for vorhaben_id, procedure in existing.items():
        if vorhaben_id not in seen and procedure.missing_since is None:
            procedure.missing_since = now
            procedure.detail_due = False
            _event(db, procedure, eba.EVENT_PROCEDURE_REMOVED, old=procedure.status_raw)
            removed += 1

    db.commit()
    return {"procedures": len(entries), "created": created, "status_changed": changed, "removed": removed}


def procedures_to_read(db: Session, now: datetime | None = None) -> list[eba.EbaProcedure]:
    """Open participations first (their deadlines run), then pending changes,
    then assigned procedures not read lately; never read before oldest."""
    now = now or datetime.utcnow()
    listed = db.query(eba.EbaProcedure).filter(eba.EbaProcedure.missing_since.is_(None)).all()

    def age(p: eba.EbaProcedure):
        return (p.detail_checked_at or datetime.min, p.vorhaben_id)

    open_now = [
        p
        for p in listed
        if p.status_raw == eba.EBA_STATUS_PARTICIPATION
        and (p.detail_due or p.detail_checked_at is None or now - p.detail_checked_at >= PARTICIPATION_REREAD)
    ]
    ids = {p.id for p in open_now}
    due = [p for p in listed if p.detail_due and p.id not in ids]
    ids.update(p.id for p in due)
    assigned = {row for (row,) in db.query(eba.EbaProcedureProject.procedure_id).distinct()}
    stale = [
        p
        for p in listed
        if p.id in assigned
        and p.id not in ids
        and (
            p.detail_checked_at is None
            or (p.status_raw != eba.EBA_STATUS_CLOSED and now - p.detail_checked_at >= ASSIGNED_REREAD)
        )
    ]
    return sorted(open_now, key=age) + sorted(due, key=age) + sorted(stale, key=age)


def derive_outcome(documents) -> str | None:
    """The document kind decides, not the portal status."""
    kinds = {d.kind.lower() for d in documents}
    if any("planfeststellungsbeschluss" in k for k in kinds):
        return eba.OUTCOME_APPROVED
    if any("plangenehmigung" in k and not k.startswith("planverzicht") for k in kinds):
        return eba.OUTCOME_PERMIT
    if any(k.startswith("planverzicht") for k in kinds):
        return eba.OUTCOME_WAIVED
    # A rejection is published as a plain notice; only the file name says so.
    if any("ablehnung" in d.filename.lower() for d in documents):
        return eba.OUTCOME_REJECTED
    return None


def apply_detail(
    db: Session,
    procedure: eba.EbaProcedure,
    page: eba_portal.DetailPage,
    participation: eba_portal.ParticipationPage | None,
) -> None:
    """Store one reading. ``participation`` is ``None`` when the participation
    page could not be read although the procedure page links to it; its files
    are then left as they are."""
    now = datetime.utcnow()
    has_baseline = procedure.detail_checked_at is not None
    participation_unread = page.participation_id is not None and participation is None

    found = {d.url: d for d in page.documents}
    if participation is not None:
        found.update({d.url: d for d in participation.documents})

    known = {d.url: d for d in procedure.documents}
    for url, doc in found.items():
        row = known.get(url)
        if row is None:
            row = eba.EbaDocument(url=url, kind=doc.kind, filename=doc.filename)
            procedure.documents.append(row)
            if has_baseline:
                _event(db, procedure, eba.EVENT_DOCUMENT_ADDED, new=doc.filename)
        elif row.missing_since is not None:
            row.missing_since = None
            _event(db, procedure, eba.EVENT_DOCUMENT_ADDED, new=doc.filename)
        row.size_bytes = doc.size_bytes
        row.last_seen_at = now
    for url, row in known.items():
        if url in found or row.missing_since is not None:
            continue
        if participation_unread and "/download/p/B-" in url:
            continue
        row.missing_since = now
        _event(db, procedure, eba.EVENT_DOCUMENT_REMOVED, old=row.filename)

    # A decision stays decided when the portal takes the file offline again.
    outcome = derive_outcome(found.values())
    if outcome is not None and outcome != procedure.outcome:
        # Without a baseline this is only news if the list announced a change.
        if has_baseline or procedure.detail_due:
            _event(db, procedure, eba.EVENT_DECISION, old=procedure.outcome, new=outcome)
        procedure.outcome = outcome

    if participation is not None and participation.objection_deadline is not None:
        old = procedure.objection_deadline
        if old is not None and old != participation.objection_deadline:
            _event(db, procedure, eba.EVENT_DEADLINE_CHANGED, old=old, new=participation.objection_deadline)
        procedure.objection_deadline = participation.objection_deadline

    procedure.participation_id = page.participation_id
    procedure.line = page.line
    procedure.authority = page.authority
    procedure.is_plan_change = procedure.is_plan_change or any("planaenderung" in d.kind for d in found.values())
    procedure.detail_checked_at = now
    procedure.detail_due = participation_unread
    db.commit()
