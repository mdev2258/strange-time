"""The house kit: the 3D bits that turn a painted wall into a Pompey house front.

Run with Blender's Python module (pip install bpy, Python 3.13):
    python tools/kit/make_kit.py            # writes assets/kit/house_kit.glb
    python tools/kit/make_kit.py --preview docs/house_kit.jpg

Every part is modelled in Blender at real size. Its axes are:
  x along the wall (left to right as you face it)
  y out of the wall (the wall face is y = 0)
  z up
so the map builder can drop it on any wall with one transform. Most parts come
twice: NAME_L0 for close up (bevels, mouldings, pot rims) and NAME_L1, a few
boxes, for the middle distance. Small clutter (alarm boxes, dishes) only has
L0; the game stops drawing it a little way off. Past the L1 range the wall
shader's painted windows and doors take over.

Materials are named, not textured: the game maps each name to its own
material (scripts/kit_streamer.gd). "paint" and "stone" take the colour of
each instance, so one door case can be cream on one house and white on the
next, and alarm boxes come in their four colours.
"""
import math
import random
import os
import sys

import bpy  # first: it makes bmesh and mathutils importable
import bmesh
from mathutils import Matrix, Vector, noise

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "assets", "kit", "house_kit.glb")

# Preview colours only; the game has its own.
MATS = {
    "stone": (0.78, 0.76, 0.70), "paint": (0.42, 0.06, 0.06), "white": (0.85, 0.85, 0.82),
    "iron": (0.04, 0.04, 0.045), "lead": (0.27, 0.29, 0.3), "slate": (0.2, 0.21, 0.24),
    "tile": (0.45, 0.2, 0.13), "brick": (0.45, 0.2, 0.14), "rubbed": (0.62, 0.28, 0.17),
    "terracotta": (0.55, 0.27, 0.16), "concrete": (0.58, 0.58, 0.56), "plastic": (0.85, 0.85, 0.83),
    "alu": (0.7, 0.72, 0.74), "mortar": (0.55, 0.54, 0.5),
    "reveal": (0.5, 0.25, 0.18), "glass": (0.02, 0.03, 0.04), "frame": (0.86, 0.85, 0.8),
    "upvc": (0.88, 0.88, 0.86), "brass": (0.62, 0.47, 0.2),
    "binbody": (0.08, 0.08, 0.08), "lid_green": (0.1, 0.35, 0.12), "binbag": (0.02, 0.02, 0.02),
    "foliage": (0.12, 0.22, 0.08), "wood": (0.35, 0.24, 0.15), "cone": (0.9, 0.3, 0.05),
}


class Part:
    """Vertices and faces in plain lists; turned into one Blender mesh at the end."""

    def __init__(self):
        self.v, self.f, self.m, self.smooth = [], [], [], []
        self.fixed = set()      # faces whose winding is set by hand (open surfaces)

    def face(self, idx, mat, smooth=False):
        self.f.append(tuple(idx))
        self.m.append(mat)
        self.smooth.append(smooth)

    def add_verts(self, pts):
        i0 = len(self.v)
        self.v.extend(Vector(p) for p in pts)
        return list(range(i0, i0 + len(pts)))

    def plane(self, pts, normal, mat):
        """One flat face (an open surface) facing `normal`."""
        v = [Vector(q) for q in pts]
        if (v[1] - v[0]).cross(v[2] - v[0]).dot(Vector(normal)) < 0:
            pts = list(reversed(pts))
        self.fixed.add(len(self.f))
        self.face(self.add_verts(pts), mat)

    def field(self, x0, x1, z0, z1, y0, y1, inset, mat):
        """A raised, chamfered panel: an x0..x1 by z0..z1 rectangle at y0 rising to a
        smaller one (inset all round) at y1."""
        b = self.add_verts([(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)])
        t = self.add_verts([(x0 + inset, y1, z0 + inset), (x1 - inset, y1, z0 + inset),
                            (x1 - inset, y1, z1 - inset), (x0 + inset, y1, z1 - inset)])
        self.face(b, mat)
        self.face(list(reversed(t)), mat)
        for i in range(4):
            j = (i + 1) % 4
            self.face([b[i], b[j], t[j], t[i]], mat)

    # ---- solids
    def box(self, x0, x1, y0, y1, z0, z1, mat):
        return self.frustum((x0, x1, y0, y1), (x0, x1, y0, y1), z0, z1, mat)

    def frustum(self, bot, top, z0, z1, mat):
        """A box whose bottom and top rectangles (x0, x1, y0, y1) differ."""
        b = self.add_verts([(bot[0], bot[2], z0), (bot[1], bot[2], z0), (bot[1], bot[3], z0), (bot[0], bot[3], z0)])
        t = self.add_verts([(top[0], top[2], z1), (top[1], top[2], z1), (top[1], top[3], z1), (top[0], top[3], z1)])
        self.face([b[3], b[2], b[1], b[0]], mat)
        self.face(t, mat)
        for i in range(4):
            j = (i + 1) % 4
            self.face([b[i], b[j], t[j], t[i]], mat)
        return b + t

    def prism(self, profile, axis, a0, a1, mat, smooth=False):
        """Extrude a closed 2D polygon along an axis. profile is in the other two
        axes, in order: axis x -> (y, z), y -> (x, z), z -> (x, y)."""
        def p3(p, a):
            if axis == "x":
                return (a, p[0], p[1])
            if axis == "y":
                return (p[0], a, p[1])
            return (p[0], p[1], a)
        n = len(profile)
        r0 = self.add_verts([p3(p, a0) for p in profile])
        r1 = self.add_verts([p3(p, a1) for p in profile])
        self.face(r0, mat)
        self.face(list(reversed(r1)), mat)
        for i in range(n):
            j = (i + 1) % n
            self.face([r0[i], r1[i], r1[j], r0[j]], mat, smooth)

    def lathe(self, prof, seg, cx, cy, cz, mat, smooth=True):
        """Spin an (r, z) polyline round a vertical axis. Ends on the axis are closed."""
        rings = []
        for r, z in prof:
            if r < 1e-6:
                rings.append(self.add_verts([(cx, cy, cz + z)]))
            else:
                rings.append(self.add_verts([(cx + r * math.cos(2 * math.pi * k / seg),
                                              cy + r * math.sin(2 * math.pi * k / seg), cz + z) for k in range(seg)]))
        for a, b in zip(rings, rings[1:]):
            for k in range(seg):
                k2 = (k + 1) % seg
                if len(a) == 1:
                    self.face([a[0], b[k2], b[k]], mat, smooth)
                elif len(b) == 1:
                    self.face([a[k], a[k2], b[0]], mat, smooth)
                else:
                    self.face([a[k], a[k2], b[k2], b[k]], mat, smooth)

    def cylinder(self, r, z0, z1, seg, cx, cy, mat):
        self.lathe([(0, z0), (r, z0), (r, z1), (0, z1)], seg, cx, cy, 0.0, mat, smooth=True)

    def sweep(self, path, prof, mat, z=0.0):
        """Sweep a closed (d, z) profile along a polyline in the xy plane, d measured
        out from the path (to its left). Corners are mitred; an end on y = 0 (the
        wall) is cut flush with the wall."""
        n = len(path)
        dirs = [(Vector(path[i + 1]) - Vector(path[i])).normalized() for i in range(n - 1)]
        nrm = [Vector((-d.y, d.x)) for d in dirs]

        def at(i, d):
            p = Vector(path[i])
            if 0 < i < n - 1:
                m = (nrm[i - 1] + nrm[i]).normalized()
                return p + m * (d / max(m.dot(nrm[i]), 0.2))
            k = 0 if i == 0 else n - 2
            q = p + nrm[k] * d
            if abs(p.y) < 1e-6 and abs(dirs[k].y) > 1e-6:      # slide back onto the wall
                q = q - dirs[k] * (q.y / dirs[k].y)
            return q

        rings = [self.add_verts([(at(i, d).x, at(i, d).y, z + h) for d, h in prof]) for i in range(n)]
        m = len(prof)
        for a, b in zip(rings, rings[1:]):
            for k in range(m):
                k2 = (k + 1) % m
                self.face([a[k], b[k], b[k2], a[k2]], mat)
        self.face(rings[0], mat)
        self.face(list(reversed(rings[-1])), mat)
        return rings

    def transform(self, idx, mat4):
        for i in idx:
            self.v[i] = mat4 @ self.v[i]


