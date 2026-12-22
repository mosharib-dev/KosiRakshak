"""Train the app's U-Net on Sen1Floods11 hand labels (Colab GPU). Run from the repo root."""
import csv, json, random, subprocess, sys
from pathlib import Path
import numpy as np, rasterio, torch
sys.path.insert(0, "backend")
from app.ai.unet import FloodUNet

ROOT, GS = Path("data/raw/s1f11"), "gs://sen1floods11/v1.1"
BAND = 2  # VH. In the app, run model analysis on the VH band of a dB scene.
DEV = "cuda" if torch.cuda.is_available() else "cpu"

def download():
    for d, src in [("S1", "data/flood_events/HandLabeled/S1Hand"), ("Label", "data/flood_events/HandLabeled/LabelHand"),
                   ("splits", "splits/flood_handlabeled")]:
        (ROOT / d).mkdir(parents=True, exist_ok=True)
        subprocess.run(["gsutil", "-m", "-q", "cp", "-n", f"{GS}/{src}/*", str(ROOT / d)], check=True)

def load(split):
    out = []
    for s1, lab in csv.reader(open(ROOT / "splits" / f"flood_{split}_data.csv")):
        with rasterio.open(ROOT / "S1" / s1) as f: x = f.read(BAND).astype(np.float32)
        with rasterio.open(ROOT / "Label" / lab) as f: y = f.read(1)
        valid = np.isfinite(x)
        if not valid.any(): continue
        lo, hi = np.percentile(x[valid], [1, 99])  # same scaling as flood_model.model_segment
        x = np.where(valid, np.clip((x - lo) / max(hi - lo, 1e-6), 0, 1), 0).astype(np.float32)
        out.append((x, np.where(valid, y, -1).astype(np.float32)))
    return out

def evaluate(net, data):
    net.eval(); tp = fp = fn = 0
    with torch.no_grad():
        for x, y in data:
            p = net(torch.from_numpy(x)[None, None].to(DEV))[0, 0].cpu().numpy() >= 0  # probability 0.5
            tp += int((p & (y == 1)).sum()); fp += int((p & (y == 0)).sum()); fn += int((~p & (y == 1)).sum())
    return {"iou": tp / max(tp + fp + fn, 1), "precision": tp / max(tp + fp, 1),
            "recall": tp / max(tp + fn, 1), "f1": 2 * tp / max(2 * tp + fp + fn, 1), "chips": len(data)}

def main(epochs=60, batch=16):
    random.seed(0); torch.manual_seed(0); download()
    train, val = load("train"), load("valid")
    net = FloodUNet().to(DEV); opt = torch.optim.AdamW(net.parameters(), lr=1e-3)
    Path("ml/models").mkdir(parents=True, exist_ok=True); best = -1
    for ep in range(epochs):
        net.train(); random.shuffle(train); total = 0
        for i in range(0, len(train), batch):
            xs, ys = [], []
            for x, y in train[i:i + batch]:
                r, c, k = random.randint(0, x.shape[0] - 256), random.randint(0, x.shape[1] - 256), random.randint(0, 3)
                a, b = np.rot90(x[r:r+256, c:c+256], k), np.rot90(y[r:r+256, c:c+256], k)
                if random.random() < .5: a, b = np.fliplr(a), np.fliplr(b)
                xs.append(a.copy()); ys.append(b.copy())
            x = torch.from_numpy(np.stack(xs))[:, None].to(DEV); y = torch.from_numpy(np.stack(ys))[:, None].to(DEV)
            m = (y >= 0).float(); t = y.clamp(0, 1); z = net(x)
            bce = (torch.nn.functional.binary_cross_entropy_with_logits(z, t, reduction="none") * m).sum() / m.sum().clamp(min=1)
            p = torch.sigmoid(z) * m
            loss = bce + 1 - (2 * (p * t).sum() + 1) / (p.sum() + (t * m).sum() + 1)
            opt.zero_grad(); loss.backward(); opt.step(); total += loss.item()
        v = evaluate(net, val); print(ep, round(total, 3), v)
        if v["iou"] > best:
            best = v["iou"]; torch.save({"model": net.state_dict()}, "ml/models/flood_unet.pt")
    net.load_state_dict(torch.load("ml/models/flood_unet.pt", map_location=DEV, weights_only=True)["model"])
    res = {"validation": evaluate(net, val), "test": evaluate(net, load("test")),
           "bolivia_unseen_event": evaluate(net, load("bolivia"))}
    Path("ml/models/metrics.json").write_text(json.dumps(res, indent=2)); print(json.dumps(res, indent=2))

if __name__ == "__main__":
    main()
