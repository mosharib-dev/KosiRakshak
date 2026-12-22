"""initial: postgis, roles, users, districts, blocks, villages

Revision ID: 0001
Revises:
"""
import geoalchemy2
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)


def _ts():
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    ]


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.create_table("roles", sa.Column("id", UUID, primary_key=True),
                    sa.Column("name", sa.String(32), nullable=False, unique=True), *_ts())
    op.create_table("users", sa.Column("id", UUID, primary_key=True),
                    sa.Column("email", sa.String(255), nullable=False),
                    sa.Column("full_name", sa.String(150), nullable=False),
                    sa.Column("hashed_password", sa.String(255), nullable=False),
                    sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
                    sa.Column("role_id", UUID, sa.ForeignKey("roles.id"), nullable=False), *_ts())
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_table("districts", sa.Column("id", UUID, primary_key=True),
                    sa.Column("name", sa.String(100), nullable=False, unique=True),
                    sa.Column("geom", geoalchemy2.Geometry("MULTIPOLYGON", srid=4326, spatial_index=True)),
                    sa.Column("is_demo", sa.Boolean, nullable=False, server_default=sa.false()),
                    sa.Column("source", sa.String(255)), *_ts())
    op.create_table("blocks", sa.Column("id", UUID, primary_key=True),
                    sa.Column("name", sa.String(100), nullable=False),
                    sa.Column("district_id", UUID, sa.ForeignKey("districts.id")),
                    sa.Column("geom", geoalchemy2.Geometry("MULTIPOLYGON", srid=4326, spatial_index=True)),
                    sa.Column("is_demo", sa.Boolean, nullable=False, server_default=sa.false()),
                    sa.Column("source", sa.String(255)), *_ts())
    op.create_index("ix_blocks_district_id", "blocks", ["district_id"])
    op.create_table("villages", sa.Column("id", UUID, primary_key=True),
                    sa.Column("name", sa.String(150), nullable=False),
                    sa.Column("block_id", UUID, sa.ForeignKey("blocks.id")),
                    sa.Column("location", geoalchemy2.Geometry("POINT", srid=4326, spatial_index=True)),
                    sa.Column("boundary", geoalchemy2.Geometry("MULTIPOLYGON", srid=4326, spatial_index=True)),
                    sa.Column("population", sa.Integer),
                    sa.Column("population_source", sa.String(255)),
                    sa.Column("is_demo", sa.Boolean, nullable=False, server_default=sa.false()),
                    sa.Column("source", sa.String(255)), *_ts())
    op.create_index("ix_villages_name", "villages", ["name"])
    op.create_index("ix_villages_block_id", "villages", ["block_id"])


def downgrade() -> None:
    for t in ("villages", "blocks", "districts", "users", "roles"):
        op.drop_table(t)