def make_object(name, part, bevel=0.0):
    me = bpy.data.meshes.new(name)
    mats = sorted(set(part.m))
    me.from_pydata([tuple(v) for v in part.v], [], part.f)
    for mname in mats:
        me.materials.append(material(mname))
    for poly, mname, sm in zip(me.polygons, part.m, part.smooth):
        poly.material_index = mats.index(mname)
        poly.use_smooth = sm
    bm = bmesh.new()
    bm.from_mesh(me)
    # Each box, prism and lathe is its own closed piece, so this turns every face
    # outwards. (Merging touching pieces first would make them non-manifold.)
    # Open surfaces (planes) keep the winding they were given.
    bm.faces.ensure_lookup_table()
    bmesh.ops.recalc_face_normals(bm, faces=[f for f in bm.faces if f.index not in part.fixed])
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    if bevel > 0:
        mod = ob.modifiers.new("bevel", "BEVEL")
        mod.width = bevel
        mod.segments = 1
        mod.limit_method = "ANGLE"
        mod.angle_limit = math.radians(50)
        bpy.context.view_layer.objects.active = ob
        bpy.ops.object.modifier_apply(modifier="bevel")
    return ob


_mat_cache = {}


def material(name):
    if name not in _mat_cache:
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        bsdf = m.node_tree.nodes.get("Principled BSDF")
        c = MATS[name]
        bsdf.inputs["Base Color"].default_value = (c[0], c[1], c[2], 1.0)
        bsdf.inputs["Roughness"].default_value = 0.45 if name in ("paint", "iron", "alu", "plastic") else 0.85
        if name in ("alu",):
            bsdf.inputs["Metallic"].default_value = 0.8
        _mat_cache[name] = m
    return _mat_cache[name]


# =================================================================== the parts
# Each takes lo (True for the L1 version) and returns a Part.

def sill(lo):
    """Stone window sill, 1 m wide (stretched to the window). Origin: top back edge."""
    p = Part()
    p.prism([(-0.01, -0.09), (0.13, -0.09), (0.13, -0.035), (0.02, 0.0), (-0.01, 0.0)], "x", -0.5, 0.5, "stone")
    return p


def lintel(lo):
    """Flat stone lintel with a keystone. Origin: bottom centre."""
    p = Part()
    p.box(-0.5, 0.5, -0.01, 0.03, 0.0, 0.2, "stone")
    p.prism([(-0.065, -0.02), (0.065, -0.02), (0.09, 0.25), (-0.09, 0.25)], "y", -0.01, 0.06, "stone")
    return p


def hood(lo):
    """Moulded label over a window, stucco style. Origin: bottom centre."""
    p = Part()
    prof = [(-0.01, 0.0), (0.03, 0.0), (0.03, 0.03), (0.06, 0.05), (0.08, 0.1), (0.08, 0.14),
            (0.1, 0.16), (0.1, 0.19), (-0.01, 0.19)]
    if lo:
        prof = [(-0.01, 0.0), (0.08, 0.06), (0.1, 0.19), (-0.01, 0.19)]
    p.prism(prof, "x", -0.5, 0.5, "stone")
    if not lo:
        for s in (-1, 1):       # label stops
            p.box(s * 0.5 - 0.06, s * 0.5 + 0.06, -0.01, 0.07, -0.2, 0.02, "stone")
    return p


def arch(lo):
    """Segmental arch of rubbed red bricks over a 1 m opening. Origin: springing line centre."""
    p = Part()
    span, rise, depth = 1.0, 0.08, 0.22
    R = (span * span / 4 + rise * rise) / (2 * rise)
    cz = rise - R
    t0 = math.asin(span / 2 / R) + 0.06
    n = 4 if lo else 11
    for k in range(n):
        a, b = -t0 + 2 * t0 * k / n, -t0 + 2 * t0 * (k + 1) / n
        if not lo:
            a, b = a + 0.004, b - 0.004
        poly = [(R * math.sin(a), cz + R * math.cos(a)), (R * math.sin(b), cz + R * math.cos(b)),
                ((R + depth) * math.sin(b), cz + (R + depth) * math.cos(b)),
                ((R + depth) * math.sin(a), cz + (R + depth) * math.cos(a))]
        proud = 0.012 if lo else (0.01 + 0.008 * ((k * 7) % 3) / 2)
        p.prism(poly, "y", -0.01, proud, "rubbed")
    return p


def door_case(lo):
    """Victorian door case: pilasters, consoles and a cornice hood round a
    1.14 m x 2.17 m opening. Origin: bottom centre of the opening."""
    p = Part()
    for s in (-1, 1):
        x = s * 0.68
        p.box(x - 0.08, x + 0.08, -0.01, 0.06, 0.0, 2.3, "stone")              # pilaster
        if not lo:
            p.box(x - 0.1, x + 0.1, -0.01, 0.085, 0.0, 0.32, "stone")          # plinth
            p.box(x - 0.11, x + 0.11, -0.01, 0.09, 2.28, 2.36, "stone")        # capital
            prof = [(-0.01, 2.36), (0.09, 2.36), (0.13, 2.45), (0.19, 2.56), (0.2, 2.64), (-0.01, 2.64)]
            p.prism(prof, "x", x - 0.07, x + 0.07, "stone")                       # console
    p.box(-0.82, 0.82, -0.01, 0.05, 2.36, 2.62, "stone")                         # frieze
    prof = [(-0.01, 2.62), (0.09, 2.62), (0.09, 2.66), (0.2, 2.72), (0.25, 2.76), (0.25, 2.8),
            (-0.01, 2.9)]
    if lo:
        prof = [(-0.01, 2.62), (0.25, 2.62), (0.25, 2.8), (-0.01, 2.9)]
    p.prism(prof, "x", -0.9, 0.9, "stone")                                        # cornice
    return p


def door_canopy(lo):
    """Concrete canopy over a council or interwar door. Origin: underside, at the wall."""
    p = Part()
    p.box(-0.8, 0.8, -0.01, 0.75, 0.0, 0.1, "concrete")
    if not lo:
        p.box(-0.82, 0.82, 0.7, 0.77, -0.04, 0.1, "concrete")                 # drip edge
        for s in (-1, 1):
            p.prism([(-0.01, 0.0), (0.5, 0.0), (-0.01, -0.35)], "x", s * 0.7 - 0.03, s * 0.7 + 0.03, "concrete")
    return p


def porch_gable(lo):
    """Interwar timber porch: a little tiled gable on brackets. Origin: eaves level at the wall."""
    p = Part()
    for s in (-1, 1):
        p.prism([(s * 1.0, -0.03), (0.0, 0.55), (0.0, 0.62), (s * 1.0, 0.04)], "y", -0.01, 1.05, "tile")
    p.prism([(-0.95, 0.0), (0.95, 0.0), (0.0, 0.52)], "y", 0.96, 0.99, "white")      # gable infill
    if not lo:
        p.prism([(-1.0, -0.06), (0.0, 0.5), (1.0, -0.06), (1.0, 0.03), (0.0, 0.6), (-1.0, 0.03)],
                "y", 1.05, 1.08, "white")                                            # barge boards
        for s in (-1, 1):
            p.prism([(-0.01, 0.0), (0.85, 0.0), (0.85, -0.06), (0.1, -0.06), (-0.01, -0.5)],
                    "x", s * 0.88 - 0.035, s * 0.88 + 0.035, "white")              # brackets
    return p


