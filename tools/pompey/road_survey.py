"""Look at the real roads on Google Street View, to decide what's beside them.

    GOOGLE_MAPS_API_KEY=... python3 -I tools/pompey/road_survey.py OSM_DIR OUT_DIR [big] [bridges] [streets]

What the map builder can't tell from OpenStreetMap alone (is there a pavement, a verge,
a crash barrier, a hard shoulder; how high a bridge really humps) gets checked here, and
what's found goes into data/roads.json by hand. Three kinds of sample:

  big       every ~150 m along the motorways, trunk roads, A and B roads, looking
            along the road (so both sides show)
  bridges   each road bridge: from the approach, looking at it, and from the top,
            looking down at whatever it crosses
  streets   ~100 ordinary streets picked at random, one look along each

Writes the images, contact sheets (sheet_KIND_NN.jpg, 4 x 3, labelled) and index.json
(sample number -> road, lat, lon, heading) to OUT_DIR. Only panoramas within 25 m of
the point are used, and each panorama once. Images stay local: Google's terms don't
allow redistributing them, so never commit them.
"""
import glob
import io
import json
import math
import os
import random
import sys
import urllib.parse
import urllib.request

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(__file__))
from osm_load import load  # noqa: E402

BOX = (50.7745, -1.1165, 50.8480, -1.0215)
KEY = os.environ.get("GOOGLE_MAPS_API_KEY", "")
W, H = 480, 300
STEP = 150.0
K = math.cos(math.radians(50.8))
BIG = {"motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link", "secondary"}
STREETS = {"residential", "unclassified", "tertiary", "living_street"}
PATHS = {"footway", "path", "cycleway", "steps", "pedestrian", "bridleway", "track"}


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "strange-time"}),
                                  timeout=60).read()


def metadata(lat, lon):
    q = urllib.parse.urlencode({"location": f"{lat},{lon}", "radius": 25, "source": "outdoor", "key": KEY})
    return json.loads(get("https://maps.googleapis.com/maps/api/streetview/metadata?" + q))


def image(pano, heading, pitch, fov):
    q = urllib.parse.urlencode({"size": f"{W}x{H}", "pano": pano, "heading": f"{heading:.0f}",
                                "pitch": pitch, "fov": fov, "key": KEY})
    return Image.open(io.BytesIO(get("https://maps.googleapis.com/maps/api/streetview?" + q))).convert("RGB")


def metres(a, b):
    return math.hypot((b[0] - a[0]) * K, b[1] - a[1]) * 111000.0


def bearing(a, b):
    """Compass heading from a to b ((lon, lat) pairs), degrees."""
    return math.degrees(math.atan2((b[0] - a[0]) * K, b[1] - a[1])) % 360.0


def walk(coords, step, start):
    """(lon, lat, heading) every `step` metres along a way, from `start` metres in."""
    out, s, acc = [], start, 0.0
    for a, b in zip(coords, coords[1:]):
        L = metres(a, b)
        while L > 0 and s <= acc + L:
            t = (s - acc) / L
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, bearing(a, b)))
            s += step
        acc += L
    return out


def label_of(t):
    return " ".join(x for x in (t.get("ref", ""), t.get("name", ""), f"({t.get('highway', '')})") if x)


