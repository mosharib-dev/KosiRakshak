"""operational tables: infrastructure, incidents, analyses, relief, audit

Revision ID: 0002
Revises: 0001
"""
import geoalchemy2
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.core.constants import (ANALYSIS_MODES, ANALYSIS_STATUSES, INCIDENT_CATEGORIES, INCIDENT_STATUSES,
                                INFRA_KINDS, RELIEF_STATUSES, SEVERITIES, sql_in)

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)
G = geoalchemy2.Geometry


def base():
    return [
        sa.Column("id", UUID, primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    ]


def demo():
    return sa.Column("is_demo", sa.Boolean, nullable=False, server_default=sa.false())


def upgrade() -> None:
    op.create_table(
        "infrastructure", *base(), sa.Column("name", sa.String(200)), sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("location", G("POINT", srid=4326, spatial_index=True)),
        sa.Column("geom", G("GEOMETRY", srid=4326, spatial_index=True)),
        sa.Column("block_id", UUID, sa.ForeignKey("blocks.id")), sa.Column("source", sa.String(255)), demo(),
        sa.CheckConstraint(f"kind in ({sql_in(INFRA_KINDS)})", name="ck_infra_kind"))
    op.create_index("ix_infrastructure_kind", "infrastructure", ["kind"])
    op.create_index("ix_infrastructure_block_id", "infrastructure", ["block_id"])

    op.create_table(
        "incidents", *base(), sa.Column("reference", sa.String(20), nullable=False),
        sa.Column("title", sa.String(200), nullable=False), sa.Column("category", sa.String(40), nullable=False),
        sa.Column("description", sa.Text, nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("severity", sa.String(10)), sa.Column("ai_category", sa.String(40)),
        sa.Column("ai_confidence", sa.Float), sa.Column("village_id", UUID, sa.ForeignKey("villages.id")),
        sa.Column("block_id", UUID, sa.ForeignKey("blocks.id")),
        sa.Column("location", G("POINT", srid=4326, spatial_index=True)),
        sa.Column("incident_date", sa.Date), sa.Column("contact_info", sa.String(255)),
        sa.Column("reporter_id", UUID, sa.ForeignKey("users.id")), sa.Column("resolution_notes", sa.Text), demo(),
        sa.CheckConstraint(f"category in ({sql_in(INCIDENT_CATEGORIES)})", name="ck_incident_category"),
        sa.CheckConstraint(f"status in ({sql_in(INCIDENT_STATUSES)})", name="ck_incident_status"),
        sa.CheckConstraint(f"severity is null or severity in ({sql_in(SEVERITIES)})", name="ck_incident_severity"))
    op.create_index("ix_incidents_reference", "incidents", ["reference"], unique=True)
    for c in ("category", "status", "village_id", "block_id", "reporter_id"):
        op.create_index(f"ix_incidents_{c}", "incidents", [c])

    op.create_table("incident_photos", *base(), sa.Column("incident_id", UUID, sa.ForeignKey("incidents.id"), nullable=False),
                    sa.Column("file_path", sa.String(500), nullable=False),
                    sa.Column("content_type", sa.String(100), nullable=False),
                    sa.Column("size_bytes", sa.Integer, nullable=False))
    op.create_index("ix_incident_photos_incident_id", "incident_photos", ["incident_id"])

    op.create_table("incident_verifications", *base(),
                    sa.Column("incident_id", UUID, sa.ForeignKey("incidents.id"), nullable=False),
                    sa.Column("verifier_id", UUID, sa.ForeignKey("users.id"), nullable=False),
                    sa.Column("decision", sa.String(20), nullable=False), sa.Column("notes", sa.Text),
                    sa.CheckConstraint("decision in ('verified','rejected','needs_info')", name="ck_verif_decision"))
    op.create_index("ix_incident_verifications_incident_id", "incident_verifications", ["incident_id"])
    op.create_index("ix_incident_verifications_verifier_id", "incident_verifications", ["verifier_id"])

    op.create_table("satellite_images", *base(), sa.Column("filename", sa.String(255), nullable=False),
                    sa.Column("stored_path", sa.String(500), nullable=False), sa.Column("sensor", sa.String(100)),
                    sa.Column("crs", sa.String(100)), sa.Column("width", sa.Integer), sa.Column("height", sa.Integer),
                    sa.Column("band_count", sa.Integer), sa.Column("acquired_at", sa.DateTime(timezone=True)),
                    sa.Column("bbox", G("POLYGON", srid=4326, spatial_index=True)),
                    sa.Column("uploaded_by", UUID, sa.ForeignKey("users.id")))
    op.create_index("ix_satellite_images_uploaded_by", "satellite_images", ["uploaded_by"])

    op.create_table("flood_analyses", *base(),
                    sa.Column("satellite_image_id", UUID, sa.ForeignKey("satellite_images.id")),
                    sa.Column("status", sa.String(20), nullable=False, server_default="queued"),
                    sa.Column("mode", sa.String(20), nullable=False), sa.Column("model_version", sa.String(100)),
                    sa.Column("flooded_area_km2", sa.Float), sa.Column("result_path", sa.String(500)),
                    sa.Column("message", sa.Text), sa.Column("started_at", sa.DateTime(timezone=True)),
                    sa.Column("completed_at", sa.DateTime(timezone=True)),
                    sa.Column("created_by", UUID, sa.ForeignKey("users.id")), demo(),
                    sa.CheckConstraint(f"status in ({sql_in(ANALYSIS_STATUSES)})", name="ck_analysis_status"),
                    sa.CheckConstraint(f"mode in ({sql_in(ANALYSIS_MODES)})", name="ck_analysis_mode"))
    op.create_index("ix_flood_analyses_status", "flood_analyses", ["status"])
    op.create_index("ix_flood_analyses_satellite_image_id", "flood_analyses", ["satellite_image_id"])
    op.create_index("ix_flood_analyses_created_by", "flood_analyses", ["created_by"])

    op.create_table("flood_polygons", *base(), sa.Column("analysis_id", UUID, sa.ForeignKey("flood_analyses.id")),
                    sa.Column("geom", G("MULTIPOLYGON", srid=4326, spatial_index=True), nullable=False),
                    sa.Column("observed_at", sa.DateTime(timezone=True)), sa.Column("source", sa.String(255)),
                    sa.Column("confidence", sa.Float), demo())
    op.create_index("ix_flood_polygons_analysis_id", "flood_polygons", ["analysis_id"])

    op.create_table("village_impact_scores", *base(),
                    sa.Column("village_id", UUID, sa.ForeignKey("villages.id"), nullable=False),
                    sa.Column("score", sa.Float, nullable=False),
                    sa.Column("factors", postgresql.JSONB, nullable=False),
                    sa.Column("weights", postgresql.JSONB, nullable=False),
                    sa.Column("computed_at", sa.DateTime(timezone=True), nullable=False),
                    sa.CheckConstraint("score >= 0 and score <= 1", name="ck_score_range"))
    op.create_index("ix_village_impact_scores_village_id", "village_impact_scores", ["village_id"])

    op.create_table("relief_requests", *base(),
                    sa.Column("incident_id", UUID, sa.ForeignKey("incidents.id")),
                    sa.Column("village_id", UUID, sa.ForeignKey("villages.id")),
                    sa.Column("block_id", UUID, sa.ForeignKey("blocks.id")),
                    sa.Column("title", sa.String(200), nullable=False), sa.Column("description", sa.Text),
                    sa.Column("status", sa.String(20), nullable=False, server_default="open"),
                    sa.Column("priority", sa.Integer, nullable=False, server_default="3"), demo(),
                    sa.CheckConstraint(f"status in ({sql_in(RELIEF_STATUSES)})", name="ck_relief_status"))
    for c in ("incident_id", "village_id", "block_id", "status"):
        op.create_index(f"ix_relief_requests_{c}", "relief_requests", [c])

    op.create_table("volunteer_assignments", *base(),
                    sa.Column("incident_id", UUID, sa.ForeignKey("incidents.id")),
                    sa.Column("relief_request_id", UUID, sa.ForeignKey("relief_requests.id")),
                    sa.Column("volunteer_id", UUID, sa.ForeignKey("users.id"), nullable=False),
                    sa.Column("assigned_by", UUID, sa.ForeignKey("users.id")),
                    sa.Column("status", sa.String(20), nullable=False, server_default="assigned"),
                    sa.Column("notes", sa.Text))
    for c in ("incident_id", "relief_request_id", "volunteer_id", "assigned_by"):
        op.create_index(f"ix_volunteer_assignments_{c}", "volunteer_assignments", [c])

    op.create_table("audit_logs", *base(), sa.Column("actor_id", UUID, sa.ForeignKey("users.id")),
                    sa.Column("action", sa.String(100), nullable=False), sa.Column("entity", sa.String(60), nullable=False),
                    sa.Column("entity_id", sa.String(64)), sa.Column("detail", postgresql.JSONB))
    op.create_index("ix_audit_logs_actor_id", "audit_logs", ["actor_id"])
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])


def downgrade() -> None:
    for t in ("audit_logs", "volunteer_assignments", "relief_requests", "village_impact_scores", "flood_polygons",
              "flood_analyses", "satellite_images", "incident_verifications", "incident_photos", "incidents",
              "infrastructure"):
        op.drop_table(t)
