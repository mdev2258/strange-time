"""Build the trains of strange-time in headless Blender (pip install bpy).

    python -I tools/trains/make_trains.py <repo>

Three classes, each as a cab car and an intermediate car that the game strings
together into the real formations:

  450  Siemens Desiro, South Western Railway, 4 cars (DMOS-TCO-TSO-DMOS), 20.4 m
       vehicles, two pairs of double sliding plug doors a side, 3+2 seating.
  444  Siemens Desiro, South Western Railway, 5 cars (DMCO-TSO-TSO-TSRMB-DMSO),
       23.57 m vehicles, single-leaf doors at the car ends, 2+2 seating.
  377  Bombardier Electrostar, Southern, 4 cars (DMOS-MOSL-TOSL-DMOS), 20.3 m
       vehicles, two pairs of double doors a side, 2+2/3+2 seating.

The body is a cross-section lofted along the car. At the cab end the section is
clamped under the nose silhouette (side view), which gives the flat raked
windscreen with the corners following the tumblehome, and narrowed in plan to
round the corners off. Faces are painted by where they are and which way they
face: window band, doors, the yellow front, the livery split (SWR's dark grey
cab ends sweep back diagonally; doors take the opposite shade), roof, skirt.
Bolted on: bogies with wheelsets and third-rail shoe beams, underframe boxes,
couplers, gangway bellows, roof air-con pods, head/tail lights and the
destination display, and an interior seen through the glass (lining with
holes for the windows, floor, seats, poles, ceiling lights, the cab desk).

Liveries follow what's published (SWR: light grey, darker grey at the cab ends,
doors in the opposite shade; Southern: white with green doors); the exact
shades are eyeballed from photos.

Writes assets/trains/gen/<class>_<cab|mid>.glb and assets/trains/gen/trains.json
(lengths, bogie and door positions, formations) for the game. Car origin: centre
of the car at rail-top height. Front (the cab, on a cab car) is +Z, metres.
"""
import json
import math
import os
import sys

import bpy  # first: bmesh only exists once bpy is loaded
import bmesh

REPO = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else ".")
OUT = os.path.join(REPO, "assets/trains/gen")

# Half cross-sections (x out from the centre line, y above rail top), bottom
# centre round to roof centre. Desiro: straight sides, gentle tumblehome, tall
# round roof. Electrostar: a touch more tumblehome, flatter roof.
DESIRO = [(0.0, 0.95), (1.30, 0.95), (1.385, 1.03), (1.40, 1.20), (1.40, 1.85), (1.39, 2.30),
          (1.365, 2.80), (1.33, 3.10), (1.25, 3.33), (1.10, 3.52), (0.85, 3.67), (0.48, 3.76), (0.0, 3.80)]
ESTAR = [(0.0, 0.95), (1.30, 0.95), (1.38, 1.03), (1.40, 1.20), (1.40, 1.85), (1.385, 2.30),
         (1.35, 2.80), (1.30, 3.08), (1.20, 3.32), (1.02, 3.52), (0.74, 3.66), (0.38, 3.74), (0.0, 3.77)]

CLASSES = {
    "450": dict(
        name="Class 450 Desiro", operator="South Western Railway", section=DESIRO,
        length=20.0, bogies=7.35, floor=1.16, win=(1.86, 2.80), door_top=3.08,
        # Door centres (from the car centre) and clear width; double leaf.
        doors=[-3.75, 3.75], door_w=1.30, leaves=2,
        # Nose: (distance back from the tip, top of the body there).
        nose=[(0.0, 1.62), (0.10, 1.80), (0.22, 2.05), (0.62, 2.80), (1.00, 3.36), (1.40, 3.66), (1.95, 3.80)],
        cab_len=2.6, seats=(2, 3), pitch=0.80, livery="swr",
        formation=["cab", "mid", "mid", "cab_r"], lengths=[4, 8, 12],
    ),
    "444": dict(
        name="Class 444 Desiro", operator="South Western Railway", section=DESIRO,
        length=23.17, bogies=8.5, floor=1.16, win=(1.86, 2.80), door_top=3.08,
        doors=[-10.25, 10.25], door_w=1.0, leaves=1,
        nose=[(0.0, 1.62), (0.10, 1.80), (0.22, 2.05), (0.62, 2.80), (1.00, 3.36), (1.40, 3.66), (1.95, 3.80)],
        cab_len=2.6, seats=(2, 2), pitch=0.86, livery="swr",
        formation=["cab", "mid", "mid", "mid", "cab_r"], lengths=[5, 10],
    ),
    "377": dict(
        name="Class 377 Electrostar", operator="Southern", section=ESTAR,
        length=19.9, bogies=7.1, floor=1.14, win=(1.84, 2.76), door_top=3.05,
        doors=[-3.6, 3.6], door_w=1.30, leaves=2,
        nose=[(0.0, 1.75), (0.08, 2.05), (0.30, 2.80), (0.56, 3.30), (0.90, 3.62), (1.40, 3.77)],
        cab_len=2.4, seats=(2, 2), pitch=0.80, livery="southern",
        formation=["cab", "mid", "mid", "cab_r"], lengths=[4, 8, 12],
    ),
}

