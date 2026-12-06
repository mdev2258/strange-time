"""Build the street cars of strange-time in headless Blender (pip install bpy).

    python -I tools/cars/make_cars.py <repo>

Each car type below is a handful of profile curves: the side silhouette (bonnet,
windscreen, roof, rear screen, boot), the belt line, the sill and the plan width.
The body is lofted through cross-sections built from those, wheel arches are pushed
in where the wheels go, faces are sorted into paint / glass / black trim by where
they are, and lights, grille, number-plate recesses, mirrors and wheels are added
as separate parts named like the A02City's (Car, Windows, FrontLights, RearLights,
Mirrors, *_Wheel), so scripts/car.gd and the parked cars treat them the same.

Writes assets/cars/gen/<type>.glb and assets/cars/gen/cars.json (sizes, collision
boxes, plate and light positions) for the game. Front is +Z, metres, game scale.
"""
import json
import math
import os
import sys

import bpy  # first: bmesh only exists once bpy is loaded
import bmesh
import numpy as np

REPO = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else ".")
OUT = os.path.join(REPO, "assets/cars/gen")

# Distances are from the nose, backwards. "top" is the silhouette (bonnet, glass,
# roof, boot), "belt" the bottom of the windows, both as (distance, height) points.
# cowl / roof_front / roof_rear / glass_end mark the windscreen, roof and rear
# screen; side_glass is where the side windows run; pillars are B/C pillar centres.
TYPES = {
    "supermini": dict(
        length=4.05, width=1.80, wheel_r=0.33, axles=(0.80, 3.33), sill=0.30,
        top=[(0.0, 0.68), (0.10, 0.82), (0.55, 0.93), (1.02, 0.99), (1.80, 1.47), (3.10, 1.48),
             (3.62, 1.20), (3.88, 1.05), (4.05, 0.98)],
        belt=[(0.0, 0.82), (1.02, 0.99), (3.30, 1.06), (4.05, 1.00)],
        cowl=1.02, roof_front=1.80, roof_rear=3.10, glass_end=3.70,
        side_glass=(1.35, 3.40), pillars=[(2.30, 0.10), (3.30, 0.22)], weight=4),
    "hatch": dict(
        length=4.35, width=1.84, wheel_r=0.34, axles=(0.88, 3.53), sill=0.31,
        top=[(0.0, 0.70), (0.10, 0.84), (0.70, 0.96), (1.15, 1.01), (1.98, 1.49), (3.38, 1.50),
             (3.92, 1.22), (4.18, 1.07), (4.35, 1.00)],
        belt=[(0.0, 0.84), (1.15, 1.01), (3.60, 1.08), (4.35, 1.02)],
        cowl=1.15, roof_front=1.98, roof_rear=3.38, glass_end=3.98,
        side_glass=(1.50, 3.70), pillars=[(2.55, 0.11), (3.55, 0.20)], weight=5),
    "saloon": dict(
        length=4.75, width=1.86, wheel_r=0.34, axles=(0.95, 3.80), sill=0.30,
        top=[(0.0, 0.70), (0.10, 0.84), (0.80, 0.95), (1.25, 1.00), (2.10, 1.46), (3.25, 1.47),
             (3.90, 1.10), (4.10, 1.06), (4.62, 1.03), (4.75, 0.92)],
        belt=[(0.0, 0.84), (1.25, 1.00), (3.80, 1.06), (4.75, 1.00)],
        cowl=1.25, roof_front=2.10, roof_rear=3.25, glass_end=3.92,
        side_glass=(1.60, 3.65), pillars=[(2.70, 0.11)], weight=3),
    "estate": dict(
        length=4.80, width=1.86, wheel_r=0.34, axles=(0.95, 3.82), sill=0.30,
        top=[(0.0, 0.70), (0.10, 0.84), (0.80, 0.95), (1.25, 1.00), (2.10, 1.48), (4.42, 1.46),
             (4.56, 1.40), (4.74, 1.08), (4.80, 0.98)],
        belt=[(0.0, 0.84), (1.25, 1.00), (4.40, 1.05), (4.80, 0.98)],
        cowl=1.25, roof_front=2.10, roof_rear=4.42, glass_end=4.72,
        side_glass=(1.60, 4.45), pillars=[(2.72, 0.11), (3.78, 0.13)], weight=3),
    "suv": dict(
        length=4.55, width=1.92, wheel_r=0.39, axles=(0.92, 3.66), sill=0.42,
        top=[(0.0, 0.86), (0.10, 1.02), (0.80, 1.13), (1.15, 1.17), (1.95, 1.70), (3.80, 1.70),
             (4.22, 1.48), (4.42, 1.22), (4.55, 1.12)],
        belt=[(0.0, 1.00), (1.15, 1.17), (3.90, 1.24), (4.55, 1.18)],
        cowl=1.15, roof_front=1.95, roof_rear=3.80, glass_end=4.30,
        side_glass=(1.50, 4.00), pillars=[(2.60, 0.12), (3.55, 0.14)], weight=3),
    "van": dict(
        length=5.30, width=2.00, wheel_r=0.37, axles=(0.95, 4.30), sill=0.40,
        top=[(0.0, 0.92), (0.10, 1.08), (0.55, 1.18), (0.85, 1.24), (1.70, 2.15), (5.22, 2.18),
             (5.30, 2.05)],
        belt=[(0.0, 1.08), (0.85, 1.24), (2.20, 1.30), (5.30, 1.28)],
        cowl=0.85, roof_front=1.70, roof_rear=5.25, glass_end=5.26,
        side_glass=(1.10, 2.25), pillars=[], weight=2, rear_glass=False),
}

