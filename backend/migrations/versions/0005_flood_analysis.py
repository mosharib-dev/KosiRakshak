"""satellite uploads: demo flag and raster metadata; analyses: results

Revision ID: 0005
Revises: 0004
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("satellite_images", sa.Column("raster_meta", postgresql.JSONB, nullable=True))
    op.add_column("satellite_images", sa.Column("is_demo", sa.Boolean, nullable=False, server_default=sa.false()))
    op.add_column("flood_analyses", sa.Column("results", postgresql.JSONB, nullable=True))


def downgrade() -> None:
    op.drop_column("flood_analyses", "results")
    op.drop_column("satellite_images", "is_demo")
    op.drop_column("satellite_images", "raster_meta")
