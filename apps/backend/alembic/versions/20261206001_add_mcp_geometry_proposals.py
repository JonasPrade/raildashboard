"""add mcp_geometry_proposals table

Pending geometry proposals of the MCP App "Geometrie-Prüfung"
(docs/features/feature-mcp-app-geometrie.md, "Vorschlagsspeicher"): geometry_propose
stores the new geometry here, geometry_apply writes it after the human's click and
deletes the row. Expand only: a new table nothing else reads, so an older backend
after a rollback simply ignores it. Written by hand (autogenerate needs a PostGIS
database).

Revision ID: 20261206001
Revises: 20261119001
Create Date: 2026-12-06
"""

from alembic import op
import sqlalchemy as sa

revision = "20261206001"
down_revision = "20261119001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mcp_geometry_proposals",
        sa.Column("id", sa.String(length=32), nullable=False),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("api_key_id", sa.Integer(), nullable=True),
        sa.Column("base_hash", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("features", sa.JSON(), nullable=False),
        sa.Column("route_feature", sa.JSON(), nullable=True),
        sa.Column("summary", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["project.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["api_key_id"], ["api_keys.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_mcp_geometry_proposals_project_id"),
        "mcp_geometry_proposals",
        ["project_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_mcp_geometry_proposals_user_id"),
        "mcp_geometry_proposals",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_mcp_geometry_proposals_expires_at"),
        "mcp_geometry_proposals",
        ["expires_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_mcp_geometry_proposals_expires_at"), table_name="mcp_geometry_proposals")
    op.drop_index(op.f("ix_mcp_geometry_proposals_user_id"), table_name="mcp_geometry_proposals")
    op.drop_index(op.f("ix_mcp_geometry_proposals_project_id"), table_name="mcp_geometry_proposals")
    op.drop_table("mcp_geometry_proposals")
