"""add EBA approval procedures, documents and change log

Revision ID: 20261225001
Revises: 20261222001
Create Date: 2026-12-25

Expand only: three new tables.
"""

from alembic import op
import sqlalchemy as sa

revision = "20261225001"
down_revision = "20261222001"
branch_labels = None
depends_on = None


def _timestamp(name: str, **kwargs):
    return sa.Column(name, sa.DateTime(), nullable=False, server_default=sa.func.now(), **kwargs)


def _procedure_fk():
    return sa.Column(
        "procedure_id", sa.Integer(), sa.ForeignKey("eba_procedure.id", ondelete="CASCADE"), nullable=False
    )


def upgrade() -> None:
    op.create_table(
        "eba_procedure",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("vorhaben_id", sa.String(20), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("place", sa.String(500)),
        sa.Column("description", sa.Text()),
        sa.Column("line", sa.String(500)),
        sa.Column("authority", sa.Text()),
        sa.Column("url", sa.String(500), nullable=False),
        sa.Column("status_raw", sa.String(80), nullable=False),
        sa.Column("published_date", sa.Date()),
        sa.Column("portal_updated_date", sa.Date()),
        sa.Column("objection_deadline", sa.Date()),
        sa.Column("participation_id", sa.String(30)),
        sa.Column("outcome", sa.String(20)),
        sa.Column("is_plan_change", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        _timestamp("first_seen_at"),
        _timestamp("last_seen_at"),
        sa.Column("missing_since", sa.DateTime()),
        sa.Column("detail_checked_at", sa.DateTime()),
        sa.Column("detail_due", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.create_index("ix_eba_procedure_vorhaben_id", "eba_procedure", ["vorhaben_id"], unique=True)
    op.create_table(
        "eba_document",
        sa.Column("id", sa.Integer(), primary_key=True),
        _procedure_fk(),
        sa.Column("kind", sa.String(200), nullable=False),
        sa.Column("filename", sa.String(500), nullable=False),
        sa.Column("url", sa.String(1000), nullable=False),
        sa.Column("size_bytes", sa.BigInteger()),
        _timestamp("first_seen_at"),
        _timestamp("last_seen_at"),
        sa.Column("missing_since", sa.DateTime()),
        sa.UniqueConstraint("procedure_id", "url", name="uq_eba_document_procedure_url"),
    )
    op.create_index("ix_eba_document_procedure_id", "eba_document", ["procedure_id"])
    op.create_table(
        "eba_procedure_event",
        sa.Column("id", sa.Integer(), primary_key=True),
        _procedure_fk(),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("old_value", sa.Text()),
        sa.Column("new_value", sa.Text()),
        _timestamp("detected_at"),
    )
    op.create_index("ix_eba_procedure_event_procedure_id", "eba_procedure_event", ["procedure_id"])
    op.create_index("ix_eba_procedure_event_detected_at", "eba_procedure_event", ["detected_at"])


def downgrade() -> None:
    op.drop_table("eba_procedure_event")
    op.drop_table("eba_document")
    op.drop_table("eba_procedure")
