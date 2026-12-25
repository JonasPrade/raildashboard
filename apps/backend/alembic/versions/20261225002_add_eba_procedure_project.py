"""assign EBA procedures to projects

Revision ID: 20261225002
Revises: 20261225001
Create Date: 2026-12-25

Expand only: one new table, one new column with a default.
"""

from alembic import op
import sqlalchemy as sa

revision = "20261225002"
down_revision = "20261225001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "eba_procedure", sa.Column("no_project", sa.Boolean(), nullable=False, server_default=sa.text("false"))
    )
    op.create_table(
        "eba_procedure_project",
        sa.Column(
            "procedure_id", sa.Integer(), sa.ForeignKey("eba_procedure.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("project.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("suggested_by", sa.String(20), nullable=False),
        sa.Column("confirmed", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_partial", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.create_index("ix_eba_procedure_project_project_id", "eba_procedure_project", ["project_id"])


def downgrade() -> None:
    op.drop_table("eba_procedure_project")
    op.drop_column("eba_procedure", "no_project")