PAINT, GLASS, TRIM, ARCH = 0, 1, 2, 3


def curve(points, d):
    """Smooth-ish interpolation through (distance, value) points."""
    xs = np.array([p[0] for p in points])
    ys = np.array([p[1] for p in points])
    return float(np.interp(d, xs, ys))


def smooth(values, k):
    """Moving average with k each side, ends held: rounds off creases in the profiles."""
    v = np.asarray(values, dtype=float)
    out = v.copy()
    for i in range(len(v)):
        lo, hi = max(0, i - k), min(len(v), i + k + 1)
        out[i] = v[lo:hi].mean()
    out[0], out[-1] = v[0], v[-1]
    return out


# Greenhouse samples: 0 = bottom of the window, 1 = middle of the roof.
U = [0.0, 0.30, 0.58, 0.78, 0.88, 0.94, 0.975, 1.0]
SIDE_ROWS = 14    # lower body, sill to shoulder


def build_type(name, t):
    L, W, R = t["length"], t["width"], t["wheel_r"]
    half_w = W / 2.0
    stations = np.concatenate([np.linspace(0.0, 0.3, 7)[:-1], np.linspace(0.3, L - 0.3, 120), np.linspace(L - 0.3, L, 7)[1:]])
    top = smooth([curve(t["top"], d) for d in stations], 1)
    belt = np.minimum(smooth([curve(t["belt"], d) for d in stations], 2), top)
    sill = t["sill"]
    # Plan view: rounded corners at both ends.
    widths = []
    for d in stations:
        e = min(d, L - d)
        k = min(e / 0.55, 1.0)
        widths.append(half_w * (0.80 + 0.20 * math.sin(k * math.pi / 2.0)))
    # Bumpers sit a little lower than the sills.
    bottoms = [sill - 0.06 * max(0.0, 1.0 - min(d, L - d) / 0.4) for d in stations]

    verts = []        # game coords (x, y, z) with z forward
    rings = []        # per station: list of vertex indices, left to right over the top
    rec = []          # per vertex: recessed into an arch?
    meta = []         # per vertex: (station, ring row, u or -1)
    z_of = lambda d: L / 2.0 - d   # nose at +L/2

    for si, d in enumerate(stations):
        w, b, s, tp = widths[si], bottoms[si], float(belt[si]), float(top[si])
        cab = max(0.0, min(1.0, (tp - s - 0.04) / 0.35))
        half = []   # (x, y, u) from bottom centre to top centre, right side
        half.append((0.0, b, -1))
        half.append((w * 0.90, b, -1))
        half.append((w * 0.985, b + 0.05, -1))
        for r in range(SIDE_ROWS):
            y = b + 0.10 + (s - 0.06 - b - 0.10) * r / (SIDE_ROWS - 1)
            mid = (b + s) / 2.0
            bulge = 1.0 - 0.025 * ((y - mid) / max(s - b, 0.1) * 2.0) ** 2
            half.append((w * bulge, y, -1))
        half.append((w * 0.975, s - 0.015, -1))
        x0 = w * 0.935
        taper = 0.17 * cab
        for u in U:
            n = 5.0
            x = x0 * (1.0 - taper * u) * (max(0.0, 1.0 - u ** n)) ** (1.0 / n)
            y = s + 0.01 + (tp - s - 0.01) * u
            half.append((x, y, u))

        # Wheel arches: push the side in around each wheel, and pull the points
        # nearest the edge onto a true circle so the arch is round, not stepped.
        ra = R + 0.075
        for ai, axle in enumerate(t["axles"]):
            for hi in range(1, len(half)):
                x, y, u = half[hi][:3]
                if u >= 0:
                    continue
                dd, dy = d - axle, y - R
                dist = math.hypot(dd, dy)
                if dist < 1e-6:
                    continue
                if dist < ra:
                    rr = ra - 0.012 if dist > ra - 0.08 else dist
                    half[hi] = (min(x, w - 0.26), R + dy / dist * rr, -2, axle + dd / dist * rr)
                elif dist < ra + 0.06 and y > 0.02:
                    half[hi] = (x, R + dy / dist * ra, u, axle + dd / dist * ra)

        ring = []
        # Right side bottom->top, then left side top->bottom (skipping the shared centres).
        for h in half:
            x, y, u = h[0], h[1], h[2]
            dz = h[3] if len(h) > 3 else d
            ring.append(len(verts))
            verts.append((x, y, z_of(dz)))
            meta.append((si, u))
        for h in reversed(half[1:-1]):
            x, y, u = h[0], h[1], h[2]
            dz = h[3] if len(h) > 3 else d
            ring.append(len(verts))
            verts.append((-x, y, z_of(dz)))
            meta.append((si, u))
        rings.append(ring)

    n_ring = len(rings[0])
    n_half = len(U) + SIDE_ROWS + 4
    faces, mats = [], []

    def face_normal(q):
        p0, p1, p2, p3 = (np.array(verts[i]) for i in q)
        n = np.cross(p2 - p0, p3 - p1)
        l = np.linalg.norm(n)
        return n / l if l > 1e-9 else n

    # The quads' winding is the same everywhere, so one test fixes which way is out.
    top_j = n_half - 2
    flip = -1.0 if face_normal((rings[60][top_j], rings[60][top_j + 1], rings[61][top_j + 1], rings[61][top_j]))[1] < 0 else 1.0

    def pillar_rows(d_mid):
        """Greenhouse rows that turn the corner to the side at d_mid: the pillar.
        Fixed per row so the pillar edge is a clean line, not a zigzag."""
        si = min(int(np.searchsorted(stations, d_mid)), len(stations) - 2)
        rows = set()
        for jj in range(n_half - 1):
            q = (rings[si][jj], rings[si][jj + 1], rings[si + 1][jj + 1], rings[si + 1][jj])
            if abs(face_normal(q)[0]) >= 0.4:
                rows.add(jj)
        return rows

    front_pillar = pillar_rows((t["cowl"] + t["roof_front"]) / 2.0)
    rear_pillar = pillar_rows((t["roof_rear"] + t["glass_end"]) / 2.0)

    def face_mat(si, j, q):
        """Material for the quad between stations si, si+1 and ring points j, j+1.
        Glass is picked by where the face points: forward = windscreen,
        back = rear screen, sideways = side windows; flat on top = roof."""
        d = (stations[si] + stations[si + 1]) / 2.0
        # Which side-profile row are we on? Mirror the left side onto the right.
        jj = j if j < n_half - 1 else n_ring - 1 - j
        a = meta[rings[si][jj]][1]
        b2 = meta[rings[si][min(jj + 1, n_half - 1)]][1]
        if a == -2 or b2 == -2:
            return ARCH
        if jj <= 1:
            return TRIM          # underside and sill
        if a < 0 or b2 < 0:
            return PAINT
        if float(top[si]) - float(belt[si]) < 0.06:
            return PAINT         # bonnet / boot lid
        nx, ny, nz = face_normal(q) * flip
        if ny > 0.94:
            return PAINT         # roof
        # Pillars sit on the corner where the glasshouse turns from front/back to side.
        if nz > 0.3 and d < t["roof_front"] + 0.1:
            return PAINT if jj in front_pillar else GLASS     # windscreen, A-pillars
        if nz < -0.3 and d > t["roof_rear"] - 0.1:
            return GLASS if t.get("rear_glass", True) and jj not in rear_pillar else PAINT
        lo, hi = t["side_glass"]
        if abs(nx) > 0.55 and lo < d < hi and not any(abs(d - p) < wdt / 2.0 for p, wdt in t["pillars"]):
            return GLASS
        return PAINT

    for si in range(len(stations) - 1):
        r0, r1 = rings[si], rings[si + 1]
        for j in range(n_ring):
            j2 = (j + 1) % n_ring
            q = (r0[j], r0[j2], r1[j2], r1[j])
            faces.append(q)
            mats.append(face_mat(si, min(j, n_ring - 2), q))
    # End caps.
    for ring, flip in ((rings[0], False), (rings[-1], True)):
        c = len(verts)
        cx = 0.0
        cy = sum(verts[i][1] for i in ring) / len(ring)
        cz = verts[ring[0]][2]
        verts.append((cx, cy, cz))
        for j in range(n_ring):
            j2 = (j + 1) % n_ring
            f = (ring[j], ring[j2], c)
            faces.append(f[::-1] if flip else f)
            mats.append(PAINT)
    return dict(verts=verts, faces=faces, mats=mats, stations=stations, top=top, belt=belt,
                widths=widths, bottoms=bottoms)