def step(lo):
    """Stone doorstep. Origin: pavement level at the wall."""
    p = Part()
    p.box(-0.65, 0.65, -0.01, 0.34, 0.0, 0.13, "stone")
    if not lo:
        p.box(-0.67, 0.67, 0.3, 0.37, 0.1, 0.14, "stone")                        # bullnose lip
    return p


# The bay window's footprint for a 2.4 m bay (the builder scales x to fit).
BAY = [(-1.2, 0.0), (-0.85, 0.6), (0.85, 0.6), (1.2, 0.0)]


def bay_cap(lo):
    """Cornice round the top of a canted bay and its leaded hipped roof. Origin: wall, bay top."""
    p = Part()
    prof = [(-0.02, -0.3), (0.03, -0.3), (0.03, -0.02), (0.09, 0.03), (0.15, 0.08), (0.15, 0.14), (-0.02, 0.14)]
    if lo:
        prof = [(-0.02, -0.3), (0.03, -0.3), (0.15, 0.06), (0.15, 0.14), (-0.02, 0.14)]
    rings = p.sweep(BAY, prof, "stone")
    # The roof sits on the cornice's top outer edge and leans back to the wall.
    eave = [Vector(p.v[r[5 if not lo else 3]]) for r in rings]
    zt = 0.14 + 0.5
    ta, tb = Vector((eave[1].x, 0.0, zt)), Vector((eave[2].x, 0.0, zt))
    ia = p.add_verts([eave[0], eave[1], eave[2], eave[3], ta, tb])
    e0, e1, e2, e3, t1, t2 = ia
    p.face([e0, e1, t1], "lead")
    p.face([e1, e2, t2, t1], "lead")
    p.face([e2, e3, t2], "lead")
    p.face([e3, e2, e1, e0], "lead")
    p.face([e0, t1, t2, e3], "lead")
    if not lo:  # lead rolls down the hips
        for e, t in ((eave[1], ta), (eave[2], tb)):
            d = (t - e)
            L = d.length
            r = Part()
            r.cylinder(0.025, 0.0, L, 6, 0.0, 0.0, "lead")
            rot = Vector((0, 0, 1)).rotation_difference(d.normalized()).to_matrix().to_4x4()
            i0 = len(p.v)
            p.v.extend(r.v)
            for f, m, s in zip(r.f, r.m, r.smooth):
                p.face([i + i0 for i in f], m, s)
            p.transform(range(i0, len(p.v)), Matrix.Translation(e) @ rot)
    return p


def bay_sill(lo):
    """Sill band round the bay at window-bottom height. Origin: wall, top of the sill."""
    p = Part()
    p.sweep(BAY, [(-0.02, -0.08), (0.07, -0.08), (0.07, -0.03), (-0.02, 0.0)], "stone")
    return p


def bay_post(lo):
    """Stone mullion at a bay's corner, 1 m tall (stretched). Origin: bottom, on the corner."""
    p = Part()
    p.box(-0.07, 0.07, -0.04, 0.04, 0.0, 1.0, "stone")
    return p


def gutter(lo):
    """Half-round cast iron gutter, 1 m long (stretched). Origin: back top edge, centre."""
    p = Part()
    if lo:
        p.box(-0.5, 0.5, 0.0, 0.13, -0.06, 0.0, "iron")
        return p
    prof = []
    for k in range(9):
        a = math.pi + math.pi * k / 8
        prof.append((0.07 + 0.06 * math.cos(a), 0.06 * math.sin(a)))
    for k in range(8, -1, -1):
        a = math.pi + math.pi * k / 8
        prof.append((0.07 + 0.052 * math.cos(a), 0.052 * math.sin(a) + 0.002))
    p.prism(prof, "x", -0.5, 0.5, "iron")
    return p


def downpipe(lo):
    """Round downpipe, 1 m tall (stretched). Origin: bottom, at the wall."""
    p = Part()
    p.cylinder(0.04, 0.0, 1.0, 4 if lo else 8, 0.0, 0.07, "iron")
    return p


def hopper(lo):
    """Hopper head at the top of a downpipe. Origin: where it meets the pipe."""
    p = Part()
    p.frustum((-0.05, 0.05, 0.02, 0.12), (-0.13, 0.13, 0.0, 0.2), 0.0, 0.2, "iron")
    if not lo:
        p.box(-0.14, 0.14, -0.005, 0.21, 0.2, 0.23, "iron")
    return p


def chimney(n_pots):
    def build(lo):
        """Chimney stack, 1.7 m of brick on the ridge, corbelled at the top, with
        clay pots in mortar flaunching. x is across the ridge. Origin: bottom centre."""
        p = Part()
        p.box(-0.55, 0.55, -0.3, 0.3, 0.0, 1.45, "brick")
        if lo:
            p.box(-0.62, 0.62, -0.37, 0.37, 1.45, 1.62, "brick")
        else:
            p.box(-0.6, 0.6, -0.35, 0.35, 1.45, 1.53, "brick")
            p.box(-0.64, 0.64, -0.39, 0.39, 1.53, 1.62, "brick")
        p.box(-0.57, 0.57, -0.32, 0.32, 1.62, 1.7, "brick")
        p.frustum((-0.5, 0.5, -0.25, 0.25), (-0.38, 0.38, -0.13, 0.13), 1.7, 1.78, "mortar")
        xs = [-0.28, 0.0, 0.28] if n_pots == 3 else [-0.24, 0.24]
        for k, x in enumerate(xs):
            if lo:
                p.lathe([(0, 0), (0.11, 0), (0.1, 0.45), (0, 0.45)], 5, x, 0.0, 1.66, "terracotta", smooth=False)
            else:
                tall = 0.45 + 0.12 * ((k * 5 + n_pots) % 3) / 2
                p.lathe([(0, 0), (0.11, 0), (0.12, 0.04), (0.095, 0.1), (0.09, tall - 0.09), (0.11, tall - 0.04),
                         (0.11, tall), (0.08, tall), (0.075, tall - 0.15), (0, tall - 0.15)],
                        10, x, 0.0, 1.66, "terracotta")
        return p
    return build


def aerial(lo):
    """A TV aerial strapped to the side of a chimney. Same origin as the chimney."""
    p = Part()
    p.cylinder(0.02, 0.9, 3.1, 6, 0.62, 0.0, "alu")
    for z in (1.0, 1.35):
        p.box(-0.57, 0.66, -0.33, 0.33, z, z + 0.025, "alu")
    p.box(0.6, 0.64, -0.55, 0.75, 2.98, 3.02, "alu")                       # boom
    for k in range(8):
        y = -0.5 + k * 0.17
        half = 0.22 - k * 0.012
        p.box(0.62 - half, 0.62 + half, y - 0.008, y + 0.008, 2.99, 3.01, "alu")
    p.box(0.6, 0.64, -0.62, -0.5, 2.85, 3.15, "alu")                        # reflector
    return p


def satellite(lo):
    """Sky dish on a wall bracket. Origin: the bracket, on the wall."""
    p = Part()
    p.box(-0.06, 0.06, -0.01, 0.02, -0.12, 0.12, "plastic")
    p.box(-0.02, 0.02, 0.0, 0.32, -0.02, 0.02, "plastic")
    idx0 = len(p.v)
    prof = [(0, 0.0)] + [(0.3 * k / 6, 0.09 * (k / 6) ** 2) for k in range(1, 7)] + \
           [(0.3 * k / 6, 0.09 * (k / 6) ** 2 + 0.012) for k in range(6, 0, -1)] + [(0, 0.012)]
    p.lathe(prof, 14, 0.0, 0.0, 0.0, "plastic")
    p.box(-0.012, 0.012, -0.012, 0.012, 0.02, 0.38, "plastic")              # LNB arm
    p.box(-0.04, 0.04, -0.04, 0.04, 0.36, 0.42, "plastic")                  # LNB
    # Point the dish out from the wall, tipped up, and hang it off the arm.
    m = Matrix.Translation((0.0, 0.42, 0.05)) @ Matrix.Rotation(math.radians(-62), 4, "X")
    p.transform(range(idx0, len(p.v)), m)
    return p


