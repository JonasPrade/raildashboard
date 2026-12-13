import math
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, model_serializer, model_validator
from typing import Optional, Any

from sqlalchemy import inspect as sa_inspect
from sqlalchemy.exc import NoInspectionAvailable

from dashboard_backend.models.projects.progress_enums import LifecycleStatus
from dashboard_backend.schemas.projects.progress_schema import (
    DatePrecisionLiteral,
    LifecycleStatusLiteral,
    MainPhaseLiteral,
)
from dashboard_backend.services.progress_derivation import stored_headline_span
from ..utils import nan_to_none


class TitelEntrySchema(BaseModel):
    titel_key: str
    kapitel: str
    titel_nr: str
    label: str
    is_nachrichtlich: bool
    cost_estimate_last_year: Optional[int] = None
    cost_estimate_aktuell: Optional[int] = None
    verausgabt_bis: Optional[int] = None
    bewilligt: Optional[int] = None
    ausgabereste_transferred: Optional[int] = None
    veranschlagt: Optional[int] = None
    vorhalten_future: Optional[int] = None

    model_config = ConfigDict(from_attributes=True)

    @classmethod
    def from_entry(cls, entry: Any) -> "TitelEntrySchema":
        return cls(
            titel_key=entry.titel.titel_key,
            kapitel=entry.titel.kapitel,
            titel_nr=entry.titel.titel_nr,
            label=entry.titel.label,
            is_nachrichtlich=entry.titel.is_nachrichtlich,
            cost_estimate_last_year=entry.cost_estimate_last_year,
            cost_estimate_aktuell=entry.cost_estimate_aktuell,
            verausgabt_bis=entry.verausgabt_bis,
            bewilligt=entry.bewilligt,
            ausgabereste_transferred=entry.ausgabereste_transferred,
            veranschlagt=entry.veranschlagt,
            vorhalten_future=entry.vorhalten_future,
        )


class BudgetSummarySchema(BaseModel):
    budget_year: int
    lfd_nr: Optional[str] = None
    bedarfsplan_number: Optional[str] = None
    cost_estimate_original: Optional[int] = None
    cost_estimate_last_year: Optional[int] = None
    cost_estimate_actual: Optional[int] = None
    delta_previous_year: Optional[int] = None
    delta_previous_year_relativ: Optional[float] = None
    spent_two_years_previous: Optional[int] = None
    allowed_previous_year: Optional[int] = None
    spending_residues: Optional[int] = None
    year_planned: Optional[int] = None
    next_years: Optional[int] = None
    titel_entries: list[TitelEntrySchema] = []

    model_config = ConfigDict(from_attributes=True)


class FinveWithBudgetsSchema(BaseModel):
    id: int
    name: Optional[str] = None
    starting_year: Optional[int] = None
    cost_estimate_original: Optional[int] = None
    is_sammel_finve: bool = False
    budgets: list[BudgetSummarySchema] = []
    # Only with ``include_subprojects``: linked to a descendant, not the project
    # itself; ``subprojects`` = the descendants carrying it (by name).
    from_subprojects: bool = False
    subprojects: list["ProjectRefSchema"] = []
    # Permanently linked to the project itself (``haushalt_year IS NULL``) —
    # the only links the project page may remove; Sammel-FinVe year links are not.
    linked_permanently: bool = False
    # Sammel-FinVe only: the Haushalt editions listing the project (or, with
    # ``include_subprojects``, one of its descendants), and the earliest edition
    # read in. ``starting_year`` is when the agreement was concluded, not when
    # the project entered it — the project list is rewritten every year.
    haushalt_years: list[int] = []
    first_edition_year: Optional[int] = None
    listing_label: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class ProjectRefSchema(BaseModel):
    id: int
    name: str
    # Set on FinVe project lists: an archived project keeps its Sammel-FinVe
    # year links as history but no longer counts in the FinVe.
    is_archived: bool = False


class ProjectOptionSchema(BaseModel):
    """Minimal project reference for pickers, dropdowns and parent/child labels.

    ``ProjectSchema`` carries ``geojson_representation`` — often hundreds of
    kilobytes per project — so a page that only needs "id → name" must not fetch
    the full list. Mirrors the ``UserOption`` pattern.
    """

    id: int
    name: str
    project_number: Optional[str] = None
    superior_project_id: Optional[int] = None

    model_config = ConfigDict(from_attributes=True)


class ProjectGroupRef(BaseModel):
    id: int
    name: str
    short_name: str
    color: str

    model_config = ConfigDict(from_attributes=True)


