"""Build the street cars of strange-time in headless Blender (pip install bpy).

    python -I tools/cars/make_cars.py <repo>

Each car type below is a handful of profile curves: the side silhouette (bonnet,
windscreen, roof, rear screen, boot), the belt line, the sill and the plan width.
The body is lofted through cross-sections built from those, wheel arches are pushed
in where the wheels go, faces are sorted into paint / glass / black trim by which
way they point, and the detail is bolted on: lamp clusters, grille, door shut lines
and handles, skirts, wipers, roof rails, mirrors, ten-spoke alloys with brake discs,
and an interior (inner shell, dashboard, steering wheel, seats) to see through the
glass. Ambient occlusion is baked into the body's vertex colours with Cycles.
Parts are named like the A02City's (Car, Windows, FrontLights, RearLights, Mirrors,
*_Wheel) plus Trim, Plastic and Interior, so scripts/car.gd and the parked cars
treat them the same.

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
        side_glass=(1.35, 3.40), pillars=[(2.30, 0.10), (3.30, 0.22)], doors=[1.32, 2.62], rails=False, weight=4),
    "hatch": dict(
        length=4.35, width=1.84, wheel_r=0.34, axles=(0.88, 3.53), sill=0.31,
        top=[(0.0, 0.70), (0.10, 0.84), (0.70, 0.96), (1.15, 1.01), (1.98, 1.49), (3.38, 1.50),
             (3.92, 1.22), (4.18, 1.07), (4.35, 1.00)],
        belt=[(0.0, 0.84), (1.15, 1.01), (3.60, 1.08), (4.35, 1.02)],
        cowl=1.15, roof_front=1.98, roof_rear=3.38, glass_end=3.98,
        side_glass=(1.50, 3.70), pillars=[(2.55, 0.11), (3.55, 0.20)], doors=[1.48, 2.55, 3.40], rails=False, weight=5),
    "saloon": dict(
        length=4.75, width=1.86, wheel_r=0.34, axles=(0.95, 3.80), sill=0.30,
        top=[(0.0, 0.70), (0.10, 0.84), (0.80, 0.95), (1.25, 1.00), (2.10, 1.46), (3.25, 1.47),
             (3.90, 1.10), (4.10, 1.06), (4.62, 1.03), (4.75, 0.92)],
        belt=[(0.0, 0.84), (1.25, 1.00), (3.80, 1.06), (4.75, 1.00)],
        cowl=1.25, roof_front=2.10, roof_rear=3.25, glass_end=3.92,
        side_glass=(1.60, 3.65), pillars=[(2.70, 0.11)], doors=[1.58, 2.70, 3.62], rails=False, weight=3),
    "estate": dict(
        length=4.80, width=1.86, wheel_r=0.34, axles=(0.95, 3.82), sill=0.30,
        top=[(0.0, 0.70), (0.10, 0.84), (0.80, 0.95), (1.25, 1.00), (2.10, 1.48), (4.42, 1.46),
             (4.56, 1.40), (4.74, 1.08), (4.80, 0.98)],
        belt=[(0.0, 0.84), (1.25, 1.00), (4.40, 1.05), (4.80, 0.98)],
        cowl=1.25, roof_front=2.10, roof_rear=4.42, glass_end=4.72,
        side_glass=(1.60, 4.45), pillars=[(2.72, 0.11), (3.78, 0.13)], doors=[1.58, 2.72, 3.66], rails=True, weight=3),
    "suv": dict(
        length=4.55, width=1.92, wheel_r=0.39, axles=(0.92, 3.66), sill=0.42,
        top=[(0.0, 0.86), (0.10, 1.02), (0.80, 1.13), (1.15, 1.17), (1.95, 1.70), (3.80, 1.70),
             (4.22, 1.48), (4.42, 1.22), (4.55, 1.12)],
        belt=[(0.0, 1.00), (1.15, 1.17), (3.90, 1.24), (4.55, 1.18)],
        cowl=1.15, roof_front=1.95, roof_rear=3.80, glass_end=4.30,
        side_glass=(1.50, 4.00), pillars=[(2.60, 0.12), (3.55, 0.14)], doors=[1.48, 2.60, 3.45], rails=True, weight=3),
    "van": dict(
        length=5.30, width=2.00, wheel_r=0.37, axles=(0.95, 4.30), sill=0.40,
        top=[(0.0, 0.92), (0.10, 1.08), (0.55, 1.18), (0.85, 1.24), (1.70, 2.15), (5.22, 2.18),
             (5.30, 2.05)],
        belt=[(0.0, 1.08), (0.85, 1.24), (2.20, 1.30), (5.30, 1.28)],
        cowl=0.85, roof_front=1.70, roof_rear=5.25, glass_end=5.26,
        side_glass=(1.10, 2.25), pillars=[], doors=[1.05, 2.22, 3.30], rails=False, weight=2, rear_glass=False),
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
    stations = np.concatenate([np.linspace(0.0, 0.3, 7)[:-1], np.linspace(0.3, L - 0.3, 96), np.linspace(L - 0.3, L, 7)[1:]])
    top = smooth([curve(t["top"], d) for d in stations], 1)
    belt = np.minimum(smooth([curve(t["belt"], d) for d in stations], 2), top)
    sill = t["sill"]
    # Plan view: rounded corners at both ends.
    widths = []
    for d in stations:
        e = min(d, L - d)
        k = min(e / 0.42, 1.0)
        widths.append(half_w * (0.86 + 0.14 * math.sin(k * math.pi / 2.0)))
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
        # Constant: tying it to the cabin height flared the glasshouse into fins
        # where the rear screen meets the boot.
        taper = 0.17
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
        lo, hi = t["side_glass"]
        if a == -1 and b2 == 0.0 and lo < d < hi:
            return TRIM          # black strip along the bottom of the side windows
        if a < 0 or b2 < 0:
            return PAINT
        if float(top[si]) - float(belt[si]) < 0.06:
            return PAINT         # bonnet / boot lid
        nx, ny, nz = face_normal(q) * flip
        if ny > 0.94:
            return PAINT         # roof
        # Pillars sit on the corner where the glasshouse turns from front/back to side.
        if nz > 0.3 and d < t["roof_front"] + 0.1:
            # Glass only above the pillar rows; below them is the scuttle and wing.
            # (Rows below that are the A-pillar: black, like the screen's frame.)
            return GLASS if front_pillar and jj > max(front_pillar) else TRIM
        if nz < -0.3 and d > t["roof_rear"] - 0.1:
            return GLASS if t.get("rear_glass", True) and rear_pillar and jj > max(rear_pillar) else PAINT
        if abs(nx) > 0.55 and lo < d < hi:
            for p, wdt in t["pillars"]:
                if abs(d - p) < wdt / 2.0:
                    return TRIM if wdt <= 0.14 else PAINT     # gloss-black B pillars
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
                widths=widths, bottoms=bottoms, rings=rings, meta=meta)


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


def mesh_object(name, verts, faces, mats, materials, smooth_angle=36.0):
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
        # The end caps are triangle fans: smooth-shaded they show a star.
        p.use_smooth = len(p.vertices) != 3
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


def lathe(name, profile, steps, mat, side=1.0):
    """Spin a (lateral x, radius) profile round the x axis. Faces point outwards."""
    bm = bmesh.new()
    n = len(profile)
    rings = []
    for k in range(steps):
        a = 2.0 * math.pi * k / steps
        rings.append([bm.verts.new((side * x, math.cos(a) * r, math.sin(a) * r)) for x, r in profile])
    for k in range(steps):
        r0, r1 = rings[k], rings[(k + 1) % steps]
        for i in range(n - 1):
            bm.faces.new((r0[i], r0[i + 1], r1[i + 1], r1[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def wheel(name, centre, r, width, mats):
    """Tyre with rounded sidewalls, a ten-spoke alloy, a brake disc behind it.
    Origin at the hub, axle along x, outer face on the outside of the car."""
    tyre_m, rim_m, dark_m, disc_m = mats
    side = 1.0 if centre[0] > 0 else -1.0
    hw = width / 2.0
    rr = r * 0.66                       # rim radius: 17-18 inch look
    parts = []
    # Tyre: bead, bulging sidewall, shoulder, tread, and back again.
    prof = [(-hw + 0.01, rr - 0.005), (-hw - 0.006, rr + (r - rr) * 0.45), (-hw + 0.012, r - 0.025),
            (-hw + 0.04, r - 0.004), (hw - 0.04, r - 0.004), (hw - 0.012, r - 0.025),
            (hw + 0.006, rr + (r - rr) * 0.45), (hw - 0.01, rr - 0.005)]
    parts.append(lathe("Tyre", prof, 36, tyre_m, side))
    # Rim barrel and lip (bright), dished face.
    face = hw - 0.012
    prof = [(face - 0.004, rr - 0.004), (face + 0.006, rr + 0.004), (face - 0.01, rr - 0.018),
            (-hw + 0.03, rr - 0.02)]
    parts.append(lathe("Barrel", prof, 36, rim_m, side))
    # Dark inside of the wheel, so the gaps between spokes look deep.
    prof = [(-hw + 0.03, rr - 0.02), (-hw + 0.05, 0.0)]
    parts.append(lathe("Back", prof, 24, dark_m, side))
    # Brake disc.
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=rr * 0.78, depth=0.022, location=(side * (face - 0.075), 0, 0),
                                        rotation=(0, math.pi / 2, 0))
    disc = bpy.context.active_object
    disc.data.materials.append(disc_m)
    parts.append(disc)
    # Ten spokes in pairs, slightly dished towards the hub.
    for k in range(10):
        a = (k // 2) * 2 * math.pi / 5 + (0.17 if k % 2 else -0.17)
        mid = rr * 0.52
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(side * (face - 0.012), math.cos(a) * mid, math.sin(a) * mid),
                                        rotation=(a, 0, 0))   # cube's y axis -> radial
        sp = bpy.context.active_object
        sp.scale = (0.024, rr * 0.86, 0.045)
        sp.rotation_euler[1] = side * 0.08
        sp.data.materials.append(rim_m)
        parts.append(sp)
    # Centre cap and wheel nuts.
    bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=rr * 0.24, depth=0.03, location=(side * (face - 0.008), 0, 0),
                                        rotation=(0, math.pi / 2, 0))
    cap = bpy.context.active_object
    cap.data.materials.append(rim_m)
    parts.append(cap)
    bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=rr * 0.09, depth=0.034, location=(side * (face - 0.006), 0, 0),
                                        rotation=(0, math.pi / 2, 0))
    logo = bpy.context.active_object
    logo.data.materials.append(dark_m)
    parts.append(logo)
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


def cyl(name, r, depth, centre, axis, mat, verts=16):
    """Cylinder along a game axis ('x', 'y' or 'z')."""
    rot = {"x": (0, math.pi / 2, 0), "y": (0, 0, 0), "z": (math.pi / 2, 0, 0)}[axis]
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=depth, location=to_blender(centre), rotation=rot)
    ob = bpy.context.active_object
    ob.name = name
    ob.data.materials.append(mat)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    return ob


def tilt(ob, rx=0.0, ry=0.0, rz=0.0):
    """Rotate about the object's own origin, in game axes (x right, y up, z forward)."""
    ob.rotation_euler = (rx, -rz, ry)
    bpy.context.view_layer.objects.active = ob
    for o in bpy.context.selected_objects:
        o.select_set(False)
    ob.select_set(True)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)
    return ob


