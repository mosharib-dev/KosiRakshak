import uuid

from geoalchemy2 import Geometry
from sqlalchemy import Boolean, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.models.mixins import Timestamps, UUIDPK


class District(UUIDPK, Timestamps, Base):
    __tablename__ = "districts"
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    geom = mapped_column(Geometry("MULTIPOLYGON", srid=4326, spatial_index=True), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    source: Mapped[str | None] = mapped_column(String(255))


class Block(UUIDPK, Timestamps, Base):
    __tablename__ = "blocks"
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    district_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("districts.id"), index=True)
    geom = mapped_column(Geometry("MULTIPOLYGON", srid=4326, spatial_index=True), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    source: Mapped[str | None] = mapped_column(String(255))


class Village(UUIDPK, Timestamps, Base):
    __tablename__ = "villages"
    name: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    block_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("blocks.id"), index=True)
    # Point is always available; polygon only if an authentic boundary dataset is imported.
    location = mapped_column(Geometry("POINT", srid=4326, spatial_index=True), nullable=True)
    boundary = mapped_column(Geometry("MULTIPOLYGON", srid=4326, spatial_index=True), nullable=True)
    population: Mapped[int | None] = mapped_column()  # only with a credible source
    population_source: Mapped[str | None] = mapped_column(String(255))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    source: Mapped[str | None] = mapped_column(String(255))
