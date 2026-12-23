"""Schemas for the DB-Bauportal importer (#47)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class BauportalCandidate(BaseModel):
    """One project the matcher considers for an open entry."""

    id: int
    name: str


class BauportalEntrySchema(BaseModel):
    """One fetched Bauportal record with its suggested / confirmed match."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    bauportal_id: int
    parent_bauportal_id: int | None = None
    shorttitle: str
    status_raw: str | None = None
    # MainPhase the status maps to (None for mixed / umbrella entries).
    mapped_phase: str | None = None
    projecttime_raw: str | None = None
    url: str | None = None
    lat: float | None = None
    lng: float | None = None
    # First fetch; superseded by the two fields below (contract release #325).
    fetched_at: datetime | None = None
    # Last change of ``status_raw`` — the observation date of the derived
    # BAUPORTAL observation (feature-routine-abrufe.md, W2).
    status_changed_at: datetime | None = None
    # Last fetch that returned the entry („Stand“).
    last_seen_at: datetime | None = None
    suggested_project_id: int | None = None
    suggested_project_name: str | None = None
    project_id: int | None = None
    project_name: str | None = None
    confirmed: bool = False
    # Verdict of the matcher for open entries without a project:
    # „sicher“, „pruefen“ or „keins“; null otherwise.
    match_kind: str | None = None
    candidates: list[BauportalCandidate] = []
    # A person decided that no project belongs to the entry.
    no_project: bool = False


class BauportalImportSummary(BaseModel):
    """Result of one ``refresh_bauportal`` run (the Celery task's result)."""

    run_id: int | None = None
    fetched: int
    created: int
    updated: int
    skipped: int
    # Entries whose status changed, and how many projects were recomputed for it.
    status_changed: int = 0
    recomputed_projects: int = 0


class BauportalUpdateInput(BaseModel):
    """Set the assigned project, confirm the match or mark "no project".

    All fields are optional; ``project_id`` may be ``null`` to clear the match.
    """

    project_id: int | None = None
    confirmed: bool | None = None
    no_project: bool | None = None


class BauportalConfirmInput(BaseModel):
    """Restrict the bulk confirmation to the listed entries."""

    entry_ids: list[int] | None = None


class BauportalDismissInput(BaseModel):
    """Entries to mark as "no project"."""

    entry_ids: list[int]


class BauportalDismissSummary(BaseModel):
    dismissed: int


class BauportalConfirmSummary(BaseModel):
    """Result of confirming several entries at once."""

    confirmed: int


class ProjectBauportalEntrySchema(BaseModel):
    """Confirmed Bauportal record shown on the project page (#287)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    bauportal_id: int
    shorttitle: str
    status_raw: str | None = None
    # MainPhase the status maps to (None for mixed / umbrella entries).
    mapped_phase: str | None = None
    projecttime_raw: str | None = None
    url: str | None = None
    fetched_at: datetime | None = None
    status_changed_at: datetime | None = None
    # Shown as „Stand“ on the project page.
    last_seen_at: datetime | None = None