# ------------------------------------------------------------------ Blender side

def to_blender(v):
    x, y, z = v
    return (x, -z, y)


def material(name, colour, metal=0.0, rough=0.5, emit=None):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*colour, 1.0)
    bsdf.inputs["Metallic"].default_value = metal
    bsdf.inputs["Roughness"].default_value = rough
    if emit is not None:
        bsdf.inputs["Emission Color"].default_value = (*emit, 1.0)
        bsdf.inputs["Emission Strength"].default_value = 1.0
    return m


def mesh_object(name, verts, faces, mats, materials, smooth_angle=48.0):
    me = bpy.data.meshes.new(name)
    me.from_pydata([to_blender(v) for v in verts], [], faces)
    for m in materials:
        me.materials.append(m)
    for p, mi in zip(me.polygons, mats):
        p.material_index = mi
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.set_sharp_from_angle(angle=math.radians(smooth_angle))
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def split_by_material(ob, names):
    """Body mesh -> one object per material (Car, Windows, Trim), as the game expects."""
    bpy.context.view_layer.objects.active = ob
    for o in bpy.context.selected_objects:
        o.select_set(False)
    ob.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.separate(type="MATERIAL")
    bpy.ops.object.mode_set(mode="OBJECT")
    for o in bpy.context.selected_objects:
        used = {o.data.materials[p.material_index].name for p in o.data.polygons} if o.data.polygons else set()
        for mname, oname in names.items():
            if mname in used:
                o.name = oname
                o.data.name = oname