def ribbon(name, pts, width, mat):
    """A thin strip through game-space points, `width` wide along z: door shut lines."""
    bm = bmesh.new()
    prev = None
    for x, y, z in pts:
        a = bm.verts.new(to_blender((x, y, z + width / 2)))
        b = bm.verts.new(to_blender((x, y, z - width / 2)))
        if prev:
            bm.faces.new((prev[0], prev[1], b, a))
        prev = (a, b)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def inner_shell(name, verts, faces, mats, mat, inset=0.03):
    """The inside of the body: every non-glass face, pulled in and turned round, so
    you see door cards and a headlining through the windows instead of the sky."""
    keep = [f for f, m in zip(faces, mats) if m != 1]
    ob = mesh_object(name, verts, keep, [0] * len(keep), [mat])
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.normal_update()
    for v in bm.verts:
        v.co -= v.normal * inset
    bmesh.ops.reverse_faces(bm, faces=bm.faces)
    bm.to_mesh(ob.data)
    bm.free()
    # It's dark and only seen through glass: a quarter of the triangles will do.
    for o in bpy.context.selected_objects:
        o.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    mod = ob.modifiers.new("d", "DECIMATE")
    mod.ratio = 0.25
    bpy.ops.object.modifier_apply(modifier="d")
    return ob


