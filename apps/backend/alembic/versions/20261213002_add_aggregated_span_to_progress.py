"""add lower span end and unknown count to project_progress

A superior project's list badge shows the span over its leaf subprojects
(„Vorplanung – Bau“, a single phase when all agree) and how many leaves have no
known state („? 3“), decided 2026-12-13 (docs/features/feature-project-progress.md
→ „Liste & Karte“). ``aggregated_phase`` already holds the upper end; this adds
the lower end and the unknown count. Expand only: two nullable columns an older
backend ignores. Filled by the next recompute. Written by hand (autogenerate
needs a PostGIS database).

Revision ID: 20261213002
Revises: 20261213001
Create Date: 2026-12-13
"""

from alembic import op
import sqlalchemy as sa

revision = "20261213002"
down_revision = "20261213001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("project_progress", sa.Column("aggregated_min_phase", sa.String(length=40), nullable=True))
    op.add_column("project_progress", sa.Column("aggregated_unknown_count", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("project_progress", "aggregated_unknown_count")
    op.drop_column("project_progress", "aggregated_min_phase")
