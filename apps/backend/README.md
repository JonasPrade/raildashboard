# Schienendashboard Backend

The Schienendashboard project aggregates nationwide railway infrastructure and project information. This repository contains the FastAPI backend together with the database schema and import utilities that ingest project and infrastructure data from sources such as ERA RINF.

## Key Features
- **FastAPI REST API:** Exposes endpoints for projects, infrastructure objects, and routing information under `/api/v1`.
- **Routing microservice integration:** Computes rail routes via a dedicated microservice, caches the geometry in PostGIS, and
  exposes CRUD-style APIs for reuse.
- **PostgreSQL/PostGIS storage:** Persists geometries and metadata for railway infrastructure in a spatial database.
- **Import and ETL tooling:** Scripts under `scripts/` assist with loading external datasets, e.g. ERA RINF XML or legacy databases.
- **Modular architecture:** Clear separation of API, database models, CRUD layer, and schemas simplifies maintenance and feature work.

## Project Structure
```
.
├── main.py                     # FastAPI application and router registration
├── dashboard_backend/
│   ├── api/                    # Routers, endpoints, and response models
│   ├── core/                   # Configuration (environment variables, settings)
│   ├── crud/                   # Database access layer
│   ├── models/                 # SQLAlchemy models
│   ├── routing/                # Routing-related services
│   └── schemas/                # Pydantic schemas for requests/responses
├── scripts/                    # Data imports and generators
├── alembic/                    # Database migrations
├── docs/                       # Project and domain documentation
└── tests/                      # Pytest suites
```
See `docs/architecture.md` (repo root) for architectural background and `docs/roadmap.md` (repo root) for the project roadmap. Backend-specific implementation details remain in `docs/` (this directory).

## Prerequisites
- Python 3.11 (or newer)
- PostgreSQL with the PostGIS extension
- `.env` file in the repository root (copy from `.env.example` in repo root)
- `libmagic` system library — required by `python-magic` for MIME byte-sniffing on file uploads:
  - **Debian/Ubuntu:** `sudo apt-get install libmagic1`
  - **macOS:** `brew install libmagic`
  - **Docker:** installed automatically via the `Dockerfile`

## Installation
1. Clone the repository and change into the project directory.
2. Create and activate a virtual environment (`python -m venv .venv && source .venv/bin/activate`).
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

## Configuration
Application settings are read via Pydantic Settings from a `.env` file in the **repository root** (not in this directory). Important variables include:

| Variable        | Description                                                      |
|-----------------|------------------------------------------------------------------|
| `DATABASE_URL`  | PostgreSQL connection string pointing to the PostGIS database    |
| `SESSION_SECRET_KEY` | Required. HMAC signing key for httpOnly session cookies. Generate: `python -c "import secrets; print(secrets.token_hex(32))"` |
| `RINF_API_URL`  | Optional: Base URL of the ERA RINF API                           |
| `RINF_USERNAME` | Optional: Username for ERA RINF                                  |
| `RINF_PASSWORD` | Optional: Password for ERA RINF                                  |
| `ROUTING_BASE_URL` | Base URL of the routing microservice (e.g. GraphHopper)          |
| `ROUTING_TIMEOUT_SECONDS` | Optional: request timeout for the routing client (default `20`) |
| `GRAPH_VERSION` | Identifier for the routing graph build used for caching           |
| `ENVIRONMENT`   | Optional: selects alternative `.env` files (e.g. `.env.test`)    |
| `OSM_PBF_DIR`   | Optional: directory containing `<COUNTRY>.osm.pbf` extracts for offline OSM imports |
| `USE_GEOMETRY`  | Optional: set to `0` to skip geometry creation during OSM offline imports |
| `CELERY_BROKER_URL` | Redis broker URL. Dev default (docker-compose.dev.yml): `redis://:devpassword@localhost:6379/0` |
| `CELERY_RESULT_BACKEND` | Redis result backend URL. Dev default: `redis://:devpassword@localhost:6379/0` |

## Database Migrations
Alembic revisions live in `alembic/versions`. Apply schema changes with:
```bash
alembic upgrade head
```
During development, create new revisions via `alembic revision --autogenerate -m "Description"`.

## Running the Application
After configuring the environment, start the development server with:
```bash
uvicorn main:app --reload
```
Interactive API documentation is available at `http://localhost:8000/docs`.

## Docker

The backend ships with a multi-stage `Dockerfile` (`apps/backend/Dockerfile`):

- **Builder stage** — installs Python dependencies into `/venv` using `python:3.12-slim`.
- **Runtime stage** — copies only the venv and application source; runs as a non-root user.

On container start, `docker-entrypoint.sh` waits for the database to be ready, optionally runs `alembic upgrade head`, then `exec`s the command (Dockerfile `CMD` = uvicorn by default, or whatever the compose `command:` overrides it with). Set `SKIP_MIGRATIONS=1` to skip the Alembic step — the production `worker` service uses this so only `backend` migrates the DB (otherwise both race on the same migration and one crashes with `psycopg2.errors.UniqueViolation` on `pg_class_relname_nsp_index`). All environment variables are passed via `compose.yaml` / `.env` — no `.env` file is baked into the image. The image sets `PYTHONPATH=/app`, so the maintenance scripts run as `docker compose exec backend python scripts/<name>.py` (on the server from `/srv/raildashboard`, see `DEPLOY.md` → „Wartungsskripte im Container“); the `scripts-check` stage of the Dockerfile (`check_scripts.py`, part of `make test`) loads every `scripts/*.py` in the runtime image. If the database is already on a revision this code does not know (a rollback after a migration), `scripts/db_ahead.py` makes the entrypoint skip the migration instead of failing. The pre-migration database dump is taken by the one-shot `backup` service in `compose.yaml` before the backend starts; the deploy gate is `GET /healthz` (see `DEPLOY.md`).

Use `make docker-prod-up` / `make docker-prod-down` from the repository root to manage the production stack. See [`docs/production_setup.md`](../../docs/production_setup.md) for the full deployment guide.

## Planning-state dates (date precision)

Planning-state dates carry a `date_precision` (EXACT, MONTH, YEAR, NOT_BEFORE, ASSUMED); the stored date is only the sort value and every display goes through `dashboard_backend/services/date_precision.py` (`date_text`). `project_progress` caches the forecast's Baubeginn and Inbetriebnahme with their precision for the list views and `list_projects`. Fill the cache for all projects once after migration `20261022004` (and whenever the lists look stale):

```bash
make refresh-progress-dates            # local checkout, project venv
make docker-refresh-progress-dates     # local checkout, running backend container
# on the server there is no Makefile:
cd /srv/raildashboard && docker compose exec backend python scripts/refresh_progress_dates.py
```

Details: `docs/features/feature-project-progress.md` → „Datumsqualifikation“.

## Authentication API

Session-based login using a signed `httpOnly` cookie (no credentials stored on the client).

| Endpoint | Auth required | Description |
|---|---|---|
| `POST /api/v1/auth/session` | No | Validate `{ username, password }`, set signed `session` cookie (7-day expiry) |
| `DELETE /api/v1/auth/session` | Session cookie | Clear the session cookie (logout) |
| `GET /api/v1/users/me` | Session cookie or Basic Auth | Return the current user; used for session restore on page load |

The cookie is `httpOnly` (JS-inaccessible), `SameSite=Strict` (CSRF-safe), and `Secure` when `ENVIRONMENT=production`. Token signing uses HMAC-SHA256 with `SESSION_SECRET_KEY`. Implementation lives in `core/security.py` (`create_session_token`, `verify_session_token`, `require_session`, `require_auth`) and `api/v1/endpoints/auth.py`.

### Personal API keys (Bearer)

Scripts and AI assistants authenticate with `Authorization: Bearer rdb_<prefix>_<secret>`.
`require_auth()` / `require_permission()` check a bearer key first, then the cookie, then
Basic. A key acts as its owner, narrowed to the key's `scopes` — **without** the admin
bypass, so a read-only admin key really is read-only. Only the SHA-256 hash of the secret is
stored (table `api_keys`, migration `20261007001`); every key expires after 90 days.
`last_used_at` is written at most once a minute. Token logic: `core/api_keys.py`, DB access:
`crud/api_keys.py`.

