import uuid
from datetime import date, datetime

from geoalchemy2 import Geometry
from sqlalchemy import (Boolean, CheckConstraint, Date, DateTime, Float, ForeignKey, Integer, String, Text)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.constants import (ANALYSIS_MODES, ANALYSIS_STATUSES, INCIDENT_CATEGORIES, INCIDENT_STATUSES,
                                INFRA_KINDS, RELIEF_STATUSES, SEVERITIES, VERIFICATION_DECISIONS, sql_in)
from app.database.base import Base
from app.models.mixins import Timestamps, UUIDPK


def fk(table: str, nullable: bool = True):
    return mapped_column(UUID(as_uuid=True), ForeignKey(f"{table}.id"), nullable=nullable, index=True)


def new_reference() -> str:
    return "INC-" + uuid.uuid4().hex[:8].upper()


class Infrastructure(UUIDPK, Timestamps, Base):
    __tablename__ = "infrastructure"
    __table_args__ = (CheckConstraint(f"kind in ({sql_in(INFRA_KINDS)})", name="ck_infra_kind"),)
    name: Mapped[str | None] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    location = mapped_column(Geometry("POINT", srid=4326, spatial_index=True))
    geom = mapped_column(Geometry("GEOMETRY", srid=4326, spatial_index=True))
    block_id: Mapped[uuid.UUID | None] = fk("blocks")
    source: Mapped[str | None] = mapped_column(String(255))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Incident(UUIDPK, Timestamps, Base):
    __tablename__ = "incidents"
    __table_args__ = (
        CheckConstraint(f"category in ({sql_in(INCIDENT_CATEGORIES)})", name="ck_incident_category"),
        CheckConstraint(f"status in ({sql_in(INCIDENT_STATUSES)})", name="ck_incident_status"),
        CheckConstraint(f"severity is null or severity in ({sql_in(SEVERITIES)})", name="ck_incident_severity"),
        CheckConstraint(f"ai_severity is null or ai_severity in ({sql_in(SEVERITIES)})", name="ck_incident_ai_severity"),
    )
    reference: Mapped[str] = mapped_column(String(20), unique=True, index=True, default=new_reference)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", index=True)
    severity: Mapped[str | None] = mapped_column(String(10))
    # AI suggestions only; never authoritative. Human reviewers set category/severity/status.
    ai_category: Mapped[str | None] = mapped_column(String(40))
    ai_confidence: Mapped[float | None] = mapped_column(Float)
    ai_severity: Mapped[str | None] = mapped_column(String(10))
    ai_keywords = mapped_column(JSONB)
    ai_model_version: Mapped[str | None] = mapped_column(String(100))
    reported_village: Mapped[str | None] = mapped_column(String(200))  # free text; villages may not be loaded
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    village_id: Mapped[uuid.UUID | None] = fk("villages")
    block_id: Mapped[uuid.UUID | None] = fk("blocks")
    location = mapped_column(Geometry("POINT", srid=4326, spatial_index=True))
    incident_date: Mapped[date | None] = mapped_column(Date)
    contact_info: Mapped[str | None] = mapped_column(String(255))  # PRIVATE: never returned by public APIs
    reporter_id: Mapped[uuid.UUID | None] = fk("users")
    resolution_notes: Mapped[str | None] = mapped_column(Text)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class IncidentPhoto(UUIDPK, Timestamps, Base):
    __tablename__ = "incident_photos"
    incident_id: Mapped[uuid.UUID] = fk("incidents", nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)


class IncidentVerification(UUIDPK, Timestamps, Base):
    __tablename__ = "incident_verifications"
    __table_args__ = (CheckConstraint(f"decision in ({sql_in(VERIFICATION_DECISIONS)})", name="ck_verif_decision"),)
    incident_id: Mapped[uuid.UUID] = fk("incidents", nullable=False)
    verifier_id: Mapped[uuid.UUID] = fk("users", nullable=False)
    decision: Mapped[str] = mapped_column(String(20), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)


