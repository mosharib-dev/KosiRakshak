# Kosi test: 1 October 2024

| Run | IoU | Precision | Recall | F1 | Model km2 | NRSC km2 |
|---|---|---|---|---|---|---|
| A: permanent water excluded | 0.076 | 0.081 | 0.562 | 0.142 | 159.0 | 23.0 |
| B: NRSC river and water also excluded | 0.125 | 0.138 | 0.562 | 0.222 | 93.7 | 23.0 |

The U-Net detected 56% of the flood area mapped by NRSC, but only 8-14% of the
area it flagged matched. It is not reliable enough to use as a Kosi flood map
without checking.

## Method
- Model input: Sentinel-1 VH. Official map: NRSC 2024/FL/BR 01102024 (Resourcesat-2 AWiFS, optical).
- Compared inside the area covered by the radar pass, the screenshot and Bihar.
  Nepal was removed after a first run showed NRSC does not map it.

## Limitations
- NRSC layer extracted by colour from a georeferenced screenshot (mean error 4.6 pixels).
- The sensors differ in type and resolution.
- The app keeps only the 1,000 largest predicted patches.
- NRSC is itself a satellite product, not ground truth.
- Causes of the disagreement have not been tested.
