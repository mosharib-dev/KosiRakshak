import json, rasterio
from rasterio.features import shapes

with rasterio.open('official_geo2.tif') as f:
    r, g, b = (f.read(i).astype(int) for i in (1, 2, 3))
    t = f.transform

def polys(mask):
    return [{'type': 'Feature', 'properties': {}, 'geometry': s}
            for s, v in shapes(mask.astype('uint8'), mask=mask, transform=t)]

def save(name, feats):
    with open(name, 'w') as out:
        json.dump({'type': 'FeatureCollection', 'features': feats}, out)
    print(name, len(feats))

flood = (r < 120) & (g > 200) & (b > 200)   # cyan
water = (r < 80) & (g < 80) & (b > 200)     # dark blue
save('official.geojson', polys(flood))
with open('river.geojson') as src:
    river = json.load(src)['features']
save('exclude.geojson', river + polys(water))
