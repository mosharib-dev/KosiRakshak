"""Flood segmentation interface (Phase 5).

Two methods share one result shape:

1. ``threshold`` (always available, NOT machine learning): Otsu threshold on one backscatter or intensity band.
   Low values are treated as candidate open water. It is a classical baseline. Permanent water, radar shadow
   and smooth bare soil can also be dark, so results need expert review and are not validated.

2. ``model`` (PyTorch U-Net): runs only when BOTH trained weights exist at settings.flood_model_weights AND
   torch is importable. Otherwise ``model_status()`` returns the exact message
   "AI inference unavailable: no trained model weights configured." No accuracy is claimed for any method.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from app.core.config import settings
from app.core.constants import RASTER_MAX_PIXELS

log = logging.getLogger(__name__)
REPO_ROOT = Path(__file__).resolve().parents[3]
UNAVAILABLE_MESSAGE = "AI inference unavailable: no trained model weights configured."
TILE = 256
THRESHOLD_LOW_CONTRAST = 3.0  # d' below this: the two classes overlap too much to trust the threshold


@dataclass
class SegmentationResult:
    flood: np.ndarray           # bool, True = flood
    probability: np.ndarray | None  # float32 0..1 when the method produces one
    method: str
    model_version: str
    threshold: float | None
    threshold_units: str
    low_contrast: bool
    notes: list[str]


# ---------- threshold baseline ----------
def otsu_threshold(values: np.ndarray) -> tuple[float, float]:
    """Return (threshold, d') where d' is the gap between the two classes in units of their pooled spread.

    A single unimodal Gaussian split at its median gives d' of about 1.6, so d' separates "two populations"
    from "one population" far better than Otsu's variance ratio, which is about 0.64 for any Gaussian.
    """
    if values.size < 2:
        raise ValueError("not enough valid pixels to compute a threshold")
    lo, hi = np.percentile(values, [1, 99])
    clipped = np.clip(values, lo, hi)
    if hi <= lo:
        return float(lo), 0.0
    hist, edges = np.histogram(clipped, bins=256, range=(lo, hi))
    hist = hist.astype(np.float64)
    centers = (edges[:-1] + edges[1:]) / 2
    total = hist.sum()
    w = np.cumsum(hist)
    m = np.cumsum(hist * centers)
    mu_t = m[-1]
    with np.errstate(divide="ignore", invalid="ignore"):
        w0 = w / total
        mu0 = np.where(w > 0, m / np.maximum(w, 1e-12), 0.0)
        mu1 = np.where(total - w > 0, (mu_t - m) / np.maximum(total - w, 1e-12), 0.0)
        between = w0 * (1 - w0) * (mu0 - mu1) ** 2
    between = np.nan_to_num(between)
    idx = int(np.argmax(between))
    t = float(centers[idx])
    lower, upper = values[values < t], values[values >= t]
    if lower.size < 2 or upper.size < 2:
        return t, 0.0
    pooled = np.sqrt((lower.var() + upper.var()) / 2) + 1e-12
    dprime = float((upper.mean() - lower.mean()) / pooled)
    return t, max(dprime, 0.0)


def threshold_segment(arr: np.ndarray, valid: np.ndarray, threshold: float | None = None,
                      units: str = "band units") -> SegmentationResult:
    if not valid.any():
        raise ValueError("the selected band has no valid pixels")
    notes: list[str] = []
    if threshold is None:
        t, sep = otsu_threshold(arr[valid])
        low = sep < THRESHOLD_LOW_CONTRAST
        if low:
            notes.append("Low contrast between dark and bright pixels. The Otsu threshold may be unreliable.")
    else:
        t, sep, low = float(threshold), None, False
        notes.append("Manual threshold supplied by the operator.")
    flood = valid & (arr < t)
    return SegmentationResult(flood=flood, probability=None, method="threshold_otsu" if threshold is None else "threshold_manual",
                              model_version="threshold-baseline-v1", threshold=t, threshold_units=units,
                              low_contrast=low, notes=notes)


# ---------- optional U-Net ----------
def _weights_path() -> Path:
    p = Path(settings.flood_model_weights)
    return p if p.is_absolute() else REPO_ROOT / p


def model_status() -> dict:
    """What the model method can do right now. Never claims a trained model without weights."""
    weights = _weights_path()
    if not weights.is_file():
        return {"available": False, "message": UNAVAILABLE_MESSAGE, "weights_path": str(weights)}
    try:
        import torch  # noqa: F401
    except ImportError:
        return {"available": False, "message": "AI inference unavailable: PyTorch is not installed.",
                "weights_path": str(weights)}
    return {"available": True, "message": "Trained weights and PyTorch found.", "weights_path": str(weights)}


def model_segment(arr: np.ndarray, valid: np.ndarray) -> SegmentationResult:
    """Tiled U-Net inference. Input is normalised per scene to 0..1 from the 1st-99th percentile."""
    status = model_status()
    if not status["available"]:
        raise ModelUnavailable(status["message"])
    import torch

    from app.ai.unet import FloodUNet

    weights = _weights_path()
    net = FloodUNet()
    state = torch.load(weights, map_location="cpu", weights_only=True)
    net.load_state_dict(state["model"] if isinstance(state, dict) and "model" in state else state)
    net.eval()

    lo, hi = np.percentile(arr[valid], [1, 99])
    norm = np.clip((arr - lo) / max(hi - lo, 1e-6), 0, 1).astype(np.float32)
    norm[~valid] = 0.0
    h, w = norm.shape
    prob = np.zeros((h, w), dtype=np.float32)
    with torch.no_grad():
        for y in range(0, h, TILE):
            for x in range(0, w, TILE):
                patch = np.zeros((TILE, TILE), dtype=np.float32)
                chunk = norm[y:y + TILE, x:x + TILE]
                patch[:chunk.shape[0], :chunk.shape[1]] = chunk
                t = torch.from_numpy(patch)[None, None]
                out = torch.sigmoid(net(t))[0, 0].numpy()
                prob[y:y + chunk.shape[0], x:x + chunk.shape[1]] = out[:chunk.shape[0], :chunk.shape[1]]
    flood = valid & (prob >= 0.5)
    return SegmentationResult(flood=flood, probability=prob, method="unet", model_version=weights.name,
                              threshold=0.5, threshold_units="probability", low_contrast=False,
                              notes=["Output from the configured trained U-Net weights."])


class ModelUnavailable(RuntimeError):
    pass


def check_pixel_budget(width: int, height: int) -> None:
    if width * height > RASTER_MAX_PIXELS:
        raise ValueError("raster too large for in-memory processing")
