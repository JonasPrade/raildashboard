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


class EbaLinkSchema(BaseModel):
    project_id: int
    project_name: str | None
    suggested_by: str
    confirmed: bool
    is_partial: bool


class EbaAssignableSchema(EbaProcedureSchema):
    description: str | None
    line: str | None
    no_project: bool
    projects: list[EbaLinkSchema]


class EbaProcedureListSchema(BaseModel):
    total: int
    procedures: list[EbaAssignableSchema]


class EbaLinkInput(BaseModel):
    confirmed: bool | None = None
    is_partial: bool | None = None


class EbaProcedureInput(BaseModel):
    no_project: bool


class ProjectEbaProcedureSchema(BaseModel):
    vorhaben_id: str
    title: str
    url: str
    status_raw: str
    outcome: str | None
    objection_deadline: date | None
    published_date: date | None
    is_plan_change: bool
    is_partial: bool
    subprojects: list[str]


class EbaEventSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: str
    old_value: str | None
    new_value: str | None
    detected_at: datetime
    procedure: EbaProcedureSchema
