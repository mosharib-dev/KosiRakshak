# Research methodology (draft)

## Question
How can satellite observations and community reports help prioritise field assessment in Supaul without claiming to forecast floods?

## Method
1. Flood mapping: train a U-Net on labelled Sentinel-1 SAR flood masks. Split by flood event, not by tile, to avoid leakage. Report IoU, precision, recall and F1 on unseen events.
2. Report classification: TF-IDF + Logistic Regression baseline. Report macro F1 separately for Hindi and English.
3. Prioritisation: transparent weighted score. Test how rankings change when the weights change.

## Status
The flood model still needs training and evaluation; no accuracy is claimed.

## Limitations
Reports are uneven across places. SAR can miss water under vegetation or in built-up areas. The score is not validated.

## API reference
Run the backend and open `/docs` (interactive) or `/openapi.json`.