class FinveListItemSchema(BaseModel):
    id: int
    name: Optional[str] = None
    starting_year: Optional[int] = None
    cost_estimate_original: Optional[int] = None
    is_sammel_finve: bool
    temporary_finve_number: bool
    project_count: int
    project_names: list[str]
    projects: list[ProjectRefSchema] = []
    # Projects linked permanently (editable); the rest are Sammel-FinVe year links.
    permanent_project_ids: list[int] = []
    budgets: list[BudgetSummarySchema] = []


class ProjectSchema(BaseModel):
    id: Optional[int] = None
    name: str
    project_number: Optional[str] = None
    superior_project_id: Optional[int] = None
    description: Optional[str] = None
    justification: Optional[str] = None
    # Other names and ids ("DT 38", "Gäubahn") — matched by the Infraplan import.
    aliases: Optional[list[str]] = None
    is_draft: bool = False
    # Archived: replaced/superseded, counts nowhere (feature-project-archive.md).
    is_archived: bool = False
    archived_reason: Optional[str] = None
    archived_at: Optional[datetime] = None
    # Successor of an archived, replaced project (feature-project-archive.md → „Ersetzt durch“).
    replaced_by_project_id: Optional[int] = None

    effects_passenger_long_rail: Optional[bool] = False
    effects_passenger_local_rail: Optional[bool] = False
    effects_cargo_rail: Optional[bool] = False

    length: Optional[float]

    nbs: bool = False
    abs: bool = False
    elektrification: bool = False
    charging_station: Optional[bool] = False
    small_charging_station: Optional[bool] = False
    second_track: bool = False
    third_track: bool = False
    fourth_track: bool = False
    curve: bool = False
    platform: bool = False
    junction_station: bool = False
    number_junction_station: Optional[int]
    overtaking_station: bool = False
    number_overtaking_station: Optional[int]
    double_occupancy: bool = False
    block_increase: bool = False
    flying_junction: bool = False
    tunnel_structural_gauge: bool = False
    increase_speed: bool = False
    new_vmax: Optional[int]
    level_free_platform_entrance: bool = False
    etcs: bool = False
    etcs_level: Optional[int]
    station_railroad_switches: Optional[bool] = False
    new_station: Optional[bool] = False
    depot: Optional[bool] = False
    battery: Optional[bool] = False
    h2: Optional[bool] = False
    efuel: Optional[bool] = False
    closure: Optional[bool] = False
    optimised_electrification: Optional[bool] = False
    filling_stations_efuel: Optional[bool] = False
    filling_stations_h2: Optional[bool] = False
    filling_stations_diesel: Optional[bool] = False
    filling_stations_count: Optional[int] = 0
    sanierung: Optional[bool] = False
    sgv740m: Optional[bool] = False
    railroad_crossing: Optional[bool] = False
    new_estw: Optional[bool] = False
    new_dstw: Optional[bool] = False
    noise_barrier: Optional[bool] = False
    overpass: Optional[bool] = False
    buffer_track: Optional[bool] = False
    gwb: Optional[bool] = False
    simultaneous_train_entries: Optional[bool] = False
    tilting: Optional[bool] = False

    geojson_representation: Optional[str] = None
    # True: geometry is aggregated from the subprojects, False: maintained on the project
    # itself (only relevant for projects that have subprojects).
    geojson_from_subprojects: bool = True
    project_groups: list[ProjectGroupRef] = []

    model_config = ConfigDict(from_attributes=True)

    @model_serializer(mode="wrap")
    def ser(self, serializer):
        # post-process the whole dict to replace any NaN in floats/lists/dicts
        data = serializer(self)
        return nan_to_none(data)


# Boolean project properties (train categories + infrastructure features).
# Derived from ProjectSchema so a new flag column shows up in the slim list
# automatically. ``is_draft``, ``is_archived`` and ``geojson_from_subprojects`` are state, not
# properties of the measure.
_NON_FEATURE_FLAGS = {"is_draft", "is_archived", "geojson_from_subprojects"}
PROJECT_FLAG_FIELDS: tuple[str, ...] = tuple(
    name
    for name, field in ProjectSchema.model_fields.items()
    if name not in _NON_FEATURE_FLAGS and field.annotation in (bool, Optional[bool])
)

# Scalar columns the slim list item reads from a Project row.
PROJECT_LIST_ITEM_COLUMNS: tuple[str, ...] = (
    "id",
    "name",
    "project_number",
    "superior_project_id",
    "description",
    "length",
    "is_draft",
)


