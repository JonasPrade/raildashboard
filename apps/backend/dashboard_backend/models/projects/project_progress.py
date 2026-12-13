"""1:1 planning-state record for a (leaf) project.

Replaces the historic commented-out ``project_progress`` relation in
``project.py``. Holds the editorial flags, lifecycle overlay, the cached
derivation output and the manual overrides. The actual per-source statements
live in :class:`ProgressObservation`.
"""

from __future__ import annotations

from datetime import date as date_type
from datetime import datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from dashboard_backend.models.base import Base
from dashboard_backend.models.projects.progress_enums import LifecycleStatus


class ProjectProgress(Base):
    __tablename__ = "project_progress"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("project.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )

    # --- Editorial flags -----------------------------------------------------
    has_planfeststellung: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    # None = derive default from project groups (BSWAG* → relevant). A concrete
    # bool is a manual override that keeps live even when groups change.
    parl_befassung_relevant: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    # --- Parliamentary involvement details (editorial, single block) ---------
    # Free-text note, link to the Bundestags-Drucksache and the relevant date.
    # The "Beschluss" itself is the PARL track state (parl_state_override).
    parl_befassung_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    parl_drucksache_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    parl_befassung_date: Mapped[date_type | None] = mapped_column(Date, nullable=True)

    # --- Planfeststellung details (editorial) --------------------------------
    # Free-text note, the relevant date, and a list of commented reference links
    # ``[{"url": str, "comment": str | None}, ...]`` (replaces single-URL +
    # document-id linking). The PF track state itself remains pf_state_override.
    pf_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    pf_date: Mapped[date_type | None] = mapped_column(Date, nullable=True)
    pf_links: Mapped[list | None] = mapped_column(JSON, nullable=True)

    lifecycle_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=LifecycleStatus.AKTIV.value,
        server_default=LifecycleStatus.AKTIV.value,
    )
    # Reason and start date of PAUSIERT / ABGEBROCHEN (cleared on AKTIV).
    lifecycle_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    lifecycle_date: Mapped[date_type | None] = mapped_column(Date, nullable=True)

    # --- Cached derivation output -------------------------------------------
    computed_phase: Mapped[str | None] = mapped_column(String(40), nullable=True)
    computed_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    computed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Construction start / commissioning of the project's own forecast, with
    # their DatePrecision — the sort and filter values of the list views
    # (refreshed whenever the planning state is read or recomputed).
    construction_start_date: Mapped[date_type | None] = mapped_column(Date, nullable=True)
    construction_start_precision: Mapped[str | None] = mapped_column(String(12), nullable=True)
    commissioning_date: Mapped[date_type | None] = mapped_column(Date, nullable=True)
    commissioning_precision: Mapped[str | None] = mapped_column(String(12), nullable=True)
    # Superior projects only: the headline the detail page shows — upper end of
    # the span over all leaf subprojects — and whether any leaf is known. NULL
    # for a project without (non-archived) subprojects. Read by the list views.
    aggregated_phase: Mapped[str | None] = mapped_column(String(40), nullable=True)
    aggregated_is_known: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    # Lower end of that span, and how many leaf subprojects have no known state
    # (the lists show „Vorplanung – Bau · ? 3“).
    aggregated_min_phase: Mapped[str | None] = mapped_column(String(40), nullable=True)
    aggregated_unknown_count: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # --- Manual overrides (win over computed) -------------------------------
    manual_phase_override: Mapped[str | None] = mapped_column(String(40), nullable=True)
    manual_override_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    pf_state_override: Mapped[str | None] = mapped_column(String(20), nullable=True)
    parl_state_override: Mapped[str | None] = mapped_column(String(20), nullable=True)

    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    observations: Mapped[list["ProgressObservation"]] = relationship(
        "ProgressObservation",
        primaryjoin="ProjectProgress.project_id == foreign(ProgressObservation.project_id)",
        viewonly=True,
    )

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<ProjectProgress(project_id={self.project_id}, phase={self.computed_phase})>"
