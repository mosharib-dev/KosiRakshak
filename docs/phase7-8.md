# Phase 7: train (Colab, GPU runtime)
    !git clone <your repo url> app && cd app && pip -q install rasterio
    from google.colab import auth; auth.authenticate_user()   # if gsutil asks
    %cd app
    !python ml/train_flood_unet.py
Download `ml/models/flood_unet.pt` and `metrics.json` into your local `ml/models/`, then `pip install torch`.
Data: Sen1Floods11. Cite it and record its licence from the dataset page.

# Phase 8: Kosi test (suggested event: late Sept / early Oct 2024)
1. Villages: DataMeet Indian Village Boundaries (ODbL, Census 2001). `python ml/prepare_villages.py bihar.geojson villages.geojson`,
   then import with source "DataMeet (ODbL)". Old census names and boundaries: spot-check them.
2. Roads and facilities: `cd backend && python -m app.geospatial.osm`
3. Scene (Google Earth Engine): `COPERNICUS/S1_GRD`, IW, over Supaul, one date just after the Birpur release,
   select `VH`, export GeoTIFF at 10-30 m in EPSG:4326 (dB values). Export a smaller area if the app rejects the size.
4. Upload in the app, run model mode on band 1, save the flood polygons as GeoJSON.
5. Official map: NRSC/Bhuvan or Bihar flood (FMIS) inundation layer for the SAME date. Record its terms of use.
   If it is only an image, georeference and digitise it in QGIS.
6. `python ml/compare_inundation.py predicted.geojson official.geojson --aoi aoi.geojson --permanent-water river.geojson`
7. Report the numbers, both dates, and the known differences.
