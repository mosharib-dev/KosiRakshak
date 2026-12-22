"""Lightweight, free, locally executed incident classifier (Phase 4).

Pipeline: character n-gram TF-IDF (robust to Devanagari and to spelling variation) + word TF-IDF,
fed to a logistic regression. Output is a SUGGESTION. A human reviewer decides category, severity
and status. Nothing here has been evaluated on real reports, so no accuracy is claimed.
"""
from __future__ import annotations

import csv
import hashlib
import re
from functools import lru_cache
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, Pipeline

from app.core.constants import INCIDENT_CATEGORIES, RESCUE_CATEGORIES

DATASET_PATH = Path(__file__).resolve().parents[3] / "ml" / "datasets" / "incident_bootstrap.csv"
# Split on whitespace and punctuation only. Python's \w drops Devanagari vowel signs, so we avoid it.
_TOKEN_PATTERN = r"[^\s.,!?;:()\[\]\"'।॥/\-]+"
MIN_TEXT_CHARS = 5

# Rule-based severity heuristic (NOT validated). Only used as a suggestion.
HIGH_RISK_TERMS = re.compile(
    r"फंस|फँस|बह गया|बह गए|मौत|घायल|सांप|साँप|गर्भवती|बचाव|तुरंत|"
    r"trapped|stranded|swept|drown|injur|dead|died|collapse|rescue|emergency|urgent",
    re.IGNORECASE,
)
# Common English and Hindi function words that must not be shown as "reasons" for a suggestion.
STOPWORDS = {
    "the", "and", "for", "with", "since", "has", "have", "are", "was", "not", "but", "from", "into", "near",
    "this", "that", "there", "their", "they", "our", "its", "all", "any", "out", "two", "three", "days", "day",
    "है", "हैं", "का", "की", "के", "में", "से", "को", "और", "पर", "नहीं", "गया", "गई", "गए", "हो", "रहा",
    "रही", "रहे", "लिए", "यह", "वह", "कि", "भी", "एक", "कर", "रहा", "हुआ", "हुई",
}
MEDIUM_CATEGORIES = {"flooding", "road_blocked", "bridge_damaged", "house_damage",
                     "drinking_water_issue", "electricity_disruption"}

LIMITATIONS = ("AI suggestion only. The reporter's chosen category and human verification take precedence. "
               "The model was bootstrapped on a small hand-written set and has not been evaluated on real "
               "reports; it has not been tested on Bhojpuri, Maithili or Angika.")


def load_rows(path: Path = DATASET_PATH) -> list[tuple[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        rows = [(r["text"].strip(), r["category"].strip())
                for r in csv.DictReader(f) if r.get("text") and r.get("category")]
    unknown = sorted({c for _, c in rows if c not in INCIDENT_CATEGORIES})
    if unknown:
        raise ValueError(f"dataset has unknown categories: {unknown}")
    return rows


def dataset_version(path: Path = DATASET_PATH) -> str:
    return "tfidf-logreg-bootstrap-" + hashlib.sha256(path.read_bytes()).hexdigest()[:8]


def suggest_severity(category: str, text: str) -> str:
    """Heuristic: high-risk wording or rescue/health categories -> high. Never overrides a human."""
    if category in RESCUE_CATEGORIES or HIGH_RISK_TERMS.search(text):
        return "high"
    if category in MEDIUM_CATEGORIES:
        return "medium"
    return "low"


class IncidentClassifier:
    def __init__(self, pipeline: Pipeline, version: str):
        self.pipeline = pipeline
        self.version = version
        self.classes = list(pipeline.named_steps["clf"].classes_)

    @classmethod
    def train(cls, rows: list[tuple[str, str]], version: str) -> "IncidentClassifier":
        if not rows:
            raise ValueError("no training rows")
        texts = [t for t, _ in rows]
        labels = [c for _, c in rows]
        features = FeatureUnion([
            ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), sublinear_tf=True)),
            ("word", TfidfVectorizer(analyzer="word", token_pattern=_TOKEN_PATTERN, ngram_range=(1, 2),
                                     sublinear_tf=True)),
        ])
        pipe = Pipeline([
            ("features", features),
            ("clf", LogisticRegression(max_iter=2000, C=10.0, class_weight="balanced")),
        ])
        pipe.fit(texts, labels)
        return cls(pipe, version)

    def _keywords(self, text: str, class_index: int, k: int = 5) -> list[str]:
        """Words that pushed the prediction toward the chosen class (model weights x tf-idf)."""
        features = self.pipeline.named_steps["features"]
        char_vec, word_vec = features.transformer_list[0][1], features.transformer_list[1][1]
        offset = len(char_vec.vocabulary_)
        x = word_vec.transform([text]).toarray().ravel()
        coef = self.pipeline.named_steps["clf"].coef_[class_index][offset:]
        contrib = x * coef
        names = word_vec.get_feature_names_out()
        order = np.argsort(-contrib)
        out: list[str] = []
        for i in order:
            if contrib[i] <= 0 or x[i] <= 0:
                break
            name = str(names[i])
            parts = name.split()
            if any(len(p) < 3 or p.lower() in STOPWORDS for p in parts):
                continue
            out.append(name)
            if len(out) == k:
                break
        return out

    def classify(self, text: str) -> dict:
        clean = " ".join(text.split())
        if len(clean) < MIN_TEXT_CHARS:
            raise ValueError(f"text must have at least {MIN_TEXT_CHARS} characters")
        probs = self.pipeline.predict_proba([clean])[0]
        order = np.argsort(-probs)
        best = int(order[0])
        category = self.classes[best]
        top = [{"category": self.classes[i], "confidence": round(float(probs[i]), 3)} for i in order[:3]]
        return {
            "status": "suggestion",
            "category": category,
            "confidence": round(float(probs[best]), 3),
            "top_categories": top,
            "suggested_severity": suggest_severity(category, clean),
            "keywords": self._keywords(clean, best),
            "model_version": self.version,
            "confidence_note": "Model probability on this text. It is not a calibrated accuracy figure.",
            "limitations": LIMITATIONS,
        }


@lru_cache(maxsize=1)
def get_classifier() -> IncidentClassifier:
    return IncidentClassifier.train(load_rows(), dataset_version())


if __name__ == "__main__":  # python -m app.ai.incident_classifier "text to classify"
    import json
    import sys

    text = " ".join(sys.argv[1:]) or "बाढ़ का पानी घरों में घुस गया है"
    print(json.dumps(get_classifier().classify(text), ensure_ascii=False, indent=2))