def alarm_box(lo):
    """Burglar alarm box (tinted per house). Origin: bottom centre, on the wall."""
    p = Part()
    p.box(-0.15, 0.15, -0.01, 0.085, 0.0, 0.38, "paint")
    p.box(-0.13, 0.13, 0.085, 0.1, 0.3, 0.36, "plastic")
    return p


def meter_box(lo):
    """Gas or electric meter cabinet by the door. Origin: bottom centre, on the wall."""
    p = Part()
    p.box(-0.25, 0.25, -0.01, 0.22, 0.0, 0.6, "plastic")
    p.box(-0.22, 0.22, 0.22, 0.23, 0.05, 0.55, "plastic")
    return p


def shop_cornice(lo):
    """Cornice over a shop fascia, 1 m long (stretched). Origin: bottom, at the wall."""
    p = Part()
    prof = [(-0.01, 0.0), (0.1, 0.0), (0.12, 0.04), (0.24, 0.12), (0.28, 0.16), (0.28, 0.2), (-0.01, 0.24)]
    if lo:
        prof = [(-0.01, 0.0), (0.28, 0.12), (0.28, 0.2), (-0.01, 0.24)]
    p.prism(prof, "x", -0.5, 0.5, "paint")
    return p


def shop_console(lo):
    """Corbel at the end of a shop fascia, 0.6 m tall. Origin: bottom, at the wall."""
    p = Part()
    prof = [(-0.01, 0.0), (0.06, 0.0), (0.12, 0.2), (0.2, 0.45), (0.24, 0.6), (-0.01, 0.6)]
    if lo:
        prof = [(-0.01, 0.0), (0.06, 0.0), (0.24, 0.6), (-0.01, 0.6)]
    p.prism(prof, "x", -0.08, 0.08, "stone")
    return p


def shop_pilaster(lo):
    """Pier between shopfronts, 2.75 m tall. Origin: bottom centre, on the wall."""
    p = Part()
    p.box(-0.16, 0.16, -0.01, 0.05, 0.0, 2.75, "stone")
    if not lo:
        p.box(-0.18, 0.18, -0.01, 0.08, 0.0, 0.4, "stone")
        p.box(-0.18, 0.18, -0.01, 0.08, 2.6, 2.75, "stone")
    return p


def balcony_rail(lo):
    """Concrete balcony slab with steel railings, 2.4 m wide. Origin: slab top, at the wall."""
    p = Part()
    p.box(-1.2, 1.2, -0.01, 1.1, -0.15, 0.0, "concrete")
    for x0, x1, y0, y1 in ((-1.2, 1.2, 1.06, 1.1), (-1.2, -1.16, 0.0, 1.1), (1.16, 1.2, 0.0, 1.1)):
        p.box(x0, x1, y0, y1, 0.98, 1.02, "iron")
        p.box(x0, x1, y0, y1, 0.05, 0.08, "iron")
    step_ = 0.3 if lo else 0.11
    k = 0
    x = -1.18
    while x <= 1.19:
        p.box(x - 0.012, x + 0.012, 1.07, 1.09, 0.0, 0.98, "iron")
        x += step_
    y = 0.08
    while y < 1.06:
        for xs in (-1.18, 1.18):
            p.box(xs - 0.01, xs + 0.01, y - 0.012, y + 0.012, 0.0, 0.98, "iron")
        y += step_
    return p


def balcony_panel(lo):
    """Concrete balcony with a solid front, 1960s style. Origin: slab top, at the wall."""
    p = Part()
    p.box(-1.2, 1.2, -0.01, 1.1, -0.15, 0.0, "concrete")
    p.box(-1.2, 1.2, 1.02, 1.1, -0.15, 1.0, "concrete")
    for s in (-1, 1):
        p.box(s * 1.2 - 0.08 * (s > 0), s * 1.2 + 0.08 * (s < 0), 0.0, 1.02, 0.0, 1.0, "concrete")
    if not lo:
        p.box(-1.22, 1.22, 1.0, 1.12, 1.0, 1.05, "concrete")
    return p


# ---- window and door pockets. The wall shader cuts a hole and one of these
# fills it: the sides of the hole (the reveal), then, set back, the frame and
# glass, or a door. Origin: bottom middle of the hole, on the wall face; y < 0
# is into the wall. Windows are made for a POCKET_W x POCKET_H hole and
# 9-sliced to size in the game (shaders/pocket.gdshaderinc): keep frame bits
# within 0.3 m of the sides and bottom, 0.45 m of the top, or in the middle.
POCKET_W, POCKET_H = 1.24, 1.54     # tools/pompey/kit_place.py
DOOR_W, DOOR_H = 1.14, 2.17
MARGIN = 0.012                      # the pocket overlaps the hole's edges a little


def reveal(p, w, h, depth, bottom=True):
    hw = w / 2 + MARGIN
    z0, z1 = (-MARGIN if bottom else 0.0), h + MARGIN
    y0, y1 = -depth, 0.004
    p.plane([(-hw, y0, z0), (-hw, y1, z0), (-hw, y1, z1), (-hw, y0, z1)], (1, 0, 0), "reveal")
    p.plane([(hw, y0, z0), (hw, y1, z0), (hw, y1, z1), (hw, y0, z1)], (-1, 0, 0), "reveal")
    p.plane([(-hw, y0, z1), (hw, y0, z1), (hw, y1, z1), (-hw, y1, z1)], (0, 0, -1), "reveal")
    p.plane([(-hw, y0, z0), (hw, y0, z0), (hw, y1, z0), (-hw, y1, z0)], (0, 0, 1), "reveal")


def glass(p, x0, x1, z0, z1, y):
    p.plane([(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)], (0, 1, 0), "glass")


def ring(p, x0, x1, z0, z1, y0, y1, t, mat, tb=None):
    """A rectangular frame of bars t wide (tb for the bottom rail)."""
    tb = t if tb is None else tb
    p.box(x0, x0 + t, y0, y1, z0, z1, mat)
    p.box(x1 - t, x1, y0, y1, z0, z1, mat)
    p.box(x0 + t, x1 - t, y0, y1, z0, z0 + tb, mat)
    p.box(x0 + t, x1 - t, y0, y1, z1 - t, z1, mat)


def sash_window(lo, bars):
    """Victorian box sash: two sliding sashes, the top one in front, with horns;
    `bars`: a glazing bar down the middle of each (two-over-two)."""
    p = Part()
    W, H = POCKET_W, POCKET_H
    reveal(p, W, H, 0.21)
    ex, ez = W / 2 + MARGIN, H + MARGIN
    # Box frame: linings round the hole, a sloped timber sill.
    p.box(-ex, -0.55, -0.21, -0.085, -MARGIN, ez, "frame")
    p.box(0.55, ex, -0.21, -0.085, -MARGIN, ez, "frame")
    p.box(-0.55, 0.55, -0.21, -0.085, 1.47, ez, "frame")
    p.prism([(-0.21, -MARGIN), (-0.06, -MARGIN), (-0.06, 0.015), (-0.21, 0.07)], "x", -0.55, 0.55, "frame")
    mid = H / 2
    if lo:
        p.box(-0.55, 0.55, -0.185, -0.1, mid - 0.025, mid + 0.025, "frame")
        glass(p, -0.55, 0.55, mid, 1.47, -0.125)
        glass(p, -0.55, 0.55, 0.07, mid, -0.165)
        return p
    # Top sash, in front.
    ring(p, -0.55, 0.55, mid - 0.02, 1.47, -0.14, -0.1, 0.045, "frame")
    for s in (-1, 1):       # horns
        x = s * 0.5275
        p.frustum((x - 0.0225, x + 0.0225, -0.14, -0.1), (x - 0.0225, x + 0.0225, -0.14, -0.1), mid - 0.075, mid - 0.02, "frame")
    glass(p, -0.505, 0.505, mid + 0.025, 1.425, -0.122)
    # Bottom sash, behind, with its deep bottom rail.
    ring(p, -0.55, 0.55, 0.07, mid + 0.02, -0.185, -0.145, 0.045, "frame", tb=0.085)
    glass(p, -0.505, 0.505, 0.155, mid - 0.025, -0.167)
    if bars:
        p.box(-0.011, 0.011, -0.135, -0.105, mid + 0.025, 1.425, "frame")
        p.box(-0.011, 0.011, -0.18, -0.15, 0.155, mid - 0.025, "frame")
    return p


