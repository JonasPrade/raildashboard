"""Keep the stored planning states current without anyone pressing a button.

The lists, the map and the filters read the cached planning state of
``project_progress``. Two things make it stale: a deploy that changes the
derivation, and a write that touches an input of the derivation on a path that
does not recompute the affected projects itself. Both queue a full recompute:

* a deploy — the worker restarts with the new image and queues one
  (:func:`request_recompute` from ``worker_ready``);
* a write — SQLAlchemy session events notice a change to an input table and
  queue one after the commit, however the write happened (REST, MCP, import
  task, script).

Requests are debounced: while one is waiting, further ones add nothing, so a
bulk edit ends in a single run. Listening on the session instead of calling
this from every write path is deliberate: a new endpoint is covered without
anyone remembering it. ``ROUTINE_JOBS_ENABLED=false`` switches it off.
See docs/features/feature-routine-abrufe.md.
"""

from __future__ import annotations

import logging

from sqlalchemy import event, inspect
from sqlalchemy.orm import ORMExecuteState, Session

from dashboard_backend.core.config import settings

logger = logging.getLogger(__name__)

# Seconds between the first change and the run: a series of edits (a bulk
# assignment, an import confirm) is picked up by one recompute.
DELAY_SECONDS = 60
# How long one waiting request blocks further ones. Longer than the delay, so
# it only expires on its own if the queued task got lost.
PENDING_KEY = "progress-recompute-pending"
PENDING_TTL_SECONDS = 600

# Set in ``session.info`` by the recompute itself, so it does not requeue itself.
SKIP = "skip_auto_recompute"
_DIRTY = "auto_recompute_dirty"

# Tables whose every change can move a planning state or a date.
INPUT_TABLES = frozenset(
    {
        "project",
        "project_to_project_group",
        "project_group",
        "finve",
        "finve_to_project",
        "vib_report",
        "vib_entry",
        "vib_entry_project",
        "vib_pfa_entry",
        "gvfg_program",
        "gvfg_entry",
        "gvfg_entry_project",
        "infraplan_report",
        "infraplan_entry",
        "infraplan_entry_project",
        "fulda_document",
        "fulda_announcement",
        "fulda_announcement_to_project",
        "bauportal_status",
        "media_report",
        "bvwp_project_data",
    }
)

# These two are also written when a project is merely read (lazy resync), so
# only the human-made part counts.
_PROGRESS_INPUTS = (
    "has_planfeststellung",
    "parl_befassung_relevant",
    "lifecycle_status",
    "manual_phase_override",
    "pf_state_override",
    "parl_state_override",
)


def _is_input(session: Session, obj: object) -> bool:
    table = getattr(obj, "__tablename__", None)
    if table == "progress_observation":
        return not obj.is_derived
    if table == "project_progress":
        state = inspect(obj)
        if obj in session.new:
            # A row created on first read carries only defaults.
            return bool(
                obj.has_planfeststellung
                or obj.manual_phase_override
                or obj.pf_state_override
                or obj.parl_state_override
                or obj.parl_befassung_relevant is not None
                or obj.lifecycle_status not in (None, "AKTIV")
            )
        return obj in session.deleted or any(
            state.attrs[name].history.has_changes() for name in _PROGRESS_INPUTS
        )
    if table not in INPUT_TABLES:
        return False
    return obj in session.new or obj in session.deleted or session.is_modified(obj)


@event.listens_for(Session, "after_flush")
def _note_changes(session: Session, _flush_context) -> None:
    if session.info.get(SKIP) or session.info.get(_DIRTY):
        return
    if any(_is_input(session, obj) for obj in (*session.new, *session.dirty, *session.deleted)):
        session.info[_DIRTY] = True


@event.listens_for(Session, "do_orm_execute")
def _note_bulk_changes(state: ORMExecuteState) -> None:
    """Bulk statements (``query.delete()``, ``insert()``) skip the flush."""
    if not (state.is_insert or state.is_update or state.is_delete):
        return
    if state.session.info.get(SKIP):
        return
    table = getattr(state.statement, "table", None)
    if table is not None and table.name in INPUT_TABLES:
        state.session.info[_DIRTY] = True


@event.listens_for(Session, "after_commit")
def _queue_after_commit(session: Session) -> None:
    if session.info.pop(_DIRTY, False):
        request_recompute()


@event.listens_for(Session, "after_rollback")
def _forget_after_rollback(session: Session) -> None:
    session.info.pop(_DIRTY, None)


def request_recompute(delay: int = DELAY_SECONDS) -> bool:
    """Queue one full recompute unless one is already waiting. Never raises —
    a missing broker must not fail the write that triggered this."""
    if not settings.routine_jobs_enabled:
        return False
    from dashboard_backend.services import job_lock

    try:
        token = job_lock.acquire(PENDING_KEY, PENDING_TTL_SECONDS)
    except job_lock.JobAlreadyRunning:
        return False
    except Exception:  # noqa: BLE001
        logger.warning("Could not request a planning-state recompute", exc_info=True)
        return False
    try:
        from dashboard_backend.tasks.progress import auto_recompute_progress_task

        auto_recompute_progress_task.apply_async(countdown=delay, retry=False)
    except Exception:  # noqa: BLE001
        job_lock.release(PENDING_KEY, token)
        logger.warning("Could not queue a planning-state recompute", exc_info=True)
        return False
    return True


def clear_pending() -> None:
    """The waiting run starts now: changes from here on need a new one."""
    from dashboard_backend.services import job_lock

    job_lock.drop(PENDING_KEY)
