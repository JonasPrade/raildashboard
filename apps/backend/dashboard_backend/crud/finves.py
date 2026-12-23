from sqlalchemy.orm import Session, joinedload, selectinload

from dashboard_backend.crud.projects.projects import subtree_ids
from dashboard_backend.models.associations.finve_to_project import FinveToProject
from dashboard_backend.models.haushalt.budget_titel_entry import BudgetTitelEntry
from dashboard_backend.models.projects.budget import Budget
from dashboard_backend.models.projects.finve import Finve
from dashboard_backend.models.projects.project import Project
from dashboard_backend.schemas.projects.project_schema import (
    BudgetSummarySchema,
    FinveListItemSchema,
    FinveWithBudgetsSchema,
    ProjectRefSchema,
    SammelFinveYearsSchema,
    SammelYearSchema,
    TitelEntrySchema,
)
from dashboard_backend.services.sammel_years import listing_label, sammel_year_diffs


def list_finves(db: Session) -> list[FinveListItemSchema]:
    """Return all FinVes with linked project refs and full budget history."""
    # selectinload (not joinedload) for the two collection hops: joining both
    # produces finves × budgets × titel_entries rows with every parent column
    # repeated, whereas selectinload runs one flat query per level.
    finves = (
        db.query(Finve)
        .options(
            selectinload(Finve.budgets)
            .selectinload(Budget.titel_entries)
            .joinedload(BudgetTitelEntry.titel)
        )
        .order_by(Finve.id)
        .all()
    )
    if not finves:
        return []

    finve_ids = [f.id for f in finves]

    # Load all (finve_id, project_id, project_name) rows; deduplicate because
    # SV-FinVes may have multiple rows per (finve_id, project_id) across years.
    # Archived projects keep their Sammel-FinVe year links as history: listed
    # last and marked, but not counted (feature-project-archive.md → W5a).
    raw = (
        db.query(
            FinveToProject.finve_id,
            Project.id,
            Project.name,
            Project.is_archived,
            FinveToProject.haushalt_year,
        )
        .join(Project, Project.id == FinveToProject.project_id)
        .filter(FinveToProject.finve_id.in_(finve_ids))
        .order_by(Project.is_archived, FinveToProject.id)
        .all()
    )

    seen: set[tuple[int, int]] = set()
    projects_by_finve: dict[int, list[ProjectRefSchema]] = {}
    permanent_by_finve: dict[int, set[int]] = {}
    for finve_id, project_id, project_name, is_archived, haushalt_year in raw:
        if haushalt_year is None:
            permanent_by_finve.setdefault(finve_id, set()).add(project_id)
        key = (finve_id, project_id)
        if key not in seen:
            seen.add(key)
            projects_by_finve.setdefault(finve_id, []).append(
                ProjectRefSchema(id=project_id, name=project_name or "", is_archived=is_archived)
            )

    result = []
    for f in finves:
        linked = projects_by_finve.get(f.id, [])
        counted = [p for p in linked if not p.is_archived]
        budgets_sorted = sorted(f.budgets, key=lambda b: b.budget_year)
        budget_schemas = []
        for b in budgets_sorted:
            titel_schemas = [TitelEntrySchema.from_entry(e) for e in b.titel_entries]
            budget_schemas.append(
                BudgetSummarySchema(
                    budget_year=b.budget_year,
                    lfd_nr=b.lfd_nr,
                    bedarfsplan_number=b.bedarfsplan_number,
                    cost_estimate_original=b.cost_estimate_original,
                    cost_estimate_last_year=b.cost_estimate_last_year,
                    cost_estimate_actual=b.cost_estimate_actual,
                    delta_previous_year=b.delta_previous_year,
                    delta_previous_year_relativ=b.delta_previous_year_relativ,
                    spent_two_years_previous=b.spent_two_years_previous,
                    allowed_previous_year=b.allowed_previous_year,
                    spending_residues=b.spending_residues,
                    year_planned=b.year_planned,
                    next_years=b.next_years,
                    titel_entries=titel_schemas,
                )
            )
        result.append(
            FinveListItemSchema(
                id=f.id,
                name=f.name,
                starting_year=f.starting_year,
                cost_estimate_original=f.cost_estimate_original,
                is_sammel_finve=f.is_sammel_finve,
                temporary_finve_number=f.temporary_finve_number,
                project_count=len(counted),
                project_names=[p.name for p in counted],
                projects=linked,
                permanent_project_ids=sorted(permanent_by_finve.get(f.id, ())),
                budgets=budget_schemas,
            )
        )
    return result