def upvc_window(lo):
    """White uPVC replacement: a chunky frame, a mullion and transom, a side
    casement and a top opener sitting proud of the frame."""
    p = Part()
    W, H = POCKET_W, POCKET_H
    reveal(p, W, H, 0.15)
    ex, ez = W / 2 + MARGIN, H + MARGIN
    p.box(-ex, -0.55, -0.15, -0.06, -MARGIN, ez, "upvc")
    p.box(0.55, ex, -0.15, -0.06, -MARGIN, ez, "upvc")
    p.box(-0.55, 0.55, -0.15, -0.06, 1.47, ez, "upvc")
    p.box(-0.55, 0.55, -0.15, -0.05, -MARGIN, 0.07, "upvc")
    tz = H - 0.41
    p.box(-0.035, 0.035, -0.13, -0.065, 0.07, tz, "upvc")              # mullion
    p.box(-0.55, 0.55, -0.13, -0.065, tz, tz + 0.065, "upvc")           # transom
    glass(p, -0.55, 0.55, 0.07, 1.47, -0.1)
    if not lo:
        ring(p, -0.55, -0.035, 0.07, tz, -0.075, -0.05, 0.055, "upvc")         # side casement
        ring(p, 0.035, 0.55, tz + 0.065, 1.47, -0.075, -0.05, 0.055, "upvc")   # top opener
        p.box(-0.1, -0.075, -0.05, -0.03, tz * 0.5 - 0.06, tz * 0.5 + 0.06, "alu")   # handle
    return p


def door_frame(p, lo, depth=0.32, fan_bars=0):
    """Reveal, doorstep, white lining and transom, fanlight. Returns nothing:
    the leaf goes in x -0.5..0.5, z 0.12..1.86."""
    W, H = DOOR_W, DOOR_H
    reveal(p, W, H, depth, bottom=False)
    p.box(-W / 2, W / 2, -depth + 0.02, 0.0, 0.0, 0.12, "reveal")       # step up, inside the reveal
    ex, ez = W / 2 + MARGIN, H + MARGIN
    p.box(-ex, -0.5, -depth, -0.19, 0.12, ez, "white")
    p.box(0.5, ex, -depth, -0.19, 0.12, ez, "white")
    p.box(-0.5, 0.5, -depth, -0.19, 2.1, ez, "white")
    p.box(-0.5, 0.5, -depth, -0.2, 1.86, 1.93, "white")
    glass(p, -0.5, 0.5, 1.93, 2.1, -0.25)
    if not lo:
        for k in range(fan_bars):
            x = -0.5 + (k + 1) / (fan_bars + 1)
            p.box(x - 0.012, x + 0.012, -0.26, -0.235, 1.93, 2.1, "white")


def knob(p, x, z, y, mat):
    idx = len(p.v)
    p.lathe([(0, 0.0), (0.012, 0.0), (0.012, 0.03), (0.035, 0.045), (0.03, 0.07), (0, 0.075)], 10, 0, 0, 0, mat)
    p.transform(range(idx, len(p.v)), Matrix.Translation((x, y, z)) @ Matrix.Rotation(-math.pi / 2, 4, "X"))


def door_vic(lo):
    """Four-panel Victorian front door, painted, brass furniture, fanlight over."""
    p = Part()
    door_frame(p, lo, fan_bars=2)
    yb, yf = -0.27, -0.22
    p.box(-0.5, 0.5, yb, -0.245, 0.12, 1.86, "paint")                 # back of the leaf
    if lo:
        p.box(-0.5, 0.5, -0.245, yf, 0.12, 1.86, "paint")
        return p
    p.box(-0.5, -0.39, -0.245, yf, 0.12, 1.86, "paint")               # stiles
    p.box(0.39, 0.5, -0.245, yf, 0.12, 1.86, "paint")
    for z0, z1 in ((0.12, 0.36), (0.86, 1.06), (1.72, 1.86)):          # rails
        p.box(-0.39, 0.39, -0.245, yf, z0, z1, "paint")
    for z0, z1 in ((0.36, 0.86), (1.06, 1.72)):
        p.box(-0.045, 0.045, -0.245, yf, z0, z1, "paint")              # muntins
        for x0, x1 in ((-0.39, -0.045), (0.045, 0.39)):
            p.field(x0 + 0.005, x1 - 0.005, z0 + 0.005, z1 - 0.005, -0.245, -0.232, 0.045, "paint")
    p.box(-0.14, 0.14, yf, yf + 0.008, 0.9, 0.97, "brass")            # letterbox
    p.box(-0.11, 0.11, yf + 0.008, yf + 0.011, 0.92, 0.95, "iron")
    knob(p, 0.0, 1.2, yf, "brass")
    p.box(-0.05, 0.05, yf, yf + 0.012, 1.42, 1.56, "brass")           # knocker
    p.box(-0.055, 0.055, yf + 0.012, yf + 0.03, 1.4, 1.44, "brass")
    return p


def door_upvc(lo):
    """White plastic door: glazed top, moulded panel below, chrome lever."""
    p = Part()
    door_frame(p, lo)
    yf = -0.2
    p.box(-0.5, 0.5, -0.27, -0.23, 0.12, 1.86, "upvc")
    ring(p, -0.5, 0.5, 0.12, 1.86, -0.23, yf, 0.08, "upvc", tb=0.18)
    p.box(-0.42, 0.42, -0.23, yf, 1.0, 1.08, "upvc")
    glass(p, -0.42, 0.42, 1.08, 1.78, -0.222)
    p.field(-0.42, 0.42, 0.3, 1.0, -0.23, -0.212, 0.09, "upvc")
    if not lo:
        p.box(-0.15, 0.15, yf, yf + 0.008, 0.62, 0.68, "alu")          # letterbox
        p.box(0.4, 0.445, yf, yf + 0.012, 0.92, 1.16, "alu")           # handle plate
        p.box(0.3, 0.44, yf + 0.012, yf + 0.05, 1.02, 1.045, "alu")    # lever
    return p


def door_comp(lo):
    """Composite door: glossy colour, a small glazed light, two panels, chrome."""
    p = Part()
    door_frame(p, lo)
    yf = -0.215
    p.box(-0.5, 0.5, -0.27, yf, 0.12, 1.86, "paint")
    glass(p, -0.2, 0.2, 1.3, 1.7, yf + 0.003)
    if not lo:
        ring(p, -0.23, 0.23, 1.27, 1.73, yf, yf + 0.012, 0.03, "paint")
        for z0, z1 in ((0.3, 0.75), (0.85, 1.15)):
            p.field(-0.32, 0.32, z0, z1, yf, yf + 0.014, 0.05, "paint")
        p.box(-0.15, 0.15, yf, yf + 0.008, 1.2, 1.25, "alu")           # letterbox
        p.box(0.38, 0.425, yf, yf + 0.012, 0.92, 1.16, "alu")
        p.box(0.28, 0.42, yf + 0.012, yf + 0.05, 1.02, 1.045, "alu")
    return p


# ---- street clutter: the stuff on and by the pavement that makes it lived on.
# Same axes as the rest of the kit (x along, y out towards the street, z up).

