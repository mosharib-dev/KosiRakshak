"""incident workflow: reported village, AI suggestion metadata, resolution time, internal notes

Revision ID: 0004
Revises: 0003
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.core.constants import SEVERITIES, VERIFICATION_DECISIONS, sql_in

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

OLD_DECISIONS = "decision in ('verified','rejected','needs_info')"


def upgrade() -> None:
    op.add_column("incidents", sa.Column("reported_village", sa.String(200), nullable=True))
    op.add_column("incidents", sa.Column("ai_severity", sa.String(10), nullable=True))
    op.add_column("incidents", sa.Column("ai_keywords", postgresql.JSONB, nullable=True))
    op.add_column("incidents", sa.Column("ai_model_version", sa.String(100), nullable=True))
    op.add_column("incidents", sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True))
    op.create_check_constraint("ck_incident_ai_severity", "incidents",
                               f"ai_severity is null or ai_severity in ({sql_in(SEVERITIES)})")
    op.drop_constraint("ck_verif_decision", "incident_verifications", type_="check")
    op.create_check_constraint("ck_verif_decision", "incident_verifications",
                               f"decision in ({sql_in(VERIFICATION_DECISIONS)})")


def downgrade() -> None:
    op.execute("update incident_verifications set decision = 'needs_info' where decision = 'note'")
    op.drop_constraint("ck_verif_decision", "incident_verifications", type_="check")
    op.create_check_constraint("ck_verif_decision", "incident_verifications", OLD_DECISIONS)
    op.drop_constraint("ck_incident_ai_severity", "incidents", type_="check")
    for col in ("resolved_at", "ai_model_version", "ai_keywords", "ai_severity", "reported_village"):
        op.drop_column("incidents", col)
