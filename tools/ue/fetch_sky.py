"""Fetch the overcast sky the day levels use: Poly Haven's "Mud Road (Pure Sky)" HDRI, CC0
(Sergey Rudavin, sky edits by Jarod Guest), 4K, to unreal/Saved/Sky/. Also writes sky.json
with the brightness that gives the same light on the street as the old grey gradient sky
(the same irradiance from the upper half), which make_area_level.py reads.

    python tools/ue/fetch_sky.py

Needs numpy and opencv-python (pip install numpy opencv-python). Downloads with curl.
"""
import json
import os
import subprocess

import cv2
import numpy as np

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
NAME = "mud_road_puresky"
URL = f"https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/4k/{NAME}_4k.hdr"
OLD_SKY = ((0.76, 0.79, 0.83), (0.48, 0.52, 0.58), 3.0)   # make_area_level.py's gradient: horizon, zenith, brightness


def irradiance(lum_of_elevation):
    """Light on a level surface from the upper hemisphere, given luminance by elevation and azimuth
    (a function of (elevation, azimuth) arrays)."""
    el = np.linspace(0, np.pi / 2, 256, endpoint=False) + np.pi / 1024
    az = np.linspace(-np.pi, np.pi, 512, endpoint=False)
    E, A = np.meshgrid(el, az, indexing="ij")
    w = np.sin(E) * np.cos(E)                                # cos(zenith) times the solid angle
    return float((lum_of_elevation(E, A) * w).sum() / w.sum())


def main():
    out = os.path.join(ROOT, "unreal", "Saved", "Sky")
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, f"{NAME}_4k.hdr")
    if not os.path.exists(path):
        subprocess.run(["curl", "-sS", "--fail", "--retry", "3", "-A", "strange-time-map-tools", "-o", path, URL],
                       check=True)
    img = cv2.imread(path, cv2.IMREAD_ANYDEPTH | cv2.IMREAD_COLOR)[:, :, ::-1]      # RGB, linear
    lum = img @ np.array([0.2126, 0.7152, 0.0722])
    h, w = lum.shape

    def hdri(E, A):                                          # equirectangular: row 0 is straight up
        r = np.clip(((np.pi / 2 - E) / np.pi * h).astype(int), 0, h - 1)
        c = np.clip(((A + np.pi) / (2 * np.pi) * w).astype(int), 0, w - 1)
        return lum[r, c]

    hor, zen = (float(np.array(c) @ np.array([0.2126, 0.7152, 0.0722])) for c in OLD_SKY[:2])
    b = OLD_SKY[2]
    old = irradiance(lambda E, A: (hor + (zen - hor) * np.sin(E) ** 0.6) * b)
    brightness = old / irradiance(hdri)
    with open(os.path.join(out, "sky.json"), "w") as f:
        json.dump({"file": os.path.basename(path), "brightness": round(brightness, 4)}, f)
    print(f"{path}: brightness {brightness:.4f} (old sky {old:.3f})")


if __name__ == "__main__":
    main()