def seat(x, y_floor, z, mat, bench_w=None):
    """A seat facing +z: cushion, back, headrest(s). Returns objects."""
    w = bench_w or 0.5
    parts = [box("Cushion", (w, 0.13, 0.5), (x, y_floor + 0.2, z), mat, 0.04)]
    back = box("Back", (w * 0.94, 0.62, 0.13), (x, y_floor + 0.56, z - 0.27), mat, 0.04)
    parts.append(tilt(back, rx=-0.28))
    heads = [x] if bench_w is None else [x - w * 0.32, x + w * 0.32]
    for hx in heads:
        parts.append(box("Head", (0.26, 0.17, 0.1), (hx, y_floor + 0.98, z - 0.38), mat, 0.04))
    return parts


def bake_ao(objs, ground_y=0.0):
    """Ambient occlusion into a vertex colour layer: dark in the arches, under the
    sills, round the lights. The game multiplies the paint by it."""
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 48
    if scene.world is None:
        scene.world = bpy.data.worlds.new("W")
    scene.world.light_settings.distance = 0.6
    # Small bolt-on parts would leave blotches in the vertex colours: leave them out.
    hidden = [o for o in bpy.data.objects if o.name in ("Trim", "Plastic", "Mirrors", "FrontLights", "RearLights", "Windows")]
    for o in hidden:
        o.hide_render = True
    bpy.ops.mesh.primitive_plane_add(size=12.0, location=(0, 0, ground_y))
    ground = bpy.context.active_object
    for ob in objs:
        me = ob.data
        if "AO" not in me.color_attributes:
            me.color_attributes.new("AO", "BYTE_COLOR", "POINT")
        me.color_attributes.active_color = me.color_attributes["AO"]
        for o in bpy.context.selected_objects:
            o.select_set(False)
        ob.select_set(True)
        bpy.context.view_layer.objects.active = ob
        bpy.ops.object.bake(type="AO", target="VERTEX_COLORS")
        # Soften: open panels stay white, deep corners go to ~0.35.
        for c in me.color_attributes["AO"].data:
            v = c.color[0]
            v = 0.35 + 0.65 * min(1.0, v * 1.15)
            c.color = (v, v, v, 1.0)
    bpy.data.objects.remove(ground, do_unlink=True)
    for o in hidden:
        o.hide_render = False