def lumpy(p, size, cuts, amp, freq, seed, mat, flat_bottom=True, dome=0.0, round_=0.04):
    """A box size (x, y, z) from z = 0, subdivided and pushed in and out by noise:
    hedges, shrubs, bin bags."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=cuts, use_grid_fill=True)
    off = Vector((seed * 17.3, seed * 5.1, seed * 9.7))
    i0 = len(p.v)
    for v in bm.verts:
        q = v.co.copy()                                   # -0.5..0.5
        d = Vector((q.x / 0.5, q.y / 0.5, q.z / 0.5))
        n = d.normalized()
        # Round the corners a bit, then lumps.
        r = Vector((q.x * size[0], q.y * size[1], (q.z + 0.5) * size[2]))
        r += Vector((n.x * 0.04, n.y * 0.04, 0.0)) * (1.0 - abs(d.x) * abs(d.y))
        # Round over the long top edges (never quite clipped square). Not the ends:
        # hedges stand end to end, and dips at every join read as a row of blocks.
        edge = abs(d.y) ** 4 * max(0.0, d.z) ** 2 * round_
        r.y -= math.copysign(edge, d.y) if d.y else 0.0
        r.z -= edge
        k = noise.noise(Vector((r.x * freq, r.y * freq, r.z * freq)) + off)
        k += 0.5 * noise.noise(Vector((r.x * freq * 2.3, r.y * freq * 2.3, r.z * freq * 2.3)) + off * 2.0)
        bottom = flat_bottom and q.z < -0.49
        push = 0.0 if bottom else amp * k
        r += n * push
        if dome and q.z > 0.0:
            r.z += dome * (1.0 - (2 * q.x) ** 2) * (1.0 - (2 * q.y) ** 2) * (q.z + 0.5)
        if bottom:
            r.z = 0.0
        p.v.append(r)
    for f in bm.faces:
        p.face([i0 + v.index for v in f.verts], mat, smooth=True)
    bm.free()


def tube(p, a, b, r, mat, seg=6):
    """A round bar from a to b."""
    a, b = Vector(a), Vector(b)
    d = b - a
    L = d.length
    idx = len(p.v)
    p.lathe([(0, 0), (r, 0), (r, L), (0, L)], seg, 0, 0, 0, mat, smooth=True)
    rot = d.to_track_quat("Z", "Y").to_matrix().to_4x4()
    p.transform(range(idx, len(p.v)), Matrix.Translation(a) @ rot)


def wheel(p, c, r, mat, w=0.025):
    """A bike wheel: a tyre ring in the yz plane round centre c, and a hub."""
    idx = len(p.v)
    prof = [(r - w, -w), (r, -w * 0.6), (r + w * 0.4, 0), (r, w * 0.6), (r - w, w)]
    seg = 16
    rings = [p.add_verts([(rr * math.cos(2 * math.pi * k / seg), rr * math.sin(2 * math.pi * k / seg), zz)
                          for k in range(seg)]) for rr, zz in prof]
    for a, b in zip(rings, rings[1:] + rings[:1]):
        for k in range(seg):
            k2 = (k + 1) % seg
            p.face([a[k], a[k2], b[k2], b[k]], mat, True)
    p.transform(range(idx, len(p.v)), Matrix.Translation(c) @ Matrix.Rotation(math.pi / 2, 4, "Y"))
    for k in range(6):
        ang = math.pi * k / 3
        tube(p, c, Vector(c) + Vector((0, math.cos(ang), math.sin(ang))) * (r - w), 0.004, "alu", 4)


def wheelie_bin(lid):
    def build(lo):
        """A 240 litre wheelie bin, lid hinged at the back (towards the wall),
        wheels and handle there too. Origin: bottom centre."""
        p = Part()
        p.frustum((-0.24, 0.24, -0.3, 0.3), (-0.29, 0.29, -0.36, 0.36), 0.06, 0.98, "binbody")
        p.box(-0.3, 0.3, -0.37, 0.38, 0.95, 1.0, "binbody")                       # rim
        p.box(-0.305, 0.305, -0.37, 0.39, 1.0, 1.045, lid)                        # lid
        if not lo:
            p.box(-0.29, 0.29, 0.37, 0.4, 0.98, 1.045, lid)                       # lid lip
            p.box(-0.26, 0.26, -0.42, -0.36, 0.98, 1.02, "binbody")               # handle
            for s in (-1, 1):
                p.box(s * 0.25 - 0.025, s * 0.25 + 0.025, -0.4, -0.34, 0.9, 1.0, "binbody")
                p.lathe([(0, -0.03), (0.1, -0.03), (0.1, 0.03), (0, 0.03)], 12, 0, 0, 0, "iron")
                idx = len(p.v) - 26
                p.transform(range(idx, len(p.v)), Matrix.Translation((s * 0.25, -0.31, 0.1)) @ Matrix.Rotation(math.pi / 2, 4, "Y"))
            p.box(-0.24, 0.24, -0.33, -0.29, 0.08, 0.12, "iron")                  # axle
            for x in (-0.12, 0.0, 0.12):
                p.box(x - 0.015, x + 0.015, 0.29, 0.325, 0.2, 0.85, "binbody")      # ribs
        return p
    return build


def food_caddy(lo):
    """Kerbside food waste caddy. Origin: bottom centre."""
    p = Part()
    p.frustum((-0.15, 0.15, -0.17, 0.17), (-0.17, 0.17, -0.19, 0.19), 0.0, 0.36, "binbody")
    p.box(-0.18, 0.18, -0.2, 0.2, 0.36, 0.4, "binbody")
    if not lo:
        p.box(-0.16, 0.16, 0.19, 0.21, 0.3, 0.34, "iron")
    return p


def bin_bag(seed):
    def build(lo):
        """A tied black sack, slumped. Origin: bottom centre."""
        p = Part()
        lumpy(p, (0.5, 0.42, 0.55), 2 if lo else 4, 0.06, 3.0, seed, "binbag", dome=0.05)
        if not lo:
            p.frustum((-0.04, 0.04, -0.04, 0.04), (-0.07, 0.07, -0.05, 0.05), 0.58, 0.7, "binbag")
        return p
    return build


def hedge(seed):
    def build(lo):
        """1.25 m of clipped privet, 0.6 deep, 1 m tall (scaled). Origin: bottom centre.
        Never quite clipped square: big soft bulges, a rounded top, and (close up)
        a few sprigs that have got away from the shears."""
        p = Part()
        lumpy(p, (1.25, 0.62, 1.0), 3 if lo else 7, 0.07 if lo else 0.1, 1.9, seed, "foliage", dome=0.09,
              round_=0.12)
        if not lo:
            rnd = random.Random(seed)
            for k in range(3):
                x = -0.45 + 0.45 * k + 0.2 * (rnd.random() - 0.5)
                y = 0.08 * (k - 1) + 0.1 * (rnd.random() - 0.5)
                i0 = len(p.v)
                lumpy(p, (0.28, 0.24, 0.22), 2, 0.05, 6.0, seed * 3 + k, "foliage", round_=0.06)
                for i in range(i0, len(p.v)):
                    v = p.v[i]
                    p.v[i] = Vector((v.x + x, v.y + y, v.z * 0.8 + 0.84))
        return p
    return build


def fence(lo):
    """Close-board fence: one 1.8 m bay along x, 1.8 m tall, boards on the +y face,
    with its post at the -x end (the next bay brings the other). Stretched to fit.
    Origin: ground, centre."""
    p = Part()
    if lo:
        p.box(-0.9, 0.9, -0.02, 0.02, 0.0, 1.8, "paint")
        p.box(-0.95, -0.85, -0.05, 0.05, 0.0, 1.85, "paint")
        return p
    p.box(-0.95, -0.85, -0.05, 0.05, 0.0, 1.82, "paint")                 # post
    p.box(-0.9, -0.85, -0.06, 0.06, 1.82, 1.86, "paint")                 # post cap
    p.box(-0.85, 0.9, 0.0, 0.03, 0.0, 0.15, "paint")                     # gravel board
    for z in (0.35, 1.5):                                                # arris rails behind
        p.prism([(-0.035, z - 0.04), (0.0, z - 0.04), (0.0, z + 0.04)], "x", -0.85, 0.9, "paint")
    # Feather-edge boards: a sawtooth, each board overlapping the last.
    n = 16
    w = 1.75 / n
    prof = []
    for i in range(n):
        x = -0.85 + i * w
        prof += [(x, 0.012), (x + w, 0.028)]
    prof += [(0.9, 0.0), (-0.85, 0.0)]
    p.prism([(x, y) for x, y in prof], "z", 0.15, 1.78, "paint")
    p.box(-0.85, 0.9, -0.005, 0.035, 1.78, 1.81, "paint")                # capping rail
    return p


def yard_wall(lo):
    """Back yard wall: 1 m of half-brick wall 1.75 m tall with a brick-on-edge
    coping (stretched). Origin: ground, on its centre line."""
    p = Part()
    p.box(-0.5, 0.5, -0.055, 0.055, 0.0, 1.7, "brick")
    p.box(-0.5, 0.5, -0.06, 0.06, 1.7, 1.79, "brick")
    return p


def shed(lo):
    """Garden shed, 2.1 m by 1.5 m, apex roof, door and window on the +y front.
    Origin: ground, centre."""
    p = Part()
    p.box(-1.05, 1.05, -0.75, 0.75, 0.0, 1.85, "paint")
    p.prism([(-0.86, 1.82), (0.86, 1.82), (0.86, 1.87), (0.0, 2.22), (-0.86, 1.87)], "x", -1.12, 1.12, "slate")
    if lo:
        return p
    p.box(-0.3, 0.35, 0.75, 0.78, 0.05, 1.75, "wood")                   # door
    p.box(0.5, 0.95, 0.75, 0.76, 1.0, 1.55, "glass")                    # window
    p.box(0.47, 0.98, 0.75, 0.79, 0.97, 1.0, "wood")
    p.box(-1.08, 1.08, -0.78, 0.78, 0.0, 0.08, "wood")                  # bearers
    return p


def garden_wall(lo):
    """Dwarf wall, 1 m long (stretched), half a brick thick. Origin: bottom centre."""
    p = Part()
    p.box(-0.5, 0.5, -0.11, 0.11, 0.0, 0.7, "brick")
    return p


def coping(lo):
    """Saddleback stone coping, 1 m long (stretched). Origin: on the wall's centre line, ground."""
    p = Part()
    p.prism([(-0.15, 0.7), (0.15, 0.7), (0.15, 0.735), (0.0, 0.79), (-0.15, 0.735)], "x", -0.5, 0.5, "stone")
    return p


