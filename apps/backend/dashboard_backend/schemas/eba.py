"""API shapes of the EBA procedures (feature-eba-verfahren.md)."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict


class EbaProcedureSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    vorhaben_id: str
    title: str
    place: str | None
    url: str
    status_raw: str
    published_date: date | None
    portal_updated_date: date | None
    objection_deadline: date | None
    outcome: str | None
    is_plan_change: bool


class EbaEventSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: str
    old_value: str | None
    new_value: str | None
    detected_at: datetime
    procedure: EbaProcedureSchema