class SatelliteImage(UUIDPK, Timestamps, Base):
    __tablename__ = "satellite_images"
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_path: Mapped[str] = mapped_column(String(500), nullable=False)
    sensor: Mapped[str | None] = mapped_column(String(100))
    crs: Mapped[str | None] = mapped_column(String(100))
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    band_count: Mapped[int | None] = mapped_column(Integer)
    acquired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    bbox = mapped_column(Geometry("POLYGON", srid=4326, spatial_index=True))
    uploaded_by: Mapped[uuid.UUID | None] = fk("users")
    raster_meta = mapped_column(JSONB)  # validated GeoTIFF metadata: dtype, nodata, pixel size, tags
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class FloodAnalysis(UUIDPK, Timestamps, Base):
    __tablename__ = "flood_analyses"
    __table_args__ = (
        CheckConstraint(f"status in ({sql_in(ANALYSIS_STATUSES)})", name="ck_analysis_status"),
        CheckConstraint(f"mode in ({sql_in(ANALYSIS_MODES)})", name="ck_analysis_mode"),
    )
    satellite_image_id: Mapped[uuid.UUID | None] = fk("satellite_images")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued", index=True)
    mode: Mapped[str] = mapped_column(String(20), nullable=False)
    model_version: Mapped[str | None] = mapped_column(String(100))
    flooded_area_km2: Mapped[float | None] = mapped_column(Float)
    result_path: Mapped[str | None] = mapped_column(String(500))
    message: Mapped[str | None] = mapped_column(Text)
    results = mapped_column(JSONB)  # area, pixel counts, threshold, warnings, limitations
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID | None] = fk("users")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class FloodPolygon(UUIDPK, Timestamps, Base):
    __tablename__ = "flood_polygons"
    analysis_id: Mapped[uuid.UUID | None] = fk("flood_analyses")
    geom = mapped_column(Geometry("MULTIPOLYGON", srid=4326, spatial_index=True), nullable=False)
    observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source: Mapped[str | None] = mapped_column(String(255))
    confidence: Mapped[float | None] = mapped_column(Float)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class VillageImpactScore(UUIDPK, Timestamps, Base):
    __tablename__ = "village_impact_scores"
    __table_args__ = (CheckConstraint("score >= 0 and score <= 1", name="ck_score_range"),)
    village_id: Mapped[uuid.UUID] = fk("villages", nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    factors = mapped_column(JSONB, nullable=False)
    weights = mapped_column(JSONB, nullable=False)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ReliefRequest(UUIDPK, Timestamps, Base):
    __tablename__ = "relief_requests"
    __table_args__ = (CheckConstraint(f"status in ({sql_in(RELIEF_STATUSES)})", name="ck_relief_status"),)
    incident_id: Mapped[uuid.UUID | None] = fk("incidents")
    village_id: Mapped[uuid.UUID | None] = fk("villages")
    block_id: Mapped[uuid.UUID | None] = fk("blocks")
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open", index=True)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=3)  # 1 highest .. 5 lowest
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class VolunteerAssignment(UUIDPK, Timestamps, Base):
    __tablename__ = "volunteer_assignments"
    incident_id: Mapped[uuid.UUID | None] = fk("incidents")
    relief_request_id: Mapped[uuid.UUID | None] = fk("relief_requests")
    volunteer_id: Mapped[uuid.UUID] = fk("users", nullable=False)
    assigned_by: Mapped[uuid.UUID | None] = fk("users")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="assigned")
    notes: Mapped[str | None] = mapped_column(Text)


class AuditLog(UUIDPK, Timestamps, Base):
    __tablename__ = "audit_logs"
    actor_id: Mapped[uuid.UUID | None] = fk("users")
    action: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    entity: Mapped[str] = mapped_column(String(60), nullable=False)
    entity_id: Mapped[str | None] = mapped_column(String(64))
    detail = mapped_column(JSONB)