def list_sammel_finves_progress(db: Session):
    """List all Sammel-FinVes with their auto-detected vs. manual planning phase
    and the projects they are linked to, for the admin assignment page."""
    from dashboard_backend.schemas.projects.progress_schema import (
        SammelFinveProgressSchema,
        SammelFinveProjectRef,
    )
    from dashboard_backend.services.progress_materialization import (
        parse_sammel_finve_phase,
    )

    finves = (
        db.query(Finve)
        .filter(Finve.is_sammel_finve.is_(True))
        .order_by(Finve.name)
        .all()
    )
    if not finves:
        return []

    finve_ids = [f.id for f in finves]
    raw = (
        db.query(FinveToProject.finve_id, Project.id, Project.name)
        .join(Project, Project.id == FinveToProject.project_id)
        .filter(FinveToProject.finve_id.in_(finve_ids), Project.is_archived.is_(False))
        .all()
    )
    seen: set[tuple[int, int]] = set()
    projects_by_finve: dict[int, list[SammelFinveProjectRef]] = {}
    for finve_id, project_id, project_name in raw:
        key = (finve_id, project_id)
        if key in seen:
            continue
        seen.add(key)
        projects_by_finve.setdefault(finve_id, []).append(
            SammelFinveProjectRef(id=project_id, name=project_name or "")
        )

    result = []
    for f in finves:
        auto = parse_sammel_finve_phase(f.name)
        auto_value = auto.value if auto is not None else None
        manual = f.progress_phase
        effective = manual or auto_value
        result.append(
            SammelFinveProgressSchema(
                finve_id=f.id,
                name=f.name,
                starting_year=f.starting_year,
                progress_phase=manual,
                auto_phase=auto_value,
                effective_phase=effective,
                needs_assignment=effective is None,
                projects=projects_by_finve.get(f.id, []),
            )
        )
    return result


def set_finve_progress_phase(db: Session, finve_id: int, phase: str | None):
    """Set or clear the manual planning-phase override on a FinVe."""
    finve = db.query(Finve).filter(Finve.id == finve_id).first()
    if finve is None:
        return None
    finve.progress_phase = phase
    db.commit()
    # Imported here: the progress module is heavy and builds on the FinVe models.
    from dashboard_backend.crud._importer_common import recompute_for

    linked = db.query(FinveToProject.project_id).filter(FinveToProject.finve_id == finve_id)
    recompute_for(db, [project_id for (project_id,) in linked.distinct()])
    db.refresh(finve)
    return finve


def get_project_finves_with_budgets(
    db: Session, project: Project, include_subprojects: bool = False
) -> list[FinveWithBudgetsSchema]:
    """FinVes linked to a project, each with its full budget history including
    the per-Haushaltstitel breakdown (budgets sorted by year).

    ``include_subprojects`` adds the FinVes of all descendant projects (parent
    projects aggregate, docs/architecture.md → Principles); a FinVe linked to
    several of them is returned once. Those not linked to the project itself
    carry ``from_subprojects``; ``subprojects`` names the descendants that
    carry each FinVe."""
    own_ids = {f.id for f in project.finve}
    permanent_ids: set[int] = set()
    # Sammel-FinVe year links (own and, below, of descendants) per FinVe.
    listed_years: dict[int, set[int]] = {}
    for fid, year in db.query(FinveToProject.finve_id, FinveToProject.haushalt_year).filter(
        FinveToProject.project_id == project.id
    ):
        if year is None:
            permanent_ids.add(fid)
        else:
            listed_years.setdefault(fid, set()).add(year)
    finve_ids = set(own_ids)
    carriers: dict[int, dict[int, str]] = {}
    if include_subprojects:
        descendants = [pid for pid in subtree_ids(db, project.id) if pid != project.id]
        if descendants:
            rows = (
                db.query(FinveToProject.finve_id, Project.id, Project.name, FinveToProject.haushalt_year)
                .join(Project, Project.id == FinveToProject.project_id)
                .filter(FinveToProject.project_id.in_(descendants))
            )
            for fid, pid, name, year in rows:
                carriers.setdefault(fid, {})[pid] = name
                if year is not None:
                    listed_years.setdefault(fid, set()).add(year)
            finve_ids.update(carriers)
    if not finve_ids:
        return []

    # Eager-load budgets → titel_entries → titel. selectinload (not joinedload)
    # for the two collection hops: a joined load multiplies the rows
    # (finves × budgets × titel_entries) and repeats every parent column in each
    # one, while selectinload issues one flat query per level.
    finves = _finve_with_budgets_query(db).filter(Finve.id.in_(finve_ids)).order_by(Finve.id).all()
    return [
        finve_with_budgets(finve).model_copy(
            update={
                "from_subprojects": finve.id not in own_ids,
                "linked_permanently": finve.id in permanent_ids,
                **_listing_fields(finve, listed_years.get(finve.id, set())),
                "subprojects": [
                    ProjectRefSchema(id=pid, name=name)
                    for pid, name in sorted(carriers.get(finve.id, {}).items(), key=lambda item: item[1])
                ],
            }
        )
        for finve in finves
    ]