class ProjectListItem(BaseModel):
    """A project as the map/list overview needs it — without geometry.

    ``ProjectSchema`` embeds ``geojson_representation`` (often hundreds of
    kilobytes per project); nesting it in every group made the project-group
    list ~8 MB. Geometry is fetched separately and simplified via
    ``GET /project_groups/{id}/geometries``. The boolean properties are folded
    into ``active_features`` (only the true ones) to keep each item small.
    """

    id: int
    name: str
    project_number: Optional[str] = None
    superior_project_id: Optional[int] = None
    description: Optional[str] = None
    length: Optional[float] = None
    # Only used to filter drafts server-side; never serialised.
    is_draft: bool = Field(default=False, exclude=True)
    active_features: list[str] = Field(
        default_factory=list,
        description="Names of the boolean project properties that are true (e.g. 'elektrification').",
    )
    headline_phase: Optional[MainPhaseLiteral] = Field(
        default=None,
        description=(
            "Headline planning phase from the stored project_progress row "
            "(manual override, else for a superior the upper end of the span over "
            "its subprojects, else the cached computed phase). Null when the "
            "project has no progress row or its phase is unknown."
        ),
    )
    headline_phase_min: Optional[MainPhaseLiteral] = Field(
        default=None,
        description=(
            "Lower end of the phase span: below headline_phase only for a superior "
            "whose subprojects are in different phases, else equal to it."
        ),
    )
    unknown_subprojects: Optional[int] = Field(
        default=None,
        description=(
            "Superior projects only: number of leaf subprojects without a known "
            "planning state. Null for projects without subprojects."
        ),
    )
    lifecycle_status: Optional[LifecycleStatusLiteral] = Field(
        default=None,
        description="Lifecycle overlay from the stored project_progress row; null without a row.",
    )
    construction_start_date: Optional[date] = Field(
        default=None,
        description="Cached concrete Baubeginn of the forecast (sort value; show only with "
        "construction_start_precision). Null without a concrete date.",
    )
    construction_start_precision: Optional[DatePrecisionLiteral] = None
    commissioning_date: Optional[date] = Field(
        default=None,
        description="Cached concrete or assumed Inbetriebnahme (sort value; show only with "
        "commissioning_precision).",
    )
    commissioning_precision: Optional[DatePrecisionLiteral] = None

    model_config = ConfigDict(from_attributes=True)

    @model_validator(mode="before")
    @classmethod
    def _from_project_row(cls, data: Any) -> Any:
        if isinstance(data, dict):
            return data
        values = {name: getattr(data, name, None) for name in PROJECT_LIST_ITEM_COLUMNS}
        values["is_draft"] = bool(values["is_draft"])
        length = values["length"]
        if isinstance(length, float) and math.isnan(length):
            values["length"] = None
        values["active_features"] = [
            name for name in PROJECT_FLAG_FIELDS if getattr(data, name, None)
        ]
        values.update(_progress_summary(data))
        return values


_LIFECYCLE_VALUES = {status.value for status in LifecycleStatus}


def _progress_summary(project: Any) -> dict[str, Any]:
    """``headline_phase`` / ``lifecycle_status`` from an eager-loaded ``progress``.

    Reads only what the query already loaded — never triggers a lazy load (one
    SELECT per project) and never the derivation / lazy resync. If a caller did
    not eager-load ``Project.progress``, both fields stay null.
    """
    try:
        state = sa_inspect(project)
    except NoInspectionAvailable:  # not an ORM instance (plain object in tests etc.)
        progress = getattr(project, "progress", None)
    else:
        if "progress" in state.unloaded:
            return {}
        progress = state.dict.get("progress")
    if progress is None:
        return {}
    span = stored_headline_span(
        progress.manual_phase_override,
        progress.computed_phase,
        progress.computed_confidence,
        progress.aggregated_phase,
        progress.aggregated_is_known,
        progress.aggregated_min_phase,
    )
    is_superior = progress.manual_phase_override is None and progress.aggregated_phase is not None
    lifecycle = progress.lifecycle_status
    return {
        "headline_phase": span[1].value if span is not None else None,
        "headline_phase_min": span[0].value if span is not None else None,
        "unknown_subprojects": (progress.aggregated_unknown_count or 0) if is_superior else None,
        "lifecycle_status": lifecycle if lifecycle in _LIFECYCLE_VALUES else LifecycleStatus.AKTIV.value,
        "construction_start_date": progress.construction_start_date,
        "construction_start_precision": progress.construction_start_precision,
        "commissioning_date": progress.commissioning_date,
        "commissioning_precision": progress.commissioning_precision,
    }


class SammelYearSchema(BaseModel):
    """One Haushalt edition of a Sammel-FinVe compared with the previous one.
    ``previous_year`` is null for the earliest edition read in: its projects
    are all ``kept`` (unknown whether they are new)."""

    year: int
    previous_year: Optional[int] = None
    added: list[ProjectRefSchema] = []
    kept: list[ProjectRefSchema] = []
    removed: list[ProjectRefSchema] = []


class SammelFinveYearsSchema(BaseModel):
    finve_id: int
    name: Optional[str] = None
    starting_year: Optional[int] = None
    years: list[SammelYearSchema] = []
