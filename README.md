# KosiRakshak Web

AI-assisted flood impact assessment platform, pilot region: Supaul, Bihar.
Complements official systems; it does not issue warnings or forecasts.

## Status
| Phase | Scope | State |
|---|---|---|
| 1 | Scaffold, FastAPI, PostGIS, Alembic | Done |
| 2 | Auth + RBAC, all 16 tables, dashboard API, React shell | Done |
| 3 | Leaflet map, GeoJSON/OSM import, village intelligence + scoring | Done |
| 4 | Incident reporting + photos, TF-IDF incident classifier, verification workflow, relief queue | Done (see Phase 4) |
| 5 | GeoTIFF upload, threshold flood baseline, U-Net interface (no weights yet), flood polygons, previews | Done (see Phase 5) |
| 6 | Analytics and exports, frontend tests, documentation | Not started |

No flood-segmentation model weights exist. AI inference is an open research/training task.

## Run (Windows Git Bash; Docker Desktop must be running)
```bash
docker compose up -d db              # PostGIS on host port 5433
cd backend
python -m venv .venv && source .venv/Scripts/activate
pip install -r requirements.txt
alembic upgrade head                 # creates all tables (0001 to 0005)
python -m app.database.seed          # roles, demo users, Supaul block names, demo incidents
python -m app.database.seed_geo      # SYNTHETIC demo villages/flood polygon/facilities (labelled DEMO)
pytest                               # creates kosirakshak_test DB automatically
uvicorn app.main:app --reload --port 8000
# second terminal
cd frontend && npm install && npm run dev    # http://localhost:5173
```

## Demo accounts (DEMO ONLY, password `Demo@12345`)
admin@, coordinator@, volunteer@, citizen@ + `kosirakshak-demo.org`

## Security model
- Self-registration always creates the `public` role; only an admin can change roles (audited).
- Roles are enforced on the backend from the database, not from the token claim.
- bcrypt password hashing; JWT access tokens; login/register rate limited (in-memory, single process).
- Public dashboard endpoints never return contact details.

## Data honesty
- Dashboard shows a data-status label: LIVE / HISTORICAL / DEMO / DATA UNAVAILABLE.
- Seed creates Supaul block NAMES only (no geometry) and demo incidents without coordinates. No village or boundary is invented, so village counts stay 0 until an authentic dataset is imported (Phase 3).
- Verify the block list against the official Supaul list before real use.

## Known limitations
- Dashboard chunk is ~390 kB (charts); heavier pages are lazy-loaded.
- `components/ui.tsx` holds shadcn-style primitives; the shadcn CLI is not used yet.
- No frontend tests yet (Phase 6); backend has 18 tests.

## Phase 3: geodata
- `python -m app.database.seed_geo`: synthetic, DEMO-labelled placeholders (not real villages or a real flood) so the map works offline. Re-running replaces them.
- Admin > Import GeoJSON: villages, infrastructure, flood polygons, block/district boundaries. WGS84 only, must fall inside Bihar bounds, source label required, re-import with the same source replaces earlier rows. Population values are ignored unless a `population_source` property is given.
- `python -m app.geospatial.osm --dry-run`: fetches schools, health facilities, main roads and village/hamlet points from the public Overpass API into `data/raw/` with a fetch log (ODbL, attribution required). The default bounding box is approximate, not an administrative boundary. **Not yet run against the live service; test with --dry-run first.**
- Village priority = weighted sum of flood impact, access problems, verified incident severity and flooded critical facilities (weights editable by admins). Preliminary prioritisation only. Villages with no flood data and no reports show "Insufficient data", never "safe".
- Authentic village/block boundaries are not bundled; obtain a properly licensed dataset and import it.

## Phase 4: incidents, photos, classification, relief
- **Public reporting** `POST /api/incidents` (multipart; anonymous allowed; up to 3 photos, JPEG/PNG/WebP, 5 MB each). New reports are `pending` and get a reference such as `INC-1A2B3C4D`. Public endpoints never return contact details.
- **Photos** are checked by their bytes (not the filename or MIME header), re-encoded to remove EXIF/GPS metadata, stored under random names, and served only to the reporter and staff with `Cache-Control: private, no-store`.
- **Visibility:** the public sees only `verified` and `resolved` reports. Reporters see their own. Coordinators and administrators see everything, including contact details, AI suggestions and internal notes. `GET /api/incidents/track/{reference}` lets anyone check a status by reference.
- **Workflow:** `POST /api/incidents/{id}/verify` (verified needs a severity; rejected and needs-info need a note), `PATCH /api/incidents/{id}/status` (transitions enforced on the server; rejected and resolved need a note), `POST /api/incidents/{id}/notes` (internal). Every change is audit-logged.
- **Relief:** verified medium or high severity reports, and rescue or health reports, enter `GET /api/relief/priorities`. Assign active volunteers with `POST /api/relief/assignments`. Close with `PATCH /api/relief/requests/{id}`, which requires a note. The queue is an ordering aid, not a dispatch system.
- **AI classification** `POST /api/ai/classify-incident` returns a suggested category, probability, rule-based severity hint and keywords. Nothing is stored and nothing is decided. The reporter's category and the human's decisions always take precedence.