def pier(lo):
    """Brick gate pier with a stone cap. Origin: bottom centre."""
    p = Part()
    p.box(-0.17, 0.17, -0.17, 0.17, 0.0, 0.88, "brick")
    p.box(-0.21, 0.21, -0.21, 0.21, 0.88, 0.94, "stone")
    p.frustum((-0.19, 0.19, -0.19, 0.19), (-0.02, 0.02, -0.02, 0.02), 0.94, 1.08, "stone")
    return p


def railing(lo):
    """1 m of cast iron railings on top of a wall, spear heads. Origin: wall centre line, ground."""
    p = Part()
    p.box(-0.5, 0.5, -0.012, 0.012, 0.79, 0.82, "iron")
    p.box(-0.5, 0.5, -0.012, 0.012, 1.42, 1.45, "iron")
    for k in range(8):
        x = -0.4375 + k * 0.125
        p.box(x - 0.008, x + 0.008, -0.008, 0.008, 0.79, 1.52, "iron")
        if not lo:
            p.frustum((x - 0.018, x + 0.018, -0.01, 0.01), (x - 0.001, x + 0.001, -0.001, 0.001), 1.52, 1.6, "iron")
    return p


def bike(lo):
    """A bike leaning on a wall, x along it. Origin: ground, between the wheels."""
    p = Part()
    r = 0.33
    rear, front = Vector((-0.52, 0.0, r)), Vector((0.52, 0.0, r))
    if lo:
        for c in (rear, front):
            p.box(c.x - r, c.x + r, -0.02, 0.02, 0.0, 2 * r, "iron")
        p.box(-0.5, 0.5, -0.02, 0.02, 0.5, 0.6, "paint")
        return p
    for c in (rear, front):
        idx = len(p.v)
        wheel(p, (0, 0, 0), r, "iron")
        p.transform(range(idx, len(p.v)), Matrix.Translation(c) @ Matrix.Rotation(math.pi / 2, 4, "Z"))
    bb = Vector((-0.08, 0.0, 0.3))
    seat = Vector((-0.2, 0.0, 0.85))
    head = Vector((0.4, 0.0, 0.82))
    for a, b in ((bb, seat), (seat, head), (bb, head + Vector((-0.03, 0, -0.08))), (bb, rear), (seat, rear), (head, front)):
        tube(p, a, b, 0.018, "paint")
    p.box(-0.3, -0.1, -0.06, 0.06, 0.88, 0.92, "iron")                         # saddle
    tube(p, head, head + Vector((-0.05, 0, 0.12)), 0.012, "iron")
    tube(p, head + Vector((-0.05, -0.25, 0.12)), head + Vector((-0.05, 0.25, 0.12)), 0.012, "iron")   # bars
    return p


def plant_pot(lo):
    """Terracotta pot with a clipped shrub, by a door. Origin: bottom centre."""
    p = Part()
    p.lathe([(0, 0), (0.15, 0), (0.2, 0.32), (0.22, 0.34), (0.22, 0.38), (0, 0.38)], 8 if lo else 14, 0, 0, 0, "terracotta")
    idx = len(p.v)
    lumpy(p, (0.42, 0.42, 0.55), 2 if lo else 4, 0.06, 4.0, 3, "foliage", flat_bottom=True, dome=0.12)
    p.transform(range(idx, len(p.v)), Matrix.Translation((0, 0, 0.32)))
    return p


def bt_cabinet(lo):
    """Green street cabinet (phone and broadband). Origin: bottom centre, front to the road."""
    p = Part()
    p.box(-0.5, 0.5, -0.2, 0.2, 0.0, 0.1, "concrete")
    p.box(-0.45, 0.45, -0.18, 0.18, 0.1, 1.2, "paint")
    p.box(-0.48, 0.48, -0.21, 0.21, 1.2, 1.26, "paint")
    if not lo:
        for x in (-0.22, 0.22):
            p.box(x - 0.2, x + 0.2, 0.18, 0.19, 0.18, 1.12, "paint")              # doors
        p.box(-0.03, 0.03, 0.19, 0.205, 0.6, 0.7, "iron")                         # locks
    return p


def bollard(lo):
    p = Part()
    p.lathe([(0, 0), (0.08, 0), (0.08, 0.85), (0.09, 0.88), (0.05, 0.95), (0, 0.96)], 6 if lo else 12, 0, 0, 0, "iron")
    return p


def litter_bin(lo):
    """Black council litter bin with a gold band. Origin: bottom centre."""
    p = Part()
    seg = 8 if lo else 16
    p.lathe([(0, 0), (0.26, 0), (0.26, 0.78), (0, 0.78)], seg, 0, 0, 0, "iron")
    p.lathe([(0, 0.78), (0.28, 0.78), (0.28, 0.92), (0.2, 0.96), (0, 0.96)], seg, 0, 0, 0, "iron")
    if not lo:
        p.lathe([(0.262, 0.6), (0.266, 0.6), (0.266, 0.66), (0.262, 0.66)], seg, 0, 0, 0, "brass")
        p.box(-0.12, 0.12, 0.2, 0.29, 0.8, 0.88, "binbag")                        # the slot
    return p


def bench(lo):
    """Timber slatted bench on iron ends, facing +y. Origin: ground, centre."""
    p = Part()
    for s in (-1, 1):
        x = s * 0.8
        p.box(x - 0.03, x + 0.03, -0.25, 0.2, 0.0, 0.42, "iron")
        p.prism([(-0.28, 0.42), (-0.22, 0.42), (-0.18, 0.85), (-0.24, 0.86)], "x", x - 0.025, x + 0.025, "iron")
    for k in range(5 if not lo else 1):
        y = 0.18 - k * 0.1 if not lo else -0.05
        p.box(-0.95, 0.95, y - (0.04 if not lo else 0.24), y + 0.04, 0.42, 0.46, "wood")
    for k in range(3 if not lo else 1):
        z = 0.55 + k * 0.11 if not lo else 0.65
        p.prism([(-0.26, z), (-0.22, z), (-0.2, z + (0.08 if not lo else 0.22)), (-0.24, z + (0.08 if not lo else 0.22))],
                "x", -0.95, 0.95, "wood")
    return p


