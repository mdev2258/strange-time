#!/usr/bin/env python3
"""Paint how grimy each part of Portsea Island is, for the shaders.

    python3 tools/pompey/grime_map.py

Writes assets/map/grime.png over the map's box (see GRIME_RECT, printed, which
goes in project.godot's shader globals):
    R  grime: soot, stains, tired paint, patched tarmac, gum on the pavements
       (Fratton, Buckland, Landport, the estates and industry: high; Craneswater,
       Gunwharf, Owen's Southsea: low)
    G  damp: green algae and moss (old town, the seafront, the estates)
    B  street-to-street noise, so neighbouring streets aren't identical
Every zone in data/housing_zones.json gets a level from its housing style;
the edges are blurred and noise is added so it never reads as a hard line.
"""
import json
import math
import os
import random
import sys

from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.join(HERE, "..", "..")
sys.path.insert(0, HERE)

BOX = (50.7745, -1.1165, 50.8480, -1.0215)   # same as build_map.py
LAT0, LON0 = 50.791, -1.084
COS0 = math.cos(math.radians(LAT0))
PX = 6.5                                      # metres per pixel

# style: (grime, damp)
LEVELS = {
    "flat_terrace": (0.85, 0.5), "bay_terrace": (0.6, 0.45), "owen_villa": (0.25, 0.4),
    "large_villa": (0.2, 0.35), "seafront": (0.45, 0.7), "old_town": (0.4, 0.75),
    "interwar": (0.45, 0.4), "council": (0.9, 0.65), "slab": (0.95, 0.7), "tower": (0.95, 0.7),
    "modern": (0.5, 0.35), "shopfront": (0.85, 0.4), "city_centre": (0.8, 0.45),
    "gunwharf": (0.1, 0.2), "naval": (0.55, 0.5), "industrial": (0.95, 0.5),
    "civic": (0.5, 0.4), "outbuilding": (0.7, 0.6),
}
DEFAULT = (0.7, 0.45)


def proj(lon, lat):
    return ((lon - LON0) * COS0 * 111320.0, -(lat - LAT0) * 110574.0)


def main():
    x0, z1 = proj(BOX[1], BOX[0])
    x1, z0 = proj(BOX[3], BOX[2])
    w, h = int(math.ceil((x1 - x0) / PX)), int(math.ceil((z1 - z0) / PX))
    zones = json.load(open(os.path.join(REPO, "data", "housing_zones.json")))
    roads = json.load(open(os.path.join(REPO, "data", "pompey.json")))["roads"]
    layers = []
    for ch in range(2):
        img = Image.new("L", (w, h), int(DEFAULT[ch] * 255))
        d = ImageDraw.Draw(img)
        for z in zones["zones"]:
            lvl = int(LEVELS.get(z.get("style"), DEFAULT)[ch] * 255)
            if "polygon" in z:
                pts = []
                for lon, lat in z["polygon"]:
                    x, y = proj(lon, lat)
                    pts.append(((x - x0) / PX, (y - z0) / PX))
                d.polygon(pts, fill=lvl)
            else:
                # A zone by street names: paint along those streets.
                clip = None
                if "clip" in z:
                    cx = [proj(lon, lat) for lon, lat in z["clip"]]
                    clip = (min(p[0] for p in cx), min(p[1] for p in cx), max(p[0] for p in cx), max(p[1] for p in cx))
                names = set(z.get("streets", []))
                width = max(2, int(2 * z.get("within", 20) / PX))
                for r in roads:
                    if r.get("n") not in names:
                        continue
                    p = r["p"]
                    pts = [((p[i] - x0) / PX, (p[i + 1] - z0) / PX) for i in range(0, len(p), 2)]
                    if clip and not any(clip[0] <= p[i] <= clip[2] and clip[1] <= p[i + 1] <= clip[3] for i in range(0, len(p), 2)):
                        continue
                    d.line(pts, fill=lvl, width=width)
        layers.append(img.filter(ImageFilter.GaussianBlur(14)))

    # Street-scale noise: a few octaves of smoothed random values.
    rng = random.Random(1704)
    noise = Image.new("L", (w, h), 128)
    for cell, amp in ((60, 0.5), (24, 0.3), (9, 0.2)):
        small = Image.new("L", (w // cell + 2, h // cell + 2))
        small.putdata([int(rng.random() * 255) for _ in range(small.size[0] * small.size[1])])
        big = small.resize((w, h), Image.BICUBIC)
        noise = Image.blend(noise, big, amp)
    out = Image.merge("RGB", (layers[0], layers[1], noise))
    path = os.path.join(REPO, "assets", "map", "grime.png")
    out.save(path)
    print(f"wrote {path} {w}x{h}")
    print(f"GRIME_RECT = Vector4({x0:.1f}, {z0:.1f}, {w * PX:.1f}, {h * PX:.1f})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