def main():
    osm_dir, out = sys.argv[1], sys.argv[2]
    kinds = set(sys.argv[3:]) or {"big", "bridges", "streets"}
    if not KEY:
        sys.exit("set GOOGLE_MAPS_API_KEY")
    os.makedirs(out, exist_ok=True)
    ways, _, _ = load(sorted(glob.glob(os.path.join(osm_dir, "*.osm"))), BOX)
    plan = []          # (kind, label, lon, lat, heading, pitch, fov)

    if "big" in kinds:
        done = []
        for w in ways:
            t = w["tags"]
            if t.get("highway") not in BIG or t.get("tunnel") == "yes" or len(w["coords"]) < 2:
                continue
            for lon, lat, hd in walk(w["coords"], STEP, 20.0):
                # Dual carriageways are two ways side by side: one look covers both.
                if any(metres((lon, lat), d) < 60.0 for d in done):
                    continue
                done.append((lon, lat))
                plan.append(("big", label_of(t), lon, lat, hd, -8, 100))

    if "bridges" in kinds:
        for w in ways:
            t = w["tags"]
            hw = t.get("highway")
            if t.get("bridge", "no") == "no" or hw is None or hw in PATHS or len(w["coords"]) < 2:
                continue
            c = w["coords"]
            a, b = c[0], c[-1]
            hd = bearing(a, b)
            # From the approach, ~70 m back, looking at the bridge.
            f = 70.0 / max(metres(a, b), 1.0)
            back = (a[0] - (b[0] - a[0]) * f, a[1] - (b[1] - a[1]) * f)
            plan.append(("bridges", label_of(t) + " approach", back[0], back[1], hd, 2, 80))
            # From the top, looking off the side at what it crosses.
            m = c[len(c) // 2] if len(c) > 2 else ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            plan.append(("bridges", label_of(t) + " side", m[0], m[1], (hd + 90) % 360, -25, 90))

    if "streets" in kinds:
        rng = random.Random(7)
        cands = [w for w in ways if w["tags"].get("highway") in STREETS and len(w["coords"]) >= 2
                 and sum(metres(a, b) for a, b in zip(w["coords"], w["coords"][1:])) > 60]
        for w in rng.sample(cands, min(100, len(cands))):
            pts = walk(w["coords"], 1e9, 25.0)
            if pts:
                lon, lat, hd = pts[0]
                plan.append(("streets", label_of(w["tags"]), lon, lat, hd, -8, 100))

    print(f"{len(plan)} samples planned", {k: sum(1 for p in plan if p[0] == k) for k in kinds})
    index, seen, per_kind = [], set(), {}
    for kind, label, lon, lat, hd, pitch, fov in plan:
        try:
            md = metadata(lat, lon)
        except Exception as e:  # noqa: BLE001
            print("metadata failed", label, e)
            continue
        if md.get("status") != "OK" or (md["pano_id"], kind, round(hd / 30)) in seen:
            continue
        seen.add((md["pano_id"], kind, round(hd / 30)))
        n = len(index)
        path = os.path.join(out, f"{kind}_{n:04d}.jpg")
        if not os.path.exists(path):
            try:
                image(md["pano_id"], hd, pitch, fov).save(path, quality=85)
            except Exception as e:  # noqa: BLE001
                print("image failed", label, e)
                continue
        index.append({"n": n, "kind": kind, "road": label, "lat": round(lat, 5), "lon": round(lon, 5),
                      "heading": round(hd), "date": md.get("date", ""), "file": os.path.basename(path)})
        per_kind.setdefault(kind, []).append(index[-1])
        if n % 50 == 0:
            print(n, label)
    json.dump(index, open(os.path.join(out, "index.json"), "w"), indent=1)

    # Contact sheets, 4 x 3, each labelled with its number, road and date.
    sw, sh = 400, 250
    for kind, items in per_kind.items():
        for s in range(0, len(items), 12):
            sheet = Image.new("RGB", (sw * 4, sh * 3), (20, 20, 20))
            d = ImageDraw.Draw(sheet)
            for k, it in enumerate(items[s:s + 12]):
                im = Image.open(os.path.join(out, it["file"])).resize((sw, sh))
                x, y = (k % 4) * sw, (k // 4) * sh
                sheet.paste(im, (x, y))
                d.rectangle([x, y, x + sw, y + 16], fill=(0, 0, 0))
                d.text((x + 3, y + 2), f"{it['n']} {it['road'][:44]} {it['date']}", fill=(255, 255, 0))
            sheet.save(os.path.join(out, f"sheet_{kind}_{s // 12:02d}.jpg"), quality=80)
    print(f"{len(index)} images")


if __name__ == "__main__":
    main()
