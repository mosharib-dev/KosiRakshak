import pytest

from app.ai.incident_classifier import (IncidentClassifier, get_classifier, load_rows, suggest_severity)
from app.core.constants import INCIDENT_CATEGORIES


def test_bootstrap_dataset_covers_every_category():
    rows = load_rows()
    counts = {c: sum(1 for _, cat in rows if cat == c) for c in INCIDENT_CATEGORIES}
    assert all(n >= 5 for n in counts.values()), counts


def test_classifier_output_is_a_labelled_suggestion():
    out = get_classifier().classify("पुल टूट गया है, पैदल भी पार करना खतरनाक है")
    assert out["status"] == "suggestion"
    assert out["category"] in INCIDENT_CATEGORIES
    assert 0 <= out["confidence"] <= 1
    assert [t["category"] for t in out["top_categories"]][0] == out["category"]
    assert out["suggested_severity"] in ("low", "medium", "high")
    assert all(isinstance(k, str) for k in out["keywords"])
    assert "not been evaluated" in out["limitations"] and out["model_version"].startswith("tfidf-logreg")


@pytest.mark.parametrize("text, expected", [
    ("पानी घरों में घुस गया है और लोग परेशान हैं", "flooding"),          # Hindi
    ("Water entered the houses and families are troubled", "flooding"),  # English
    ("Bridge is broken and unsafe to cross", "bridge_damaged"),
    ("Hand pump is underwater, no drinking water", "drinking_water_issue"),
    ("Please update the register of affected families", "other"),
])
def test_smoke_examples_classify_as_expected(text, expected):
    # Smoke tests on the bootstrap model only. They are NOT an accuracy measurement.
    assert get_classifier().classify(text)["category"] == expected


def test_keywords_are_model_derived_and_skip_stopwords():
    kws = get_classifier().classify("Family trapped on the roof, need a boat urgently")["keywords"]
    assert kws and all(len(k) >= 3 for k in kws)
    assert not any(k.lower() in ("the", "on", "need") for k in kws)


def test_too_short_text_is_refused():
    with pytest.raises(ValueError):
        get_classifier().classify("hi")


def test_unknown_category_in_dataset_is_refused(tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_text("text,category\nhello there friend,dancing\n", encoding="utf-8")
    with pytest.raises(ValueError, match="unknown categories"):
        load_rows(bad)


def test_severity_heuristic_never_marks_routine_reports_high():
    assert suggest_severity("rescue_assistance_request", "anything") == "high"
    assert suggest_severity("other", "people trapped in a house") == "high"
    assert suggest_severity("road_blocked", "road is under water") == "medium"
    assert suggest_severity("other", "camp register needs an update") == "low"


def test_model_trains_from_rows_deterministically_enough_to_predict():
    clf = IncidentClassifier.train(load_rows(), "test")
    assert set(clf.classes) == set(INCIDENT_CATEGORIES)
