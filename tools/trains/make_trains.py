"""Build the trains of strange-time in headless Blender (pip install bpy pillow).

    python -I tools/trains/make_trains.py <repo> [450,444,377]

Three classes, each as a cab car and an intermediate car that the game strings
together into the real formations:

  450  Siemens Desiro, South Western Railway, 4 cars (DMOS-TCO-TSO-DMOS), 20.4 m
       vehicles, two pairs of double sliding plug doors a side, 3+2 seating.
  444  Siemens Desiro, South Western Railway, 5 cars (DMCO-TSO-TSO-TSRMB-DMSO),
       23.57 m vehicles, single-leaf doors at the car ends, 2+2 seating.
  377  Bombardier Electrostar, Southern, 4 cars (DMOS-MOSL-TOSL-DMOS), 20.3 m
       vehicles, two pairs of double doors a side, 2+2/3+2 seating.

The body is a smooth cross-section (straight sides, tumblehome, a squared-off
round roof) lofted along the car. The cab front is a surface of its own: a
height field over the section, set back by the rake (upright lower front, a
raked windscreen rolling over into the roof), bowed forward in the middle and
rolled round at the corners, which the side shell runs into. The gangway door
stands proud of it, as on the real ones.

The livery is a painted texture (Pillow), not face colours: SWR's silver with
the navy cab ends sweeping back to a cyan slash, doors in the opposite shade,
the SWR logo and lettering, unit numbers; Southern's white over dark green with
light green doors and cab sides. Windows are painted in with rounded rubbers
and part-transparent glass, so the interior shows through. Doors are recessed
into the shell. Bolted on, with rounded edges: bogies (flanged wheels,
axleboxes, coil and air springs, dampers, traction motors, third-rail shoe
beams), underframe cases, air tanks, couplers, ribbed gangway bellows, roof
pods, round lamps, wipers, the front skirt, and the interior (seats with
headrests, luggage racks, poles, lights, the cab desk). Ambient occlusion is
baked into vertex colours for depth.

Colours are matched by eye to photos of 444042, 450s in the 2020s repaint and
Southern 377s. Writes assets/trains/gen/<class>_<cab|mid>.glb and trains.json
(lengths, bogie and door positions, formations). Car origin: centre of the car
at rail-top height. Front (the cab, on a cab car) is +Z, metres.
"""
import json
import math
import os
import sys

import bpy  # first: bmesh only exists once bpy is loaded
import bmesh
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

REPO = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else ".")
OUT = os.path.join(REPO, "assets/trains/gen")
TEX_W, TEX_H = 2048, 1024
SIDE_H = 384                 # texture rows per side (right, then left)
FRONT = (768, 256)           # front tile: top row, size (square, bottom-left)
FRONT_X = 1.5                # front tile spans x -1.5..1.5
FRONT_Y = (0.85, 3.95)

FONT_PATHS = ["/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]


def font(px):
    for p in FONT_PATHS:
        if os.path.exists(p):
            return ImageFont.truetype(p, max(6, int(px)))
    return ImageFont.load_default()


CLASSES = {
    "450": dict(
        name="Class 450 Desiro", operator="South Western Railway", body="desiro",
        length=20.0, bogies=7.35, floor=1.16, win=(1.88, 2.78), door_top=3.02, door_bottom=1.10,
        doors=[-3.75, 3.75], door_w=1.40, leaves=2, pane=1.62, pitch=1.95,
        # Rake: how far the front is set back at each height (upright lower
        # front, a modest raked screen); bow: how much further forward the
        # middle is than the sides; corner: plan radius at the front corners.
        rake=[(0.95, 0.0), (1.85, 0.05), (3.28, 0.40)], nose_len=1.35, bow=0.20, corner=0.32,
        cab_len=2.6, seats=(2, 3), seat_pitch=0.80, livery="swr", number="450 075",
        formation=["cab", "mid", "mid", "cab_r"], lengths=[4, 8, 12],
    ),
    "444": dict(
        name="Class 444 Desiro", operator="South Western Railway", body="desiro",
        length=23.17, bogies=8.5, floor=1.16, win=(1.88, 2.78), door_top=3.02, door_bottom=1.10,
        doors=[-10.25, 10.25], door_w=1.05, leaves=1, pane=1.72, pitch=2.05,
        rake=[(0.95, 0.0), (1.85, 0.05), (3.28, 0.40)], nose_len=1.35, bow=0.20, corner=0.32,
        cab_len=2.6, seats=(2, 2), seat_pitch=0.88, livery="swr", number="444 042",
        formation=["cab", "mid", "mid", "mid", "cab_r"], lengths=[5, 10],
    ),
    "377": dict(
        name="Class 377 Electrostar", operator="Southern", body="electrostar",
        length=19.9, bogies=7.1, floor=1.14, win=(1.90, 2.74), door_top=3.0, door_bottom=1.08,
        doors=[-3.6, 3.6], door_w=1.40, leaves=2, pane=1.30, pitch=1.70,
        rake=[(0.95, 0.0), (1.92, 0.04), (3.22, 0.55)], nose_len=1.3, bow=0.15, corner=0.30,
        cab_len=2.4, seats=(2, 2), seat_pitch=0.80, livery="southern", number="377 134",
        formation=["cab", "mid", "mid", "cab_r"], lengths=[4, 8, 12],
    ),
}

BODIES = {
    # half width, width at the cantrail, where the tumblehome starts, cantrail height, roof height, roof squareness
    "desiro": dict(W=1.40, Wc=1.31, y_th=2.30, yc=3.06, H=3.81, sq=2.7),
    "electrostar": dict(W=1.40, Wc=1.27, y_th=2.10, yc=3.02, H=3.77, sq=2.5),
}

NAVY = (24, 33, 52)
SILVER = (172, 177, 183)
CYAN = (40, 175, 215)
YELLOW = (246, 196, 18)
LIVERIES = {
    "swr": dict(body=SILVER, end=NAVY, door_light=(182, 187, 193), door_dark=(46, 55, 72),
                roof=(150, 152, 155), skirt=(34, 36, 40), seat=(28, 48, 110)),
    "southern": dict(body=(232, 234, 233), lower=(12, 84, 52), cab=(108, 184, 82), door=(118, 192, 88),
                     roof=(150, 152, 155), skirt=(32, 34, 36), seat=(34, 74, 58)),
}

GAP = 0.62          # body end to body end between coupled cars


# ================================================================ geometry helpers

def to_blender(v):
    x, y, z = v
    return (x, -z, y)


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


class Mesh:
    """Faces in game space with a material key and optional per-corner UVs.
    Each face is wound to face the direction it's given (or away from / towards
    the car's long axis), so no normal recalculation is needed."""

    def __init__(self):
        self.verts = []
        self.faces = []
        self.mats = []
        self.uvs = []
        self.index = {}

    def v(self, p):
        key = (round(p[0], 5), round(p[1], 5), round(p[2], 5))
        if key not in self.index:
            self.index[key] = len(self.verts)
            self.verts.append(key)
        return self.index[key]

    def face(self, pts, mat, uv=None, outward=True, want=None, centre_y=2.3):
        idx = [self.v(p) for p in pts]
        uv = list(uv) if uv is not None else [(0.0, 0.0)] * len(pts)
        ci, cu = [], []
        for i, u in zip(idx, uv):
            if not ci or ci[-1] != i:
                ci.append(i)
                cu.append(u)
        if len(ci) > 1 and ci[0] == ci[-1]:
            ci.pop()
            cu.pop()
        if len(set(ci)) < 3 or len(set(ci)) != len(ci):
            if len(set(ci)) < 3:
                return
            # A repeated corner in the middle: keep the first of each.
            seen, a, b = set(), [], []
            for i, u in zip(ci, cu):
                if i not in seen:
                    seen.add(i)
                    a.append(i)
                    b.append(u)
            ci, cu = a, b
        P = [self.verts[i] for i in ci]
        n = (0.0, 0.0, 0.0)
        for i in range(1, len(P) - 1):
            c = cross(sub(P[i], P[0]), sub(P[i + 1], P[0]))
            n = (n[0] + c[0], n[1] + c[1], n[2] + c[2])
        if dot(n, n) < 1e-14:
            return
        if want is None:
            cx = sum(p[0] for p in P) / len(P)
            cy = sum(p[1] for p in P) / len(P)
            away = (cx, cy - centre_y, 0.0)
            want = away if outward else (-away[0], -away[1], -away[2])
        if dot(n, want) < 0.0:
            ci.reverse()
            cu.reverse()
        self.faces.append(ci)
        self.mats.append(mat)
        self.uvs.append(cu)

    def build(self, name, materials, smooth_angle=35.0):
        keys = []
        for k in self.mats:
            if k not in keys:
                keys.append(k)
        me = bpy.data.meshes.new(name)
        me.from_pydata([to_blender(v) for v in self.verts], [], self.faces)
        for k in keys:
            me.materials.append(materials[k])
        uvl = me.uv_layers.new(name="UVMap")
        for p, mk, fu in zip(me.polygons, self.mats, self.uvs):
            p.material_index = keys.index(mk)
            p.use_smooth = True
            for li, u in zip(p.loop_indices, fu):
                uvl.data[li].uv = u
        me.set_sharp_from_angle(angle=math.radians(smooth_angle))
        me.validate()
        ob = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(ob)
        return ob


def box(m, mat, centre, size):
    """Axis-aligned box into a Mesh (sharp, for small or hidden things)."""
    cx, cy, cz = centre
    hx, hy, hz = size[0] / 2, size[1] / 2, size[2] / 2
    def C(a, b, d):
        return (cx + (hx if a else -hx), cy + (hy if b else -hy), cz + (hz if d else -hz))
    for q, n in [
        ([C(1, 0, 0), C(1, 1, 0), C(1, 1, 1), C(1, 0, 1)], (1, 0, 0)),
        ([C(0, 0, 0), C(0, 0, 1), C(0, 1, 1), C(0, 1, 0)], (-1, 0, 0)),
        ([C(0, 1, 0), C(0, 1, 1), C(1, 1, 1), C(1, 1, 0)], (0, 1, 0)),
        ([C(0, 0, 0), C(1, 0, 0), C(1, 0, 1), C(0, 0, 1)], (0, -1, 0)),
        ([C(0, 0, 1), C(1, 0, 1), C(1, 1, 1), C(0, 1, 1)], (0, 0, 1)),
        ([C(0, 0, 0), C(0, 1, 0), C(1, 1, 0), C(1, 0, 0)], (0, 0, -1)),
    ]:
        m.face(q, mat, want=n)


# Rounded parts are made with Blender primitives and a bevel, then joined.
PARTS = []


def _finish(ob, mat, bevel, segs=2):
    if bevel > 0:
        mod = ob.modifiers.new("b", "BEVEL")
        mod.width = bevel
        mod.segments = segs
        mod.limit_method = "ANGLE"
        bpy.context.view_layer.objects.active = ob
        bpy.ops.object.modifier_apply(modifier="b")
    ob.data.materials.clear()
    ob.data.materials.append(mat)
    for p in ob.data.polygons:
        p.use_smooth = True
    ob.data.set_sharp_from_angle(angle=math.radians(40))
    PARTS.append(ob)
    return ob


def rbox(mat, centre, size, bevel=0.02, rot=(0.0, 0.0, 0.0), segs=2):
    """Box with rounded edges; rot is (x, y, z) radians about game axes."""
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=to_blender(centre))
    ob = bpy.context.active_object
    ob.scale = (size[0], size[2], size[1])
    ob.rotation_euler = (rot[0], -rot[2], rot[1])
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    return _finish(ob, mat, min(bevel, min(size) * 0.45), segs)


