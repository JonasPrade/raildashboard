import os
from pathlib import Path
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


def _find_env_file() -> str | None:
    """Walk up from this file to find a .env file (works both locally and in Docker).
    In Docker the env vars are injected directly, so no .env file will be found
    and pydantic-settings falls back to reading from the process environment."""
    suffix = f".{os.getenv('ENVIRONMENT')}" if os.getenv('ENVIRONMENT') else ""
    for parent in Path(__file__).resolve().parents:
        candidate = parent / f".env{suffix}"
        if candidate.exists():
            return str(candidate)
    return None


class Settings(BaseSettings):
    # Explicitly map environment variable names for clarity
    database_url: str  # expects DATABASE_URL in .env
    # SQLAlchemy connection pool (see database.py). Keep pool_size + max_overflow
    # per uvicorn worker below the Postgres max_connections budget.
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_pool_recycle_seconds: int = 1800
    environment: str = "development"
    debug: bool = False
    rinf_api_url: Optional[str] = None
    rinf_username: Optional[str] = None
    rinf_password: Optional[str] = None
    osm_pbf_dir: Path = Path("data/osm")
    routing_base_url: str = "http://localhost:8989"
    routing_timeout_seconds: float = 20.0
    graph_version: str = "unknown"
    backend_cors_origins: list[str] = ["http://localhost:5173"]
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/0"
    session_secret_key: str  # Required: 32-byte hex string for HMAC-signing session tokens
    upload_dir: str = "/app/uploads/text-attachments"  # UPLOAD_DIR env var
    # Uploaded import PDFs wait here until the Celery task has read them; the task
    # receives only the file name, never the bytes. Must be on a volume shared by
    # backend and worker. IMPORT_STAGING_DIR env var.
    import_staging_dir: str = "/app/uploads/import-staging"
    # Uploaded Infraplan PDFs, kept per draft so it can be re-parsed and page
    # images rendered. Same shared volume as above. INFRAPLAN_PDF_DIR env var.
    infraplan_pdf_dir: str = "/app/uploads/infraplan"
    # Uploaded InfraGO-Zustandsbericht PDFs (page text/images for the MCP import).
    # Same shared volume. CONDITION_PDF_DIR env var.
    condition_pdf_dir: str = "/app/uploads/zustandsbericht"
    # Archive of EBA procedure documents, on the same shared volume. EBA_ARCHIVE_DIR
    # env var. EBA_ARCHIVE_MAX_GB = 0 switches the archive off (default).
    eba_archive_dir: str = "/app/uploads/eba"
    eba_archive_max_gb: float = 0.0
    # LLM settings for optional VIB semantic extraction (OpenAI-compatible)
    # llm_base_url empty = feature disabled
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = "gpt-4o-mini"

    # OCR settings for VIB PDF text extraction (Mistral OCR API)
    # ocr_api_key empty = pymupdf fallback is used instead
    ocr_api_key: str = ""
    ocr_base_url: str = "https://api.mistral.ai"
    ocr_model: str = "mistral-ocr-latest"
    # Strip repeated header/footer lines (page numbers, running headers) from OCR output.
    # Can be overridden per-import via the upload form.
    ocr_strip_headers_footers: bool = True

    # Haushalt import: which extraction feeds the parser. Mirrors the staged plan
    # in docs/features/feature-pdf-import-unification.md.
    #   "pdfplumber" — the verified path, no OCR call (default)
    #   "compare"    — both paths run, pdfplumber supplies the values, and the
    #                  row/value diff is stored with the run (step 4 of the plan)
    #   "ocr"        — the shared OCR stage supplies the values, pdfplumber is the
    #                  fallback (step 6 — only after a compare run came back clean)
    haushalt_extraction: str = "pdfplumber"

    # MCP endpoint (/mcp, Streamable HTTP) for AI assistants, authenticated with
    # personal API keys. False = the route is not mounted at all.
    mcp_enabled: bool = True
    # Jobs the backend queues by itself at start (today: the initial fill of the
    # map overlaps when their tables are empty). Off in the test suite.
    start_background_jobs: bool = True
    # Scheduled routine jobs (Bauportal, members of parliament, recompute
    # of the planning state) started by the `scheduler` service (Celery Beat).
    # False = the scheduler queues nothing; the buttons in the admin area keep
    # working. Off in the test suite. docs/features/feature-routine-abrufe.md
    routine_jobs_enabled: bool = True

    model_config = SettingsConfigDict(
        env_file=_find_env_file(),
        case_sensitive=False,
        extra="ignore"
    )

settings = Settings()