LIVERIES = {
    # body, alt (cab ends), door on body, door on alt, roof, skirt
    "swr": dict(body=(0.66, 0.68, 0.70), alt=(0.13, 0.15, 0.18), door=(0.20, 0.22, 0.25),
                door_alt=(0.66, 0.68, 0.70), roof=(0.42, 0.43, 0.44), skirt=(0.10, 0.10, 0.11),
                seat=(0.10, 0.16, 0.36), sweep=True),
    "southern": dict(body=(0.86, 0.87, 0.86), alt=(0.86, 0.87, 0.86), door=(0.03, 0.30, 0.13),
                     door_alt=(0.03, 0.30, 0.13), roof=(0.48, 0.49, 0.50), skirt=(0.12, 0.12, 0.12),
                     seat=(0.12, 0.28, 0.20), sweep=False),
}

GAP = 0.62          # body end to body end between coupled cars


# ================================================================ helpers

def to_blender(v):
    x, y, z = v
    return (x, -z, y)


def material(name, colour, metal=0.0, rough=0.5, emit=None, alpha=1.0):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*colour, 1.0)
    bsdf.inputs["Metallic"].default_value = metal
    bsdf.inputs["Roughness"].default_value = rough
    if emit is not None:
        bsdf.inputs["Emission Color"].default_value = (*emit, 1.0)
        bsdf.inputs["Emission Strength"].default_value = 2.0
    if alpha < 1.0:
        bsdf.inputs["Alpha"].default_value = alpha
        for attr, val in (("surface_render_method", "BLENDED"), ("blend_method", "BLEND")):
            try:
                setattr(m, attr, val)
            except (AttributeError, TypeError):
                pass
    return m


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def norm(a):
    l = math.sqrt(dot(a, a)) or 1.0
    return (a[0] / l, a[1] / l, a[2] / l)


class Mesh:
    """Faces in game space, each with a material key; written out as one object.
    Faces are wound so their normal points away from (outward=True) or towards
    the car's long axis, so no normal recalculation is needed."""

    def __init__(self):
        self.verts = []
        self.faces = []
        self.mats = []
        self.index = {}

    def v(self, p):
        key = (round(p[0], 5), round(p[1], 5), round(p[2], 5))
        if key not in self.index:
            self.index[key] = len(self.verts)
            self.verts.append(key)
        return self.index[key]

    def face(self, pts, mat, outward=True, centre_y=2.3, want=None):
        idx = [self.v(p) for p in pts]
        # Drop repeated corners (clamped nose rings), keep order.
        clean = []
        for i in idx:
            if not clean or clean[-1] != i:
                clean.append(i)
        if len(clean) > 1 and clean[0] == clean[-1]:
            clean.pop()
        if len(set(clean)) < 3:
            return
        P = [self.verts[i] for i in clean]
        n = (0.0, 0.0, 0.0)
        for i in range(1, len(P) - 1):
            c = cross(sub(P[i], P[0]), sub(P[i + 1], P[0]))
            n = (n[0] + c[0], n[1] + c[1], n[2] + c[2])
        if dot(n, n) < 1e-12:
            return
        cx = sum(p[0] for p in P) / len(P)
        cy = sum(p[1] for p in P) / len(P)
        cz = sum(p[2] for p in P) / len(P)
        if want is None:
            away = (cx, cy - centre_y, 0.0)
            if abs(away[0]) < 1e-6 and abs(away[1]) < 1e-6:
                away = (0.0, 0.0, cz)
            want = away if outward else (-away[0], -away[1], -away[2])
        if dot(n, want) < 0.0:
            clean.reverse()
        self.faces.append(clean)
        self.mats.append(mat)

    def build(self, name, materials, smooth_angle=30.0):
        keys = sorted(set(self.mats), key=lambda k: list(materials).index(k))
        me = bpy.data.meshes.new(name)
        me.from_pydata([to_blender(v) for v in self.verts], [], self.faces)
        for k in keys:
            me.materials.append(materials[k])
        for p, mk in zip(me.polygons, self.mats):
            p.material_index = keys.index(mk)
            p.use_smooth = True
        me.set_sharp_from_angle(angle=math.radians(smooth_angle))
        me.validate()
        ob = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(ob)
        return ob


