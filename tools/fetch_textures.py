#!/usr/bin/env python3
"""Download the CC0 Poly Haven textures the game uses into assets/textures/<id>/.

    python3 tools/fetch_textures.py

Each texture gets its 1k diffuse, OpenGL normal and roughness maps. The size in
metres that one tile of the texture covers is printed: it goes in TEX_SIZES in
scripts/world_builder.gd. Already-downloaded files are skipped.
"""
import json
import os
import sys
import urllib.request

TEXTURES = [
    # walls
    "red_brick_03",          # clean Victorian red brick
    "brick_wall_02",         # yellow/red London stock: lots of Pompey terraces
    "red_bricks_04",         # older, sootier red brick
    "plastered_wall_02",     # clean painted render
    "grey_plaster_03",       # stained, tired render
    # ground
    "asphalt_02",            # road
    "asphalt_06",            # newer, smoother tarmac: patches, tarmac pavements
    "concrete_pavement_02",
    "concrete_pavement",     # square slabs
    "dirty_concrete",        # yards, forecourts, grime
    "brushed_concrete",      # kerbs
    "leafy_grass",
    "dry_river_pebbles",
    # roofs
    "roof_slates_03",        # Welsh slate
    "grey_roof_tiles",       # mossy concrete interlocking tiles (most re-roofs)
    "roof_07",               # old red clay tiles
]
MAPS = {"diff": "Diffuse", "nor_gl": "nor_gl", "rough": "Rough"}
ROOT = os.path.join(os.path.dirname(__file__), "..", "assets", "textures")


UA = {"User-Agent": "strange-time-texture-fetch/1.0"}


def get_json(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return json.load(r)


def download(url, path):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
        data = r.read()
    with open(path, "wb") as f:
        f.write(data)


def main():
    for tid in TEXTURES:
        files = get_json(f"https://api.polyhaven.com/files/{tid}")
        info = get_json(f"https://api.polyhaven.com/info/{tid}")
        size_m = max(info.get("dimensions", [1000, 1000])) / 1000.0
        out = os.path.join(ROOT, tid)
        os.makedirs(out, exist_ok=True)
        for short, key in MAPS.items():
            path = os.path.join(out, f"{tid}_{short}_1k.jpg")
            if os.path.exists(path):
                continue
            url = files[key]["1k"]["jpg"]["url"]
            download(url, path)
        print(f'"{tid}": {size_m:g},')
    return 0


if __name__ == "__main__":
    sys.exit(main())
