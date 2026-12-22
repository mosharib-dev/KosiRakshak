"""Cut a state village file down to one district, ready for Admin > Import GeoJSON."""
import argparse, json
ap = argparse.ArgumentParser()
ap.add_argument("src"); ap.add_argument("out")
ap.add_argument("--district-key", default="DISTRICT"); ap.add_argument("--district", default="Supaul")
ap.add_argument("--name-key", default="NAME")
a = ap.parse_args()
feats = json.load(open(a.src, encoding="utf-8"))["features"]
keep = [{"type": "Feature", "geometry": f["geometry"], "properties": {"name": f["properties"].get(a.name_key)}}
        for f in feats if str(f["properties"].get(a.district_key, "")).strip().lower() == a.district.lower()]
if not keep: raise SystemExit(f"No match. Available keys: {list(feats[0]['properties'])}")
json.dump({"type": "FeatureCollection", "features": keep}, open(a.out, "w", encoding="utf-8"))
print(len(keep), "villages written")