def box(m, mat, centre, size, outward_dir=None):
    """Axis-aligned box into Mesh m (game space)."""
    cx, cy, cz = centre
    hx, hy, hz = size[0] / 2, size[1] / 2, size[2] / 2
    c = [(cx + sx * hx, cy + sy * hy, cz + sz * hz) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
    # Index: sx*4 + sy*2 + sz with s in {0,1}
    def C(a, b, d):
        return c[a * 4 + b * 2 + d]
    quads = [
        ([C(1, 0, 0), C(1, 1, 0), C(1, 1, 1), C(1, 0, 1)], (1, 0, 0)),
        ([C(0, 0, 0), C(0, 0, 1), C(0, 1, 1), C(0, 1, 0)], (-1, 0, 0)),
        ([C(0, 1, 0), C(0, 1, 1), C(1, 1, 1), C(1, 1, 0)], (0, 1, 0)),
        ([C(0, 0, 0), C(1, 0, 0), C(1, 0, 1), C(0, 0, 1)], (0, -1, 0)),
        ([C(0, 0, 1), C(1, 0, 1), C(1, 1, 1), C(0, 1, 1)], (0, 0, 1)),
        ([C(0, 0, 0), C(0, 1, 0), C(1, 1, 0), C(1, 0, 0)], (0, 0, -1)),
    ]
    for q, n in quads:
        m.face(q, mat, want=n)


def cylinder(m, mat, centre, r, length, axis="x", n=16):
    cx, cy, cz = centre
    ring0, ring1 = [], []
    for k in range(n):
        a = 2 * math.pi * k / n
        u, w = math.cos(a) * r, math.sin(a) * r
        if axis == "x":
            ring0.append((cx - length / 2, cy + u, cz + w))
            ring1.append((cx + length / 2, cy + u, cz + w))
        elif axis == "y":
            ring0.append((cx + u, cy - length / 2, cz + w))
            ring1.append((cx + u, cy + length / 2, cz + w))
        else:
            ring0.append((cx + u, cy + w, cz - length / 2))
            ring1.append((cx + u, cy + w, cz + length / 2))
    ax = {"x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1)}[axis]
    for k in range(n):
        a0, a1, b1, b0 = ring0[k], ring0[(k + 1) % n], ring1[(k + 1) % n], ring1[k]
        mid = ((a0[0] + b1[0]) / 2 - cx, (a0[1] + b1[1]) / 2 - cy, (a0[2] + b1[2]) / 2 - cz)
        out = sub(mid, tuple(dot(mid, ax) * a for a in ax))
        m.face([a0, a1, b1, b0], mat, want=out)
    m.face(ring1, mat, want=ax)
    m.face(ring0, mat, want=(-ax[0], -ax[1], -ax[2]))


def interp_profile(prof, extra_y):
    """Insert points on the side of the half-section at the heights in extra_y,
    so face rows break exactly at the window band, door tops and so on."""
    out = [prof[0]]
    for a, b in zip(prof, prof[1:]):
        lo, hi = sorted((a[1], b[1]))
        ys = sorted(y for y in extra_y if lo + 1e-4 < y < hi - 1e-4)
        if b[1] < a[1]:
            ys.reverse()
        for y in ys:
            t = (y - a[1]) / (b[1] - a[1])
            out.append((a[0] + (b[0] - a[0]) * t, y))
        out.append(b)
    return out


def full_loop(half):
    """Half-section (bottom centre .. roof centre) -> closed loop, right side up
    then the left side back down."""
    right = list(half)
    left = [(-x, y) for (x, y) in reversed(half[1:-1])]
    return right + left


def nose_top(nose, d):
    if d <= nose[0][0]:
        return nose[0][1]
    for (d0, y0), (d1, y1) in zip(nose, nose[1:]):
        if d <= d1:
            t = (d - d0) / (d1 - d0)
            # Ease so the windscreen meets the roof in a curve.
            return y0 + (y1 - y0) * t
    return 99.0


def nose_d_at(nose, y):
    """Inverse of nose_top along the centre line: how far back the front is at height y."""
    for (d0, y0), (d1, y1) in zip(nose, nose[1:]):
        if y0 <= y <= y1:
            return d0 + (d1 - d0) * (y - y0) / (y1 - y0)
    return 0.0 if y < nose[0][1] else nose[-1][0]


def plan_w(d):
    """Plan narrowing at the very front: rounded corners."""
    t = min(1.0, d / 0.55)
    return 0.86 + 0.14 * math.sin(t * math.pi / 2)


# ================================================================ the car

def make_car(cls, c, cab):
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for me in list(bpy.data.meshes):
        bpy.data.meshes.remove(me)
    lv = LIVERIES[c["livery"]]
    M = {
        "Body": material("Body", lv["body"], 0.25, 0.35),
        "BodyAlt": material("BodyAlt", lv["alt"], 0.25, 0.35),
        "Door": material("Door", lv["door"], 0.25, 0.35),
        "DoorAlt": material("DoorAlt", lv["door_alt"], 0.25, 0.35),
        "Glass": material("Glass", (0.05, 0.07, 0.08), 0.4, 0.06, alpha=0.5),
        "Black": material("Black", (0.025, 0.025, 0.028), 0.1, 0.4),
        "Yellow": material("Yellow", (0.95, 0.72, 0.03), 0.1, 0.4),
        "Roof": material("Roof", lv["roof"], 0.0, 0.8),
        "Skirt": material("Skirt", lv["skirt"], 0.2, 0.7),
        "Under": material("Under", (0.09, 0.09, 0.09), 0.4, 0.75),
        "Bogie": material("Bogie", (0.07, 0.07, 0.07), 0.5, 0.6),
        "Wheel": material("Wheel", (0.35, 0.33, 0.31), 0.85, 0.35),
        "Shoe": material("Shoe", (0.6, 0.55, 0.15), 0.3, 0.6),
        "Interior": material("Interior", (0.82, 0.82, 0.79), 0.0, 0.6),
        "Floor": material("Floor", (0.22, 0.23, 0.25), 0.0, 0.8),
        "Seat": material("Seat", lv["seat"], 0.0, 0.9),
        "Pole": material("Pole", (0.95, 0.75, 0.05), 0.3, 0.4),
        "CeilLight": material("CeilLight", (1, 1, 1), 0, 0.3, emit=(1.0, 0.97, 0.9)),
        "Display": material("Display", (0.1, 0.05, 0.0), 0, 0.3, emit=(1.0, 0.55, 0.05)),
        "HeadLight": material("HeadLight", (1, 1, 1), 0, 0.2, emit=(1.0, 0.98, 0.92)),
        "TailLight": material("TailLight", (0.6, 0.02, 0.02), 0, 0.2, emit=(1.0, 0.05, 0.03)),
        "Bellows": material("Bellows", (0.05, 0.05, 0.05), 0.0, 0.9),
        "Desk": material("Desk", (0.15, 0.16, 0.18), 0.1, 0.6),
    }
    L = c["length"]
    z_back, z_front = -L / 2, L / 2
    win_lo, win_hi = c["win"]
    floor = c["floor"]
    door_top = c["door_top"]
    nose = c["nose"]
    nose_len = nose[-1][0]
    cab_len = c["cab_len"]
    half = interp_profile(c["section"], [1.05, floor, 1.45, win_lo, 2.0, 2.4, win_hi, door_top, 3.3])
    loop = full_loop(half)
    roof_y = c["section"][-1][1]

    # Door spans (z ranges) on this car. A 444 cab car has its front door just
    # behind the cab instead of at the very end.
    doors = []
    for zc in c["doors"]:
        if cab and c["leaves"] == 1 and zc > 0:
            zc = z_front - cab_len - 0.75
        doors.append((zc - c["door_w"] / 2 - 0.06, zc + c["door_w"] / 2 + 0.06))
    cab_door = (z_front - cab_len + 0.15, z_front - cab_len + 0.85) if cab else None

    # Windows: panes between the doors and the ends, on a regular pitch.
    panes = []
    spans = []
    edges = sorted([z_back + 0.9] + [d for dr in doors for d in dr] + [(z_front - cab_len - 0.1) if cab else z_front - 0.9])
    for a, b in zip(edges[0::2], edges[1::2]):
        spans.append((a + 0.15, b - 0.15))
    for a, b in spans:
        if b - a < 0.8:
            continue
        n = max(1, round((b - a) / 1.9))
        pitch = (b - a) / n
        for k in range(n):
            panes.append((a + k * pitch + 0.12, a + (k + 1) * pitch - 0.12))
    if cab:
        panes.append((z_front - cab_len + 1.05, z_front - 1.15))   # cab side window

    def in_any(z, spans_):
        return any(a <= z <= b for a, b in spans_)

    def dark_zone(z, y):
        """SWR: the cab end is dark grey, the split sweeping back as it rises."""
        if not lv["sweep"] or not cab:
            return False
        d = z_front - z
        return d < 3.4 + (y - 1.0) * 1.15

    def paint(cx, cy, cz, n):
        nz = n[2]
        ny = n[1]
        d = z_front - cz
        # The front: raked screen and the nose below it.
        if cab and d < nose_len + 0.05 and nz > 0.3:
            if cy < 1.95:
                return "Yellow"
            if abs(cx) < 0.42:
                return "Yellow" if cy < 3.2 else "Black"   # gangway door
            if cy < 3.32 and abs(cx) < 1.22:
                return "Glass"
            return "Black" if cy < 3.5 else "BodyAlt" if lv["sweep"] else "Body"
        if not cab and nz > 0.9 or nz < -0.9:
            return "Black"                              # flat ends (behind bellows)
        if ny > 0.55 and cy > 3.2:
            return "Roof"
        if cy < 1.06:
            return "Skirt"
        side_door = in_any(cz, doors) or (cab_door is not None and cab_door[0] <= cz <= cab_door[1])
        if side_door and floor - 0.05 <= cy <= door_top:
            if win_lo + 0.1 <= cy <= win_hi - 0.05 and not (cab_door and cab_door[0] <= cz <= cab_door[1]):
                return "Glass"
            return "DoorAlt" if dark_zone(cz, cy) else "Door"
        if win_lo <= cy <= win_hi:
            return "Glass" if in_any(cz, panes) else "Black"
        return "BodyAlt" if dark_zone(cz, cy) else "Body"

    # ---------------------------------------------------------- rings
    zs = set()
    step = 0.2
    k = 0
    while z_back + k * step < z_front - (nose_len if cab else 0.0) - 1e-6:
        zs.add(round(z_back + k * step, 4))
        k += 1
    for a, b in doors + panes + ([cab_door] if cab_door else []):
        zs.add(round(a, 4))
        zs.add(round(b, 4))
    if cab:
        # Fine steps through the livery sweep region and the nose.
        z = z_front - 7.5
        while z < z_front - nose_len:
            zs.add(round(z, 4))
            z += 0.08
        dd = sorted(set([p[0] for p in nose] + [i * 0.1 for i in range(int(nose_len / 0.1) + 1)]))
        for d in dd:
            zs.add(round(z_front - d, 4))
    zs.add(round(z_back, 4))
    zs.add(round(z_front, 4))
    zs = sorted(z for z in zs if z_back - 1e-6 <= z <= z_front + 1e-6)

    def ring(z):
        d = z_front - z
        if cab and d < nose_len:
            top = nose_top(nose, d)
            w = plan_w(d)
            return [(x * w, min(y, top), z) for x, y in loop]
        return [(x, y, z) for x, y in loop]

    body = Mesh()
    rings = [ring(z) for z in zs]
    n = len(loop)
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for j in range(n):
            q = [r0[j], r0[(j + 1) % n], r1[(j + 1) % n], r1[j]]
            cx = sum(p[0] for p in q) / 4
            cy = sum(p[1] for p in q) / 4
            cz = sum(p[2] for p in q) / 4
            nn = cross(sub(q[1], q[0]), sub(q[3], q[0]))
            # Orientation-free normal estimate for painting: away from the axis.
            nn = norm(nn)
            if dot(nn, (cx, cy - 2.3, 0.0)) < 0:
                nn = (-nn[0], -nn[1], -nn[2])
            # Front faces of the nose: their normal points forward.
            if cab and z_front - cz < nose_len:
                tn = norm(cross(sub(q[1], q[0]), sub(q[3], q[0])))
                if abs(tn[2]) > 0.25:
                    nn = tn if tn[2] > 0 else (-tn[0], -tn[1], -tn[2])
            body.face(q, paint(cx, cy, cz, nn), outward=True,
                      want=nn if cab and z_front - cz < nose_len else None)
    # End caps.
    back = rings[0]
    body.face(back, "Black", want=(0, 0, -1))
    front = rings[-1]
    if cab:
        body.face(front, "Yellow", want=(0, 0, 1))
    else:
        body.face(front, "Black", want=(0, 0, 1))
    objs = [body.build("Body", M)]

    # ---------------------------------------------------------- details
    det = Mesh()
    lights_h = Mesh()
    lights_t = Mesh()
    # Bogies: frame, wheelsets, shoe beams (third rail both sides).
    bogies = [-c["bogies"], c["bogies"]]
    bog_objs = []
    for bi, zb in enumerate(bogies):
        bm = Mesh()
        box(bm, "Bogie", (0, 0.62, zb), (2.0, 0.32, 2.9))
        box(bm, "Bogie", (0, 0.48, zb), (0.9, 0.22, 1.2))
        for s in (-1, 1):
            box(bm, "Bogie", (s * 1.0, 0.55, zb), (0.22, 0.42, 3.2))
            box(bm, "Shoe", (s * 1.33, 0.12, zb + 1.0), (0.36, 0.05, 0.3))
            box(bm, "Bogie", (s * 1.2, 0.3, zb + 1.0), (0.3, 0.12, 0.12))
            # Springs and dampers.
            cylinder(bm, "Under", (s * 1.0, 0.85, zb), 0.12, 0.22, "y", 10)
        for wz in (zb - 1.3, zb + 1.3):
            cylinder(bm, "Bogie", (0, 0.42, wz), 0.08, 1.6, "x", 10)
            for s in (-1, 1):
                cylinder(bm, "Wheel", (s * 0.75, 0.42, wz), 0.42, 0.13, "x", 20)
                cylinder(bm, "Bogie", (s * 0.89, 0.42, wz), 0.22, 0.12, "x", 12)
        bog_objs.append(bm.build("Bogie%d" % bi, M, 50))
    # Underframe equipment between the bogies.
    spans_u = [(-c["bogies"] + 2.0, -1.2), (1.2, c["bogies"] - 2.0)]
    sizes = [(1.9, 0.5, 1.6), (1.6, 0.42, 2.4), (2.1, 0.55, 1.2), (1.4, 0.38, 1.8)]
    k = 0
    for a, b in spans_u:
        z = a
        while z < b - 0.6:
            sx, sy, sz = sizes[k % len(sizes)]
            sz = min(sz, b - z)
            box(det, "Under", (0.0, 0.95 - sy / 2, z + sz / 2), (sx, sy, sz))
            z += sz + 0.25
            k += 1
    # Couplers and gangways.
    for end, zz in (("back", z_back), ("front", z_front)):
        sgn = 1 if end == "front" else -1
        if end == "front" and cab:
            box(det, "Black", (0, 0.92, zz + sgn * 0.18), (0.36, 0.32, 0.5))
            box(det, "Under", (0, 0.75, zz - sgn * 0.3), (2.3, 0.35, 0.7))     # obstacle deflector
        else:
            box(det, "Black", (0, 0.92, zz + sgn * 0.12), (0.3, 0.28, 0.4))
            box(det, "Bellows", (0, floor + 1.08, zz + sgn * 0.15), (1.2, 2.2, 0.3))
            box(det, "Black", (-0.55, floor + 1.08, zz + sgn * 0.31), (0.1, 2.2, 0.02))
            box(det, "Black", (0.55, floor + 1.08, zz + sgn * 0.31), (0.1, 2.2, 0.02))
    # Roof: air-con pods and a run of roof fairing.
    for zc in (z_back + 3.4, z_front - (cab_len + 2.2 if cab else 3.4)):
        box(det, "Roof", (0, roof_y - 0.02, zc), (1.7, 0.26, 2.6))
        box(det, "Under", (0, roof_y + 0.12, zc), (1.3, 0.04, 2.0))
    # Front: lights, display, wipers, horn grille.
    if cab:
        dz = nose_d_at(nose, 3.28)
        box(det, "Black", (0, 3.28, z_front - dz + 0.02), (1.3, 0.22, 0.06))
        box(det, "Display", (0, 3.28, z_front - dz + 0.06), (1.15, 0.15, 0.02))
        for s in (-1, 1):
            lx = s * 0.88
            box(det, "Black", (lx, 1.32, z_front + 0.01), (0.55, 0.26, 0.04))
            box(lights_h, "HeadLight", (lx - s * 0.08, 1.32, z_front + 0.035), (0.22, 0.14, 0.02))
            box(lights_t, "TailLight", (lx + s * 0.16, 1.32, z_front + 0.035), (0.12, 0.12, 0.02))
            # Marker light up top, either side of the display.
            box(lights_h, "HeadLight", (s * 0.85, 3.4, z_front - nose_d_at(nose, 3.4) + 0.05), (0.1, 0.1, 0.03))
            # Wiper parked at the bottom of each screen.
            wy = 2.08
            box(det, "Black", (s * 0.8, wy, z_front - nose_d_at(nose, wy) + 0.04), (0.6, 0.03, 0.03))
        # Gangway door handrails.
        for s in (-1, 1):
            y0 = 1.95
            box(det, "Black", (s * 0.5, 2.5, z_front - nose_d_at(nose, 2.5) + 0.06), (0.04, 0.9, 0.04))

    # ---------------------------------------------------------- interior
    inn = Mesh()
    ins = [(max(0.0, x - 0.08) if x > 0.01 else 0.0, max(floor, min(y, roof_y - 0.22))) for x, y in half]
    ins = [(x, y) for x, y in ins]
    ins[0] = (0.0, floor)
    # Dedupe consecutive equal points.
    tmp = []
    for p in ins:
        if not tmp or abs(tmp[-1][0] - p[0]) + abs(tmp[-1][1] - p[1]) > 1e-4:
            tmp.append(p)
    iloop = full_loop(tmp)
    ni = len(iloop)
    iz0 = z_back + 0.12
    iz1 = (z_front - cab_len) if cab else z_front - 0.12
    izs = [z for z in zs if iz0 < z < iz1]
    izs = [iz0] + izs + [iz1]
    for i in range(len(izs) - 1):
        za, zb = izs[i], izs[i + 1]
        zm = (za + zb) / 2
        for j in range(ni):
            a, b = iloop[j], iloop[(j + 1) % ni]
            ym = (a[1] + b[1]) / 2
            xm = (a[0] + b[0]) / 2
            if abs(a[1] - floor) < 1e-4 and abs(b[1] - floor) < 1e-4:
                mat = "Floor"
            else:
                mat = "Interior"
                # Holes where the glass is, so you can see in (and out).
                window = win_lo <= ym <= win_hi and (in_any(zm, panes) or (in_any(zm, doors)))
                if window and abs(xm) > 1.0:
                    continue
            inn.face([(a[0], a[1], za), (b[0], b[1], za), (b[0], b[1], zb), (a[0], a[1], zb)], mat,
                     outward=False, centre_y=2.3)
    # End walls (with a gangway opening on the inner ends).
    for zz, sgn in ((iz0, 1), (iz1, -1)):
        pts = [(x, y, zz) for x, y in iloop]
        inn.face(pts, "Interior", want=(0, 0, sgn))
    # Ceiling light strips and grab poles.
    zz = iz0 + 0.6
    while zz < iz1 - 0.6:
        for s in (-1, 1):
            box(inn, "CeilLight", (s * 0.55, roof_y - 0.25, zz), (0.16, 0.02, 1.2))
        zz += 1.5
    for a, b in doors:
        zc = (a + b) / 2
        for s in (-1, 1):
            cylinder(inn, "Pole", (s * 0.55, (floor + roof_y - 0.25) / 2, zc), 0.018, roof_y - 0.25 - floor, "y", 8)
    # Seats: bays between the vestibules, facing away from the middle of each bay.
    left, right = c["seats"]
    sw = 0.46
    aisle_x = -1.32 + left * sw + 0.25           # centre of the aisle
    seat_spans = []
    edges2 = sorted([iz0 + 0.3] + [d for dr in doors for d in dr] + [iz1 - 0.3])
    for a, b in zip(edges2[0::2], edges2[1::2]):
        seat_spans.append((a + 0.35, b - 0.35))
    for a, b in seat_spans:
        if b - a < 1.0:
            continue
        rows = int((b - a) / c["pitch"])
        for r in range(rows):
            zr = a + (r + 0.5) * (b - a) / rows
            facing = 1 if zr > (a + b) / 2 else -1
            for x0, cnt in ((-1.30, left), (aisle_x + 0.25, right)):
                w = cnt * sw
                if x0 + w > 1.33:
                    w = 1.33 - x0
                xc = x0 + w / 2
                box(inn, "Seat", (xc, floor + 0.42, zr), (w, 0.14, 0.48))
                box(inn, "Seat", (xc, floor + 0.78, zr - facing * 0.24), (w, 0.66, 0.1))
                box(inn, "Interior", (xc, floor + 0.2, zr), (w - 0.1, 0.3, 0.06))
    if cab:
        # Cab: desk under the screens, the driver's seat, bulkhead with door.
        box(inn, "Desk", (0.35, 1.45, z_front - 0.95), (2.0, 0.55, 0.7))
        box(inn, "Desk", (0.5, floor + 0.45, z_front - 1.8), (0.55, 0.12, 0.55))
        box(inn, "Desk", (0.5, floor + 0.85, z_front - 2.05), (0.55, 0.75, 0.1))
        box(inn, "Interior", (0, floor + 0.05, z_front - 1.3), (2.6, 0.1, 2.4))
    objs.append(inn.build("Interior", M))
    objs.append(det.build("Details", M, 45))
    objs.extend(bog_objs)
    if cab:
        objs.append(lights_h.build("HeadLights", M))
        objs.append(lights_t.build("TailLights", M))

    name = "%s_%s" % (cls, "cab" if cab else "mid")
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    path = os.path.join(OUT, name + ".glb")
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_yup=True,
                              export_apply=True, export_animations=False)
    tris = sum(len(p.vertices) - 2 for o in objs for p in o.data.polygons)
    print("TRAIN", name, os.path.getsize(path) // 1024, "KB", tris, "tris")
    return {
        "path": "res://assets/trains/gen/%s.glb" % name,
        "length": L,
        "bogies": bogies,
        "doors": [[(a + b) / 2, b - a] for a, b in doors],
        "floor": floor,
        "cab": [z_front - cab_len, z_front] if cab else None,
        "seats_z": [[a, b] for a, b in seat_spans],
        "aisle_x": aisle_x,
    }


def main():
    os.makedirs(OUT, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    only = sys.argv[2].split(",") if len(sys.argv) > 2 else None
    meta = {"gap": GAP, "classes": {}}
    jpath = os.path.join(OUT, "trains.json")
    if only and os.path.exists(jpath):
        with open(jpath) as f:
            meta = json.load(f)
    for cls, c in CLASSES.items():
        if only and cls not in only:
            continue
        entry = {k: c[k] for k in ("name", "operator", "formation", "lengths", "livery")}
        entry["cars"] = {"cab": make_car(cls, c, True), "mid": make_car(cls, c, False)}
        meta["classes"][cls] = entry
    with open(jpath, "w") as f:
        json.dump(meta, f, indent=1)


main()
