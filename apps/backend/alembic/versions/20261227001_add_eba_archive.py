"""archive of EBA procedure documents

Revision ID: 20261227001
Revises: 20261225002
Create Date: 2026-12-27

Expand only: two new tables, two nullable columns.
"""

from alembic import op
import sqlalchemy as sa

revision = "20261227001"
down_revision = "20261225002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("eba_document", sa.Column("zip_members", sa.JSON(), nullable=True))
    op.add_column("eba_document", sa.Column("archive_error", sa.Text(), nullable=True))
    op.create_table(
        "eba_archive_file",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("procedure_id", sa.Integer(), sa.ForeignKey("eba_procedure.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_url", sa.String(1000), nullable=False),
        sa.Column("member", sa.String(500), nullable=False, server_default=""),
        sa.Column("filename", sa.String(500), nullable=False),
        sa.Column("mode", sa.String(10), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("folder", sa.String(200), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("has_source", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("stored_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("procedure_id", "source_url", "member", name="uq_eba_archive_file_source"),
    )
    op.create_index("ix_eba_archive_file_procedure_id", "eba_archive_file", ["procedure_id"])
    op.create_table(
        "eba_archive_page",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("file_id", sa.Integer(), sa.ForeignKey("eba_archive_file.id", ondelete="CASCADE"), nullable=False),
        sa.Column("page_no", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("markdown", sa.Text(), nullable=False),
        sa.Column("flags", sa.JSON(), nullable=False),
        sa.Column("figures", sa.JSON(), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("file_id", "page_no", name="uq_eba_archive_page"),
    )
    op.create_index("ix_eba_archive_page_file_id", "eba_archive_page", ["file_id"])


def downgrade() -> None:
    op.drop_table("eba_archive_page")
    op.drop_table("eba_archive_file")
    op.drop_column("eba_document", "archive_error")
    op.drop_column("eba_document", "zip_members")