### Classifier: what it is and is not
- TF-IDF (character 2-4 grams plus words) and logistic regression, scikit-learn, run locally. Model version is a hash of the training file.
- Trained on `ml/datasets/incident_bootstrap.csv`: 72 hand-written Hindi and English examples, 8 per category. It is a pipeline bootstrap, not real data. **No accuracy has been measured, and none may be claimed.** It has not been tested on Bhojpuri, Maithili or Angika.
- Severity suggestions come from a simple keyword and category rule. They are not validated.
- `GET /api/ai/classifier` reports this status.

## Phase 5: satellite uploads and flood analysis
- **Upload** `POST /api/satellite/images` (coordinator or admin; `.tif`/`.tiff`, up to 100 MB). The file's bytes, CRS, transform (north-up only), size (25 million pixels maximum) and band data type are checked before storage. Only a file carrying the tag `DATA_STATUS=DEMO` is labelled demo, so users cannot mark real data as demo.
- **Threshold baseline** (always available, **not machine learning**): Otsu threshold on one band, or a manual threshold. Low values are flagged as candidate open water. Dark non-water surfaces such as radar shadow, smooth soil and roads can also be flagged, so results need expert review. A scene whose dark and bright populations overlap (d′ < 3) is flagged as low contrast.
- **AI model** (`mode=model`): a PyTorch U-Net in `backend/app/ai/unet.py`. It runs only when trained weights exist at `ml/models/flood_unet.pt` and PyTorch is installed. Otherwise the analysis is stored with status `unavailable` and the message `AI inference unavailable: no trained model weights configured.` **No trained weights are included, and the U-Net has not been trained or tested on real data.**
- **Area**: flooded pixels multiplied by each row's ground area. For geographic coordinates these are computed on the WGS84 ellipsoid with pyproj, so a 1°×1° cell at the equator comes to 12,308.8 km². Projected rasters use the exact pixel area.
- **Outputs**: a flood polygon (multipolygon, EPSG:4326) shown on the map as an unverified AI layer, a preview PNG with the flood mask overlaid, and a results record with the threshold, pixel counts, warnings and limitations.
- **Public**: `GET /api/ai/analyses` and `GET /api/ai/analyses/{id}` return only completed analyses. Previews are staff only.
- **Demo data**: `python -m app.geospatial.demo_raster` writes `data/demo/DEMO_synthetic_sar_channel.tif`. It is synthetic, with a meandering dark channel, ponds, and a nodata border. It is not satellite data.
- **Status**: `GET /api/ai/status` reports each method and whether it is available. It reports `accuracy_reported: false`.

## Tests
`pytest` runs 96 backend tests (1 skipped without PyTorch) against a real PostGIS test database (`kosirakshak_test`, rebuilt each run). Phase 5 tests cover GeoTIFF validation, geodesic areas checked against the WGS84 reference, Otsu and segmentation accuracy on a synthetic scene, low-contrast detection, nodata handling, upload and role rules, the end-to-end analysis with an independently computed area, and the honest unavailable state. Earlier-phase tests still run. Frontend tests are a Phase 6 item.

 against a real PostGIS test database (`kosirakshak_test`, rebuilt each run). Phase 4 tests cover reporting, spoofed images, EXIF stripping, private photos, visibility, contact privacy, verification and transition rules, notes, relief assignment, and an end-to-end flow from submission to dashboard update. Frontend tests are a Phase 6 item.

## Phase 6: Analytics & Reports
`pip install -r requirements.txt` (adds fpdf2), then open Analytics & Reports as coordinator/admin.
API: `GET /api/reports/summary`, `GET /api/reports/export?format=csv|pdf` (params: start, end, demo).
Limitations: PDF core fonts cannot print Hindi (shown as ?).