def _listing_fields(finve: Finve, years: set[int]) -> dict:
    """Haushalt editions listing a project in a Sammel-FinVe (empty otherwise)."""
    if not finve.is_sammel_finve:
        return {}
    first_edition = min((b.budget_year for b in finve.budgets), default=None)
    return {
        "haushalt_years": sorted(years),
        "first_edition_year": first_edition,
        "listing_label": listing_label(years, first_edition),
    }


def get_sammel_finve_years(db: Session, finve_id: int) -> SammelFinveYearsSchema | None:
    """Per Haushalt edition of a Sammel-FinVe: which projects are new, which
    stay and which dropped out compared with the previous edition. Archived
    projects keep their year links as history and are listed (marked)."""
    finve = db.query(Finve).options(selectinload(Finve.budgets)).filter(Finve.id == finve_id).first()
    if finve is None:
        return None
    rows = (
        db.query(FinveToProject.haushalt_year, Project.id, Project.name, Project.is_archived)
        .join(Project, Project.id == FinveToProject.project_id)
        .filter(FinveToProject.finve_id == finve_id, FinveToProject.haushalt_year.isnot(None))
        .all()
    )
    links: dict[int, set[int]] = {}
    refs: dict[int, ProjectRefSchema] = {}
    for year, pid, name, is_archived in rows:
        links.setdefault(year, set()).add(pid)
        refs[pid] = ProjectRefSchema(id=pid, name=name or "", is_archived=is_archived)

    def as_refs(ids: list[int]) -> list[ProjectRefSchema]:
        return sorted((refs[i] for i in ids), key=lambda r: r.name.lower())

    diffs = sammel_year_diffs({b.budget_year for b in finve.budgets}, links)
    return SammelFinveYearsSchema(
        finve_id=finve.id,
        name=finve.name,
        starting_year=finve.starting_year,
        years=[
            SammelYearSchema(
                year=d.year,
                previous_year=d.previous_year,
                added=as_refs(d.added),
                kept=as_refs(d.kept),
                removed=as_refs(d.removed),
            )
            for d in diffs
        ],
    )


def _finve_with_budgets_query(db: Session):
    return db.query(Finve).options(
        selectinload(Finve.budgets)
        .selectinload(Budget.titel_entries)
        .joinedload(BudgetTitelEntry.titel)
    )


def get_finve_with_budgets(db: Session, finve_id: int) -> Finve | None:
    """One FinVe with budgets → titel_entries → titel eager-loaded, or None."""
    return _finve_with_budgets_query(db).filter(Finve.id == finve_id).first()


def finve_with_budgets(finve: Finve) -> FinveWithBudgetsSchema:
    """Schema of a FinVe with its full budget history (sorted by year), including
    the per-Haushaltstitel breakdown. Expects the budgets to be loaded."""
    budget_schemas = [
        BudgetSummarySchema(
            budget_year=b.budget_year,
            lfd_nr=b.lfd_nr,
            bedarfsplan_number=b.bedarfsplan_number,
            cost_estimate_original=b.cost_estimate_original,
            cost_estimate_last_year=b.cost_estimate_last_year,
            cost_estimate_actual=b.cost_estimate_actual,
            delta_previous_year=b.delta_previous_year,
            delta_previous_year_relativ=b.delta_previous_year_relativ,
            spent_two_years_previous=b.spent_two_years_previous,
            allowed_previous_year=b.allowed_previous_year,
            spending_residues=b.spending_residues,
            year_planned=b.year_planned,
            next_years=b.next_years,
            titel_entries=[TitelEntrySchema.from_entry(e) for e in b.titel_entries],
        )
        for b in sorted(finve.budgets, key=lambda b: b.budget_year)
    ]
    return FinveWithBudgetsSchema(
        id=finve.id,
        name=finve.name,
        starting_year=finve.starting_year,
        cost_estimate_original=finve.cost_estimate_original,
        is_sammel_finve=finve.is_sammel_finve,
        budgets=budget_schemas,
    )