def box(name, size, centre, mat, bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=to_blender(centre))
    ob = bpy.context.active_object
    ob.name = name
    ob.scale = (size[0], size[2], size[1])
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel > 0:
        mod = ob.modifiers.new("b", "BEVEL")
        mod.width = bevel
        mod.segments = 2
        bpy.ops.object.modifier_apply(modifier="b")
    ob.data.materials.append(mat)
    return ob


def join(objs, name):
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    ob = bpy.context.active_object
    ob.name = name
    ob.data.name = name
    return ob


def wheel(name, centre, r, width, mats):
    """Tyre plus a five-spoke alloy, origin at the hub, axle along x."""
    tyre_m, rim_m, dark_m = mats
    parts = []
    bpy.ops.mesh.primitive_cylinder_add(vertices=28, radius=r, depth=width, location=(0, 0, 0), rotation=(0, math.pi / 2, 0))
    tyre = bpy.context.active_object
    tyre.data.materials.append(tyre_m)
    mod = tyre.modifiers.new("b", "BEVEL")
    mod.width = 0.05
    mod.segments = 3
    bpy.ops.object.modifier_apply(modifier="b")
    parts.append(tyre)
    side = 1.0 if centre[0] > 0 else -1.0
    face_x = side * (width / 2.0 + 0.002)
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=r * 0.66, depth=0.02, location=(face_x, 0, 0), rotation=(0, math.pi / 2, 0))
    rim = bpy.context.active_object
    rim.data.materials.append(rim_m)
    parts.append(rim)
    for k in range(5):
        a = k * 2 * math.pi / 5
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(face_x + side * 0.012, math.cos(a) * r * 0.33, math.sin(a) * r * 0.33),
                                        rotation=(a, 0, 0))
        sp = bpy.context.active_object
        sp.scale = (0.02, 0.035, r * 0.5)
        sp.data.materials.append(dark_m)
        parts.append(sp)
    bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=r * 0.66, depth=0.012, location=(face_x + side * 0.004, 0, 0), rotation=(0, math.pi / 2, 0))
    lip = bpy.context.active_object
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.inset(thickness=r * 0.06)
    bpy.ops.mesh.select_all(action="INVERT")
    bpy.ops.object.mode_set(mode="OBJECT")
    lip.data.materials.append(rim_m)
    parts.append(lip)
    bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=r * 0.13, depth=0.03, location=(face_x + side * 0.01, 0, 0), rotation=(0, math.pi / 2, 0))
    hub = bpy.context.active_object
    hub.data.materials.append(dark_m)
    parts.append(hub)
    for p in parts:
        p.select_set(True)
        bpy.context.view_layer.objects.active = p
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    ob = join(parts, name)
    for p in ob.data.polygons:
        p.use_smooth = True
    ob.data.set_sharp_from_angle(angle=math.radians(40))
    ob.location = to_blender(centre)
    return ob


