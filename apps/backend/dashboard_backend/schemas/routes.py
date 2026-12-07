from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class Waypoint(BaseModel):
    lat: float = Field(ge=-90.0, le=90.0)
    lon: float = Field(ge=-180.0, le=180.0)


TrackClass = Literal["rail", "light_rail", "subway", "tram", "narrow_gauge", "unknown"]


class RouteNetworks(BaseModel):
    """Which tracks a route may use (services/routing_networks.py). Default: existing
    main line track only."""

    construction: bool = Field(
        False, description="Tracks under construction from OSM (railway=construction)."
    )
    proposed: bool = Field(False, description="Proposed tracks from OSM (railway=proposed).")
    track_classes: List[TrackClass] = Field(
        default_factory=lambda: ["rail"],
        min_length=1,
        description="Track classes: rail (Vollbahn, default) or any combination of "
        "light_rail (S-Bahn/Stadtbahn), subway, tram, narrow_gauge — never rail together "
        "with those. unknown admits planned tracks without a type (needs construction or "
        "proposed) and combines with anything.",
    )
    bridge_gaps: bool = Field(
        False,
        description="Combined mode (EK-2026-389): existing track of the classes not chosen "
        "is allowed at a heavy penalty (priority x0.01), so gaps in the chosen network — "
        "e.g. S-Bahn track mapped as railway=rail where it is shared with regional trains "
        "— are bridged. The result reports bridged_km and foreign_waypoints.",
    )


# Upper bound for waypoints of one request: every leg is a separate path search.
MAX_ROUTE_WAYPOINTS = 100

# Request options passed on to the routing service. Everything else is rejected;
# the editor sends none (docs/features/feature-routing.md).
ALLOWED_ROUTE_OPTIONS = frozenset({"instructions", "calc_points", "snap_preventions"})


class RouteIn(BaseModel):
    waypoints: List[Waypoint] = Field(min_length=2, max_length=MAX_ROUTE_WAYPOINTS)
    profile: Literal["rail_default"] = "rail_default"
    options: Dict[str, Any] = Field(default_factory=dict)
    networks: RouteNetworks = Field(default_factory=RouteNetworks)
    compare_project_id: Optional[int] = Field(
        None,
        description="Compare the route with this project's lines; the result carries "
        "properties.deviation (null when the project has no lines).",
    )

    @field_validator("options")
    @classmethod
    def _only_allowed_options(cls, value: Dict[str, Any]) -> Dict[str, Any]:
        unknown = sorted(set(value) - ALLOWED_ROUTE_OPTIONS)
        if unknown:
            raise ValueError(
                f"Unsupported options: {', '.join(unknown)} (allowed: {', '.join(sorted(ALLOWED_ROUTE_OPTIONS))})"
            )
        for key, item in value.items():
            scalar = isinstance(item, (bool, int, float)) or (isinstance(item, str) and len(item) <= 64)
            names = isinstance(item, list) and len(item) <= 10 and all(isinstance(x, str) and len(x) <= 64 for x in item)
            if not (scalar or names):
                raise ValueError(f"Invalid value for option {key}")
        return value


class RoutePreviewOut(BaseModel):
    """GeoJSON Feature returned by the calculate endpoint (not yet persisted)."""

    type: Literal["Feature"] = "Feature"
    geometry: Dict[str, Any]
    properties: Dict[str, Any]


class RouteConfirmIn(BaseModel):
    """Body for the confirm endpoints (add or replace).

    The frontend sends back the GeoJSON Feature it received from /routes/calculate.
    """

    feature: Dict[str, Any]


class RouteOut(BaseModel):
    route_id: UUID
    project_id: int
    distance_m: float
    duration_ms: int
    bbox: List[float]
    geom_geojson: Dict[str, Any]
    details: Dict[str, Any]