def make(name, t):
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for me in list(bpy.data.meshes):
        bpy.data.meshes.remove(me)

    paint = material("Paint", (0.8, 0.8, 0.8), 0.45, 0.3)
    glass = material("Glass", (0.05, 0.06, 0.07), 0.0, 0.05)
    glass.node_tree.nodes.get("Principled BSDF").inputs["Alpha"].default_value = 0.5
    if hasattr(glass, "surface_render_method"):
        glass.surface_render_method = "BLENDED"
    trim = material("Trim", (0.02, 0.02, 0.022), 0.1, 0.25)
    matt = material("Plastic", (0.03, 0.03, 0.032), 0.0, 0.8)
    arch = material("Arch", (0.015, 0.015, 0.015), 0.0, 0.9)
    head = material("HeadLamp", (0.9, 0.9, 0.88), 0.0, 0.1, emit=(0.0, 0.0, 0.0))
    housing = material("LampHousing", (0.5, 0.52, 0.55), 0.9, 0.15)
    tail = material("TailLamp", (0.55, 0.03, 0.03), 0.0, 0.15)
    amber = material("Indicator", (0.9, 0.45, 0.05), 0.0, 0.15)
    chrome = material("Rim", (0.62, 0.63, 0.65), 0.85, 0.3)
    disc_m = material("Disc", (0.35, 0.35, 0.36), 0.8, 0.5)
    tyre = material("Tyre", (0.03, 0.03, 0.03), 0.0, 0.85)
    inside = material("Interior", (0.06, 0.06, 0.065), 0.0, 0.9)
    cloth = material("Seat", (0.09, 0.09, 0.1), 0.0, 0.95)

    g = build_type(name, t)
    L, W, R = t["length"], t["width"], t["wheel_r"]
    st, top, belt, widths, bottoms = g["stations"], g["top"], g["belt"], g["widths"], g["bottoms"]
    rings, meta, verts = g["rings"], g["meta"], g["verts"]
    shell = inner_shell("Shell", verts, g["faces"], g["mats"], inside)
    body = mesh_object("Body", verts, g["faces"], g["mats"], [paint, glass, trim, arch])
    split_by_material(body, {"Paint": "Car", "Glass": "Windows", "Trim": "Trim", "Arch": "Arches"})

    nose_z, tail_z = L / 2.0, -L / 2.0
    zd = lambda d: nose_z - d
    near = lambda d: int(np.argmin(np.abs(st - d)))
    w_front = widths[0]
    w_back = widths[-1]
    b_front = bottoms[0]
    s_front = float(belt[0])
    s_back = float(belt[-1])
    t_back = float(top[-1])
    sill = t["sill"]
    ra = R + 0.075
    mid_belt = float(np.median(belt))

    def side_x(d, y):
        """Half-width of the body side at distance d and height y (below the belt)."""
        ring = rings[near(d)]
        best = None
        for k in range(3, 3 + SIDE_ROWS + 1):
            vx, vy, _ = verts[ring[k]]
            if meta[ring[k]][1] == -2:
                continue
            if best is None or abs(vy - y) < abs(best[1] - y):
                best = (vx, vy)
        return best[0] if best else widths[near(d)]

    trim_parts, plastic, painted, lights_f, lights_r = [], [], [], [], []

    # --- Front: lamp clusters (housing + two projectors + a running-light strip),
    # grille with chrome slats, lower intake, fog lamps, number-plate plinth.
    lamp_y = s_front - 0.12
    lx = w_front - 0.27
    for sd in (-1, 1):
        trim_parts.append(box("HLHouse", (0.42, 0.14, 0.05), (sd * lx, lamp_y, nose_z - 0.01), housing, 0.025))
        for k in (-1, 1):
            lights_f.append(cyl("Proj", 0.042, 0.03, (sd * lx + k * 0.1, lamp_y - 0.01, nose_z + 0.012), "z", head))
        lights_f.append(box("DRL", (0.36, 0.018, 0.02), (sd * lx, lamp_y + 0.052, nose_z + 0.012), head, 0.006))
        trim_parts.append(box("Ind", (0.08, 0.05, 0.03), (sd * (lx + 0.17), lamp_y - 0.035, nose_z + 0.006), amber, 0.01))
        plastic.append(cyl("Fog", 0.035, 0.03, (sd * (w_front - 0.2), b_front + 0.15, nose_z + 0.005), "z", head))
    gw = (lx - 0.21) * 2.0
    trim_parts.append(box("Grille", (gw, 0.13, 0.05), (0.0, lamp_y - 0.01, nose_z), trim, 0.02))
    for k in range(3):
        trim_parts.append(box("Slat", (gw * 0.94, 0.012, 0.02), (0.0, lamp_y - 0.045 + k * 0.035, nose_z + 0.02), chrome))
    plastic.append(box("Intake", (w_front * 1.05, 0.11, 0.05), (0.0, b_front + 0.1, nose_z), matt, 0.02))
    plastic.append(box("Splitter", (w_front * 1.6, 0.03, 0.08), (0.0, b_front + 0.015, nose_z - 0.02), matt, 0.01))

    # --- Back: wrap-round tail lamps with a bright bar, reversing lamps, bumper
    # insert, exhaust.
    tail_y = min(s_back, t_back) - 0.12
    tx = w_back - 0.2
    for sd in (-1, 1):
        lights_r.append(box("TL", (0.38, 0.17, 0.06), (sd * tx, tail_y, tail_z + 0.005), tail, 0.025))
        lights_r.append(box("TLBar", (0.3, 0.03, 0.02), (sd * tx, tail_y + 0.03, tail_z - 0.025), tail, 0.008))
        wrap = box("TLSide", (0.05, 0.15, 0.22), (sd * (w_back + 0.02), tail_y, tail_z + 0.16), tail, 0.02)
        lights_r.append(wrap)
        trim_parts.append(box("Rev", (0.08, 0.05, 0.02), (sd * (tx - 0.1), tail_y - 0.05, tail_z - 0.025), head, 0.008))
    if not t.get("rear_glass", True):
        # Van: twin back doors with windows, a split down the middle and a handle.
        dy0, dy1 = mid_belt + 0.12, float(max(top)) - 0.3
        for sd in (-1, 1):
            trim_parts.append(box("BackGlass", (w_back * 0.8, dy1 - dy0, 0.02), (sd * w_back * 0.48, (dy0 + dy1) / 2.0, tail_z - 0.004), trim, 0.03))
        trim_parts.append(box("Split", (0.012, float(max(top)) - bottoms[-1] - 0.35, 0.012), (0.0, (float(max(top)) + bottoms[-1] + 0.1) / 2.0, tail_z - 0.004), trim))
        painted.append(box("BackHandle", (0.16, 0.04, 0.03), (-0.12, mid_belt - 0.05, tail_z - 0.012), paint, 0.012))
    plastic.append(box("RearBumper", (w_back * 1.85, 0.12, 0.06), (0.0, bottoms[-1] + 0.1, tail_z), matt, 0.02))
    plastic.append(box("Diffuser", (w_back * 1.2, 0.05, 0.1), (0.0, bottoms[-1] + 0.02, tail_z + 0.03), matt, 0.01))
    trim_parts.append(cyl("Exhaust", 0.035, 0.18, (-(w_back - 0.35), bottoms[-1] + 0.05, tail_z + 0.04), "z", chrome, 12))

    # --- Sides: door shut lines that follow the body, handles, side skirts, rubbing strips.
    for d in t["doors"]:
        ring = rings[near(d)]
        floor_y = sill + 0.07
        for axle in t["axles"]:
            if abs(d - axle) < ra + 0.02:
                floor_y = max(floor_y, R + math.sqrt(max(0.0, (ra + 0.02) ** 2 - (d - axle) ** 2)) + 0.02)
        pts = []
        for k in range(3, 3 + SIDE_ROWS + 1):
            vx, vy, vz = verts[ring[k]]
            if meta[ring[k]][1] == -2 or vy < floor_y or vy > float(belt[near(d)]) - 0.02:
                continue
            pts.append((vx + 0.0025, vy, zd(d)))
        if len(pts) >= 2:
            for sd in (-1, 1):
                trim_parts.append(ribbon("Shut", [(sd * x, y, z) for x, y, z in pts], 0.007, trim))
    for i in range(len(t["doors"]) - 1):
        d = t["doors"][i + 1] - 0.2
        hy = mid_belt - 0.1
        for sd in (-1, 1):
            painted.append(box("Handle", (0.03, 0.035, 0.17), (sd * (side_x(d, hy) + 0.01), hy, zd(d)), paint, 0.012))
    a0, a1 = t["axles"]
    span = a1 - a0 - 2 * ra - 0.04
    for sd in (-1, 1):
        x = side_x((a0 + a1) / 2.0, sill + 0.08)
        plastic.append(box("Skirt", (0.045, 0.1, span), (sd * x, sill + 0.06, zd((a0 + a1) / 2.0)), matt, 0.015))
        x = side_x((a0 + a1) / 2.0, sill + 0.22)
        trim_parts.append(box("Strip", (0.02, 0.025, span * 0.92), (sd * (x + 0.005), sill + 0.22, zd((a0 + a1) / 2.0)), chrome, 0.008))

    # --- Glass furniture: wipers at the bottom of the screen; roof rails on the estate and SUV.
    ci = near(t["cowl"] + 0.06)
    wy = float(top[ci]) + 0.02
    for k, x0 in enumerate((-0.05, 0.62)):
        wiper = box("Wiper", (0.62, 0.018, 0.025), (x0 - 0.3, wy, zd(t["cowl"] + 0.06)), matt)
        tilt(wiper, rz=0.12 if k == 0 else 0.05)
        plastic.append(wiper)
    if t.get("rails"):
        rf, rb = t["roof_front"] + 0.15, t["roof_rear"] - 0.05
        ry = float(max(top)) + 0.035
        rx = widths[near((rf + rb) / 2.0)] * 0.66
        for sd in (-1, 1):
            plastic.append(box("Rail", (0.035, 0.035, rb - rf), (sd * rx, ry, zd((rf + rb) / 2.0)), matt, 0.012))
            for d in (rf + 0.05, rb - 0.05):
                plastic.append(box("Foot", (0.04, 0.05, 0.08), (sd * rx, ry - 0.02, zd(d)), matt, 0.01))

    # --- Mirrors: painted shell on a black arm, with the glass facing back.
    mi = near(t["cowl"] + 0.18)
    my = float(belt[mi]) + 0.07
    mx = widths[mi] + 0.1
    mz = zd(t["cowl"] + 0.18)
    for sd in (-1, 1):
        painted.append(box("M", (0.17, 0.11, 0.09), (sd * mx, my, mz), paint, 0.03))
        plastic.append(box("Arm", (0.1, 0.035, 0.05), (sd * (mx - 0.1), my - 0.03, mz + 0.01), matt, 0.01))
        trim_parts.append(box("MGlass", (0.14, 0.085, 0.01), (sd * mx, my, mz - 0.046), trim))
        trim_parts.append(box("MInd", (0.08, 0.015, 0.02), (sd * (mx + 0.04), my - 0.045, mz + 0.02), amber))

    # --- Interior: dashboard, steering wheel (right-hand drive: the car's right is -x),
    # front seats, rear bench, or a bulkhead in the van.
    floor = sill + 0.05
    inner = [shell]
    di = near(t["cowl"] + 0.25)
    dash_y = float(belt[di]) - 0.04
    inner.append(box("Dash", (widths[di] * 1.75, 0.2, 0.5), (0.0, dash_y, zd(t["cowl"] + 0.3)), inside, 0.05))
    bpy.ops.mesh.primitive_torus_add(major_radius=0.17, minor_radius=0.018, major_segments=24, minor_segments=6,
                                     location=to_blender((-W * 0.22, dash_y + 0.1, zd(t["cowl"] + 0.62))))
    sw = bpy.context.active_object
    sw.data.materials.append(inside)
    sw.rotation_euler = (math.radians(-90 + 25), 0, 0)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)
    inner.append(sw)
    fz = zd(t["roof_front"] + 0.35)
    for sd in (-1, 1):
        inner += seat(sd * W * 0.22, floor, fz, cloth)
    if name == "van":
        bz = zd(t["roof_front"] + 0.85)
        inner.append(box("Bulkhead", (W * 0.7, float(max(top)) - floor - 0.3, 0.05), (0.0, (float(max(top)) - 0.2 + floor) / 2.0, bz), inside))
    else:
        rz = zd(t["pillars"][0][0] + 0.55)
        inner += seat(0.0, floor, rz, cloth, bench_w=W * 0.7)
        inner.append(box("Parcel", (W * 0.75, 0.03, 0.4), (0.0, mid_belt + 0.02, zd(t["pillars"][0][0] + 1.05)), inside))

    join(trim_parts + [bpy.data.objects["Trim"]], "Trim")
    join(plastic, "Plastic")
    join(painted, "Mirrors")
    join(lights_f, "FrontLights")
    join(lights_r, "RearLights")
    join(inner, "Interior")

    # Wheels: inset so the tyre face sits just inside the arch.
    wmats = (tyre, chrome, arch, disc_m)
    tyre_w = 0.24
    for (axle, tag) in ((t["axles"][0], "F"), (t["axles"][1], "R")):
        si = near(axle)
        x = widths[si] - tyre_w / 2.0 - 0.03
        for side, sname in ((1, "L"), (-1, "R")):
            wheel(f"{tag}{sname}_Wheel", (side * x, R, nose_z - axle), R, tyre_w, wmats)

    bake_ao([bpy.data.objects["Car"], bpy.data.objects["Interior"]])

    bpy.ops.object.select_all(action="SELECT")
    path = os.path.join(OUT, name + ".glb")
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_yup=True,
                              export_apply=True, export_animations=False, export_vertex_color="ACTIVE",
                              export_active_vertex_color_when_no_material=True)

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
