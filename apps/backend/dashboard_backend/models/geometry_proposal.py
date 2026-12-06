"""Pending geometry proposal of the MCP App "Geometrie-Prüfung".

``geometry_propose`` stores the complete new geometry here instead of writing it;
``geometry_apply`` writes it once the human clicks „Übernehmen“ in the view and
deletes the row in the same transaction. In the database, not in the process:
the backend runs several Uvicorn workers and the MCP endpoint is stateless
(docs/features/feature-mcp-app-geometrie.md, "Vorschlagsspeicher").

Times are naive UTC like the rest of the schema. A row past ``expires_at`` is
dead: apply ignores it, and the next proposal purges it.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base

KIND_ROUTE = "route"
KIND_EDIT = "edit"


class GeometryProposal(Base):
    __tablename__ = "mcp_geometry_proposals"

    # 32 random hex characters (secrets.token_hex(16)): not guessable, not sequential.
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    project_id: Mapped[int] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # The key that made the proposal, for traceability only; the binding is to the
    # user. A deleted key leaves the proposal (and its short lifetime) intact.
    api_key_id: Mapped[int | None] = mapped_column(
        ForeignKey("api_keys.id", ondelete="SET NULL"), nullable=True
    )
    # SHA-256 of the canonical JSON of the project's features when proposed.
    base_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    # The complete new feature list, unsimplified: exactly what apply writes.
    features: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    # kind "route": the calculated route feature for RouteService.confirm_and_store.
    route_feature: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    summary: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