def make(name, t):
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for me in list(bpy.data.meshes):
        bpy.data.meshes.remove(me)

    paint = material("Paint", (0.8, 0.8, 0.8), 0.45, 0.3)
    glass = material("Glass", (0.05, 0.06, 0.07), 0.0, 0.05)
    trim = material("Trim", (0.035, 0.035, 0.04), 0.0, 0.7)
    arch = material("Arch", (0.015, 0.015, 0.015), 0.0, 0.9)
    head = material("HeadLamp", (0.9, 0.9, 0.88), 0.0, 0.1, emit=(0.0, 0.0, 0.0))
    tail = material("TailLamp", (0.55, 0.03, 0.03), 0.0, 0.15)
    chrome = material("Rim", (0.62, 0.63, 0.65), 0.85, 0.3)
    tyre = material("Tyre", (0.03, 0.03, 0.03), 0.0, 0.85)

    g = build_type(name, t)
    L, W, R = t["length"], t["width"], t["wheel_r"]
    body = mesh_object("Body", g["verts"], g["faces"], g["mats"], [paint, glass, trim, arch])
    split_by_material(body, {"Paint": "Car", "Glass": "Windows", "Trim": "Trim", "Arch": "Arches"})

    st, top, belt, widths, bottoms = g["stations"], g["top"], g["belt"], g["widths"], g["bottoms"]
    nose_z, tail_z = L / 2.0, -L / 2.0
    w_front = widths[0]
    w_back = widths[-1]
    b_front = bottoms[0]
    s_front = float(belt[0])
    s_back = float(belt[-1])
    t_back = float(top[-1])

    # Lights, grille, bumper strips, plate recesses.
    lamp_y = s_front - 0.12
    lamps = [box("HL", (0.36, 0.11, 0.06), (side * (w_front - 0.26), lamp_y, nose_z - 0.005), head, 0.02) for side in (-1, 1)]
    join(lamps, "FrontLights")
    tail_y = min(s_back, t_back) - 0.12
    tails = [box("TL", (0.36, 0.16, 0.06), (side * (w_back - 0.22), tail_y, tail_z + 0.005), tail, 0.02) for side in (-1, 1)]
    join(tails, "RearLights")
    trim_parts = [
        box("Grille", (w_front * 0.85, 0.13, 0.05), (0.0, lamp_y - 0.01, nose_z), trim, 0.015),
        box("Intake", (w_front * 1.1, 0.12, 0.05), (0.0, b_front + 0.12, nose_z), trim, 0.015),
        box("RearBumper", (w_back * 1.8, 0.10, 0.05), (0.0, bottoms[-1] + 0.11, tail_z), trim, 0.015),
    ]
    # Rubbing strips along the doors.
    for side in (-1, 1):
        mid = (t["axles"][0] + t["axles"][1]) / 2.0
        span = t["axles"][1] - t["axles"][0] - 2 * R - 0.25
        si = int(np.argmin(np.abs(st - mid)))
        x = widths[si] * 0.99
        trim_parts.append(box("Strip", (0.03, 0.05, span), (side * x, t["sill"] + 0.18, nose_z - mid), trim, 0.01))
    join(trim_parts + [bpy.data.objects["Trim"]], "Trim")

    # Mirrors at the bottom of the A-pillars.
    ci = int(np.argmin(np.abs(st - (t["cowl"] + 0.18))))
    my = float(belt[ci]) + 0.08
    mx = widths[ci] + 0.09
    mirrors = [box("M", (0.16, 0.11, 0.08), (side * mx, my, nose_z - t["cowl"] - 0.18), paint, 0.025) for side in (-1, 1)]
    join(mirrors, "Mirrors")

    # Wheels: inset so the tyre face sits just inside the arch.
    wmats = (tyre, chrome, arch)
    tyre_w = 0.24
    for (axle, tag) in ((t["axles"][0], "F"), (t["axles"][1], "R")):
        si = int(np.argmin(np.abs(st - axle)))
        x = widths[si] - tyre_w / 2.0 - 0.03
        for side, sname in ((1, "L"), (-1, "R")):
            wheel(f"{tag}{sname}_Wheel", (side * x, R, nose_z - axle), R, tyre_w, wmats)

    bpy.ops.object.select_all(action="SELECT")
    path = os.path.join(OUT, name + ".glb")
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_yup=True,
                              export_apply=True, export_animations=False)

    # What the game needs to know.
    cabin = [i for i in range(len(st)) if top[i] - belt[i] > 0.25]
    roof = float(max(top))
    c0, c1 = st[cabin[0]], st[cabin[-1]]
    s_mid = float(np.median(belt))
    return {
        "path": "res://assets/cars/gen/%s.glb" % name,
        "length": L, "width": W, "height": roof, "wheel_r": R, "weight": t["weight"],
        "mass": 1100.0 + (W * L * roof - 10.0) * 120.0,
        "nose_z": nose_z, "tail_z": tail_z,
        "plate_front_y": b_front + 0.25, "plate_rear_y": bottoms[-1] + 0.3,
        "lamp": [0.0, lamp_y, nose_z - 0.05],
        "belt_y": s_mid, "side_x": max(widths) + 0.005,
        "boxes": [
            [[W * 0.98, s_mid - t["sill"] + 0.02, L * 0.98], [0.0, (s_mid + t["sill"]) / 2.0, 0.0]],
            [[W * 0.80, roof - s_mid, c1 - c0], [0.0, (roof + s_mid) / 2.0, nose_z - (c0 + c1) / 2.0]],
        ],
        "roof": [0.0, roof, nose_z - (t["roof_front"] + t["roof_rear"]) / 2.0],
    }


def main():
    os.makedirs(OUT, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    meta = {}
    for name, t in TYPES.items():
        meta[name] = make(name, t)
        print("CAR", name, os.path.getsize(os.path.join(OUT, name + ".glb")) // 1024, "KB")
    with open(os.path.join(OUT, "cars.json"), "w") as f:
        json.dump(meta, f, indent=1)


main()