def a_board(lo):
    """Shop A-board on the pavement. Origin: ground, centre."""
    p = Part()
    for s in (-1, 1):
        p.prism([(s * 0.02, 1.0), (s * 0.3, 0.0), (s * 0.33, 0.0), (s * 0.05, 1.0)], "x", -0.3, 0.3, "paint")
        if not lo:
            p.prism([(s * 0.06, 0.9), (s * 0.27, 0.12), (s * 0.29, 0.12), (s * 0.08, 0.9)], "x", -0.25, 0.25, "slate")
    return p


def grit_bin(lo):
    """Yellow grit bin with a sloping lid. Origin: bottom centre."""
    p = Part()
    p.box(-0.4, 0.4, -0.3, 0.3, 0.0, 0.55, "paint")
    p.prism([(-0.32, 0.55), (0.32, 0.55), (0.32, 0.62), (-0.32, 0.72)], "x", -0.42, 0.42, "paint")
    return p


def cone(lo):
    p = Part()
    p.box(-0.18, 0.18, -0.18, 0.18, 0.0, 0.04, "iron")
    seg = 8 if lo else 16
    p.lathe([(0, 0.04), (0.13, 0.04), (0.09, 0.28), (0, 0.28)], seg, 0, 0, 0, "cone")
    p.lathe([(0, 0.28), (0.09, 0.28), (0.07, 0.4), (0, 0.4)], seg, 0, 0, 0, "white")
    p.lathe([(0, 0.4), (0.07, 0.4), (0.03, 0.62), (0, 0.62)], seg, 0, 0, 0, "cone")
    return p


PARTS = {
    "sill": (sill, True), "lintel": (lintel, True), "hood": (hood, True), "arch": (arch, True),
    "door_case": (door_case, True), "door_canopy": (door_canopy, True), "porch_gable": (porch_gable, True),
    "step": (step, True), "bay_cap": (bay_cap, True), "bay_sill": (bay_sill, True), "bay_post": (bay_post, True),
    "gutter": (gutter, True), "downpipe": (downpipe, True), "hopper": (hopper, True),
    "chimney2": (chimney(2), True), "chimney3": (chimney(3), True), "aerial": (aerial, False),
    "satellite": (satellite, False), "alarm_box": (alarm_box, False), "meter_box": (meter_box, False),
    "shop_cornice": (shop_cornice, True), "shop_console": (shop_console, True),
    "shop_pilaster": (shop_pilaster, True), "balcony_rail": (balcony_rail, True),
    "balcony_panel": (balcony_panel, True),
    "pk_sash": (lambda lo: sash_window(lo, False), True), "pk_sash2": (lambda lo: sash_window(lo, True), True),
    "pk_upvc": (upvc_window, True), "pk_door_vic": (door_vic, True), "pk_door_upvc": (door_upvc, True),
    "pk_door_comp": (door_comp, True),
    "st_bin": (wheelie_bin("binbody"), True), "st_bin_green": (wheelie_bin("lid_green"), True),
    "st_caddy": (food_caddy, False), "st_bag": (bin_bag(1), False), "st_bag2": (bin_bag(2), False),
    "st_hedge": (hedge(4), True), "st_hedge2": (hedge(7), True), "st_wall": (garden_wall, False),
    "st_coping": (coping, False), "st_pier": (pier, False), "st_railing": (railing, True), "st_bike": (bike, True),
    "st_pot": (plant_pot, False), "st_cabinet": (bt_cabinet, True), "st_bollard": (bollard, False),
    "st_litter": (litter_bin, True), "st_bench": (bench, True), "st_aboard": (a_board, False),
    "st_grit": (grit_bin, False), "st_cone": (cone, False),
    "st_fence": (fence, True), "st_yardwall": (yard_wall, False), "st_shed": (shed, True),
}
BEVEL = {"st_bin": 0.01, "st_bin_green": 0.01, "st_pier": 0.01, "st_cabinet": 0.015, "st_grit": 0.01, "sill": 0.008, "lintel": 0.008, "door_case": 0.006, "step": 0.01, "chimney2": 0.012,
         "chimney3": 0.012, "alarm_box": 0.012, "meter_box": 0.02, "shop_pilaster": 0.008}


def clear():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for me in list(bpy.data.meshes):
        bpy.data.meshes.remove(me)


def build_all():
    clear()
    obs = {}
    for name, (fn, has_l1) in PARTS.items():
        obs[name + "_L0"] = make_object(name + "_L0", fn(False), BEVEL.get(name, 0.0))
        if has_l1:
            obs[name + "_L1"] = make_object(name + "_L1", fn(True))
    return obs


def export(obs):
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    for ob in bpy.data.objects:
        ob.select_set(ob.name in obs)
    bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB", use_selection=True, export_apply=True,
                              export_yup=True, export_texcoords=False, export_materials="EXPORT",
                              export_extras=False, export_animations=False)
    tris = {n: sum(len(p.vertices) - 2 for p in o.data.polygons) for n, o in obs.items()}
    print(f"wrote {OUT}: {len(obs)} meshes, {os.path.getsize(OUT) / 1024:.0f} KB")
    for n in sorted(tris):
        print(f"  {n:20s} {tris[n]:5d} tris")


def preview(path, obs):
    """Lay the L0 parts out on a grey floor and render them with Cycles."""
    names = [n for n in obs if n.endswith("_L0")]
    for n, ob in obs.items():
        ob.hide_render = not n.endswith("_L0")
    cols = 7
    for i, n in enumerate(names):
        ob = obs[n]
        r, c = divmod(i, cols)
        ob.location = (c * 3.4, -r * 4.2, 0.0)
        ob.rotation_euler = (0.0, 0.0, math.pi)     # face the camera
        if n.startswith("balcony"):
            ob.location.z += 0.16
        if n.startswith(("sill", "lintel", "hood", "arch", "gutter", "shop_cornice")):
            ob.location.z += 1.0
        if n.startswith(("bay_cap", "bay_sill")):
            ob.location.z += 0.8
        bpy.ops.object.text_add(location=(c * 3.4 - 1.2, -r * 4.2 + 1.5, 0.01))
        t = bpy.context.object
        t.data.body = n[:-3]
        t.data.size = 0.32
        t.data.materials.append(material("iron"))
    bpy.ops.mesh.primitive_plane_add(size=80, location=(10, -8, 0))
    bpy.context.object.data.materials.append(material("concrete"))
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = 24
    sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = 1800, 1250
    world = bpy.data.worlds.new("w")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.55, 0.6, 0.68, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.6
    sc.world = world
    sun = bpy.data.lights.new("sun", "SUN")
    sun.energy = 3.5
    so = bpy.data.objects.new("sun", sun)
    so.rotation_euler = (math.radians(50), math.radians(10), math.radians(-35))
    sc.collection.objects.link(so)
    cam = bpy.data.cameras.new("cam")
    cam.lens = 30
    co = bpy.data.objects.new("cam", cam)
    co.location = (10.2, -33.0, 19.0)
    co.rotation_euler = (math.radians(55), 0, 0)
    sc.collection.objects.link(co)
    sc.camera = co
    sc.render.image_settings.file_format = "JPEG"
    sc.render.filepath = os.path.abspath(path)
    bpy.ops.render.render(write_still=True)
    print("preview", path)


if __name__ == "__main__":
    obs = build_all()
    export(obs)
    if "--preview" in sys.argv:
        preview(sys.argv[sys.argv.index("--preview") + 1], obs)
