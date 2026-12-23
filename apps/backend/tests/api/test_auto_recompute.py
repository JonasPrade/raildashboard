"""Stored planning states follow changes and deploys on their own
(services/auto_recompute.py), and deleting a subproject updates its parent."""

from __future__ import annotations

from datetime import date

import pytest

from dashboard_backend.core.config import settings
from dashboard_backend.crud.finves import set_finve_progress_phase
from dashboard_backend.crud.projects.progress import recompute_progress
from dashboard_backend.crud.projects.projects import delete_project
from dashboard_backend.models.associations.finve_to_project import FinveToProject
from dashboard_backend.models.projects.finve import Finve
from dashboard_backend.models.projects.progress_observation import ProgressObservation
from dashboard_backend.models.projects.project import Project
from dashboard_backend.models.projects.project_progress import ProjectProgress
from dashboard_backend.services import auto_recompute, job_lock
from dashboard_backend.tasks import progress as progress_tasks


@pytest.fixture
def queued(monkeypatch):
    """Switch the automatic recompute on and record what it would queue."""
    monkeypatch.setattr(settings, "routine_jobs_enabled", True)
    calls: list[int] = []
    monkeypatch.setattr(
        progress_tasks.auto_recompute_progress_task,
        "apply_async",
        lambda **kwargs: calls.append(kwargs["countdown"]),
    )
    auto_recompute.clear_pending()
    yield calls
    auto_recompute.clear_pending()


def _project(db, name, **kwargs) -> Project:
    project = Project(name=name, **kwargs)
    db.add(project)
    db.commit()
    return project


def test_a_change_to_an_input_queues_one_run(db_session, queued):
    project = _project(db_session, "A")
    _project(db_session, "B")

    assert queued == [auto_recompute.DELAY_SECONDS]  # debounced
    auto_recompute.clear_pending()  # the run started
    project.name = "A2"
    db_session.commit()
    assert len(queued) == 2


def test_bulk_delete_queues_and_rollback_does_not(db_session, queued):
    _project(db_session, "A")
    auto_recompute.clear_pending()
    queued.clear()

    db_session.add(Project(name="verworfen"))
    db_session.flush()
    db_session.rollback()
    db_session.commit()
    assert queued == []

    db_session.query(FinveToProject).delete()
    db_session.commit()
    assert len(queued) == 1


def test_reading_a_planning_state_queues_nothing(db_session, queued):
    project = _project(db_session, "A")
    auto_recompute.clear_pending()
    queued.clear()

    recompute_progress(db_session, project.id)  # lazy resync and cache writes

    assert queued == []


def test_a_manual_input_of_the_planning_state_queues(db_session, queued):
    project = _project(db_session, "A")
    recompute_progress(db_session, project.id)
    auto_recompute.clear_pending()
    queued.clear()

    row = db_session.query(ProjectProgress).filter_by(project_id=project.id).one()
    row.manual_phase_override = "BAU"
    db_session.commit()

    assert len(queued) == 1


def test_switched_off_queues_nothing(db_session, queued, monkeypatch):
    monkeypatch.setattr(settings, "routine_jobs_enabled", False)
    _project(db_session, "A")
    assert queued == []


def test_the_queued_run_frees_the_pending_mark_and_the_job_lock(db_session, queued, monkeypatch):
    monkeypatch.setattr(progress_tasks, "Session", lambda: db_session)
    monkeypatch.setattr(progress_tasks.auto_recompute_progress_task, "update_state", lambda **_: None)
    _project(db_session, "A")

    result = progress_tasks.auto_recompute_progress_task.run()

    assert result["projects"] == 1
    assert job_lock.held_since("progress_recompute") is None
    assert job_lock.held_since(auto_recompute.PENDING_KEY) is None
    assert len(queued) == 1  # the run did not requeue itself


def test_deleting_a_subproject_updates_the_parent(db_session):
    parent = _project(db_session, "Parent", geojson_from_subprojects=True)
    keep = _project(db_session, "keep", superior_project_id=parent.id)
    gone = _project(db_session, "gone", superior_project_id=parent.id)
    parent.geojson_representation = '{"type": "FeatureCollection", "features": ["stale"]}'
    db_session.add(ProgressObservation(
        project_id=gone.id, track="MAIN", asserted_state="BAU", source_type="MANUELL",
        observed_date=date(2026, 1, 1), confidence=1.0,
    ))
    db_session.commit()
    recompute_progress(db_session, gone.id)
    cache = lambda: db_session.query(ProjectProgress).filter_by(project_id=parent.id).one()  # noqa: E731
    assert cache().aggregated_phase == "BAU"

    assert delete_project(db_session, gone.id)

    assert keep.id is not None
    assert cache().aggregated_phase != "BAU"
    db_session.refresh(parent)
    assert "stale" not in (parent.geojson_representation or "")


def test_a_sammel_finve_phase_reaches_its_projects_at_once(db_session):
    project = _project(db_session, "A")
    finve = Finve(name="Sammel-FinVe", is_sammel_finve=True)
    db_session.add(finve)
    db_session.commit()
    db_session.add(FinveToProject(finve_id=finve.id, project_id=project.id, haushalt_year=2026))
    db_session.commit()
    recompute_progress(db_session, project.id)

    set_finve_progress_phase(db_session, finve.id, "BAU")

    row = db_session.query(ProjectProgress).filter_by(project_id=project.id).one()
    assert row.computed_phase == "BAU"
