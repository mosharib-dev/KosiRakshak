# ML datasets

## incident_bootstrap.csv (Phase 4 classifier bootstrap)

- **What it is:** 72 short incident descriptions in Hindi (Devanagari) and English, 8 per category, written by the project team to bootstrap the TF-IDF + logistic regression incident classifier so the pipeline runs end to end.
- **What it is not:** It is not real community data, not representative of Bihari dialects (Maithili, Bhojpuri, Angika), and has not been split, cross-validated or evaluated. **No accuracy figure may be claimed from it.**
- **Replacement:** Replace or extend it with anonymised, consented, labelled reports reviewed by coordinators. Keep a held-out test set that is never used for tuning, and record the dataset's provenance and licence here before using it.
