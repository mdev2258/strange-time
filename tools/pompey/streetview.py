"""Look at real streets with Google Street View, to check the housing-style zones.

    GOOGLE_MAPS_API_KEY=... python streetview.py TILE_DIR SAMPLES.json OUT_DIR

SAMPLES.json: [{"label": "...", "street": "Manners Road", "near": [lon, lat]?, "at": 0.4?,
                "side": "both"|"left"|"right"?, "pitch": 5?}, ...]

For each sample it finds the named road in the OSM tiles (the stretch nearest "near",
if given), stands "at" of the way along it and looks square-on at the houses on one or
both sides. Writes the images and 3x3 contact sheets (sheet_NN.jpg) to OUT_DIR.
Images stay local: Google's terms don't allow redistributing them, so never commit them.
"""
import glob
import io
import json
import math
import os
import sys
import urllib.parse
import urllib.request

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(__file__))
from osm_load import load  # noqa: E402

ISLAND = (50.774, -1.118, 50.850, -1.020)
KEY = os.environ.get("GOOGLE_MAPS_API_KEY", "")
W, H = 560, 360


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "strange-time"}),
                                  timeout=60).read()


def metadata(lat, lon):
    q = urllib.parse.urlencode({"location": f"{lat},{lon}", "radius": 30, "source": "outdoor", "key": KEY})
    return json.loads(get("https://maps.googleapis.com/maps/api/streetview/metadata?" + q))


def image(pano, heading, pitch, fov):
    q = urllib.parse.urlencode({"size": f"{W}x{H}", "pano": pano, "heading": f"{heading:.0f}",
                                "pitch": pitch, "fov": fov, "key": KEY})
    return Image.open(io.BytesIO(get("https://maps.googleapis.com/maps/api/streetview?" + q))).convert("RGB")


def point_on(coords, t):
    k = math.cos(math.radians(50.8))
    segs = [math.hypot((b[0] - a[0]) * k, b[1] - a[1]) for a, b in zip(coords, coords[1:])]
    goal, run = sum(segs) * t, 0.0
    for (a, b), s in zip(zip(coords, coords[1:]), segs):
        if run + s >= goal and s > 0:
            f = (goal - run) / s
            lon, lat = a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f
            bearing = math.degrees(math.atan2((b[0] - a[0]) * k, b[1] - a[1])) % 360
            return lon, lat, bearing
        run += s
    a, b = coords[-2], coords[-1]
    return b[0], b[1], math.degrees(math.atan2((b[0] - a[0]) * k, b[1] - a[1])) % 360


def find(ways, street, near):
    cands = [w for w in ways if w["tags"].get("name") == street and w["tags"].get("highway")]
    if not cands:
        return None
    if near:
        def d(w):
            return min(math.hypot(c[0] - near[0], c[1] - near[1]) for c in w["coords"])
        cands.sort(key=d)
        return cands[0]["coords"]
    return max(cands, key=lambda w: len(w["coords"]))["coords"]


def main():
    tiles = sorted(glob.glob(os.path.join(sys.argv[1], "*.osm")))
    samples = json.load(open(sys.argv[2]))
    out = sys.argv[3]
    os.makedirs(out, exist_ok=True)
    ways, _, _ = load(tiles, ISLAND)
    shots = []
    for s in samples:
        coords = find(ways, s["street"], s.get("near"))
        if not coords:
            print("no street", s["street"])
            continue
        lon, lat, bearing = point_on(coords, s.get("at", 0.45))
        meta = metadata(lat, lon)
        if meta.get("status") != "OK":
            print("no pano", s["label"], meta.get("status"))
            continue
        sides = {"both": (90, -90), "left": (-90,), "right": (90,)}[s.get("side", "right")]
        for off in sides:
            heading = (bearing + off) % 360
            fn = os.path.join(out, f"{len(shots):03d}.jpg")
            if not os.path.exists(fn):
                image(meta["pano_id"], heading, s.get("pitch", 5), s.get("fov", 85)).save(fn, quality=85)
            shots.append((fn, f"{s['label']}  [{meta.get('date', '?')}]"))
        print("ok", s["label"], meta.get("date"))
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 17)
    except OSError:
        font = ImageFont.load_default()
    for i in range(0, len(shots), 9):
        sheet = Image.new("RGB", (W * 3, H * 3), "black")
        for j, (fn, label) in enumerate(shots[i:i + 9]):
            x, y = (j % 3) * W, (j // 3) * H
            sheet.paste(Image.open(fn), (x, y))
            d = ImageDraw.Draw(sheet)
            d.rectangle([x, y, x + W, y + 24], fill=(0, 0, 0))
            d.text((x + 6, y + 3), label, fill=(255, 255, 0), font=font)
        sheet.save(os.path.join(out, f"sheet_{i // 9:02d}.jpg"), quality=82)
    json.dump(shots, open(os.path.join(out, "shots.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
