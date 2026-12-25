### Environment variables

Copy `.env.example` to `.env` and fill in values. Required variables:

| Variable | Used by | Notes |
|---|---|---|
| `DATABASE_URL` | Backend | `postgresql+psycopg2://user:pw@host:port/db` |
| `SESSION_SECRET_KEY` | Backend | Required. 32-byte hex string for HMAC-signing session cookies. Generate with `python -c "import secrets; print(secrets.token_hex(32))"` |
| `REACT_APP_TILE_LAYER_URL` | Frontend | Raster tile URL for map background |
| `REACT_APP_TILE_LAYER_URL_DARK` | Frontend | Optional raster tile URL for the dark colour scheme; empty → light tiles in both |
| `VITE_API_BASE_URL` | Frontend | Defaults to `http://localhost:8000` |
| `VITE_APP_VERSION` | Frontend (build) | Optional. Version shown in the footer („Fassung …“), read by `vite.config.ts` from the build environment (not from `.env`). `release.yml` passes the short commit SHA; unset → `dev` |
| `ROUTING_BASE_URL` | Backend | GraphHopper instance URL |
| `OVERPASS_URL` | Backend (script) | Optional. Overpass endpoint for `scripts/import_osm_stops.py` (`make import-osm-stops` locally); in the production container use `--overpass-url <url>` (`compose.yaml` does not pass this variable through); default `https://overpass-api.de/api/interpreter` |
| `CELERY_BROKER_URL` | Backend | Dev: `redis://:devpassword@localhost:6379/0` (password set in `docker-compose.dev.yml`) |
| `CELERY_RESULT_BACKEND` | Backend | Same as `CELERY_BROKER_URL` |
| `RINF_API_URL` / `RINF_USERNAME` / `RINF_PASSWORD` | Backend | Optional — ERA RINF API credentials; omit if RINF imports are not used |
| `LLM_BASE_URL` | Backend | Optional — OpenAI-compatible endpoint for AI extraction; leave empty to disable |
| `LLM_API_KEY` | Backend | Optional — API key for the LLM endpoint |
| `LLM_MODEL` | Backend | Optional — model name (default: `gpt-4o-mini`) |
| `OCR_API_KEY` | Backend | Optional — Mistral OCR key for the shared PDF text stage; empty falls back to pymupdf |
| `OCR_BASE_URL` | Backend | Optional — Mistral OCR endpoint (default: `https://api.mistral.ai`) |
| `OCR_MODEL` | Backend | Optional — OCR model name (default: `mistral-ocr-latest`) |
| `OCR_STRIP_HEADERS_FOOTERS` | Backend | Optional — drop running headers/footers from OCR output (default: `true`) |
| `MCP_ENABLED` | Backend | Optional, default `true`. Mounts the MCP endpoint `/mcp` (Streamable HTTP, personal API keys) for AI assistants; `false` removes the route entirely — see `docs/features/feature-mcp-server.md` |
| `START_BACKGROUND_JOBS` | Backend | Optional, default `true`. Lets the backend queue its start-up jobs: today the initial fill of the map overlaps when `project_map_geometry` is empty (`docs/features/feature-map-overlapping-geometries.md`). `false` only for the test suite |
| `ROUTINE_JOBS_ENABLED` | Backend, scheduler | Optional, default `true`. Lets the `scheduler` service (Celery Beat) queue the routine jobs — EBA procedures daily 02:10, DB-Bauportal daily 02:40, members of parliament Mondays 02:50, recompute of the planning state daily 03:10 (Europe/Berlin), plus the automatic recompute after deploys and changes. `false` leaves the schedule empty and switches the automatic recompute off; `/admin/system` then shows „Zeitplan abgeschaltet“ and the buttons keep working. `false` in the test suite — see `docs/features/feature-routine-abrufe.md` |
| `HAUSHALT_EXTRACTION` | Backend | Optional — which extraction feeds the Haushalt parser: `pdfplumber` (default), `compare` (both run, pdfplumber supplies the values, the diff is recorded) or `ocr` (OCR supplies the values, pdfplumber is the fallback). Keep the default: the comparison against the real API (2026-09-10, `mistral-ocr-latest`) found 34 of 141 rows missing and 79 differing values — see `docs/features/feature-pdf-import-unification.md` |
| `ROUTING_TIMEOUT_SECONDS` | Backend | Optional — timeout in seconds for routing requests (default: `20`) |
| `GRAPH_VERSION` | Backend | Routing graph build identifier; increment after deploying a new OSM extract |
| `BACKEND_CORS_ORIGINS` | Backend | JSON array of allowed CORS origins; defaults to `["http://localhost:5173"]` — **must be set in production** |
| `DB_POOL_SIZE` | Backend | Optional — SQLAlchemy pool size per uvicorn worker (default: `10`) |
| `DB_MAX_OVERFLOW` | Backend | Optional — extra connections above the pool under load (default: `20`) |
| `DB_POOL_RECYCLE_SECONDS` | Backend | Optional — retire pooled connections after this age (default: `1800`) |

> Sizing note: the backend container runs 2 uvicorn workers, so the worst case is
> `2 × (DB_POOL_SIZE + DB_MAX_OVERFLOW)` connections. Keep that below the Postgres
> `max_connections` budget, leaving headroom for the Celery worker and migrations.

> ⚠️ **Never modify or overwrite `.env`.** It contains personal local settings. Only read from it.

### Test environment setup

`make test-backend` sets `ENVIRONMENT=test` automatically, which tells the backend to load `.env.test` instead of `.env`. There are two files to create (both are gitignored):

| File | Loaded by | Setup |
|---|---|---|
| `.env.test` (repo root) | pydantic settings via `config.py` | `cp .env.test.example .env.test` |
| `apps/backend/env.test` (no dot!) | `tests/db_related_tests/conftest.py` directly | `cp apps/backend/env.test.example apps/backend/env.test` |

In both files, set `DATABASE_URL` to the test database connection string. The URL **must contain the word `test`** — the test suite enforces this to prevent accidental writes to a production database.

**Test database tiers:**
- `tests/api/` — SQLite in-memory, no setup needed, runs without `.env.test`
- `tests/db_related_tests/` — real PostgreSQL + PostGIS, requires both files above

---
