"""Lists show a superior project's phase as the detail page does: the upper end
of the span over its subprojects, not its own row (decided 2026-12-13).

Case: Gäubahn — the parent's own row said Genehmigungsplanung, its Abschnitt
Nord is in Bau; the detail page showed „Vorplanung – Bau“, the list
„Genehmigungsplanung“.
"""

from __future__ import annotations

import pytest

from dashboard_backend.crud.projects.progress import refresh_date_cache
from dashboard_backend.mcp.tools.projects import effective_phase_expr, is_known_expr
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


def _list_phases(client, group):
    body = client.get(f"/api/v1/project_groups/{group.id}").json()
    return {p["name"]: p["headline_phase"] for p in body["projects"]}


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


def test_detail_page_writes_the_same_value(client, db_session, gaeubahn):
    # The detail page re-derives the leaves (here: no observations → unknown)
    # and stores exactly what it shows.
    body = client.get(f"/api/v1/projects/{gaeubahn['parent'].id}/progress").json()
    db_session.expire_all()
    row = db_session.query(ProjectProgress).filter_by(project_id=gaeubahn["parent"].id).one()
    assert (row.aggregated_phase, row.aggregated_is_known) == (body["effective_phase"], body["is_known"])


def test_superior_without_known_leaf_is_unknown(client, db_session, gaeubahn):
    for name in ("north", "s1"):
        progress = db_session.query(ProjectProgress).filter_by(project_id=gaeubahn[name].id).one()
        progress.computed_confidence = 0.0
    db_session.commit()
    _refresh(db_session, gaeubahn["south"], gaeubahn["parent"])
    phases = _list_phases(client, gaeubahn["group"])
    assert phases["Gäubahn"] is None  # its own row no longer counts


def test_project_without_subprojects_keeps_its_own_row(client, db_session, gaeubahn):
    for name in ("s1", "s2"):
        gaeubahn[name].is_archived = True
    db_session.commit()
    _refresh(db_session, gaeubahn["south"])
    assert _list_phases(client, gaeubahn["group"])["Abschnitt Süd"] == "IN_BETRIEB"
