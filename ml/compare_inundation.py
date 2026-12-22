"""Compare predicted flood polygons with an official inundation map (WGS84 GeoJSON)."""
import argparse, json
from shapely.geometry import shape
from shapely.ops import unary_union, transform
from pyproj import Transformer

TO_M = Transformer.from_crs(4326, 32645, always_xy=True).transform  # UTM 45N covers Supaul

def load(path):
    d = json.load(open(path, encoding="utf-8"))
    return transform(TO_M, unary_union([shape(f["geometry"]).buffer(0) for f in d.get("features", [d])]))

def compare(pred, ref, aoi, water=None):
    if water is not None: aoi = aoi.difference(water)
    p, r = pred.intersection(aoi), ref.intersection(aoi)
    tp = p.intersection(r).area; fp, fn = p.area - tp, r.area - tp
    d = lambda a, b: round(a / b, 4) if b > 0 else None
    return {"iou": d(tp, tp + fp + fn), "precision": d(tp, p.area), "recall": d(tp, r.area),
            "f1": d(2 * tp, p.area + r.area), "predicted_km2": round(p.area / 1e6, 2), "official_km2": round(r.area / 1e6, 2)}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("predicted"); ap.add_argument("official")
    ap.add_argument("--aoi", required=True, help="area both maps observed")
    ap.add_argument("--permanent-water", help="river/pond polygons to exclude")
    a = ap.parse_args()
    print(json.dumps(compare(load(a.predicted), load(a.official), load(a.aoi),
                             load(a.permanent_water) if a.permanent_water else None), indent=2))
