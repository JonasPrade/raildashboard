"""Lists show a superior project's phase as the detail page does: the span over
its subprojects („Vorplanung – Bau“, one phase when all agree) and how many
leaves are unknown — not its own row (decided 2026-12-13).

Case: Gäubahn — the parent's own row said Genehmigungsplanung, its Abschnitt
Nord is in Bau; the detail page showed „Vorplanung – Bau“, the list
„Genehmigungsplanung“.
"""

from __future__ import annotations

import pytest

from dashboard_backend.crud.projects.progress import refresh_date_cache
from dashboard_backend.mcp.tools.projects import (
    ProjectFilter,
    effective_phase_expr,
    filter_clause,
    is_known_expr,
)
from dashboard_backend.models.projects.project import Project
from dashboard_backend.models.projects.project_group import ProjectGroup
from dashboard_backend.models.projects.project_progress import ProjectProgress


@pytest.fixture()
def gaeubahn(db_session):
    group = ProjectGroup(name="Bedarfsplan Test", short_name="BPT")
    parent = Project(name="Gäubahn")
    db_session.add(parent)
    db_session.flush()
    north = Project(name="Abschnitt Nord", superior_project_id=parent.id)
    south = Project(name="Abschnitt Süd", superior_project_id=parent.id)
    db_session.add_all([north, south])
    db_session.flush()
    s1 = Project(name="Süd S1", superior_project_id=south.id)
    s2 = Project(name="Süd S2", superior_project_id=south.id)
    db_session.add_all([s1, s2])
    db_session.flush()
    group.projects = [parent, north, south, s1, s2]
    db_session.add(group)
    db_session.add_all(
        [
            ProjectProgress(project_id=parent.id, computed_phase="GENEHMIGUNGSPLANUNG", computed_confidence=0.5),
            ProjectProgress(project_id=north.id, computed_phase="BAU", computed_confidence=0.6),
            ProjectProgress(project_id=south.id, computed_phase="IN_BETRIEB", computed_confidence=0.5),
            ProjectProgress(project_id=s1.id, computed_phase="VORPLANUNG", computed_confidence=0.5),
            ProjectProgress(project_id=s2.id, computed_phase="NICHT_GESTARTET", computed_confidence=0.0),
        ]
    )
    db_session.commit()
    return {"group": group, "parent": parent, "north": north, "south": south, "s1": s1, "s2": s2}


def _refresh(db_session, *projects):
    for project in projects:  # deepest first, as the recompute does
        refresh_date_cache(db_session, project)
    db_session.commit()


def _list(client, group):
    body = client.get(f"/api/v1/project_groups/{group.id}").json()
    return {p["name"]: p for p in body["projects"]}


def _list_phases(client, group):
    return {name: p["headline_phase"] for name, p in _list(client, group).items()}


def _spans(client, group):
    return {
        name: (p["headline_phase_min"], p["headline_phase"], p["unknown_subprojects"])
        for name, p in _list(client, group).items()
    }


def test_list_shows_the_span_of_the_subprojects(client, db_session, gaeubahn):
    _refresh(db_session, gaeubahn["south"], gaeubahn["parent"])
    phases = _list_phases(client, gaeubahn["group"])
    # The south's own row (IN_BETRIEB) is replaced by its leaves; unknown S2 stays out.
    assert phases["Abschnitt Süd"] == "VORPLANUNG"
    assert phases["Gäubahn"] == "BAU"
    assert phases["Abschnitt Nord"] == "BAU"

    rows = dict(
        db_session.query(Project.name, effective_phase_expr())
        .outerjoin(ProjectProgress, ProjectProgress.project_id == Project.id)
        .filter(is_known_expr())
    )
    assert rows["Gäubahn"] == "BAU" and rows["Abschnitt Süd"] == "VORPLANUNG"
    assert "Süd S2" not in rows


def test_list_carries_lower_end_and_unknown_count(client, db_session, gaeubahn):
    _refresh(db_session, gaeubahn["south"], gaeubahn["parent"])
    spans = _spans(client, gaeubahn["group"])
    # South: only S1 known (Vorplanung), S2 unknown.
    assert spans["Abschnitt Süd"] == ("VORPLANUNG", "VORPLANUNG", 1)
    # Gäubahn: leaves Nord (Bau), S1 (Vorplanung), S2 unknown — counted through South.
    assert spans["Gäubahn"] == ("VORPLANUNG", "BAU", 1)
    # A leaf covers one phase and has no unknown count.
    assert spans["Abschnitt Nord"] == ("BAU", "BAU", None)
    assert spans["Süd S2"] == (None, None, None)


