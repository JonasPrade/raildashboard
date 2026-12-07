"""Store of pending geometry proposals (MCP App "Geometrie-Prüfung").

A proposal holds the complete new geometry of one project for 15 minutes. It is
bound to the user who made it and to the geometry it was computed from
(``base_hash``), and it can be taken for writing exactly once. Writing itself and
the permission check stay with the MCP tool (``mcp/tools/geometry_review.py``);
this module only guards the row. See docs/features/feature-mcp-app-geometrie.md,
"Vorschlagsspeicher".

Unknown, foreign and expired ids all fail with the same message, so ids cannot
be probed.
"""

from __future__ import annotations

import hashlib
import json
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete
from sqlalchemy.orm import Session

from dashboard_backend.models.geometry_proposal import GeometryProposal

PROPOSAL_TTL = timedelta(minutes=15)

NOT_FOUND_MESSAGE = (
    "Vorschlag nicht gefunden oder abgelaufen. Vorschläge gelten 15 Minuten und nur "
    "für den Nutzer, der sie angelegt hat — bitte mit geometry_propose neu vorschlagen."
)
CONFLICT_MESSAGE = (
    "Die Geometrie wurde inzwischen geändert; der Vorschlag passt nicht mehr dazu und "
    "wurde verworfen. Nichts wurde geschrieben — bitte neu vorschlagen."
)


class ProposalNotFoundError(Exception):
    def __init__(self) -> None:
        super().__init__(NOT_FOUND_MESSAGE)


class ProposalConflictError(Exception):
    def __init__(self) -> None:
        super().__init__(CONFLICT_MESSAGE)


def _now() -> datetime:
    """Naive UTC, like every timestamp in the schema. Tests replace it."""
    return datetime.now(UTC).replace(tzinfo=None)


def features_hash(features: list[dict[str, Any]]) -> str:
    """SHA-256 of the canonical JSON form of a feature list."""
    canonical = json.dumps(features, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def purge_expired(db: Session, now: datetime | None = None) -> int:
    result = db.execute(
        delete(GeometryProposal).where(GeometryProposal.expires_at <= (now or _now()))
    )
    return result.rowcount or 0


def create_proposal(
    db: Session,
    *,
    project_id: int,
    user_id: int,
    api_key_id: int | None,
    base_features: list[dict[str, Any]],
    features: list[dict[str, Any]],
    kind: str,
    route_feature: dict[str, Any] | None,
    summary: dict[str, Any],
) -> GeometryProposal:
    """Purge expired proposals, then store a new one and commit."""
    now = _now()
    purge_expired(db, now)
    proposal = GeometryProposal(
        id=secrets.token_hex(16),
        project_id=project_id,
        user_id=user_id,
        api_key_id=api_key_id,
        base_hash=features_hash(base_features),
        kind=kind,
        features=features,
        route_feature=route_feature,
        summary=summary,
        created_at=now,
        expires_at=now + PROPOSAL_TTL,
    )
    db.add(proposal)
    db.commit()
    return proposal


def load_for_user(db: Session, proposal_id: str, user_id: int) -> GeometryProposal:
    """The live proposal ``proposal_id`` of ``user_id``; anything else is not found."""
    proposal = db.get(GeometryProposal, proposal_id) if isinstance(proposal_id, str) else None
    if proposal is None or proposal.user_id != user_id or proposal.expires_at <= _now():
        raise ProposalNotFoundError()
    return proposal


def check_base(db: Session, proposal: GeometryProposal, current: list[dict[str, Any]]) -> None:
    """Raise a conflict when the project geometry changed since the proposal; the
    proposal is deleted and that deletion committed (it can never fit again)."""
    if features_hash(current) == proposal.base_hash:
        return
    db.execute(delete(GeometryProposal).where(GeometryProposal.id == proposal.id))
    db.commit()
    raise ProposalConflictError()


def claim(db: Session, proposal_id: str, user_id: int) -> None:
    """Delete the proposal as the first step of applying it, without committing.

    The caller writes the geometry and commits in the same transaction. The
    DELETE locks the row: a concurrent second apply waits for the first commit,
    then deletes nothing and is refused, so only one apply ever writes.
    """
    result = db.execute(
        delete(GeometryProposal)
        .where(
            GeometryProposal.id == proposal_id,
            GeometryProposal.user_id == user_id,
            GeometryProposal.expires_at > _now(),
        )
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        raise ProposalNotFoundError()


def discard(db: Session, proposal_id: str, user_id: int) -> bool:
    """Delete the user's proposal; False when there is none (unknown, foreign, expired)."""
    now = _now()
    purge_expired(db, now)
    result = db.execute(
        delete(GeometryProposal)
        .where(GeometryProposal.id == proposal_id, GeometryProposal.user_id == user_id)
        .execution_options(synchronize_session=False)
    )
    db.commit()
    return result.rowcount == 1