def rcyl(mat, centre, r, length, axis="x", verts=20, bevel=0.0, r2=None):
    rot = {"x": (0, math.pi / 2, 0), "y": (0, 0, 0), "z": (math.pi / 2, 0, 0)}[axis]
    if r2 is None:
        bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=length, location=to_blender(centre), rotation=rot)
    else:
        bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r, radius2=r2, depth=length, location=to_blender(centre), rotation=rot)
    ob = bpy.context.active_object
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    return _finish(ob, mat, bevel)


def rtube(mat, a, b, r, verts=10):
    """Cylinder from game point a to b."""
    va, vb = to_blender(a), to_blender(b)
    mid = tuple((va[i] + vb[i]) / 2 for i in range(3))
    d = tuple(vb[i] - va[i] for i in range(3))
    L = math.sqrt(sum(x * x for x in d))
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=L, location=mid)
    ob = bpy.context.active_object
    from mathutils import Vector
    ob.rotation_mode = "QUATERNION"
    ob.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(Vector(d).normalized())
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    return _finish(ob, mat, 0.0)


def lathe_x(mat, centre, profile, steps=28):
    """Spin (offset along x, radius) round an axis along x through centre: wheels."""
    bm = bmesh.new()
    rings = []
    for k in range(steps):
        a = 2.0 * math.pi * k / steps
        rings.append([bm.verts.new(to_blender((centre[0] + x, centre[1] + math.cos(a) * r, centre[2] + math.sin(a) * r)))
                      for x, r in profile])
    for k in range(steps):
        r0, r1 = rings[k], rings[(k + 1) % steps]
        for i in range(len(profile) - 1):
            bm.faces.new((r0[i], r0[i + 1], r1[i + 1], r1[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("lathe")
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("lathe", me)
    bpy.context.scene.collection.objects.link(ob)
    return _finish(ob, mat, 0.0)


def join_parts(name, parts=None):
    parts = parts if parts is not None else PARTS
    if not parts:
        return None
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in parts:
        o.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    ob = bpy.context.active_object
    ob.name = name
    ob.data.name = name
    parts.clear()
    return ob


def material(name, colour, metal=0.0, rough=0.5, emit=None, image=None, alpha=False, strength=2.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*colour, 1.0)
    bsdf.inputs["Metallic"].default_value = metal
    bsdf.inputs["Roughness"].default_value = rough
    if emit is not None:
        bsdf.inputs["Emission Color"].default_value = (*emit, 1.0)
        bsdf.inputs["Emission Strength"].default_value = strength
    if image is not None:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = image
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        if alpha:
            nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
            for attr, val in (("surface_render_method", "BLENDED"), ("blend_method", "BLEND")):
                try:
                    setattr(m, attr, val)
                except (AttributeError, TypeError):
                    pass
    try:
        m.use_backface_culling = image is None
    except AttributeError:
        pass
    return m


# ================================================================ the shape

def half_section(b, breaks):
    """Right half of the body section, bottom centre to roof centre: a rounded
    bottom corner, the straight side (with extra rows at the heights in breaks),
    the tumblehome, then a squared-off elliptical roof."""
    W, Wc, y_th, yc, H, sq = b["W"], b["Wc"], b["y_th"], b["yc"], b["H"], b["sq"]
    pts = [(0.0, 0.95), (W * 0.5, 0.95), (W - 0.08, 0.95)]
    for a in (-60, -30):
        t = math.radians(a)
        pts.append((W - 0.08 + 0.08 * math.cos(t), 1.03 + 0.08 * math.sin(t)))
    ys = set([1.03, yc] + [y for y in breaks if 1.03 < y < yc])
    y = 1.03
    while y < yc:
        ys.add(round(y, 4))
        y += 0.22
    for k in range(1, 6):
        ys.add(y_th + (yc - y_th) * k / 6)

    def side_x(y):
        if y <= y_th:
            return W
        u = (y - y_th) / (yc - y_th)
        return W - (W - Wc) * u * u

    for y in sorted(ys):
        pts.append((side_x(y), y))
    n = 14
    for k in range(1, n + 1):
        t = (math.pi / 2) * k / n
        c, s = math.cos(t), math.sin(t)
        x = Wc * (abs(c) ** (2.0 / sq))
        yy = yc + (H - yc) * (abs(s) ** (2.0 / sq))
        pts.append((x if k < n else 0.0, yy))
    # Arc length along it, for the texture.
    s = [0.0]
    for a, b2 in zip(pts, pts[1:]):
        s.append(s[-1] + math.hypot(b2[0] - a[0], b2[1] - a[1]))
    return pts, s


def rake_at(c, b, y):
    """How far back from the tip the front is at height y, on the centre line."""
    r = c["rake"]
    if y <= r[0][0]:
        return r[0][1]
    for (y0, d0), (y1, d1) in zip(r, r[1:]):
        if y <= y1:
            t = (y - y0) / (y1 - y0)
            return d0 + (d1 - d0) * t
    # Above the screen: roll over into the roof (a quarter ellipse).
    y0, d0 = r[-1]
    H = b["H"]
    u = min(1.0, (y - y0) / (H - y0))
    return d0 + (c["nose_len"] - d0) * (1.0 - math.sqrt(max(0.0, 1.0 - u * u)))


def front_d(c, b, x, y):
    """Set-back of the front surface at (x, y): rake, plus the bow in plan,
    plus the rounded corners."""
    W = b["W"]
    ax = abs(x)
    d = rake_at(c, b, y) + c["bow"] * (ax / W) ** 2
    r = c["corner"]
    if ax > W - r:
        q = min(r, ax - (W - r))
        d += r - math.sqrt(max(0.0, r * r - q * q))
    return d


# ================================================================ the livery

class Livery:
    """Paints the texture. Side regions are in (z, height) metres; the front
    tile in (x, y). Everything is drawn at 2x and scaled down (anti-aliasing)."""

    SS = 2

    def __init__(self, cls, c, b, half, arc, cab, L):
        self.c, self.b, self.cab, self.L = c, b, cab, L
        self.z_front, self.z_back = L / 2, -L / 2
        self.lv = LIVERIES[c["livery"]]
        ys = [p[1] for p in half]
        # Height -> arc length on the side (monotonic from the bottom corner up).
        k0 = 3
        self.ys = np.array(ys[k0:])
        self.ss = np.array(arc[k0:])
        self.S = arc[-1]
        self.img = Image.new("RGBA", (TEX_W * self.SS, TEX_H * self.SS), (0, 0, 0, 255))
        self.d = ImageDraw.Draw(self.img)

    # -- coordinate helpers (pixel space at SS scale)
    def col(self, side, z):
        u = (self.z_front - z) / self.L if side == 0 else (z - self.z_back) / self.L
        return u * TEX_W * self.SS

    def row(self, side, y):
        s = float(np.interp(y, self.ys, self.ss))
        return (side * SIDE_H + (self.S - s) / self.S * SIDE_H) * self.SS

    def m(self, metres):
        """A length on the side in pixels (horizontal scale)."""
        return metres / self.L * TEX_W * self.SS

    def rect(self, side, z0, z1, y0, y1, fill, radius=0.0, outline=None, width=0.0):
        a, b = self.col(side, z0), self.col(side, z1)
        r0, r1 = self.row(side, y1), self.row(side, y0)
        box = [min(a, b), r0, max(a, b), r1]
        rr = self.m(radius)
        w = max(1, int(self.m(width))) if outline else 0
        if rr > 0:
            self.d.rounded_rectangle(box, radius=rr, fill=fill, outline=outline, width=w)
        else:
            self.d.rectangle(box, fill=fill, outline=outline, width=w)

    def poly(self, side, pts, fill):
        self.d.polygon([(self.col(side, z), self.row(side, y)) for z, y in pts], fill=fill)

    def text(self, side, z, y, s, h, fill, anchor="mm"):
        f = font(self.m(h) * 1.25)
        self.d.text((self.col(side, z), self.row(side, y)), s, font=f, fill=fill, anchor=anchor)

    # -- front tile
    def fx(self, x):
        return (x + FRONT_X) / (2 * FRONT_X) * FRONT[1] * self.SS

    def fy(self, y):
        y0, y1 = FRONT_Y
        return (FRONT[0] + (y1 - y) / (y1 - y0) * FRONT[1]) * self.SS

    def frect(self, x0, x1, y0, y1, fill, radius=0.0, outline=None, width=0.0):
        box = [self.fx(x0), self.fy(y1), self.fx(x1), self.fy(y0)]
        rr = radius / (2 * FRONT_X) * FRONT[1] * self.SS
        w = max(1, int(width / (2 * FRONT_X) * FRONT[1] * self.SS)) if outline else 0
        if rr > 0:
            self.d.rounded_rectangle(box, radius=rr, fill=fill, outline=outline, width=w)
        else:
            self.d.rectangle(box, fill=fill, outline=outline, width=w)

    def ftext(self, x, y, s, h, fill):
        f = font(h / (2 * FRONT_X) * FRONT[1] * self.SS * 1.25)
        self.d.text((self.fx(x), self.fy(y)), s, font=f, fill=fill, anchor="mm")

    # -- the painting
    def paint(self, doors, panes, logo):
        c, lv = self.c, self.lv
        zf, zb = self.z_front, self.z_back
        win_lo, win_hi = c["win"]
        glass = (14, 20, 26, 150)
        rubber = (12, 12, 14, 255)
        for side in (0, 1):
            # Base, roof, skirt.
            self.rect(side, zb - 0.5, zf + 0.5, 0.9, self.b["H"] + 0.1, lv["body"] + (255,))
            self.rect(side, zb - 0.5, zf + 0.5, self.b["yc"] - 0.02, self.b["H"] + 0.1, lv["roof"] + (255,))
            self.rect(side, zb - 0.5, zf + 0.5, self.b["yc"] - 0.05, self.b["yc"] - 0.02, (90, 92, 96, 255))
            self.rect(side, zb - 0.5, zf + 0.5, 0.9, 1.07, lv["skirt"] + (255,))
            if c["livery"] == "swr":
                if self.cab:
                    # Navy cab end, sweeping back towards the bottom, then the cyan slash.
                    zb0, zt0 = zf - 6.4, zf - 4.6
                    self.poly(side, [(zf + 0.5, 1.0), (zb0, 1.0), (zt0, self.b["yc"]), (zf + 0.5, self.b["yc"])], NAVY + (255,))
                    w = 0.16
                    self.poly(side, [(zb0, 1.07), (zb0 - w, 1.07), (zt0 - w, self.b["yc"] - 0.03), (zt0, self.b["yc"] - 0.03)], CYAN + (255,))
                    self.poly(side, [(zb0 - w - 0.12, 1.07), (zb0 - w - 0.17, 1.07), (zt0 - w - 0.17, self.b["yc"] - 0.03), (zt0 - w - 0.12, self.b["yc"] - 0.03)], NAVY + (255,))
                    # Yellow wraps a hand's width round the front corners, low down.
                    self.rect(side, zf - 0.38, zf + 0.5, 1.07, 1.86, YELLOW + (255,), radius=0.06)
                else:
                    # Navy panel at the front end with the slash, and the logo beside it.
                    zb0, zt0 = zf - 1.7, zf - 1.0
                    self.poly(side, [(zf + 0.5, 1.07), (zb0, 1.07), (zt0, self.b["yc"] - 0.03), (zf + 0.5, self.b["yc"] - 0.03)], NAVY + (255,))
                    w = 0.13
                    self.poly(side, [(zb0, 1.07), (zb0 - w, 1.07), (zt0 - w, self.b["yc"] - 0.03), (zt0, self.b["yc"] - 0.03)], CYAN + (255,))
            else:
                # Southern: dark green below the windows, light green cab ends.
                self.rect(side, zb - 0.5, zf + 0.5, 1.07, win_lo - 0.08, lv["lower"] + (255,))
                self.rect(side, zb - 0.5, zf + 0.5, win_lo - 0.08, win_lo - 0.05, (240, 240, 240, 255))
                if self.cab:
                    self.poly(side, [(zf + 0.5, 1.07), (zf - 2.45, 1.07), (zf - 1.85, self.b["yc"] - 0.03), (zf + 0.5, self.b["yc"] - 0.03)], lv["cab"] + (255,))
                    self.rect(side, zf - 0.32, zf + 0.5, 1.07, 1.92, YELLOW + (255,), radius=0.05)
            # Windows: tinted glass in a black rubber with round corners.
            for a, b2 in panes:
                self.rect(side, a, b2, win_lo, win_hi, rubber, radius=0.12)
                self.rect(side, a + 0.035, b2 - 0.035, win_lo + 0.035, win_hi - 0.035, glass, radius=0.09)
                # A soft reflection band.
                self.poly(side, [(a + 0.3, win_hi - 0.06), (a + 0.55, win_hi - 0.06), (a + 0.25, win_lo + 0.06), (a + 0.0 + 0.06, win_lo + 0.06)],
                          (90, 100, 110, 60))
            if self.cab:
                zc0, zc1 = zf - c["cab_len"] + 0.95, zf - 1.05
                self.rect(side, zc0, zc1, win_lo + 0.05, win_hi, rubber, radius=0.1)
                self.rect(side, zc0 + 0.035, zc1 - 0.035, win_lo + 0.085, win_hi - 0.035, glass, radius=0.07)
                self.text(side, zf - 1.9, 1.45, c["number"], 0.12, (235, 235, 235, 255))
            # Doors: the shade opposite to what's round them, seals, split, windows, buttons.
            for a, b2 in doors:
                zc = (a + b2) / 2
                if c["livery"] == "swr":
                    on_navy = (self.cab and zf - zc < 5.5) or (not self.cab and zf - zc < 1.3)
                    fill = lv["door_light"] if on_navy else lv["door_dark"]
                else:
                    fill = lv["door"]
                y0, y1 = c["door_bottom"], c["door_top"]
                self.rect(side, a, b2, y0, y1, (20, 20, 22, 255), radius=0.05)
                self.rect(side, a + 0.025, b2 - 0.025, y0 + 0.02, y1 - 0.025, fill + (255,), radius=0.04)
                leaves = [(a, zc), (zc, b2)] if c["leaves"] == 2 else [(a, b2)]
                if c["leaves"] == 2:
                    self.rect(side, zc - 0.012, zc + 0.012, y0, y1, (20, 20, 22, 255))
                for la, lb in leaves:
                    wa, wb = la + 0.12, lb - 0.12
                    self.rect(side, wa, wb, win_lo + 0.02, win_hi - 0.05, rubber, radius=0.07)
                    self.rect(side, wa + 0.03, wb - 0.03, win_lo + 0.05, win_hi - 0.08, glass, radius=0.05)
                # Door buttons on the leaves, lit green.
                bz = zc if c["leaves"] == 2 else b2 - 0.15
                for dz in ((-0.1, 0.1) if c["leaves"] == 2 else (0.0,)):
                    self.rect(side, bz + dz - 0.04, bz + dz + 0.04, 1.42, 1.5, (25, 25, 25, 255), radius=0.02)
                    self.rect(side, bz + dz - 0.025, bz + dz + 0.025, 1.435, 1.485, (90, 230, 90, 255), radius=0.015)
            # Lettering.
            if c["livery"] == "swr":
                if self.cab:
                    self.text(side, zf - 3.4, 1.4, "South Western Railway", 0.11, (235, 238, 240, 255))
                else:
                    if logo:
                        la, lb = logo
                        self.text(side, (la + lb) / 2, (win_lo + win_hi) / 2 + 0.02, "SWR", 0.62, NAVY + (255,))
                    self.text(side, 0.0, 1.45, "South Western Railway", 0.11, NAVY + (255,))
            else:
                self.text(side, zf - 4.2 if self.cab else 0.0, 1.47, "southern", 0.26, (245, 245, 245, 255))
            # Gangway end of the side: a dark strip where the corner meets the end.
            if not self.cab or True:
                self.rect(side, zb - 0.5, zb + 0.03, 0.9, self.b["H"] + 0.1, (40, 42, 46, 255))
            if not self.cab:
                self.rect(side, zf - 0.03, zf + 0.5, 0.9, self.b["H"] + 0.1, (40, 42, 46, 255))
        if self.cab:
            self.paint_front()

    def paint_front(self):
        c = self.c
        H = self.b["H"]
        if c["livery"] == "swr":
            self.frect(-FRONT_X, FRONT_X, FRONT_Y[0], FRONT_Y[1], NAVY + (255,))
            self.frect(-FRONT_X, FRONT_X, 1.04, 1.86, YELLOW + (255,))
            self.frect(-FRONT_X, FRONT_X, FRONT_Y[0], 1.04, (22, 22, 24, 255))
            for s in (-1, 1):
                x0, x1 = (0.46, 1.30) if s > 0 else (-1.30, -0.46)
                # Yellow frame round the screen, then the black rubber, then glass.
                self.frect(x0, x1, 1.80, 3.30, YELLOW + (255,), radius=0.12)
                self.frect(x0 + 0.06, x1 - 0.06, 1.92, 3.22, (12, 12, 14, 255), radius=0.09)
                self.frect(x0 + 0.09, x1 - 0.09, 1.95, 3.19, (16, 22, 28, 135), radius=0.07)
                # Lamp housing.
                lx0, lx1 = (0.5, 1.05) if s > 0 else (-1.05, -0.5)
                self.frect(lx0, lx1, 1.36, 1.68, (18, 18, 20, 255), radius=0.12)
                self.ftext(s * 0.88, 3.48, c["number"].replace(" ", ""), 0.085, (240, 240, 240, 255))
        else:
            self.frect(-FRONT_X, FRONT_X, FRONT_Y[0], FRONT_Y[1], (16, 16, 18, 255))
            self.frect(-FRONT_X, FRONT_X, 1.04, 1.94, YELLOW + (255,))
            self.frect(-FRONT_X, FRONT_X, FRONT_Y[0], 1.04, (22, 22, 24, 255))
            for s in (-1, 1):
                x0, x1 = (0.46, 1.26) if s > 0 else (-1.26, -0.46)
                self.frect(x0, x1, 2.00, 3.22, (10, 10, 12, 255), radius=0.08)
                self.frect(x0 + 0.04, x1 - 0.04, 2.04, 3.18, (16, 22, 28, 135), radius=0.06)
                lx0, lx1 = (0.52, 1.1) if s > 0 else (-1.1, -0.52)
                self.frect(lx0, lx1, 1.38, 1.7, (18, 18, 20, 255), radius=0.1)
                # Light green round the corners, as on the sides.
                cx0, cx1 = (1.33, FRONT_X) if s > 0 else (-FRONT_X, -1.33)
                self.frect(cx0, cx1, 1.94, 3.3, self.lv["cab"] + (255,))
            self.ftext(0.0, 3.5, c["number"].replace(" ", ""), 0.08, (240, 240, 240, 255))

    def finish(self, path):
        img = self.img.resize((TEX_W, TEX_H), Image.LANCZOS)
        a = np.asarray(img).astype(np.float32)
        # Grime: darker and browner towards the bottom of each side and on the
        # roof edge; a little low-frequency mottling everywhere.
        rng = np.random.default_rng(7)
        noise = rng.normal(0.0, 1.0, (TEX_H // 32 + 2, TEX_W // 32 + 2)).astype(np.float32)
        noise = np.asarray(Image.fromarray(noise).resize((TEX_W, TEX_H), Image.BICUBIC))
        shade = 1.0 + 0.025 * noise
        rows = np.arange(TEX_H, dtype=np.float32)
        for side in (0, 1):
            r0 = side * SIDE_H
            yb = self.row(side, 1.45) / self.SS
            yt = self.row(side, 1.07) / self.SS
            t = np.clip((rows - yb) / max(1.0, yt - yb), 0, 1)
            shade[r0:r0 + SIDE_H] *= (1.0 - 0.22 * t[r0:r0 + SIDE_H] ** 1.5)[:, None]
            cr = self.row(side, self.b["yc"] + 0.12) / self.SS
            tt = np.clip(1.0 - np.abs(rows - cr) / 10.0, 0, 1)
            shade[r0:r0 + SIDE_H] *= (1.0 - 0.12 * tt[r0:r0 + SIDE_H])[:, None]
        a[..., :3] *= shade[..., None]
        a[..., 0] *= 1.0 + 0.01 * (1.0 - shade)
        a = np.clip(a, 0, 255).astype(np.uint8)
        Image.fromarray(a, "RGBA").save(path)
        return path

    # UV helpers (Blender UV: v up from the bottom)
    def uv_side(self, side, z, s):
        u = (self.z_front - z) / self.L if side == 0 else (z - self.z_back) / self.L
        row = side * SIDE_H + (self.S - s) / self.S * SIDE_H
        return (u, 1.0 - row / TEX_H)

    def uv_front(self, x, y):
        y0, y1 = FRONT_Y
        col = (x + FRONT_X) / (2 * FRONT_X) * FRONT[1]
        row = FRONT[0] + (y1 - y) / (y1 - y0) * FRONT[1]
        return (col / TEX_W, 1.0 - row / TEX_H)


# ================================================================ the car

def make_car(cls, c, cab):
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for coll in (bpy.data.meshes, bpy.data.materials, bpy.data.images):
        for x in list(coll):
            coll.remove(x)
    b = BODIES[c["body"]]
    L = c["length"]
    zf, zb = L / 2, -L / 2
    win_lo, win_hi = c["win"]
    floor = c["floor"]
    dtop, dbot = c["door_top"], c["door_bottom"]
    H = b["H"]
    nose_len = c["nose_len"]
    cab_len = c["cab_len"]
    lv = LIVERIES[c["livery"]]
    name = "%s_%s" % (cls, "cab" if cab else "mid")

    half, arc = half_section(b, [1.07, dbot, dbot + 0.025, floor, win_lo, win_hi, dtop - 0.025, dtop])
    nh = len(half)

    # ------------------------------------------------ layout
    doors = []
    for zc in c["doors"]:
        if cab and c["leaves"] == 1 and zc > 0:
            zc = zf - cab_len - 0.8
        doors.append((zc - c["door_w"] / 2, zc + c["door_w"] / 2))
    logo = None
    if not cab and c["livery"] == "swr":
        near = max(d[1] for d in doors) if max(d[1] for d in doors) > zf - 2.0 else zf - 1.0
        logo = (near - 2.3, near - 0.2) if near < zf - 1.5 else (zf - 3.9, zf - 1.8)
    panes = []
    edges = sorted([zb + 0.75] + [d for dr in doors for d in dr] + [(zf - cab_len - 0.15) if cab else zf - 0.75])
    for a, b2 in zip(edges[0::2], edges[1::2]):
        a, b2 = a + 0.2, b2 - 0.2
        if logo and a < logo[1] and b2 > logo[0]:
            # Leave room for the logo: windows only on the far side of it.
            if logo[0] - a > b2 - logo[1]:
                b2 = logo[0] - 0.1
            else:
                a = logo[1] + 0.1
        if b2 - a < 0.9:
            continue
        n = max(1, round((b2 - a) / c["pitch"]))
        pw = (b2 - a) / n
        gap = max(0.18, pw - c["pane"])
        for k in range(n):
            panes.append((a + k * pw + gap / 2, a + (k + 1) * pw - gap / 2))

    liv = Livery(cls, c, b, half, arc, cab, L)
    liv.paint(doors, panes, logo)
    tex_path = os.path.join(OUT, "_tex_%s.png" % name)
    liv.finish(tex_path)
    image = bpy.data.images.load(tex_path)
    image.pack()

    M = {
        "Livery": material("Livery", (1, 1, 1), 0.1, 0.38, image=image, alpha=True),
        "BodyRoof": material("BodyRoof", (0.8, 0.8, 0.8), 0.1, 0.75, image=image),
        "Black": material("Black", (0.02, 0.02, 0.022), 0.1, 0.5),
        "Rubber": material("Rubber", (0.015, 0.015, 0.015), 0.0, 0.8),
        "Under": material("Under", (0.075, 0.075, 0.08), 0.35, 0.7),
        "UnderGrey": material("UnderGrey", (0.16, 0.165, 0.17), 0.3, 0.65),
        "Bogie": material("Bogie", (0.055, 0.055, 0.06), 0.5, 0.6),
        "Wheel": material("Wheel", (0.36, 0.34, 0.32), 0.85, 0.38),
        "Tread": material("Tread", (0.62, 0.62, 0.62), 0.95, 0.2),
        "Spring": material("Spring", (0.6, 0.12, 0.08), 0.4, 0.5),
        "Shoe": material("Shoe", (0.42, 0.36, 0.24), 0.0, 0.8),
        "Steel": material("Steel", (0.55, 0.56, 0.58), 0.9, 0.3),
        "Yellow": material("Yellow", (0.95, 0.70, 0.04), 0.1, 0.45),
        "Gangway": material("Gangway", (0.035, 0.04, 0.05) if c["livery"] == "swr" else (0.95, 0.5, 0.03), 0.0, 0.6),
        "Roof": material("Roof", tuple(v / 255 for v in lv["roof"]), 0.2, 0.6),
        "Interior": material("Interior", (0.80, 0.80, 0.77), 0.0, 0.6, emit=(0.8, 0.8, 0.77), strength=0.22),
        "Panel": material("Panel", (0.62, 0.64, 0.66), 0.1, 0.5, emit=(0.62, 0.64, 0.66), strength=0.15),
        "Floor": material("Floor", (0.17, 0.18, 0.2), 0.0, 0.85),
        "Seat": material("Seat", tuple(v / 255 for v in lv["seat"]), 0.0, 0.92),
        "Headrest": material("Headrest", (0.82, 0.82, 0.80), 0.0, 0.8),
        "SeatShell": material("SeatShell", (0.25, 0.26, 0.28), 0.1, 0.5),
        "Pole": material("Pole", (0.95, 0.72, 0.05), 0.3, 0.35),
        "CeilLight": material("CeilLight", (1, 1, 1), 0, 0.3, emit=(1.0, 0.97, 0.9)),
        "Display": material("Display", (0.1, 0.05, 0.0), 0, 0.3, emit=(1.0, 0.55, 0.05)),
        "HeadLight": material("HeadLight", (1, 1, 1), 0, 0.1, emit=(1.0, 0.98, 0.92)),
        "TailLight": material("TailLight", (0.6, 0.02, 0.02), 0, 0.1, emit=(1.0, 0.05, 0.03)),
        "LampRim": material("LampRim", (0.7, 0.7, 0.72), 0.9, 0.25),
        "Bellows": material("Bellows", (0.04, 0.04, 0.045), 0.0, 0.9),
        "Desk": material("Desk", (0.12, 0.13, 0.15), 0.1, 0.6),
        "Glass": material("Glass", (0.1, 0.14, 0.16), 0.3, 0.05),
    }

    # ------------------------------------------------ rings along the car
    zs = set()
    z = zb
    while z < zf - 1e-6:
        zs.add(round(z, 4))
        z += 0.5
    for a, b2 in doors:
        for q in (a, a + 0.025, b2 - 0.025, b2):
            zs.add(round(q, 4))
    if cab:
        dmax = max(front_d(c, b, x, y) for x, y in half)
        z = zf - dmax - 0.3
        while z < zf:
            zs.add(round(z, 4))
            z += 0.04
    zs.add(round(zb, 4))
    zs.add(round(zf, 4))
    zs = sorted(zs)

    def recessed(z, y):
        if not (dbot + 0.02 <= y <= dtop - 0.02):
            return False
        return any(a + 0.02 <= z <= b2 - 0.02 for a, b2 in doors)

    loop_idx = list(range(nh)) + list(range(nh - 2, 0, -1))      # right up, left down
    loop_side = [0] * nh + [1] * (nh - 2)
    zend = [zf - front_d(c, b, half[i][0], half[i][1]) if cab else zf for i in loop_idx]

    def vert(j, z):
        i = loop_idx[j]
        x, y = half[i]
        sgn = 1.0 if loop_side[j] == 0 else -1.0
        zz = min(z, zend[j])
        if recessed(zz, y) and x > 1.2:
            x -= 0.022
        return (sgn * x, y, zz)

    body = Mesh()
    nl = len(loop_idx)
    for zi in range(len(zs) - 1):
        z0, z1 = zs[zi], zs[zi + 1]
        for j in range(nl):
            j2 = (j + 1) % nl
            q = [vert(j, z0), vert(j2, z0), vert(j2, z1), vert(j, z1)]
            cx = sum(p[0] for p in q) / 4
            side = 0 if cx >= 0 else 1
            uv = [liv.uv_side(side, p[2], arc[loop_idx[jj]]) for p, jj in zip(q, (j, j2, j2, j))]
            # Bottom faces: plain dark (no texture needed).
            if half[loop_idx[j]][1] < 0.96 and half[loop_idx[j2]][1] < 0.96:
                body.face(q, "Under", outward=True)
            elif min(half[loop_idx[j]][1], half[loop_idx[j2]][1]) > b["yc"] + 0.04:
                body.face(q, "BodyRoof", uv, outward=True)
            else:
                body.face(q, "Livery", uv, outward=True)
    # Ends.
    back = [vert(j, zb) for j in range(nl)]
    body.face(back, "Black", want=(0, 0, -1))
    if cab:
        # The front: a grid over the section, each point set back by front_d.
        rows = sorted(set(round(y, 4) for x, y in half if y > 0.94))
        hw_of = {}
        for x, y in half:
            ry = round(y, 4)
            hw_of[ry] = max(hw_of.get(ry, 0.0), x)
        ncol = 32
        grid = []
        for y in rows:
            hw = hw_of[y]
            grid.append([(hw * (2 * k / ncol - 1), y) for k in range(ncol + 1)])
        for r in range(len(grid) - 1):
            for k in range(ncol):
                pts2 = [grid[r][k], grid[r][k + 1], grid[r + 1][k + 1], grid[r + 1][k]]
                q = [(x, y, zf - front_d(c, b, x, y)) for x, y in pts2]
                # Normal points forward (and up on the roll-over).
                body.face(q, "Livery", [liv.uv_front(x, y) for x, y in pts2],
                          want=(0.0, 0.25 if pts2[0][1] > 3.3 else 0.0, 1.0))
    else:
        front = [vert(j, zf) for j in range(nl)]
        body.face(front, "Black", want=(0, 0, 1))
    body_ob = body.build("Body", M)

    # ------------------------------------------------ cab front details
    lights_h, lights_t = [], []
    if cab:
        fd = lambda x, y: zf - front_d(c, b, x, y)
        # Gangway door standing proud of the front.
        gw, gy0, gy1 = 0.44, 1.12, 3.38 if c["livery"] == "swr" else 3.32
        zdoor = fd(0, gy0) + 0.05
        g = Mesh()
        ys = [gy0 + (gy1 - gy0) * k / 12 for k in range(13)]
        for s in (-1, 1):
            for y0, y1 in zip(ys, ys[1:]):
                q = [(s * gw, y0, zdoor), (s * gw, y1, zdoor), (s * gw, y1, fd(s * gw, y1) - 0.05), (s * gw, y0, fd(s * gw, y0) - 0.05)]
                g.face(q, "Gangway", want=(s, 0, 0))
        g.face([(-gw, gy0, zdoor), (gw, gy0, zdoor), (gw, gy1, zdoor), (-gw, gy1, zdoor)], "Gangway", want=(0, 0, 1))
        g.face([(-gw, gy1, zdoor), (gw, gy1, zdoor), (gw, gy1, fd(gw, gy1) - 0.05), (-gw, gy1, fd(-gw, gy1) - 0.05)], "Gangway", want=(0, 1, 0))
        g.face([(-gw, gy0, zdoor), (gw, gy0, zdoor), (gw, gy0, fd(gw, gy0) - 0.05), (-gw, gy0, fd(-gw, gy0) - 0.05)], "Gangway", want=(0, -1, 0))
        g_ob = g.build("Gangway", M, 30)
        if c["livery"] == "swr":
            # Yellow kick panel at the bottom, the louvred window up top.
            rbox(M["Yellow"], (0, 1.45, zdoor + 0.006), (gw * 2 - 0.08, 0.6, 0.02), 0.01)
            rbox(M["Black"], (0, 2.85, zdoor + 0.006), (gw * 2 - 0.16, 0.85, 0.02), 0.02)
            for k in range(7):
                rbox(M["UnderGrey"], (-0.27 + k * 0.09, 2.85, zdoor + 0.018), (0.025, 0.78, 0.012), 0.004)
            rbox(M["Steel"], (0.3, 2.15, zdoor + 0.03), (0.04, 0.45, 0.04), 0.015)
        else:
            rbox(M["Black"], (0, 2.85, zdoor + 0.006), (gw * 2 - 0.2, 0.6, 0.02), 0.02)
            rbox(M["Steel"], (0.3, 2.1, zdoor + 0.03), (0.04, 0.45, 0.04), 0.015)
        # Destination display over the door.
        rbox(M["Black"], (0, gy1 + 0.13, fd(0, gy1 + 0.13) + 0.01), (0.9, 0.2, 0.03), 0.01)
        rbox(M["Display"], (0, gy1 + 0.13, fd(0, gy1 + 0.13) + 0.027), (0.8, 0.12, 0.005), 0.0)
        # Lamps: a big headlight and a tail light in each housing.
        for s in (-1, 1):
            for lx, r, kind in ((0.66, 0.085, "h"), (0.90, 0.065, "t")):
                x = s * lx
                y = 1.52
                zz = fd(x, y)
                rcyl(M["LampRim"], (x, y, zz + 0.012), r + 0.018, 0.03, "z", 24)
                lamp = rcyl(M["HeadLight"] if kind == "h" else M["TailLight"], (x, y, zz + 0.03), r, 0.012, "z", 24)
                PARTS.remove(lamp)
                (lights_h if kind == "h" else lights_t).append(lamp)
            # Marker lamp up by the display.
            x = s * 0.62
            mk = rcyl(M["HeadLight"], (x, 3.42, fd(x, 3.42) + 0.02), 0.035, 0.02, "z", 16)
            PARTS.remove(mk)
            lights_h.append(mk)
            # Wiper, parked along the bottom of each screen.
            wy = 1.98
            rbox(M["Black"], (s * 0.86, wy, fd(s * 0.86, wy) + 0.03), (0.62, 0.025, 0.025), 0.008, rot=(0, 0, s * 0.08))
        # Skirt below the front, raked back, and the coupler.
        sk = Mesh()
        xs = [-1.35 + 2.7 * k / 20 for k in range(21)]
        for x0, x1 in zip(xs, xs[1:]):
            za0, za1 = fd(x0, 0.95) - 0.02, fd(x1, 0.95) - 0.02
            q = [(x0, 0.95, za0), (x1, 0.95, za1), (x1 * 0.96, 0.32, za1 - 0.22), (x0 * 0.96, 0.32, za0 - 0.22)]
            sk.face(q, "Under", want=(0, -0.3, 1))
        sk_ob = sk.build("Skirt", M)
        rcyl(M["Black"], (0, 0.84, zf + 0.05), 0.09, 0.5, "z", 16)
        rbox(M["Black"], (0, 0.84, zf + 0.32), (0.42, 0.34, 0.22), 0.05)
        rbox(M["Steel"], (0, 0.84, zf + 0.44), (0.3, 0.22, 0.03), 0.01)
        rbox(M["Black"], (0, 0.28, zf - 0.32), (2.2, 0.1, 0.25), 0.03)   # obstacle deflector lip
        front_ob = join_parts("FrontDetails")

    # ------------------------------------------------ gangway bellows (inner ends)
    for zz, sgn in ((zb, -1), (zf, 1)):
        if cab and sgn > 0:
            continue
        for k in range(5):
            w = 1.28 if k % 2 == 0 else 1.22
            rbox(M["Bellows"], (0, floor + 1.1, zz + sgn * (0.03 + k * 0.058)), (w, 2.28 if k % 2 == 0 else 2.22, 0.055), 0.025)
        rbox(M["Black"], (0, floor + 1.1, zz + sgn * 0.31), (1.34, 2.34, 0.03), 0.02)
        rcyl(M["Black"], (0, 0.86, zz + sgn * 0.15), 0.08, 0.3, "z", 14)
        rbox(M["Black"], (0, 0.86, zz + sgn * 0.3), (0.32, 0.28, 0.08), 0.03)

    # ------------------------------------------------ roof
    roof_y = H
    pods = [zb + 3.3, zf - (cab_len + 2.4 if cab else 3.3)]
    for zc in pods:
        rbox(M["Roof"], (0, roof_y - 0.06, zc), (1.75, 0.32, 2.7), 0.12)
        for k in range(4):
            rbox(M["Under"], (-0.45 + k * 0.3, roof_y + 0.11, zc + 0.6), (0.2, 0.012, 0.9), 0.004)
        rbox(M["UnderGrey"], (0, roof_y + 0.105, zc - 0.7), (1.2, 0.012, 0.6), 0.004)
    if cab:
        rcyl(M["Steel"], (0.3, roof_y - 0.02, zf - nose_len - 0.5), 0.05, 0.25, "z", 10)   # horn
    roof_ob = join_parts("Roof_Details")

    # ------------------------------------------------ underframe
    spans_u = [(-c["bogies"] + 1.9, -1.0), (1.0, c["bogies"] - 1.9)]
    sizes = [(1.95, 0.52, 1.7), (1.7, 0.44, 2.3), (2.15, 0.58, 1.25), (1.5, 0.40, 1.9), (2.0, 0.5, 1.4)]
    k = 0
    for a, b2 in spans_u:
        z = a
        while z < b2 - 0.6:
            sx, sy, sz = sizes[k % len(sizes)]
            sz = min(sz, b2 - z)
            mat = M["Under"] if k % 3 else M["UnderGrey"]
            rbox(mat, (0.05 * (k % 2), 0.95 - sy / 2, z + sz / 2), (sx, sy, sz), 0.04)
            # Louvres / ribs on the outward faces.
            for s in (-1, 1):
                rbox(M["Black"], (s * (sx / 2 + 0.005), 0.95 - sy / 2, z + sz / 2), (0.01, sy * 0.6, sz * 0.7), 0.004)
            z += sz + 0.22
            k += 1
    # Air tanks and conduits along the car.
    rcyl(M["UnderGrey"], (0.8, 0.62, 0.0), 0.17, 1.6, "z", 18, bevel=0.05)
    rcyl(M["UnderGrey"], (-0.85, 0.62, 0.0), 0.15, 1.2, "z", 18, bevel=0.05)
    for x in (1.15, -1.15):
        rtube(M["Black"], (x, 0.9, -c["bogies"] + 1.5), (x, 0.9, c["bogies"] - 1.5), 0.03)
    # Solebar shadow line.
    under_ob = join_parts("Underframe")

    # ------------------------------------------------ bogies
    bogies = [-c["bogies"], c["bogies"]]
    bog_objs = []
    wheel_prof = [(-0.07, 0.0), (-0.07, 0.30), (-0.065, 0.37), (-0.06, 0.4), (-0.055, 0.405), (-0.05, 0.445),
                  (-0.035, 0.452), (-0.025, 0.43), (-0.02, 0.42), (0.065, 0.41), (0.07, 0.40), (0.07, 0.30), (0.05, 0.22), (0.05, 0.0)]
    for bi, zbog in enumerate(bogies):
        motor = (bi == 1) == cab or c["livery"] == "swr"
        for s in (-1, 1):
            # Side frame: deep in the middle, swept up over the axleboxes.
            rbox(M["Bogie"], (s * 1.0, 0.62, zbog), (0.2, 0.36, 1.5), 0.05)
            for e in (-1, 1):
                rbox(M["Bogie"], (s * 1.0, 0.68, zbog + e * 1.1), (0.18, 0.22, 0.9), 0.05)
                rbox(M["Bogie"], (s * 1.0, 0.56, zbog + e * 1.38), (0.17, 0.24, 0.4), 0.05, rot=(e * 0.5, 0, 0))
            # Air spring on top.
            rcyl(M["Rubber"], (s * 1.0, 0.92, zbog), 0.24, 0.2, "y", 24, bevel=0.06)
            rcyl(M["Bogie"], (s * 1.0, 1.03, zbog), 0.2, 0.04, "y", 20)
            # Vertical and yaw dampers.
            rtube(M["Spring"], (s * 1.18, 0.5, zbog + 0.45), (s * 1.18, 0.95, zbog + 0.55), 0.04)
            rtube(M["Black"], (s * 1.12, 0.78, zbog - 0.4), (s * 1.12, 0.82, zbog - 0.95), 0.035)
        # Crossbeam.
        rbox(M["Bogie"], (0, 0.6, zbog), (1.8, 0.26, 0.5), 0.05)
        for wz in (zbog - 1.3, zbog + 1.3):
            rcyl(M["Bogie"], (0, 0.42, wz), 0.075, 1.75, "x", 14)
            for s in (-1, 1):
                prof = [(s * x, r) for x, r in wheel_prof]
                if s < 0:
                    prof = list(reversed(prof))
                lathe_x(M["Wheel"], (s * 0.75, 0.42, wz), prof, 32)
                # Axlebox, coil springs over it.
                rcyl(M["Bogie"], (s * 1.0, 0.42, wz), 0.13, 0.2, "x", 18, bevel=0.03)
                rcyl(M["Steel"], (s * 1.11, 0.42, wz), 0.07, 0.02, "x", 14)
                for dz in (-0.17, 0.17):
                    rcyl(M["Spring"], (s * 1.0, 0.63, wz + dz), 0.075, 0.18, "y", 14)
                # Brake disc on the wheel / caliper.
                rbox(M["Black"], (s * 0.6, 0.5, wz - e * 0.0), (0.1, 0.18, 0.16), 0.02)
            if motor and wz < zbog:
                rbox(M["Under"], (0.15, 0.45, wz + 0.55), (0.8, 0.5, 0.55), 0.06)
        # Third-rail shoe beams both sides, off the leading wheelset.
        for s in (-1, 1):
            rbox(M["Shoe"], (s * 1.12, 0.3, zbog + 1.3), (0.12, 0.1, 0.62), 0.02)
            rbox(M["Steel"], (s * 1.3, 0.16, zbog + 1.3), (0.34, 0.035, 0.24), 0.01)
            rbox(M["Black"], (s * 1.25, 0.22, zbog + 1.3), (0.12, 0.1, 0.1), 0.02)
        bog_objs.append(join_parts("Bogie%d" % bi))

    # ------------------------------------------------ interior
    inn = Mesh()
    ins = []
    for x, y in half:
        if y < 0.96:
            continue
        ins.append((max(0.0, x - 0.09), max(floor, min(y, H - 0.24))))
    ins = [(0.0, floor), (ins[0][0], floor)] + ins
    clean = []
    for p in ins:
        if not clean or abs(clean[-1][0] - p[0]) + abs(clean[-1][1] - p[1]) > 1e-4:
            clean.append(p)
    if clean[-1][0] > 1e-4:
        clean.append((0.0, clean[-1][1]))
    iloop = clean + [(-x, y) for x, y in reversed(clean[1:-1])]
    ni = len(iloop)
    iz0 = zb + 0.15
    iz1 = (zf - cab_len) if cab else zf - 0.15
    izs = sorted(set([iz0, iz1] + [z for z in zs if iz0 < z < iz1] + [p for pr in panes for p in pr]))
    izs = [z for z in izs if iz0 <= z <= iz1]

    def in_window(z):
        return any(a - 0.02 <= z <= b2 + 0.02 for a, b2 in panes) or any(a + 0.1 <= z <= b2 - 0.1 for a, b2 in doors)

    for i in range(len(izs) - 1):
        za, zb2 = izs[i], izs[i + 1]
        zm = (za + zb2) / 2
        for j in range(ni):
            a, b2 = iloop[j], iloop[(j + 1) % ni]
            ym = (a[1] + b2[1]) / 2
            xm = (a[0] + b2[0]) / 2
            if abs(a[1] - floor) < 1e-4 and abs(b2[1] - floor) < 1e-4:
                mat = "Floor"
            else:
                if win_lo - 0.02 <= ym <= win_hi + 0.02 and abs(xm) > 1.1 and in_window(zm):
                    continue
                mat = "Interior"
            inn.face([(a[0], a[1], za), (b2[0], b2[1], za), (b2[0], b2[1], zb2), (a[0], a[1], zb2)], mat, outward=False)
    # Window reveals: fill the gap between lining and glass round each pane.
    for a, b2 in panes:
        for s in (-1, 1):
            xo, xi = s * 1.395, s * 1.30
            for y0, y1 in ((win_lo - 0.02, win_lo - 0.02), (win_hi + 0.02, win_hi + 0.02)):
                pass
            inn.face([(xi, win_lo - 0.02, a - 0.02), (xo, win_lo - 0.02, a - 0.02), (xo, win_lo - 0.02, b2 + 0.02), (xi, win_lo - 0.02, b2 + 0.02)], "Panel", want=(0, 1, 0))
            inn.face([(xi, win_hi + 0.02, a - 0.02), (xo, win_hi + 0.02, a - 0.02), (xo, win_hi + 0.02, b2 + 0.02), (xi, win_hi + 0.02, b2 + 0.02)], "Panel", want=(0, -1, 0))
            for zz, w in ((a - 0.02, 1), (b2 + 0.02, -1)):
                inn.face([(xi, win_lo - 0.02, zz), (xo, win_lo - 0.02, zz), (xo, win_hi + 0.02, zz), (xi, win_hi + 0.02, zz)], "Panel", want=(0, 0, w))
    for zz, sgn in ((iz0, 1), (iz1, -1)):
        inn.face([(x, y, zz) for x, y in iloop], "Panel", want=(0, 0, sgn))
    # Lights, racks, poles.
    zz = iz0 + 0.6
    while zz < iz1 - 0.6:
        for s in (-1, 1):
            box(inn, "CeilLight", (s * 0.52, H - 0.255, zz), (0.2, 0.02, 1.3))
        zz += 1.55
    for s in (-1, 1):
        for a, b2 in [(iz0 + 0.3, iz1 - 0.3)]:
            box(inn, "Glass", (s * 1.08, win_hi + 0.18, (a + b2) / 2), (0.38, 0.02, b2 - a))
            box(inn, "Steel", (s * 0.89, win_hi + 0.17, (a + b2) / 2), (0.03, 0.04, b2 - a))
    interior_ob = inn.build("Interior", M)
    for a, b2 in doors:
        zc = (a + b2) / 2
        for s in (-1, 1):
            rcyl(M["Pole"], (s * 0.5, (floor + H - 0.25) / 2, zc), 0.019, H - 0.25 - floor, "y", 10)
        rcyl(M["Pole"], (0.0, H - 0.4, zc), 0.019, 1.0, "x", 10)
    # Seats: airline-style rows in pairs facing the middle of each bay.
    left, right = c["seats"]
    sw = 0.43 if right + left == 5 else 0.47
    xl0 = -1.27
    aisle = 2.54 - (left + right) * sw
    xr0 = xl0 + left * sw + aisle
    seat_spans = []
    seat_list = []
    edges2 = sorted([iz0 + 0.2] + [d for dr in doors for d in dr] + [iz1 - 0.2])
    for a, b2 in zip(edges2[0::2], edges2[1::2]):
        seat_spans.append((a + 0.4, b2 - 0.4))
    for a, b2 in seat_spans:
        if b2 - a < 1.0:
            continue
        rows = int((b2 - a) / c["seat_pitch"])
        for r in range(rows):
            zr = a + (r + 0.5) * (b2 - a) / rows
            facing = 1 if zr < (a + b2) / 2 else -1
            for x0, cnt in ((xl0, left), (xr0, right)):
                for k in range(cnt):
                    xc = x0 + (k + 0.5) * sw
                    seat_list.append([round(xc, 3), round(floor + 0.51, 3), round(zr, 3), facing])
                    rbox(M["Seat"], (xc, floor + 0.45, zr), (sw - 0.03, 0.12, 0.47), 0.04, segs=1)
                    rbox(M["Seat"], (xc, floor + 0.85, zr - facing * 0.24), (sw - 0.04, 0.72, 0.09), 0.04, rot=(-facing * 0.12, 0, 0), segs=1)
                    rbox(M["Headrest"], (xc, floor + 1.12, zr - facing * 0.21), (sw - 0.12, 0.16, 0.03), 0.01, rot=(-facing * 0.12, 0, 0), segs=1)
                    rbox(M["SeatShell"], (xc, floor + 0.85, zr - facing * 0.3), (sw - 0.04, 0.74, 0.03), 0.012, rot=(-facing * 0.12, 0, 0), segs=1)
                rbox(M["SeatShell"], (x0 + cnt * sw / 2, floor + 0.2, zr), (cnt * sw - 0.15, 0.36, 0.05), 0.015, segs=1)
    if cab:
        # Cab: desk under the screens, the driver's seat on the left, bulkhead door.
        rbox(M["Desk"], (-0.25, 1.5, zf - 0.95), (2.2, 0.45, 0.75), 0.08, rot=(0.25, 0, 0))
        rbox(M["Desk"], (-0.55, floor + 0.5, zf - 1.75), (0.55, 0.14, 0.55), 0.05)
        rbox(M["Desk"], (-0.55, floor + 0.95, zf - 2.02), (0.52, 0.8, 0.12), 0.05)
        rbox(M["Floor"], (0, floor + 0.04, zf - 1.3), (2.6, 0.08, 2.3), 0.0)
        rbox(M["Panel"], (0, floor + 1.15, zf - cab_len + 0.03), (2.6, 2.3, 0.05), 0.0)
    seats_ob = join_parts("Seats")

    objs = [body_ob, interior_ob, roof_ob, under_ob, seats_ob] + bog_objs
    if cab:
        objs += [g_ob, sk_ob, front_ob]
        objs.append(join_parts("HeadLights", lights_h))
        objs.append(join_parts("TailLights", lights_t))
    objs = [o for o in objs if o is not None]

    bake_ao([o for o in objs if o.name in ("Body", "Underframe", "Roof_Details", "Bogie0", "Bogie1", "Gangway", "Skirt", "FrontDetails")])

    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    path = os.path.join(OUT, name + ".glb")
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_yup=True,
                              export_apply=True, export_animations=False, export_vertex_color="ACTIVE",
                              export_active_vertex_color_when_no_material=True)
    os.remove(tex_path)
    tris = sum(len(p.vertices) - 2 for o in objs for p in o.data.polygons)
    print("TRAIN", name, os.path.getsize(path) // 1024, "KB", tris, "tris")
    return {
        "path": "res://assets/trains/gen/%s.glb" % name,
        "length": L,
        "bogies": bogies,
        "doors": [[(a + b2) / 2, b2 - a] for a, b2 in doors],
        "floor": floor,
        "cab": [zf - cab_len, zf] if cab else None,
        "seats_z": [[a, b2] for a, b2 in seat_spans],
        "aisle_x": (xl0 + left * sw + xr0) / 2,
        "seats": seat_list,
    }


def bake_ao(objs):
    """Ambient occlusion into vertex colours: dark in the door recesses, under
    the solebar, round the bogies. Godot multiplies the paint by it."""
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 24
    if scene.world is None:
        scene.world = bpy.data.worlds.new("W")
    scene.world.light_settings.distance = 0.7
    bpy.ops.mesh.primitive_plane_add(size=40.0, location=(0, 0, -0.05))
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
        for col in me.color_attributes["AO"].data:
            v = col.color[0]
            v = 0.45 + 0.55 * min(1.0, v * 1.1)
            col.color = (v, v, v, 1.0)
    bpy.data.objects.remove(ground, do_unlink=True)


def main():
    os.makedirs(OUT, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    only = sys.argv[2].split(",") if len(sys.argv) > 2 else None
    jpath = os.path.join(OUT, "trains.json")
    meta = {"gap": GAP, "classes": {}}
    if only and os.path.exists(jpath):
        with open(jpath) as f:
            meta = json.load(f)
    for cls, c in CLASSES.items():
        if only and cls not in only:
            continue
        entry = {k: c[k] for k in ("name", "operator", "formation", "lengths", "livery")}
        entry["cars"] = {"cab": make_car(cls, c, True), "mid": make_car(cls, c, False)}
        meta["classes"][cls] = entry
    meta["gap"] = GAP
    with open(jpath, "w") as f:
        json.dump(meta, f, indent=1)


main()
