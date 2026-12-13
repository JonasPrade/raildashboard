"""add aggregated headline phase to project_progress

A superior project's headline is the span over its subprojects
(docs/features/feature-project-progress.md → „Liste & Karte“). The list views
read only the cache, so the aggregated phase (upper end of the span) and whether
any leaf is known are cached on the parent's row. Expand only: two nullable
columns an older backend ignores. Filled by the next recompute
(scripts/recompute_progress.py) and on every subproject change. Written by hand
(autogenerate needs a PostGIS database).

Revision ID: 20261213001
Revises: 20261206001
Create Date: 2026-12-13
"""

from alembic import op
import sqlalchemy as sa

revision = "20261213001"
down_revision = "20261206001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("project_progress", sa.Column("aggregated_phase", sa.String(length=40), nullable=True))
    op.add_column("project_progress", sa.Column("aggregated_is_known", sa.Boolean(), nullable=True))


def downgrade() -> None:
    op.drop_column("project_progress", "aggregated_is_known")
    op.drop_column("project_progress", "aggregated_phase")