def test_phase_filter_matches_every_phase_in_the_span(db_session, gaeubahn):
    _refresh(db_session, gaeubahn["south"], gaeubahn["parent"])

    def names(**spec):
        query = (
            db_session.query(Project.name)
            .outerjoin(ProjectProgress, ProjectProgress.project_id == Project.id)
            .filter(filter_clause(ProjectFilter(field="phase", **spec)))
        )
        return {name for (name,) in query}

    # Genehmigungsplanung lies inside Gäubahn's span Vorplanung – Bau.
    assert names(value="GENEHMIGUNGSPLANUNG") == {"Gäubahn"}
    assert names(value="BAU") == {"Gäubahn", "Abschnitt Nord"}
    assert "Gäubahn" in names(value="VORPLANUNG")
    assert "Gäubahn" not in names(value="IN_BETRIEB")
    assert "Gäubahn" in names(op="in", value=["IN_BETRIEB", "BAU"])
    assert "Gäubahn" not in names(op="ne", value="BAU")


def test_detail_page_writes_the_same_value(client, db_session, gaeubahn):
    # The detail page re-derives the leaves (here: no observations → unknown)
    # and stores exactly what it shows.
    body = client.get(f"/api/v1/projects/{gaeubahn['parent'].id}/progress").json()
    db_session.expire_all()
    row = db_session.query(ProjectProgress).filter_by(project_id=gaeubahn["parent"].id).one()
    assert (row.aggregated_phase, row.aggregated_is_known) == (body["effective_phase"], body["is_known"])
    lower = body["span_min_phase"] or body["effective_phase"]
    assert row.aggregated_min_phase == lower
    assert row.aggregated_unknown_count == body["unknown_subprojects"] == 3  # Nord, S1, S2 — no observations


def test_superior_without_known_leaf_falls_back_to_its_own_row(client, db_session, gaeubahn):
    # No leaf known: Süd's own row (IN_BETRIEB) stands in for its leaves and so
    # reaches Gäubahn; Gäubahn's own row only counts when nothing below is known
    # (decided 2026-12-13, case 1491 Weimar – Gera – Gößnitz).
    for name in ("north", "s1"):
        progress = db_session.query(ProjectProgress).filter_by(project_id=gaeubahn[name].id).one()
        progress.computed_confidence = 0.0
    db_session.commit()
    _refresh(db_session, gaeubahn["south"], gaeubahn["parent"])
    spans = _spans(client, gaeubahn["group"])
    assert spans["Abschnitt Süd"] == ("IN_BETRIEB", "IN_BETRIEB", 2)
    assert spans["Gäubahn"] == ("IN_BETRIEB", "IN_BETRIEB", 3)

    south = db_session.query(ProjectProgress).filter_by(project_id=gaeubahn["south"].id).one()
    south.computed_confidence = 0.0
    db_session.commit()
    _refresh(db_session, gaeubahn["south"], gaeubahn["parent"])
    assert _spans(client, gaeubahn["group"])["Gäubahn"] == ("GENEHMIGUNGSPLANUNG", "GENEHMIGUNGSPLANUNG", 3)


def test_superior_without_any_known_state_is_unknown(client, db_session, gaeubahn):
    for name in ("north", "s1", "south", "parent"):
        progress = db_session.query(ProjectProgress).filter_by(project_id=gaeubahn[name].id).one()
        progress.computed_confidence = 0.0
    db_session.commit()
    _refresh(db_session, gaeubahn["south"], gaeubahn["parent"])
    assert _list_phases(client, gaeubahn["group"])["Gäubahn"] is None
    assert _spans(client, gaeubahn["group"])["Gäubahn"] == (None, None, 3)


def test_project_without_subprojects_keeps_its_own_row(client, db_session, gaeubahn):
    for name in ("s1", "s2"):
        gaeubahn[name].is_archived = True
    db_session.commit()
    _refresh(db_session, gaeubahn["south"])
    assert _list_phases(client, gaeubahn["group"])["Abschnitt Süd"] == "IN_BETRIEB"
