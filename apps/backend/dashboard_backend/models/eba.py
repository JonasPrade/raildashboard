"""EBA approval procedures from beteiligung.bund.de (feature-eba-verfahren.md).

``eba_procedure`` holds one row per procedure (``vorhaben_id``),
``eba_document`` the files its pages link to, and ``eba_procedure_event`` the
change log the nightly job writes. Dates of the portal are plain dates; our own
timestamps are naive UTC.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import JSON, BigInteger, Boolean, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from dashboard_backend.models.base import Base

# status_raw, as shown in the portal's list
EBA_STATUS_RUNNING = "laufend"
EBA_STATUS_PARTICIPATION = "Öffentlichkeitsbeteiligung möglich"
EBA_STATUS_CLOSED = "abgeschlossen"

# outcome, derived from the document kinds (never from the status)
OUTCOME_APPROVED = "BESCHLUSS"
OUTCOME_PERMIT = "PLANGENEHMIGUNG"
OUTCOME_WAIVED = "PLANVERZICHT"
OUTCOME_REJECTED = "ABGELEHNT"

EVENT_NEW_PROCEDURE = "NEW_PROCEDURE"
EVENT_STATUS_CHANGED = "STATUS_CHANGED"
EVENT_PARTICIPATION_OPENED = "PARTICIPATION_OPENED"
EVENT_DEADLINE_CHANGED = "DEADLINE_CHANGED"
EVENT_DOCUMENT_ADDED = "DOCUMENT_ADDED"
EVENT_DOCUMENT_REMOVED = "DOCUMENT_REMOVED"
EVENT_DECISION = "DECISION"
EVENT_PROCEDURE_REMOVED = "PROCEDURE_REMOVED"
EVENT_PROCEDURE_RETURNED = "PROCEDURE_RETURNED"


class EbaProcedure(Base):
    __tablename__ = "eba_procedure"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    vorhaben_id: Mapped[str] = mapped_column(String(20), nullable=False, unique=True, index=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    place: Mapped[str | None] = mapped_column(String(500), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    line: Mapped[str | None] = mapped_column(String(500), nullable=True)
    authority: Mapped[str | None] = mapped_column(Text, nullable=True)
    url: Mapped[str] = mapped_column(String(500), nullable=False)
    status_raw: Mapped[str] = mapped_column(String(80), nullable=False)
    published_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    portal_updated_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    # Last day for objections, from the participation page.
    objection_deadline: Mapped[date | None] = mapped_column(Date, nullable=True)
    participation_id: Mapped[str | None] = mapped_column(String(30), nullable=True)
    outcome: Mapped[str | None] = mapped_column(String(20), nullable=True)
    is_plan_change: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    first_seen_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow, server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow, server_default=func.now())
    # Set while the procedure is no longer in the portal's list.
    missing_since: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # When the detail pages were last read; NULL = no baseline for documents yet.
    detail_checked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # The list showed a change the detail pages have not been read for.
    detail_due: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))

    # A person or agent decided that no project of ours belongs to it.
    no_project: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))

    projects: Mapped[list["EbaProcedureProject"]] = relationship(back_populates="procedure", cascade="all, delete-orphan")
    documents: Mapped[list["EbaDocument"]] = relationship(back_populates="procedure", cascade="all, delete-orphan")
    events: Mapped[list["EbaProcedureEvent"]] = relationship(back_populates="procedure", cascade="all, delete-orphan")


class EbaProcedureProject(Base):
    """Assignment procedure ↔ project. Only confirmed rows are shown publicly."""

    __tablename__ = "eba_procedure_project"

    procedure_id: Mapped[int] = mapped_column(Integer, ForeignKey("eba_procedure.id", ondelete="CASCADE"), primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey("project.id", ondelete="CASCADE"), primary_key=True, index=True)
    # "mcp" (proposed by an agent) or "ui" (set by a person in the admin page).
    suggested_by: Mapped[str] = mapped_column(String(20), nullable=False)
    confirmed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    # The procedure covers only a part of the project (e.g. one PFA).
    is_partial: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))

    procedure: Mapped["EbaProcedure"] = relationship(back_populates="projects")


class EbaDocument(Base):
    __tablename__ = "eba_document"
    __table_args__ = (UniqueConstraint("procedure_id", "url", name="uq_eba_document_procedure_url"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    procedure_id: Mapped[int] = mapped_column(Integer, ForeignKey("eba_procedure.id", ondelete="CASCADE"), nullable=False, index=True)
    # Document kind as the portal names it in the download path.
    kind: Mapped[str] = mapped_column(String(200), nullable=False)
    filename: Mapped[str] = mapped_column(String(500), nullable=False)
    url: Mapped[str] = mapped_column(String(1000), nullable=False)
    size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow, server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow, server_default=func.now())
    missing_since: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # File names inside a ZIP of plan documents, known after it was read once.
    zip_members: Mapped[list | None] = mapped_column(JSON, nullable=True)
    # Why the last archive attempt failed.
    archive_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    procedure: Mapped[EbaProcedure] = relationship(back_populates="documents")


class EbaProcedureEvent(Base):
    __tablename__ = "eba_procedure_event"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    procedure_id: Mapped[int] = mapped_column(Integer, ForeignKey("eba_procedure.id", ondelete="CASCADE"), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(40), nullable=False)
    old_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    new_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    detected_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow, server_default=func.now(), index=True)

    procedure: Mapped[EbaProcedure] = relationship(back_populates="events", lazy="joined")


ARCHIVE_ORIGINAL = "ORIGINAL"  # stored as published (notice, decision)
ARCHIVE_SPLIT = "SPLIT"  # plan document split into pages
ARCHIVE_DELETED = "DELETED"  # removed by a person; the row keeps it from being fetched again
PAGE_TEXT = "TEXT"
PAGE_PLAN = "PLAN"


class EbaArchiveFile(Base):
    """One archived PDF (feature-eba-verfahren.md, stage 4)."""

    __tablename__ = "eba_archive_file"
    __table_args__ = (UniqueConstraint("procedure_id", "source_url", "member", name="uq_eba_archive_file_source"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    procedure_id: Mapped[int] = mapped_column(Integer, ForeignKey("eba_procedure.id", ondelete="CASCADE"), nullable=False, index=True)
    source_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    # Name inside the ZIP, empty for a file published on its own.
    member: Mapped[str] = mapped_column(String(500), nullable=False, default="", server_default="")
    filename: Mapped[str] = mapped_column(String(500), nullable=False)
    mode: Mapped[str] = mapped_column(String(10), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    # Folder below EBA_ARCHIVE_DIR and the bytes it holds.
    folder: Mapped[str] = mapped_column(String(200), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # A split file keeps its source PDF until every flagged page is reviewed.
    has_source: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    stored_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow, server_default=func.now())

    procedure: Mapped[EbaProcedure] = relationship()
    pages: Mapped[list["EbaArchivePage"]] = relationship(
        back_populates="file", cascade="all, delete-orphan", order_by="EbaArchivePage.page_no"
    )


class EbaArchivePage(Base):
    __tablename__ = "eba_archive_page"
    __table_args__ = (UniqueConstraint("file_id", "page_no", name="uq_eba_archive_page"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    file_id: Mapped[int] = mapped_column(Integer, ForeignKey("eba_archive_file.id", ondelete="CASCADE"), nullable=False, index=True)
    page_no: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    markdown: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # Why a person or agent should look: figure, plan, little_text, table.
    flags: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    # [{"file": "p006-1.jpg", "caption": "…"}]
    figures: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    file: Mapped[EbaArchiveFile] = relationship(back_populates="pages")
