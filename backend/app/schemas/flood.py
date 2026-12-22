import uuid
from typing import Literal

from pydantic import BaseModel, Field


class FloodAnalysisIn(BaseModel):
    satellite_image_id: uuid.UUID
    mode: Literal["threshold", "model"] = "threshold"
    band: int = Field(1, ge=1, le=99)
    # Manual threshold in the band's own units (e.g. dB). Omit to use Otsu.
    threshold: float | None = Field(None, ge=-200, le=200)