| Endpoint | Auth | Description |
|---|---|---|
| `GET /api/v1/api-keys/` | Cookie or Basic | Own keys (metadata only) |
| `POST /api/v1/api-keys/` | Cookie or Basic + `mcp.access` | Create `{ name, scopes }` → token returned **once** |
| `DELETE /api/v1/api-keys/{id}` | Cookie or Basic | Revoke own key (others' with `user.manage`) |
| `GET /api/v1/api-keys/all` | Cookie or Basic + `user.manage` | Every user's keys |

A bearer key on these endpoints gets `403` — a key cannot mint or revoke keys.

### MCP endpoint (`/mcp`)

`dashboard_backend/mcp/` mounts an MCP server (SDK `mcp`, `MCPServer`) at `/mcp` —
Streamable HTTP, stateless, JSON responses, disabled with `MCP_ENABLED=false`. Only bearer
keys holding `mcp.access` get in (admin-only for now); tools call the CRUD layer directly
and check the key's capabilities before writing. Tools: `list_project_groups`, `list_projects` (named filters plus a generic `filters` list), `list_project_filters` (catalog of filterable fields),
`get_project`, `get_project_progress`, `list_project_finves`, `list_finves`, `get_finve`
(free FinVe search by number, name or Bedarfsplan number), `list_gvfg_programs`,
`list_gvfg_entries`, `get_gvfg_entry` (with the key's history across editions),
`list_project_gvfg` (GVFG-Bundesprogramm), `get_project_texts`,
`list_text_types`, `list_text_categories`, `list_todos`, `list_todo_tags`, `search_operational_points`, `get_project_geometry`,
`list_data_gaps`, `check_geometry` (data maintenance across many projects), `list_skills`,
`get_skill` (skills from `.claude/skills` marked `metadata: mcp: true`; the image carries
them as `/app/skills` via the named build context `skills`) (read)
and `create_project`, `create_project_group`, `compute_project_length`, `update_project`, `set_project_groups`,
`add_progress_observation`,
`delete_progress_observation`, `set_phase_override`, `set_project_lifecycle` (AKTIV/PAUSIERT/ABGEBROCHEN,
reason required for the latter two), `update_progress_tracks` (Planfeststellung and parliamentary
track), `upsert_project_text`, `create_todo`,
`update_todo`, `update_todo_tag`, `add_todo_comment`, `route_project_geometry` (GraphHopper route, preview or apply),
`edit_project_geometry` (draw lines/points, add operational points, delete features),
`show_geometry_review` / `geometry_propose` / `geometry_apply` (MCP App "Geometrie-Prüfung":
map + findings view rendered by Claude Web/Desktop from `ui://raildashboard/geometry-review.html`
(`mcp/apps/geometry_review.html`); proposals live 15 min in `mcp_geometry_proposals` and are
written only when the user clicks "Übernehmen", see `docs/features/feature-mcp-app-geometrie.md`),
`assign_gvfg_entry` (needs `assignment.manage`: replace a GVFG Vorhaben's projects, optionally
in every edition), `update_finve_projects` (needs `finve.edit`: add/remove a FinVe's permanent
project links, logged per project and with the planning state recomputed),
`set_sammel_finve_year_projects` (needs `finve.edit`: set a Sammel-FinVe's projects for one
Haushalt year, logged as `sammel_finve_years`), `resolve_haushalt_unmatched_row` (needs
`haushalt.import`) (write; Haushalt follow-up reads: `list_haushalt_years`,
`list_haushalt_finves`, `suggest_haushalt_finve_projects`, `list_haushalt_unmatched_rows`),
and `merge_projects` (destructive, needs `project.merge`: merge a duplicate into another
project, preview by default, `apply=true` deletes the duplicate and leaves a `project_redirect`;
same logic as `POST /api/v1/projects/merge`, see `docs/features/feature-project-merge.md`).
Added 2026-10-31 (see `feature-mcp-server.md` → „Ausbau 2026-10-31“): constituencies and members
of parliament (`list_politicians`, `get_politician`, `list_constituencies`, `get_constituency`,
`get_project_constituencies`, read-only), change history (`get_project_changelog`,
`get_project_text_changelog`, `get_todo` with `history`) and `revert_project_change` (shared
with the REST revert in `services/changelog_revert.py`), press reports (`list_media_reports`,
`add_media_report`, `update_media_report`, `delete_media_report`, `progress.edit`), and
maintenance tools (`list_projects(archived=…)`, `delete_project_text`, `update_project_group`,
`get_project_group_timeline`, `list_project_documents`, `set_track_document`,
`recompute_project_progress`, `list_progress_conflicts`, `list_sammel_finve_phases`,
`set_sammel_finve_phase`, `get_system_status` with `settings.manage`). Text attachments are read with `read_text_attachment` (PDF/Word text) and `get_text_attachment_image` (#338).
The routing tool uses the same `RouteService` as `/routes/calculate`, injected per request
like the DB session. Claude Code config:

```json
{ "mcpServers": { "raildashboard": { "type": "http", "url": "https://<host>/mcp",
  "headers": { "Authorization": "Bearer rdb_..." } } } }
```

See `docs/features/feature-mcp-server.md`.

## App settings

```
GET   /api/v1/settings/     # public
PATCH /api/v1/settings/     # capability: settings.manage
```

Singleton row `app_settings` (id 1, created on first read). Fields:

| Field | Meaning |
|---|---|
| `map_group_mode` | `preconfigured` (pre-select the groups marked `is_default_selected`) or `all` |
| `impressum_url`, `datenschutz_url` | Optional external page (http/https only, max. 500 chars). Set → the footer link and `/impressum` / `/datenschutz` go there |
| `impressum_markdown`, `datenschutz_markdown` | Optional Markdown, rendered on `/impressum` / `/datenschutz` when no URL is set |

`PATCH` is partial: only the fields sent change; `""` or `null` clears a legal-page field
(migration `20261021004`). Maintained in the admin UI on `/admin` → card „Impressum und
Datenschutz“; see `docs/features/feature-idt-design.md` → „Impressum und Datenschutz (W8)“.

## Celery Worker

Long-running tasks (PDF parsing, route computation) run asynchronously via Celery with Redis as broker and result backend.

### Environment variables

| Variable | Default | Description |
|---|---|---|
| `CELERY_BROKER_URL` | `redis://:devpassword@localhost:6379/0` | Redis broker URL (dev Docker Redis requires password) |
| `CELERY_RESULT_BACKEND` | `redis://:devpassword@localhost:6379/0` | Redis result backend URL |

### Dev — start worker locally

Redis must be running first (included in the dev Docker stack):

```bash
make docker-dev-up   # starts DB + Redis
make celery-worker   # starts worker in the foreground
```

### Prod — worker container

The production `compose.yaml` includes a dedicated `worker` service that reuses the backend image but overrides the default `CMD` with the Celery command (`command: celery -A dashboard_backend.celery_app worker --loglevel=info`). The entrypoint sees `SKIP_MIGRATIONS=1` and skips `alembic upgrade head`, then `exec`s the celery process. `depends_on.backend.condition: service_started` keeps the worker out of the migration race window. It starts automatically with `make docker-prod-up`.

View worker logs:
```bash
make docker-worker-logs
```

### Scheduled routine jobs — `scheduler` container

A second service on the backend image, `scheduler`, runs Celery Beat
(`command: celery -A dashboard_backend.celery_app beat --loglevel=info`, `SKIP_MIGRATIONS=1`)
and queues the routine jobs that the worker executes (`docs/features/feature-routine-abrufe.md`):

| Job | Europe/Berlin | Task | Run record |
|---|---|---|---|
| EBA approval procedures from beteiligung.bund.de, change log | daily 02:10 | `tasks.eba.refresh_eba` | `routine_job_run` (`job = eba`) |
| DB-Bauportal fetch + recompute of projects whose confirmed entry changed its status | daily 02:40 | `tasks.bauportal.refresh_bauportal` | `routine_job_run` (`job = bauportal`) |
| Members of parliament (abgeordnetenwatch) | Mondays 02:50 | `tasks.parliament.refresh_parliament_data` | `parliament_import_run` |
| Recompute the planning state of every project | daily 03:10, after every deploy and after input changes | `tasks.progress.recompute_all_progress_task` | `routine_job_run` (`job = progress_recompute`) |

- **Timetable:** `dashboard_backend/schedule.py` — the only source for the Beat schedule,
  its test and the `/admin/system` block. Beat queues small wrapper tasks
  (`tasks/routine.py`) that check `ROUTINE_JOBS_ENABLED` and the job lock first.
- **Lock:** `services/job_lock.py`, Redis `SET NX EX` under `routine-lock:<job>` (TTL = task
  time limit). The buttons (`POST /import/bauportal/fetch`, `/parliament/import`,
  `/admin/progress-recompute`, `/eba/fetch`) answer `409` „Läuft bereits seit …“ while it is held; a
  scheduled run that finds it is recorded as `skipped` in `routine_job_run`.
- **Retries:** network errors (httpx transport errors, 5xx, `TransientFetchError`) up to three
  times after 1, 4 and 16 minutes; data errors fail at once. The recompute is not retried.
- **Status:** `GET /api/v1/system/routine-jobs` (`settings.manage`). Not part of `/healthz`.
- **Switch:** `ROUTINE_JOBS_ENABLED=false` leaves the Beat schedule empty (the test suite
  sets it). Locally: `.venv/bin/celery -A dashboard_backend.celery_app beat` next to the worker.

### Task status polling

After starting a task the API returns a `task_id`. The frontend polls:

```
GET /api/v1/tasks/{task_id}
```

Response: `{ task_id, status, result, error, hint }` — `status` is one of `PENDING`, `STARTED`, `SUCCESS`, `FAILURE`.
Both endpoints require a logged-in user.

`hint` says what the status cannot: Celery answers `PENDING` both for "queued, starting in a
moment" and for "no worker is running" — the second leaves an import spinning forever. While a job
is pending the endpoint therefore consults the worker health (see below) and returns the reason plus
the command to check it; on `FAILURE` it returns the exception class, its message and the file/line
it was raised in, so the worker log can be searched straight away.

### Worker health

```
GET /api/v1/tasks/workers[?refresh=true]     # capability: settings.manage
```

Broker reachability, every worker that answers a broadcast ping (with what it is working on and its
concurrency), and the Redis queue length. Backed by `services/worker_health.py`: every probe carries
a timeout and turns a failure into a value, so the check never hangs and never raises; the broker URL
is returned without its credentials. Results are cached for 5 s (the task polling shares that cache);
`refresh=true` forces a fresh probe. The admin UI renders it at `/admin/system` —
see `docs/features/feature-worker-status.md`.

```
GET /api/v1/system/routing                   # capability: settings.manage
```

One bounded `GET <ROUTING_BASE_URL>/health` against GraphHopper (`services/routing_health.py`): status
`ok` / `error` (non-200) / `unreachable`, response time, and a German message naming the next step.
Never raises; shown on `/admin/system` next to the worker check.

### Tests

Tests use `CELERY_BROKER_URL=memory://` and `CELERY_RESULT_BACKEND=cache+memory://` (set in `tests/conftest.py`) combined with `task_always_eager=True` — tasks run synchronously in-process; no Redis instance required.

## Aufgaben / To-Dos

User-facing task list (Aufgaben), **distinct from the Celery `/tasks/{task_id}` job-status endpoints above** — to avoid the namespace clash this feature uses `todo` throughout the code/URL layer (route prefix `/api/v1/todos`).

| Endpoint | Auth | Description |
|---|---|---|
| `GET /api/v1/todos/` | Logged-in | List tasks; filters `status`, `priority`, `assignee_id`, `project_id`, `created_by_id`, `include_done`, `tag`, `q` (text search) |
| `GET /api/v1/todos/tags` | Logged-in | All tags with task count |
| `PATCH /api/v1/todos/tags/{id}` | `todo.edit` | Rename / describe a tag (409 if the name is taken) |
| `DELETE /api/v1/todos/tags/{id}` | `todo.delete` | Remove a tag from all tasks and delete it |
| `GET /api/v1/todos/{id}` | Logged-in | Single task |
| `GET /api/v1/todos/{id}/history` | Logged-in | Change history, newest first |
| `POST /api/v1/todos/` | `todo.create` | Create |
| `PATCH /api/v1/todos/{id}` | `todo.edit` | Partial update incl. `assignee_ids`, `tags`, `clear_due_date`, `clear_project` |
| `DELETE /api/v1/todos/{id}` | `todo.delete` | Delete |
| `GET /api/v1/users/options` | Logged-in | Minimal `{id, username}` list for the assignee picker |

A task optionally links to one project (`project_id`, `ON DELETE SET NULL`) or is a free note, and assigns to multiple users via the `todo_assignee` m:n table. Status `OPEN`/`IN_PROGRESS`/`DONE` (DONE stamps `completed_at`), priority `LOW`/`MEDIUM`/`HIGH`, optional `due_date`. Tags (`todo_tag`, m:n via `todo_tag_link`) are written as names — unknown ones are created, matching is case-insensitive; `@LLM` marks work for the LLM via MCP, `@Jonas` a part Jonas does first. Rename/delete of a tag is logged on every affected task. Every create/update/delete is logged in `todo_change_log` / `todo_change_log_entry`. The `todo.*` capabilities ship with the editor system role. See `docs/features/feature-tasks.md`.

## Shared PDF text extraction

`services/document_ocr.py` is stage 1 of every PDF importer: `extract_document_text(pdf_bytes, …)`
returns an `OcrResult(text, pages, model, status, images)` — Mistral OCR when `OCR_API_KEY` is set,
pymupdf otherwise. Credentials and model come from `settings`, so callers pass only the bytes and an
optional page range. `OcrResult.tables` carries the markdown of each recognised table per page, which
is what lets a table source read the grid rather than the prose. VIB reads through it;
the Haushalt import can run it alongside or instead of pdfplumber (`HAUSHALT_EXTRACTION`).

Draft models keep that outcome via `models/mixins.py::OcrSourceMixin` (`ocr_raw_text`, `ocr_status`,
`ocr_model`) — currently `vib_draft_report` and `haushalts_parse_result`.

## Haushaltsberichte Import

Yearly import of Annex VWIB Part B (federal budget) as PDF. Requires `pdfplumber` (already in `requirements.txt`).

The parser runs three stages (see `docs/features/feature-pdf-import-unification.md`):

1. **Text** — pdfplumber per page: table rows plus page text, or the shared OCR stage.
   `HAUSHALT_EXTRACTION` picks: `pdfplumber` (default, no OCR call), `compare` (both run,
   pdfplumber supplies the values and the row/value diff is recorded on the run) or `ocr` (OCR
   supplies the values, pdfplumber is the fallback). Both paths hand stage 2 the same rows of
   cells — pdfplumber from the ruling grid, OCR from its HTML tables via
   `tasks/haushalt_markdown.py` — so the comparison measures the text recognition and nothing else.
   (HTML, not markdown: a record spans several printed lines inside one table row and markdown
   cannot express a line break inside a cell.) pdfplumber additionally keeps the lines the report
   printed inside each row (`ExtractedPage.row_lines`), which is what ties a Kap./Titel value to the
   Titel it is printed beside — see *Mittelherkunft* in
   `docs/features/feature-haushalt-import.md`. If OCR fails or finds no rows, pdfplumber carries the
   import and the failure is recorded. **Keep the default:** the comparison against the real API
   (2026-09-10) found 34 of 141 rows missing and 79 differing values — see
   `docs/features/feature-pdf-import-unification.md`.
2. **Segmentation** — Part B contains five tables (`Tabelle 1 - Bedarfsplanmaßnahmen`,
   `Tabelle 2 - Lärmsanierung`, ERTMS, Kleine und Mittlere Maßnahmen, InvKG). All of them are
   imported, each as its own section with its own column map; the sections found, their page ranges
   and row counts come back in the parse result (`sections`). Pages without horizontal rules (the
   ERTMS table) have their rows rebuilt from the text lines first — see *Row reconstruction* below.
3. **Column mapping** — `tasks/haushalt_columns.py` maps the table's own header onto the 16 canonical
   fields once per document, then every value is transferred deterministically through that map.
   No number passes through a model. Detection order: deterministic header match → one LLM call with
   the header texts only → the fixed 2026 layout. The result is stored per run in
   `haushalts_parse_result.column_map_json` / `column_map_source` and shown in the review UI.

### Import workflow

1. **Upload PDF** — `POST /api/v1/import/haushalt/parse` (multipart: `pdf`, `year`) → returns `task_id`
2. **Poll task** — `GET /api/v1/tasks/{task_id}` until `status == "SUCCESS"`; result contains `parse_result_id`
3. **Review** — `GET /api/v1/import/haushalt/parse-result/{id}` returns full parse result (rows classified as `new` / `update` / `unmatched`). Each row includes pre-populated `project_ids` from existing `FinveToProject` associations.
4. **Confirm** — `POST /api/v1/import/haushalt/confirm` — transactionally writes Finve, Budget, BudgetTitelEntry; syncs `FinveToProject` for both `new` and `update` rows (bidirectional add/remove); 409 Conflict on double-import
5. **Unmatched rows** — `GET /api/v1/import/haushalt/unmatched?resolved=false`; resolve with `PATCH /api/v1/import/haushalt/unmatched/{id}`. Rows without a FinVe number (e.g. early-planning projects like `B0134 L 06`) are automatically placed here.

### Inspecting a parse run

```
make list-parse-results               # which runs exist
make summarise-parse-result ID=3      # how run 3 read the PDF
make dump-parse-result ID=3           # the full result_json (megabytes)
```

The summary prints the text source, the column mapping, one line per table of Teil B with its page
range and row count, the rows by status and table, how many measures were identified by key instead
of a FinVe number, and — in `compare` mode — the OCR comparison. That is the fastest way to review
an import without clicking through the review UI.

### Comparing the two extraction paths

```
cd apps/backend
OCR_API_KEY=… .venv/bin/python scripts/compare_haushalt_extraction.py EP12_Teil_B.pdf 2027
```

Exit code 0 means both paths found the same rows with the same values — the condition for setting
`HAUSHALT_EXTRACTION=ocr`. Exit code 1 lists every differing row and field. The script refuses to
run without a working OCR key rather than reporting a comparison against the pymupdf fallback,
which recognises no table structure.

### Row identity without a FinVe number

Only the Bedarfsplan table prints a FinVe number, which stays the primary key of `finve`. The other
tables identify their measures by a string, stored in the new `finve.finve_key` (migration
`20260908002`) and built in `tasks/haushalt_keys.py`:

| First column in the PDF | Key |
|---|---|
| `YYY SV 52/2017` | `t2:SV 52/2017` |
| `YYY` + FinVe column `F08Q0770` | `t3:F08Q0770` |
| `YYY F 03 E 0793` | `t4:F 03 E 0793` |
| `B0094 5/ Nr.1 F 21/S 0555` | `t5:B0094` |
| `YYY` with no designation | slug of the measure name plus its starting year |

Those rows get their `finve.id` from the database, carry `temporary_finve_number = true`, and
`upsert_finve` matches them on `finve_key` in the next report year. `ProposedBudget.fin_ve` is
therefore empty in the parse result and filled in on confirm from the Finve row.

### Row reconstruction on pages without rules

`_page_table_rows()` falls back to a text-line extraction when a page's first column runs to
hundreds of characters — the symptom of pdfplumber collapsing a whole section into one cell because
the page prints no horizontal rules (the ERTMS pages, and one page of the KMM table).
`_regroup_text_rows()` then joins the lines of each column back together between identifier lines,
reproducing the same multi-line cells the ruling-line extraction gives. The column grid is shifted
one point right (`_COLUMN_EDGE_SHIFT`) because the report right-aligns its cells and a "–"
placeholder overhangs its rule — without the shift `33.186` reads as `- 33.186`, i.e. -33186.

### PDF format notes (2026+)

The 2026/2027 PDFs share a pdfplumber layout that differs from prior years:
- First three columns (Lfd.Nr., FinVe, Bedarfsplan) are merged into one cell, e.g. `B0080 275 N19` — parsed by `_parse_combined_id_cell()`
- Kap./Titel sub-entries and nachrichtlich entries are embedded as multi-line cells in the main row — extracted by `_extract_inline_titel_entries()` / `_extract_nachrichtlich_entries()`
- Some entries carry a `(alt)` suffix on the Kapitel number (e.g. `Kap. 1202 (alt)`) — handled by the extended `_KAP_TITEL_RE` regex
- Projects in early planning phase have no FinVe number (`B0134 L 06`) — automatically classified as unmatched
- Heading, unit (`Jahr | €1.000 | %`) and column-number rows repeat on every page — recognised by `haushalt_columns.is_header_row()` and skipped
- The closing `TABELLENSUMMEN` row is a totals line, not a FinVe row
- Column headings shift between report years (`Vorhalten für 2027 ff.` → `Vorbehalten für 2028 ff.`) — handled by the column mapping, not by new per-year indices

All import endpoints require role `editor` or `admin`.

### Auto-suggestion matching

During parsing, new FinVes (not yet in DB) are automatically matched against all projects using fuzzy name similarity (`tasks/finve_matching.py`):
- Normalises both names (lowercase, strip ABS/NBS prefixes, punctuation → spaces)
- Scores with `difflib.SequenceMatcher` (60%) + token overlap (40%), threshold 0.45
- Top 3 matches stored as `suggested_project_ids`; pre-populated into `project_ids` for the review UI

### FinVe data in project detail

```
GET /api/v1/projects/{project_id}/finves
```

Returns all FinVes linked to a project with their full budget history including per-Haushaltstiteln breakdown (`BudgetTitelEntry`). Eager-loads `budgets → titel_entries` with `selectinload` and `titel` with `joinedload`. The two collection hops deliberately use `selectinload`: joining both multiplies the result into finve × budget × titel-entry rows with every parent column repeated. No authentication required beyond the standard project read access.

### FinVe overview endpoint

```
GET /api/v1/finves/
```

Returns all FinVes with full budget history and linked projects. Requires any authenticated role (viewer/editor/admin). Response includes: `id`, `name`, `starting_year`, `cost_estimate_original`, `is_sammel_finve`, `temporary_finve_number`, `project_count`, `project_names`, `projects` (list of `{id, name}`), `budgets` (full `BudgetSummarySchema` with `titel_entries`). Implemented in `crud/finves.py`.

### SV-FinVe year-scoped project tracking

`finve_to_project` now has a `haushalt_year` column (migration `20260310001`):

| Value | Meaning |
|---|---|
| `NULL` | Permanent link — used for regular FinVes |
| `<year>` | Year-scoped link — used for Sammelfinanzierungsvereinbarungen |

Two partial unique indexes enforce uniqueness separately for permanent and year-scoped rows. During `POST /confirm`, SV-FinVes only sync the current import year's rows (preserving historical membership); regular FinVes sync the `NULL`-year rows as before. Deleting a confirmed parse result also removes its year-scoped `FinveToProject` rows.

### Parse-run provenance (migration `20260908001`)

`haushalts_parse_result` additionally stores what a run read and how: `ocr_raw_text` / `ocr_status` /
`ocr_model` (the document text, from `OcrSourceMixin`) and `column_map_json` / `column_map_source`
(the column layout the values were transferred through).

### New models (migration `20260306001`)

| Table | Description |
|---|---|
| `haushalt_titel` | Lookup table for Haushaltskapitel/Titel |
| `budget_titel_entry` | Per-titel breakdown per Budget row |
| `haushalts_parse_result` | Persisted raw PDF parser output |
| `finve_change_log` / `finve_change_log_entry` | Finve change history |
| `budget_change_log` / `budget_change_log_entry` | Budget change history |
| `unmatched_budget_row` | Unresolved PDF rows |

### Project group membership

`ProjectSchema` now includes a `project_groups` list of lightweight refs (`ProjectGroupRef`: id, name, short_name, color). Editors and admins can update a project's group membership via the standard PATCH endpoint:

```
PATCH /api/v1/projects/{project_id}
Body: { "project_group_ids": [1, 3] }
```

When `project_group_ids` is present in the payload, `update_project()` (CRUD layer) replaces the many-to-many `project_to_project_group` rows atomically. Omitting the field leaves existing group assignments unchanged. Requires `editor` or `admin` role.

### Project lists: pick the narrowest route

`ProjectSchema` contains `geojson_representation`, which dominates the payload of any
project list. Three routes serve different needs — use the narrowest one that fits:

```
GET /api/v1/projects/                      # full ProjectSchema for every project
GET /api/v1/projects/options               # id, name, project_number, superior_project_id
GET /api/v1/projects/{project_id}/subprojects   # full ProjectSchema, direct children only
```

`/options` (`ProjectOptionSchema`, mirroring `GET /users/options`) backs every picker and
dropdown; `/subprojects` backs the project detail page, which renders the children on a map
and therefore needs their geometry — but only theirs. Both exclude drafts. Reach for
`GET /` only when the whole corpus is genuinely rendered.

> Route order matters: `/options` and `/drafts` are declared before `/{project_id}` in
> `api/v1/endpoints/projects.py`, otherwise FastAPI captures them as a project id.

### Project groups: slim list + simplified geometries

```
GET /api/v1/project_groups/                         # groups + ProjectListItem[] (no geometry)
GET /api/v1/project_groups/{group_id}               # one group, same shape
GET /api/v1/project_groups/{group_id}/geometries?only_superior=true
GET /api/v1/project_groups/{group_id}/timeline?only_superior=true
```

The list embeds `ProjectListItem` (id, name, number, parent, description, length and
`active_features` — the names of the boolean properties that are true — plus
`headline_phase` / `lifecycle_status` from the stored `project_progress` row, `null`
without a row or when the phase is unknown); the CRUD query
uses `load_only(..., raiseload=True)`, so geometry is never loaded on that path. The
progress rows come in with one bulk `selectinload(Project.progress)`; the list only reads
the cached derivation output and never triggers the lazy resync.
`/geometries` returns `{project_id: FeatureCollection}` for the map overview: one
MultiLineString (simplified, 0.0002° ≈ 20 m) and one MultiPoint per project,
coordinates rounded to ~1 m (`services/geometry_simplify.py`, memoised per process by
source hash). With `only_superior=true` subprojects are skipped — their geometry is
already part of their parent's. The exact geometry stays on `GET /projects/{id}`.

`/timeline` feeds the "Zeitstrahl" view: per project the dated milestones (phase starts,
Planfeststellung, parliamentary involvement) with source and certainty (`CONCRETE` or
`EVIDENCE` = "spätestens seit"). Only projects with at least one concrete date are listed
(`without_dates_count` counts the rest); BVWP estimates are never used. A superior pools its
subtree. Inputs are bulk-loaded (`crud/projects/progress_timeline.py`), the assembly is the
pure `services/progress_timeline.py`; concrete dates share the forecast's precedence via
`progress_forecast.concrete_milestone_dates`. See `docs/features/feature-project-timeline.md`.

All four send a content-hash `ETag` with `Cache-Control: no-cache` and answer
`If-None-Match` with `304` (`core/http_cache.py`). The app compresses responses ≥ 1 KB
with `GZipMiddleware` (`main.py`) when the client sends `Accept-Encoding: gzip`.
See `docs/features/feature-slim-project-groups.md`.

### BVWP assessment data

```
GET /api/v1/projects/{project_id}/bvwp
```

Returns the full BVWP assessment record for a project (`BvwpProjectDataSchema`, ~200 optional fields). Returns `404` if no BVWP data exists for that project — the frontend uses this to conditionally show the section. No authentication required. Implemented in `crud/projects/bvwp.py` + `schemas/projects/bvwp_schema.py`.

## Wahlkreise und Abgeordnete

Project geometries are intersected with the 299 Bundestag constituencies, and the members
of parliament responsible for those constituencies are attached to the result. Concept and
the decisions behind it: `docs/features/feature-abgeordnete.md`.

Two imports, because the two halves age at very different speeds.

**Constituency outlines** — once per election. Normally uploaded on the admin page
`/admin/abgeordnete` („Wahlkreisgeometrien importieren"): `POST
/api/v1/parliament/constituencies/import` (multipart: `geojson`, `election_year`, optional
`period_external_id`; capability `parliament.import`). The endpoint checks the file at once
(valid JSON, a FeatureCollection, features with a number and a geometry, coordinates in
degrees — a UTM-32 shapefile export is rejected with a hint to reproject), stages it in
`IMPORT_STAGING_DIR` and starts the Celery task `import_constituency_file`, which writes
the outlines into the current period (or the one given) and rebuilds
`project_to_constituency` right after. Upload limit 50 MB, the 2025 file is 2.5 MB.

The same import as a server-side script:

```bash
cd apps/backend
PYTHONPATH=. .venv/bin/python scripts/import_constituencies.py wkr2025.geojson \
    --period 161 --election-year 2025
```

The file comes from Die Bundeswahlleiterin (© GeoBasis-DE / BKG); if the original is
unreachable there is an open mirror at
`github.com/ZeitOnline/bundestagswahl-historische-wahlkreis-daten`
(`shapes_2025/wkr2025.geojson`). Upload and script accept both that file's `wkr_id`/`name`/`bl`
fields and the shapefile export's `WKR_NR`/`WKR_NAME`/`LAND_NAME`. It rebuilds
`project_to_constituency` afterwards unless `--skip-recompute` is given. Needs PostGIS.

**Members of parliament** — every Monday 02:50 from the `scheduler` and whenever needed by
hand, as the same Celery task (`POST /api/v1/parliament/import`, capability
`parliament.import`; `409` while a run is going): four paged endpoints of
the abgeordnetenwatch API v2 (CC0) for the period, the 299 constituencies, the 630 mandates
and the memberships of the transport and budget committees. The run is idempotent and
recorded as an Abrufstand (`parliament_import_run`, `triggered_by_user_id = NULL` for a
scheduled run, shown as „Zeitplan“), which the UI shows and flags as stale after 60 days.

Three rules the importer enforces, all of them earned the hard way:

- The constituency number lives only in the label of a mandate's `constituency`
  (`"14 - Rostock – Landkreis Rostock II (Bundestag …)"`) — cut before the first `" - "`.
- Faction labels contain soft hyphens (`\u00ad`); they are stripped on import.
- Only `mandate_won == "constituency"` is a direct mandate. `moved_up` is not. Where a
  mandate has several committee roles, the strongest wins (Vorsitz > Stellv. Vorsitz >
  Obfrau/Obmann > Sprecher/in > Mitglied > Stellv. Mitglied).

### Intersection

`services/constituency_matching.py` holds one statement per project: the project's GeoJSON
is split into line-ish and point geometries, the lines are merged with `ST_UnaryUnion` (an
aggregated parent geometry may carry the same section twice) and intersected with
`constituency.geom`; kilometres come from `ST_Length(…::geography)`. A point-only project
(a station) gets `length_km = 0` and is weighted by its share of the project's points
instead. The GiST index on `constituency.geom` carries the `&&` prefilter — measured 7 ms
for a line project spanning ten constituencies.

The recompute hangs off the existing geojson cascade in `crud/projects/projects.py`, so a
change to a subproject refreshes the parent too. `POST /api/v1/parliament/recompute-links`
rebuilds the whole portfolio; it is needed after a geometry import, not in daily operation.
On a non-PostgreSQL backend (the SQLite test suite) the recompute is a documented no-op.

### Endpoints

| Method | Path | Auth |
|---|---|---|
| `GET` | `/api/v1/projects/{id}/constituencies` | public |
| `GET` | `/api/v1/parliament/status` | public |
| `GET` | `/api/v1/parliament/politicians` (`query`, `committee`, `fraction`) | public |
| `GET` | `/api/v1/parliament/politicians/{mandate_id}` | public |
| `GET` | `/api/v1/parliament/constituencies` | public |
| `GET` | `/api/v1/parliament/constituencies/{id}` | public |
| `GET` | `/api/v1/parliament/constituencies/geojson` (`tolerance`) | public |
| `POST` | `/api/v1/parliament/import` | `parliament.import` |
| `POST` | `/api/v1/parliament/recompute-links` | `parliament.import` |

Reading is public like every other `GET` here — the assignment is public information about
officeholders from a CC0 source. `parliament.import` is in the capability catalogue but
seeded to **no** system role: `admin` holds it through the superadmin bypass, and any other
role is given it under `/admin/roles`.

## GVFG-Bundesprogramm Import

Reads the GVFG-Bundesprogramm PDF (BMV, Referat E 22) — the main part and, for editions that
ship it separately (2024–2028), the annex with the informational part. Spec:
`docs/features/feature-gvfg-import.md`.

- `services/gvfg_parser.py` — pdfplumber tables, columns by a fixed header vocabulary (an
  unknown column aborts), numbers placed by the header column positions and the height of
  the ∑/A/B/C line. Checks the "Summe über <Land>" lines and each ∑ line; differences are
  warnings for the review (the PDFs' own sum lines are not always complete).
- `tasks/gvfg.py` — Celery task `parse_gvfg_pdf_task`, stores a `GvfgParseResult` with
  project suggestions (`crud/gvfg.build_suggestions`).
- `POST /api/v1/import/gvfg/parse` → review in `/admin/gvfg-import` →
  `POST /api/v1/import/gvfg/parse-result/{id}/confirm` (`gvfg.import`). Reads:
  `GET /api/v1/gvfg/programs`, `/programs/{id}/entries`, `/projects/{id}/entries`.

## Verkehrsinvestitionsbericht (VIB) Import

**Preferred way in: MCP + skill** (`docs/features/feature-vib-import.md` → Phase 7). An
agent reads the report itself (skill `.claude/skills/vib-import/`) and writes it with the
MCP tools in `dashboard_backend/mcp/tools/vib.py` (DB layer `crud/vib_agent.py`, permission
`vib.import`). Entries written over MCP are unconfirmed (`vib_entry.confirmed = false`)
and only feed the planning state after `confirm_vib_report`; the upload below writes
confirmed entries and stays as the second way.

PFA rows → subprojects (Phase 8): `get_vib_entry` suggests a subproject per open PFA row
from the whole subtree below the entry's projects — previous year's confirmed row, then the
section number (`nr_pfa` "7.1" ↔ "Abschnitt 7" / "PF 15-16" in name or `project_number`),
then place names — with a reason and a strong/weak flag (`tasks/vib_matching.py`).
`apply_vib_pfa_suggestions` takes over the strong ones, `assign_vib_pfas` assigns many rows,
`create_vib_pfa_subprojects` creates draft subprojects (no geometry) for sections on request.

Yearly import of the Bundestag printed paper „Verkehrsinvestitionsbericht für das Berichtsjahr XXXX". Only **Section B** (Schienenwege der Eisenbahnen des Bundes) is imported; sections C and D are ignored.

### Import workflow

1. **Upload PDF** — `POST /api/v1/import/vib/parse` (multipart: `pdf`, `year`) → returns `task_id`
2. **Poll task** — `GET /api/v1/tasks/{task_id}` until `status == "SUCCESS"`
3. **Review** — `GET /api/v1/import/vib/parse-result/{task_id}` — returns all extracted `VibEntryProposed` objects with auto-matched `project_id` and `suggested_project_ids`
4. **Confirm** — `POST /api/v1/import/vib/confirm` — writes `VibReport` + `VibEntry` + `VibPfaEntry` rows; returns `{ report_id, entries_created, pfa_entries_created }`
5. **Project detail** — `GET /api/v1/projects/{id}/vib` — all VIB entries linked to a project, newest year first

All VIB import endpoints require role `editor` or `admin`.

### Extracted fields per entry

| Field | Source |
|---|---|
| `vib_section` | Heading regex (`B.4.x.x`) |
| `vib_name_raw` | TOC lookup (canonical name) |
| `category` | Section number: B.4.1=laufend, B.4.2=neu, B.4.3=potentiell |
| `planungsstand` | Label `Planungsstand:` in body text |
| `bauaktivitaeten` | Label `Bauaktivitäten [year]:` |
| `teilinbetriebnahmen` | Label `Teilinbetriebnahmen [year]:` |
| `verkehrliche_zielsetzung` | Label `Verkehrliche Zielsetzung` |
| `strecklaenge_km`, `gesamtkosten_mio_eur`, `entwurfsgeschwindigkeit` | Regex on `Projektkenndaten` block |
| `raw_text` | Full accumulated plain text (capped at 8 000 chars) |
| `pfa_entries` | `pdfplumber` table extraction |

### Review UI fields

In addition to the parsed data, the admin can set per entry:
- `project_id` — links the VIB entry to an existing project (auto-suggested via VDE-number + fuzzy name matching)
- `project_status` — `"Planung"` or `"Bau"` (user-assigned high-level status)
- `raw_text` — directly editable in the review card before confirming

### DB models (migration `20260313001`, `20260331001`)

| Table | Description |
|---|---|
| `vib_report` | One row per imported year (drucksache_nr, report_date) |
| `vib_entry` | One row per Vorhaben; FK → vib_report + project (nullable) |
| `vib_pfa_entry` | PFA table rows; FK → vib_entry |
| `vib_draft_report` | Temporary parse result stored before user confirmation |

### Auto-suggestion matching

`tasks/vib_matching.py` — VDE-number extraction (highest confidence) + fuzzy name matching (SequenceMatcher + token overlap, threshold 0.50). Top suggestions stored in `suggested_project_ids` in the parse result.

## InfraGO-Zustandsbericht

The yearly condition report of DB InfraGO (grades per asset class, network and Land)
is read in by an agent over MCP (`mcp/tools/condition.py`, skill
`zustandsbericht-import`), not by a parser. Concept: `docs/features/feature-zustandsbericht.md`.

1. Admin → Zustandsbericht: create the year (`POST /api/v1/import/condition/reports`) and
   upload the PDF (`POST …/reports/{year}/pdf`, stored in `CONDITION_PDF_DIR`, default
   `/app/uploads/zustandsbericht`).
2. The agent writes one table per call (`set_condition_values`). `services/condition_checks.py`
   checks the table with the stored values — distribution = 100 %, quantities per grade =
   rated quantity, grades 4–6 = renewal need, classes = total — and refuses the write
   unless `override_reason` says the printed report does not add up (recorded on the report).
3. A person checks the values next to the page image (`/admin/zustandsbericht/{year}`,
   corrections count as checked) and releases the year (`POST …/reports/{year}/release`).
4. Public reads: `GET /api/v1/condition/reports`, `/reports/{year}`, `/series` (the newest
   released report wins per reference year). Page `/netzzustand`.

Test fixture with every value of the 2025 report: `tests/fixtures/zustandsbericht_2025.json`.

## EBA procedure archive

Stage 4 of `docs/features/feature-eba-verfahren.md`, off unless `EBA_ARCHIVE_MAX_GB` > 0.
Files live in `EBA_ARCHIVE_DIR` (default `/app/uploads/eba`, the shared upload volume).

- `tasks.eba_archive.archive_eba_notices` runs after the nightly read and stores notices and
  decisions of confirmed procedures as published.
- `tasks.eba_archive.archive_eba_plans` splits the plan documents of one procedure (MCP
  `archive_eba_documents`; without chosen files only the explanatory reports).
- Flagged pages are reviewed over MCP (`get_eba_archive`, `get_eba_archive_page`,
  `get_eba_archive_page_image`, `correct_eba_archive_page`, skill `eba-archiv`).
- `GET /api/v1/eba/procedures/{vorhaben_id}/archive` (`progress.edit`) returns a ZIP.
- `DELETE /api/v1/eba/archive/{file_id}` removes one file; it is not fetched again.

## Infraplan Import

Yearly import of the federal **Infraplan** (five-year plan for the rail
infrastructure, BMV). The parser reads the measure tables of chapter 2.3 —
Bedarfsplan Teil A–D, GVFG Kat. A/C, InvKG — into a draft, suggests projects per
row and notes the pages with KPI charts. After the review the draft is confirmed
as a year; its rows feed the planning state, forecast and cost forecast, and KPI
values are entered per year. The same flow runs through the MCP tools
(`mcp/tools/infraplan.py`, skill `infraplan-import`).
Concept: `docs/features/feature-infraplan-import.md`.

### Import workflow

1. **Upload PDF** — `POST /api/v1/import/infraplan/parse` (multipart: `pdf`, `year`)
   → `{ task_id, parse_result_id }`. The PDF is stored with the draft
   (`INFRAPLAN_PDF_DIR`, default `/app/uploads/infraplan` in the `uploads` volume)
   and the Celery task `parse_infraplan_pdf` starts right away.
2. **Poll task** — `GET /api/v1/tasks/{task_id}`.
3. **Draft** — `GET /api/v1/import/infraplan/parse-result/{id}`: rows, warnings,
   KPI pages; `GET …/parse-result` lists all drafts without rows.
4. **Re-parse** — `POST …/parse-result/{id}/reparse` reads the stored PDF again
   (e.g. after a parser fix); `DELETE …/parse-result/{id}` discards draft and PDF.
5. **Page image** — `GET …/parse-result/{id}/page/{page}.png?dpi=110` renders one
   page with pymupdf (KPI review, MCP).

6. **Review** — the parse task stores suggestions per row
   (`tasks/infraplan_matching.py`: project number / text of the previous year (with its
   note) → project number / GVFG key → Deutschlandtakt alias (`project.aliases`) →
   subproject of the parent named by the Bezeichnung (section number or words) → fuzzy
   name; abbreviations like Ubf, Vbk, 2gl., Mü are written out first; ≥ 0.85
   preselected). `PATCH
   …/parse-result/{id}/rows/{row_key}` sets projects/values, `POST
   …/apply-suggestions` takes over suggestions from a threshold, `POST
   …/rows/{row_key}/subproject` creates a subproject (or, without `parent_id`, a project
   of its own) and assigns the row. The draft lists projects of the previous year that
   have no row (`missing_from_previous`). The MCP tools add batch calls
   (`assign_infraplan_rows`, `create_infraplan_subprojects`), a compact overview and the
   page text for the KPI charts (`services/infraplan_page_text.py`).
7. **Confirm** — `POST /api/v1/import/infraplan/confirm`
   `{parse_result_id, published_on, force}` writes `infraplan_report` /
   `infraplan_entry` / `infraplan_entry_project` and re-materialises the planning
   state (source `INFRAPLAN`). 409 when the year exists or warnings are open.
   `DELETE /api/v1/import/infraplan/report/{year}` removes one year and reopens its draft.
8. **Open rows** — `GET /api/v1/admin/unassigned-infraplan-entries`, `PATCH
   …/{id}/assign` (`assignment.manage`). A row that never gets a project can be
   ignored for good with `PUT /api/v1/admin/dismissed-assignments/infraplan/{id}`
   (same for `finve`, `vib`, `gvfg`; `DELETE` undoes it).
9. **KPIs** — `GET …/kpis`, `GET/PUT …/report/{year}/kpi-values` (manual values are
   checked), `POST …/report/{year}/kpi-values/approve`.

All import endpoints require the capability `infraplan.import` (group Finanzierung,
granted to editors). Public reads: `GET /api/v1/infraplan/projects/{id}`,
`/infraplan/reports`, `/infraplan/reports/{year}/entries`, `/infraplan/kpis`
(checked values only).

### Parser (`tasks/infraplan.py`, `tasks/infraplan_columns.py`)

Deterministic, no LLM and no OCR:

- **Stage 1** — pdfplumber words with font size (`extract_words(extra_attrs=["size"])`)
  and the column edges of every table header (`find_tables()`). Only pages that
  print „Projektnummer“ are searched for tables.
- **Stage 2** — sections by their headings, rows by the running number
  (`12 | E.…`) in column 1. Superscript footnote markers (smaller font) are
  split off before words are joined (`1.720,48` + `[14]`); the footnote area
  at the foot of the page is cut off and its texts are stored per row. A page
  without a header row reuses the columns of the last header of the same
  section. Hyphenation at line ends is undone.
- **Stage 3** — header texts → canonical fields; values normalised: German
  numbers, `Ref. Teil B 20 | E.…` cost references (resolved to the entry that
  carries the cost), commissioning (`offen` / `bis 2035` / `2029/2030` →
  `ibn_year` + `ibn_qualifier`), Lph, Befassung, project numbers (GVFG keys
  normalised to `07 D 2825_A`).
- **Checks** — running numbers 1..n per section: gaps and duplicates, unresolved
  cost references and missing sections go to `warnings_json`.
- **KPI pages** — inside the KPI chapters, a „Steuerungskennzahl:“ /
  „Informationskennzahl:“ heading sets the current KPI; a page with a chart
  caption plus unit line („(jährlich in km)“) is stored in `kpi_pages_json`.

The Infraplan 2026 yields 271 rows (A 38, B 40, C 71, D 34, GVFG A 42, GVFG C 41,
InvKG 5) without warnings.

**Unreadable glyphs.** Some prints of the Infraplan 2026 map the full stop of the
table font to U+FFFD in their ToUnicode table („4gl�“, „1�676,02“). Stage 1 restores
it (`restore_full_stops`). Anything still unreadable (U+FFFD, `(cid:N)`) and cost cells
that are neither a number nor a reference become warnings (`UNREADABLE_TEXT`,
`UNPARSED_COST`) instead of being lost silently. Drafts parsed before the fix — and
the years confirmed from them — are repaired in place, keeping assignments and KPI
values:

```bash
cd /srv/raildashboard
docker compose exec backend python scripts/repair_infraplan_full_stops.py          # dry run
docker compose exec backend python scripts/repair_infraplan_full_stops.py --apply
```

### Test fixtures

The PDF is not part of the repository (it lies outside the Docker build context
anyway). `scripts/dump_infraplan_pages.py` writes stage 1 of the parser as JSON:
`tests/fixtures/infraplan_2026_pages.json` (pages 33–56, measure tables) and
`tests/fixtures/infraplan_2026_kpi_pages.json` (selected KPI pages). The parser
tests (`tests/unit/test_infraplan_parse_2026.py`) run on these.

### DB models (migration `20261015002`)

`infraplan_parse_result`, `infraplan_report`, `infraplan_entry`,
`infraplan_entry_project`, `infraplan_kpi`, `infraplan_kpi_value`, plus
`progress_observation.infraplan_entry_id` and `SourceType.INFRAPLAN` — see
`docs/models.md`.

## Routing API

Rail routes are computed and persisted in a two-step flow. `project_id` in all route endpoints is an **integer** (FK to `project.id`); `route_id` is a UUID.

### Step 1 — Calculate (no DB write)

```
POST /api/v1/routes/calculate
Body: { waypoints: [{lat, lon}, …], profile: "rail_default", options: {},
        networks: {construction: false, proposed: false}, compare_project_id: null }
```

Calls the routing microservice (GraphHopper), returns a GeoJSON `Feature` with `properties.cache_key`, `distance_m`, `duration_ms`, `bbox`, and `details`. Nothing is written to the database. Requires `editor` or `admin` role.

`networks` admits tracks OSM maps as under construction or proposed, each on its own (default: existing track only — profile `rail_default`; with a switch the backend uses the flexible profile `rail_flex` with a query custom model, `services/routing_networks.py`). The result adds `networks`, `sections` (track status per stretch: `existing | construction | proposed`, coordinate index range, km) and `status_km`. With `compare_project_id`, `properties.deviation` compares the route with that project's lines (`services/geometry_deviation.py`). Saved lines carry `properties.geometry_source` (`routing | manual | upload`) and, for routed lines, `track_status`. See `docs/features/feature-routing.md` → „Geplante und im Bau befindliche Gleise aus OSM“.

`networks.track_classes` chooses the kinds of track: `["rail"]` (default) or any combination of `light_rail`, `subway`, `tram`, `narrow_gauge` — never `rail` with those (422). `unknown` admits planned tracks without a type in OSM, combines with anything and needs `construction` or `proposed` (else 422). Sections carry `railway_class`, the result adds `class_km`, saved routed lines carry `railway_class`. See `docs/features/feature-routing.md` → „Gleisarten (S-Bahn, U-Bahn, Straßenbahn, Schmalspur)“. `networks.bridge_gaps: true` (combined mode, EK-2026-389) admits the classes not chosen at priority ×0.01 so gaps in the chosen network are bridged; the result adds `bridged_km` and `foreign_waypoints` (→ „Kombimodus“). `GET /operational-points?q=` matches word by word (RINF names are padded with spaces).

`GET /api/v1/operational-points?q=…&network=subway&network=tram` filters by network; every hit carries `network` (`rail` = RINF, `light_rail | subway | tram` = stops imported from OSM) and `source` (`rinf | osm`). The OSM stops come from `make import-osm-stops` (local) or `make docker-import-osm-stops` (container): Overpass query for Germany (`OVERPASS_URL` overrides the endpoint, `ARGS=--dry-run` only reports), rules in `dashboard_backend/services/osm_stops.py`.

Errors:
- `422` — routing service returned no paths, or GraphHopper answered 400 (point not snappable / no connection on the chosen network)
- `502` — upstream routing microservice error

### Step 2 — Confirm (DB write)

```
POST /api/v1/projects/{project_id}/routes          → 201
Body: { "feature": <GeoJSON Feature from step 1> }
```

Persists the feature to the `routes` table and links it to the project. Returns `RouteOut` (`route_id`, `project_id`, `distance_m`, `duration_ms`, `bbox`, `geom_geojson`, `details`). Requires `editor` or `admin` role.

```
PUT /api/v1/projects/{project_id}/routes/{route_id}
Body: { "feature": <GeoJSON Feature from step 1> }
```

Replaces an existing route in-place. Returns `404` if the route does not belong to the project.

### Other endpoints

```
GET /api/v1/projects/{project_id}/routes?limit=50&offset=0   # list routes for a project
GET /api/v1/routes/{route_id}                                 # single route detail
```

### Caching

Routes are hashed (SHA-256) from waypoints, profile, options, and `GRAPH_VERSION`. Increment `GRAPH_VERSION` in `.env` whenever a new OSM extract is deployed to bust the cache.

### Parent GeoJSON auto-merge

When `geojson_representation` is updated on any project via `PATCH /api/v1/projects/{id}`, the CRUD layer (`crud/projects/projects.py :: recompute_parent_geojson`) automatically recomputes the `geojson_representation` of all ancestor projects as a `FeatureCollection` of their children's features. The cascade walks up the `superior_project_id` chain recursively until it reaches a root project. Sub-projects without a geometry are ignored.

### Geometry source of a superior project

`project.geojson_from_subprojects` (boolean, default `true`) decides where a project with sub-projects gets its geometry from:

- `true` — aggregated from the sub-projects as described above. Writing `geojson_representation` directly is rejected with HTTP 400, because the next change in the subtree would discard it.
- `false` — maintained on the project itself. The upward cascade stops at such a project: its geometry does not change, so neither does the geometry its own ancestors aggregate.

Switching the flag back to `true` rebuilds the project's geometry from its sub-projects immediately (and cascades upwards); switching it to `false` keeps the last aggregated geometry as the starting point for manual editing. The flag has no effect on a project without (non-archived) sub-projects: `aggregates_subproject_geometry` (flag *and* a sub-project) is the one predicate every recompute, write check and report uses, and a parent that loses its last sub-project keeps its last geometry. See `docs/features/feature-parent-geometry-mode.md`.

## Testing
Pytest drives automated tests:
```bash
pytest
```
For database-dependent tests use a dedicated test database and set `ENVIRONMENT=test` so that `.env.test` is picked up.

## Data Imports
The `scripts/` directory contains helpers for ingesting external data sources:
- `import_rinf_data/import_xml.py`: Parses ERA RINF XML files and loads them into the database.
- `import_old_db/`: Utilities for migrating legacy datasets.
- `generate_rinf_models/`: Generators for models and schemas derived from RINF structures.
- `import_osm_railways.py`: Imports OpenStreetMap railway data either offline from `.osm.pbf` extracts or via the Overpass API.
- `dump_infraplan_pages.py`: Writes the words (with position and font size) and table headers of selected Infraplan pages as the parser's test fixture — see [Infraplan Import](#infraplan-import). The Infraplan itself is imported through the upload endpoint, not by a script.

### Offline OpenStreetMap workflow
Offline imports rely on the PostGIS-enabled database so that geometries can be stored and spatial indexes remain valid. Prepare the Geofabrik extracts and import them as follows:

1. Download the `.osm.pbf` extract for the target country from [Geofabrik](https://www.geofabrik.de/data/download.html) and place it inside `data/osm/` (or any custom directory referenced by `OSM_PBF_DIR`). Example for Germany:
   ```bash
   mkdir -p data/osm
   wget https://download.geofabrik.de/europe/germany-latest.osm.pbf -O data/osm/DE.osm.pbf
   ```
2. Install the optional high-performance parser dependency that accelerates `pyosmium` (already compatible with Python 3.11+):
   Not needed each time, just if not installed
   ```bash
   pip install python-rapidjson
   ```
   This step is optional but recommended for large extracts.
3. Ensure the PostGIS database is available (the script connects via `DATABASE_URL`) and run the importer from the repository root:
   Not needed each time, just if not installed
   ```bash
   # Uses data/osm/DE.osm.pbf automatically
   python scripts/import_osm_railways.py DE --cleanup-existing
   ```
4. When maintaining multiple country extracts, repeat the download/import cycle per ISO 3166-1 alpha-2 country code (e.g. `AT`, `CH`).

Additional flags:
- `--track-types`: restrict the railway types to import (default: `rail`, `light_rail`, `subway`, `tram`).
- `--use-overpass`: fall back to the legacy Overpass import if an offline extract is unavailable.
- `--cleanup-existing`: remove prior OSM entries for the country before importing (useful for full refreshes).

The script looks up PBF files in `OSM_PBF_DIR` (default: `data/osm`) when `--pbf-path` is omitted. Override the environment variable to point at a shared network drive or cache directory as needed.

Run other scripts from within the virtual environment, for example:
```bash
python scripts/import_rinf_data/import_xml.py --help
```

## Contributing

Consult **`AGENT.md`** at the repository root before making substantial changes. Backend-specific reminders are in `agent.md` (this directory).

- Follow the existing module layout (`api`, `crud`, `models`, `schemas`).
- Introduce new groups of database tables in dedicated subdirectories (e.g. `osmr`, `eba_data`, `project_data`).
- Add meaningful tests for new functionality.
- Update this README and relevant files in `docs/` whenever setup steps or data flows change.

## Further Documentation
Project-wide documentation (architecture, data models, roadmap) lives in `docs/` at the repository root.
This directory's `docs/` folder contains backend-specific implementation details (RINF import, data mapping, routing, user management). Review the relevant documents whenever introducing new features or import paths.

