"""Bauportal entries can be marked "no project"; drop machine-prefilled guesses.

The old matcher pre-filled its guess into ``project_id``. More than half of
these guesses were wrong, so unconfirmed rows that still carry the guess are
reset; suggestions are computed live from now on
(docs/features/feature-bauportal-matching.md).

Revision ID: 20261222001
Revises: 20261213002
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261222001"
down_revision = "20261213002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "bauportal_status",
        sa.Column("no_project", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.execute(
        "UPDATE bauportal_status SET project_id = NULL "
        "WHERE confirmed = false AND project_id = suggested_project_id"
    )


def downgrade() -> None:
    op.drop_column("bauportal_status", "no_project")
