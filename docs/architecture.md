# Architecture

## Overview

Schienendashboard is a full-stack web application with a FastAPI backend and a React frontend, both living in the `apps/` directory of the monorepo.

```
apps/
├── backend/   # FastAPI + SQLAlchemy + PostGIS (Python)
└── frontend/  # React + Vite + Mantine + MapLibre (TypeScript)
```

The frontend communicates with the backend exclusively via the REST API. Types are generated automatically from the OpenAPI schema (`make gen-api`).

### Principles (Grundsätze)

- **Parent projects always aggregate.** Every quantitative value that belongs to projects (costs, funding, lengths, counts) is summed over the sub-projects (`superior_project_id`) for a parent that has no value of its own — for every project and every source (FinVe, GVFG, Infraplan, …). Values referenced by several rows (shared totals, cost references) are counted once. A feature must not opt out of this; if a sum would be misleading, show it with a note, but still show it. (Decided 2026-10-15.) **An archived project is not a sub-project**: it counts nowhere — not in sums, geometry aggregation, the planning-state span, child lists or `is_superior` (decided 2026-10-23, `docs/features/feature-project-archive.md`). Drafts still aggregate (open question #265). **Dates aggregate conservatively:** a parent's commissioning includes every part — a leaf not in operation without its own date (unknown leaves included, cancelled ones excluded) or an open PFA section without a date keeps it open (`NOT_BEFORE`, never earlier than today); in doubt the date moves later (decided 2026-10-31, `docs/features/feature-project-timeline.md` → „Oberprojekte schließen alle Teilabschnitte ein“).
- **The more recent source wins when two sources state the same fact.** Example: for a GVFG project, Lph, commissioning date and costs come from whichever is newer, the GVFG-Bundesprogramm edition or the Infraplan. Manual entries still override derived ones. For the planning-state headline (decided 2026-10-22): trust only decides among reports within one year of the newest; FinVes are lower bounds that never age; a newer, *less trusted* report never sets a project back automatically — it is surfaced as a conflict in the admin area instead (`docs/features/feature-project-progress.md`).
- **A planning-state date is never shown without its precision.** Dates of observations, forecast steps and timeline milestones carry a `date_precision` (EXACT, MONTH, YEAR, NOT_BEFORE, ASSUMED); the stored date is only the sort value. Every display goes through the formatter (`services/date_precision.py`, `src/shared/datePrecision.ts`), a lower bound („nach 2031“) never counts as a date in a period filter, and a date computed by a rule is ASSUMED with its derivation. A commissioning known only by its year is the timetable change (Fahrplanwechsel, early December): shown as 12/YYYY, sort value 31 Dec. See `docs/features/feature-project-progress.md` → „Datumsqualifikation“. (Decided 2026-10-22.)
- **Contradictions between plans are surfaced, not silently resolved.** Before a feature doc is written or changed, run the `widerspruchs-check` skill (`.claude/skills/widerspruchs-check/`) and let the user decide each conflict.
- **The UI follows the design system of the Initiative Deutschlandtakt and the studio's Anwendungsebene.** Colours, sizes, spacing, borders and icons come from `src/shared/theme/tokens.css` (the design system, verbatim) and the Mantine scales mixed from it; every mapping from a domain term to a colour (phase, traffic type, source, status) lives in `src/shared/theme/semanticColors.ts` and nowhere else. Rules: `docs/DESIGN.md`. (Decided 2026-10-21.)

---

## Backend Structure

The backend follows a classical layered architecture to separate responsibilities.


The codebase follows a strict separation of concerns. Every new feature touches all relevant layers:

| Layer | Location | Responsibility |
|---|---|---|
| Routers | `dashboard_backend/api/v1/endpoints/` | HTTP endpoints, request validation |
| Schemas | `dashboard_backend/schemas/` | Pydantic request/response models |
| CRUD | `dashboard_backend/crud/` | Database queries via SQLAlchemy |
| Models | `dashboard_backend/models/` | SQLAlchemy ORM models |
| Services | `dashboard_backend/services/` | Business logic, external client calls |


- Use **type hints** in all new or modified Python functions.
- Use **SQLAlchemy ORM** for all database interactions – never raw SQL strings, never SQLite.
- The database is **PostgreSQL with the PostGIS extension**. All spatial data uses **EPSG:4326 (WGS 84)**. Use `geoalchemy2.types.Geometry` for geometry columns, e.g. `Geometry(geometry_type='MULTILINESTRING', srid=4326)`.
- Group related database tables in a dedicated subdirectory (e.g. `models/osmr/`, `models/eba_data/`) to keep domain boundaries clear.


### 1. API Layer (`api/`)
- Provides endpoints using FastAPI
- Versioned under `/api/v1`
- Endpoints grouped by topic (projects, documents, routing, etc.)

### 2. Schema Layer (`schemas/`)
- Defines input and output models using Pydantic
- Decouples API data representation from database structure
- Provides typing, validation, and auto-documentation

### 3. CRUD Layer (`crud/`)
- Contains read and write database operations (e.g. `get_project`, `create_project`)
- Clean abstraction layer between API and database

### 4. Database Layer (`models/`)
- SQLAlchemy ORM models for all core entities
- Uses `geoalchemy2` for geodata (PostGIS)

### 5. Configuration & Infrastructure (`core/`)
- Database connection (SQLAlchemy engine, session)
- Environment variables loaded via Pydantic Settings from the repo-root `.env`

### 6. Service Layer (`services/`)
- Parser-related tasks and raw data transformation
- e.g. PDF processing, RailML import

### 7. Haushaltsberichte Import (`models/haushalt/`, `crud/haushalt_import.py`, `tasks/haushalt.py`)

Annual import of the federal budget annex (VWIB Part B) as PDF. The parser runs as a Celery task (`parse_haushalt_pdf`) using `pdfplumber` and writes structured results into the following tables:

| Table | Purpose |
|---|---|
| `haushalt_titel` | Lookup: Haushaltskapitel/Titel (auto-extended via `get_or_create`) |
| `budget_titel_entry` | Per-Titel breakdown linked to a Budget row (UNIQUE budget_id + titel_id) |
| `haushalts_parse_result` | Persisted raw parser output; `confirmed_at` prevents double-import |
| `finve_change_log` / `_entry` | Change history for Finve records |
| `budget_change_log` / `_entry` | Change history for Budget records |
| `unmatched_budget_row` | PDF rows that could not be matched to a known Finve |

API prefix: `/api/v1/import/haushalt` — requires role `editor` or `admin`.
Frontend: `src/features/haushalt-import/` — routes `/admin/haushalt-import`, `/admin/haushalt-import/review/:id`, `/admin/haushalt-unmatched`.

### 8. Celery Task Queue (`celery_app.py` + `tasks/`)
Long-running operations (PDF parsing, route computation) run as Celery tasks so that HTTP requests return immediately.

| Component | Description |
|---|---|
| `celery_app.py` | Celery instance; broker and result backend configured via `CELERY_BROKER_URL` / `CELERY_RESULT_BACKEND` |
| `tasks/` | Task modules; imported in `tasks/__init__.py` so the worker discovers them automatically |
| `GET /api/v1/tasks/{task_id}` | Polls task status — returns `PENDING`, `STARTED`, `SUCCESS`, or `FAILURE` |

**Dev:** Redis runs in Docker (`make docker-dev-up`); worker starts locally with `make celery-worker`.
**Prod:** A dedicated `worker` container uses the same backend image with the Celery command as entrypoint (see `compose.yaml`).
**Tests:** `CELERY_BROKER_URL=memory://` and `CELERY_RESULT_BACKEND=cache+memory://` are set in `tests/conftest.py`; `task_always_eager=True` runs tasks in-process without a broker.

Both the status endpoint and task-launch endpoints require a logged-in user (any role).

### 9. Wahlkreise und Abgeordnete (`models/parliament/`, `services/constituency_matching.py`, `services/parliament_import.py`, `tasks/parliament.py`)

Project geometries are intersected with the 299 Bundestag constituencies, and the members of parliament responsible for those constituencies are attached to the result. The intersection is materialised in `project_to_constituency` (kilometres, share, overlap kind) and refreshed from the existing geojson cascade in `crud/projects/projects.py`, including the aggregation from subprojects — never on page load.

The people come from the abgeordnetenwatch API v2 (CC0) via an idempotent Celery task; the constituency outlines (Die Bundeswahlleiterin, © GeoBasis-DE / BKG) are uploaded as GeoJSON on the admin page (Celery task `import_constituency_file`; `scripts/import_constituencies.py` is the server-side alternative). Both record an Abrufstand in `parliament_import_run`. Reading requires a login (any role), importing needs the `parliament.import` capability. See `docs/features/feature-abgeordnete.md`.

The intersection is PostGIS-only; on a non-PostgreSQL bind (the SQLite test suite) `compute_links_for_project` is a documented no-op so that saving a project keeps working.

### 10. Entry Point (`main.py`)
- Initialises the FastAPI app
- Registers API routers
- Configures global middleware (CORS, logging)

### Data folder
All changeable runtime data lives in `apps/backend/data/`.

### Authentication & authorisation

The backend accepts three credentials, checked in this order: a personal **API key** (`Authorization: Bearer rdb_…`, table `api_keys`, see `docs/features/feature-mcp-server.md`), the signed **session cookie** (bound to the user's current password: a password change ends earlier sessions; the login answers 429 after repeated failed attempts for a user name, `core/login_throttle.py`), and **HTTP Basic Auth**. A key acts as its owner narrowed to the key's `scopes` — without the admin bypass. The `AuthRouter` class (`routing/auth_router.py`) automatically enforces authentication on all non-GET endpoints and rejects API keys there unless the route names a capability. Use it instead of the standard `APIRouter` for any router that handles write operations. Every write route under `/api/v1` must declare `require_permission(...)`; `tests/unit/test_route_permissions.py` fails otherwise (explicit exceptions: login, logout, revoking an API key, the debug task).

**Roles & permissions:** Authorisation is capability-based. The capability catalog lives in `core/permissions.py`; roles map to capability keys via the `roles` / `role_permissions` tables, and every user has exactly one role (`users.role_id`). Protect endpoints with `Depends(require_permission("project.edit"))` from `core/security.py` (admin is an implicit super-admin that bypasses the check). Further checks inside an endpoint use `has_effective_permission(current_user, key)`, which reads the request's effective set (for a key: owner ∩ scopes, no admin bypass) — never `User.has_permission` in `api/` (enforced by a test). `viewer`/`editor`/`admin` are seeded as system roles reproducing the historic behaviour; admins can create further custom roles via `/admin/roles`. The frontend mirrors this with the `can(key)` helper (`lib/auth.ts`), fed by the effective permissions returned from `/users/me`. See `docs/features/feature-user-roles-permissions.md`.

**MCP endpoint:** `dashboard_backend/mcp/` mounts an MCP server (official `mcp` SDK, Streamable HTTP, stateless, JSON responses) at `/mcp` next to `/api/v1`. It accepts only bearer API keys carrying `mcp.access`; its tools call the CRUD layer directly and check the key's capabilities before every write.

**Visibility of sensitive data:** Version history (changelog) and any data containing usernames or internal change records must **only be visible to logged-in users**. Anonymous visitors (unauthenticated viewers) must not see this data. This rule applies everywhere change tracking is displayed, not only in `ProjectHistorySection`.

### Error handling (backend)

- `404` for missing resources, `400` for invalid input, `409` for conflicts (e.g. duplicate username), `403` for authorisation failures.
- Use `HTTPException` directly; do not wrap in custom exception classes unless there's a cross-cutting reason.

### Query performance rules

- **Eager-load anything a response schema serialises.** A nested Pydantic model over a
  relationship (`ProjectGroupSchema.projects`, `ProjectSchema.project_groups`,
  `UserRead.permissions`) turns into one lazy `SELECT` per parent row at serialisation
  time. Declare the loader options in the CRUD function that feeds the endpoint.
- **`selectinload` for collections, `joinedload` for many-to-one.** Chaining `joinedload`
  across two collections produces a row per element of the cross product with every parent
  column repeated; `selectinload` issues one flat query per level instead.
- **Keep geometry out of list payloads.** `geojson_representation` dwarfs every other
  column. List endpoints use a slim schema plus `load_only(..., raiseload=True)`
  (`ProjectListItem`, `ProjectOptionSchema`); maps fetch geometry separately and
  simplified (`GET /project_groups/{id}/geometries`).
- **Filter in SQL, not in the schema.** Rows dropped by a Pydantic validator (e.g. drafts)
  were still fetched, hydrated and serialised.
- **Index the other direction of an m:n table.** Postgres does not index foreign-key
  columns automatically, and a composite primary key or unique constraint only serves
  lookups that lead with its first column. Every association table therefore carries an
  explicit index on the trailing column.
- **Return the narrowest schema.** `ProjectSchema` carries `geojson_representation`; list
  routes that feed pickers use `ProjectOptionSchema` (`GET /projects/options`) instead —
  see `apps/backend/README.md` → *Project lists: pick the narrowest route*.

### Database migrations

Every model change requires an Alembic migration:

```bash
make migrate-create MSG="short description"
make migrate
```

Never modify existing migration files. Always create a new revision.

> **PostGIS caveat:** Alembic autogenerate does not detect changes to PostGIS geometry columns reliably. Write the `op.add_column` / `op.alter_column` calls manually for geometry fields.

### Testing (backend)

```bash
make test-backend
```

- Run tests for every Python change (documentation-only changes are exempt).
- For database-dependent tests, use a dedicated test database and set `ENVIRONMENT=test` so `.env.test` is loaded.
- Extend `tests/api/` immediately whenever you add or change an API route.

### Data import scripts

- Place new import scripts under `scripts/` with an `argparse`-based CLI.
- Document new import paths in `docs/` and add a short example to `apps/backend/README.md`.



---

## Frontend Structure

The frontend is a feature-oriented React application.

```
src/
├── features/     # Domain-specific modules (map, projects, documentation …)
├── components/   # App shell (header, footer, frame, error boundary)
├── shared/       # Cross-feature utilities, generated API client, theme/ (IDT tokens + Mantine theme)
├── lib/          # Infrastructure (API client config, React Query setup, auth)
└── router.tsx    # Central route definitions
```

### Key technology choices
| Concern | Library |
|---|---|
| UI framework | Mantine, styled after the studio's Anwendungsebene (`src/shared/theme/components.css`) |
| Design tokens | Design system of the Initiative Deutschlandtakt (`src/shared/theme/tokens.css`), see `docs/DESIGN.md` |
| Icons | lucide-react (the only icon set) |
| Typeface | Inter (InterVariable, self-hosted woff2 in `src/shared/theme/fonts/`; no Google Fonts) |
| Colour scheme | Light and dark (system default, toggle in the header, choice in `localStorage` key `schienendashboard.thema`; `data-theme` set before first paint by an inline script in `index.html`) |
| Map rendering | MapLibre GL |
| Server state | TanStack React Query |
| Routing | React Router |
| Build tool | Vite |
| Type safety | TypeScript strict mode |

New functional areas go into `src/features/<name>/`. Shared UI components used by two or more features go into `src/shared/ui/`; only the app shell (header, footer, frame, error boundary) lives in `src/components/`.

```
src/
├── features/     # Domain-specific feature modules (map, projects, documentation …)
├── components/   # App shell (header, footer, frame, error boundary)
├── shared/       # Cross-feature utilities and generated API client
├── lib/          # Infrastructure (API client config, React Query setup, auth)
└── router.tsx    # Central route definitions
```

- New functional areas go into `src/features/<name>/`.
- Shared UI components (used by two or more features) go into `src/shared/ui/`.
- Global types go into `src/types/` or `shared/`. Feature-specific types stay local.

### TypeScript

- **Avoid `any`.** Use `unknown` for temporarily untyped values; add type guards to refine them.
- Enable strict mode; do not disable TypeScript checks with `@ts-ignore` without a comment explaining why.

### UI components

- Use **Mantine** for layout and UI work. Keep theme overrides in `src/shared/theme/theme.ts`; Mantine CSS variables map onto the DS tokens in `src/shared/theme/mantine-bridge.css`. The primary colour is the brand violet (`--accent-primary`); never hard-code a hex value in a component, take tokens or `semanticColors.ts` (`docs/DESIGN.md`).
- Extract recurring patterns into shared building blocks under `src/shared/ui/`: `EmptyState`, `LoadingState`, `ErrorState`, `SaveStatus`, `Stat`/`StatBand`, `SwatchTag`, `ResponsiveTable` (cards under 48em), `FileDropZone`. Icons come from `lucide-react` only.
- Every mapping from a domain term to a colour goes into `src/shared/theme/semanticColors.ts`; layout tokens live in `src/shared/theme/layout.css`, chart furniture in `src/shared/ui/charts.css`.

### Routing

- Register new pages in `src/router.tsx` as children of the shared `Layout` component.
- Every page except the map start page (`MapPage`) is loaded via `lazyWithRetry()` (`src/lib/lazyWithRetry.ts`). A single `Suspense` boundary around the `Outlet` in `Layout` covers all of them — do not wrap routes individually.
- Keep heavy libraries out of the entry chunk: `maplibre-gl` is only reached through `features/map/LazyMapView.tsx` (import `MapView` from there, never directly), `@mantine/charts` and its CSS only through `FinveBudgetDetails`. Library CSS is imported next to the component that uses it, not in `main.tsx`. After a build, `dist/index.html` must only modulepreload `vendor-react`.
- Links to a project detail page should warm it on hover/focus via `usePrefetchProjectPage()` (route chunk + project data).

### State management

| State type | Tool | Where |
|---|---|---|
| Server data (fetched from API) | **React Query** | Hooks in `src/shared/api/queries.ts` |
| Filter / view state (shareable via URL) | **URL search params** (`useSearchParams`) | Component or page level |
| Local UI state (modal open, slider value) | **React `useState`** | Component level |

After every successful mutation all project-data views are marked stale (`src/lib/invalidateProjectData.ts`); a new query that shows project data is added to its list.

Do **not** introduce Zustand or Redux. The project intentionally avoids client-side global stores.

**React Query hook naming:**
- Queries: `use<Resource>` — e.g. `useProjects()`, `useProjectGroups()`
- Mutations: `use<Verb><Resource>` — e.g. `useCreateProject()`, `useUpdateProject()`

### Error handling (frontend)

- Use Mantine `Alert` (color `"red"`) for inline error states in forms and data views. Its look is set once in the theme after the Anwendungsebene (2 px frame, red inset edge, no red fill; decided 2026-10-21, W3 in `feature-idt-design.md`), so call sites do not style it.
- Use React Query's `isError` / `error` fields — do not catch fetch errors manually.
- Show data states with the shared blocks, not ad-hoc markup: `LoadingState` (flat placeholder bars, never a spinner), `EmptyState` (title, one sentence, the one helping action), `ErrorState` (what failed, retry), and `SaveStatus` for inline saving (saved at HH:MM / saving / failed with retry). Route-level errors are caught by `RouteErrorBoundary`.
- Do not use `console.error` in production code paths.

### Map (MapLibre)

- All map sources are registered once on map init; data is updated via `source.setData()`.
- Source naming: `"project-routes"` (LineString), `"project-points"` (Point). Layer naming: `"project-routes-line"`, `"project-points-circle"`.
- All GeoJSON uses **EPSG:4326**. Feature properties are the only channel for per-feature metadata in click/hover handlers (MapLibre serialises them to plain JSON).
- Do not store extra state in MapLibre feature properties beyond what's needed for rendering and popups.

### Generated files — do not edit manually

`src/shared/api/types.gen.ts` and `src/shared/api/client.gen.ts` are auto-generated from the backend OpenAPI schema. **Never edit them by hand.** After changing the backend schema, regenerate:

```bash
# Backend must be running at http://localhost:8000
make gen-api
```

### Project field sync rule

**Whenever a project field is added, renamed, or removed** (in the SQLAlchemy model, Pydantic schema, or `ProjectSchema`), all of the following files must be updated in the same change:

| File | What to update |
|---|---|
| `features/projects/ProjectEdit.tsx` | `ProjectEditFormValues` type, `createInitialValues()`, form field in the correct group |
| `features/projects/ProjectDetail.tsx` | `createUpdatePayload()` |
| `shared/api/queries.ts` | `ProjectUpdatePayload` type |
| `dashboard_backend/schemas/projects/project_update_schema.py` | `ProjectUpdate` Pydantic schema |

### Code quality (frontend)

Before committing, run:

```bash
npm run build       # TypeScript check + production build
npm run lint        # ESLint
npm run test        # Vitest unit/integration tests
```

- Apply `useMemo`/`useCallback` for expensive computations and to stabilise references passed as deps.

