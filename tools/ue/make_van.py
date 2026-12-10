"""The parked van for the Unreal street, in headless Blender (Python 3.13, pip install bpy numpy).

    py -3.13 -I tools/ue/make_van.py [repo] [--preview DIR]

A medium panel van of no make: a lofted body (rounded-box sections along the length,
the bonnet and raked windscreen in the top line, the sides leaning in a little above the
waist), wheel arches cut out of it, and the rest bolted on: cab side glass, barn-door
glass, shut lines, the nearside sliding door and its rail, lamps, grille, mirrors, plates
(plain), bumpers, steel wheels with hubcaps. Black cladding and bumpers come from where a
face is. Front is -Y, metres, Z up; the nearside (UK kerb side, the van's left) is +X.

Writes assets/cars/ue/van.glb, which tools/ue/build_area.py reads (its material names map
onto make_area_level.py's through CAR_MATS). --preview renders two views into DIR.
"""
import math
import os
import sys

import bpy  # first: bmesh only exists once bpy is loaded
import bmesh
import numpy as np

args = [a for a in sys.argv[1:] if not a.startswith("--")]
REPO = os.path.abspath(args[0] if args else ".")
PREVIEW = sys.argv[sys.argv.index("--preview") + 1] if "--preview" in sys.argv else None
OUT = os.path.join(REPO, "assets", "cars", "ue", "van.glb")

L, W, H = 5.05, 1.99, 2.0             # length, body width, roof
R, TYRE_W = 0.34, 0.215               # 215/65 R16
AXLES = (0.93, 3.86)                  # from the nose
COWL, SCREEN_TOP = 1.0, 1.74          # windscreen, bottom and top, from the nose
ZS, LEAN = 1.15, 0.045                # the sides lean in by LEAN of the half-width above ZS
CLAD = 0.56                           # black cladding below this
BUMPER = 0.74, 0.5                    # the front bumper's top, and how far back it wraps
Z_ROWS = [0.36, 0.44, 0.50, CLAD, 0.65, BUMPER[0], 0.80, 0.88, 0.96, 1.04, 1.10, ZS, 1.3, 1.45, 1.6, 1.72, 1.85]
# (distance from the nose, height): the top line and the underside.
TOP = [(0.0, 0.60), (0.03, 0.80), (0.10, 0.95), (0.30, 1.03), (0.65, 1.09), (COWL, 1.14), (1.30, 1.48),
       (1.58, 1.83), (SCREEN_TOP, 1.94), (1.92, 1.99), (2.4, 2.0), (L - 0.08, 2.0), (L - 0.02, 1.985), (L, 1.95)]
BOT = [(0.0, 0.42), (0.10, 0.33), (0.30, 0.30), (L - 0.30, 0.30), (L - 0.06, 0.36), (L, 0.42)]


def interp(pts, d):
    return float(np.interp(d, [p[0] for p in pts], [p[1] for p in pts]))


def half_w(d):
    """Plan: the nose rounded in, the back corners just turned."""
    w = W / 2 * (0.88 + 0.12 * math.sin(min(d / 0.75, 1.0) * math.pi / 2))
    e = L - d
    return w * (1 - 0.04 * (1 - e / 0.12) ** 2) if e < 0.12 else w


def side_x(d, z):
    w = half_w(d)
    return w * (1 - LEAN * max(0.0, z - ZS) / (H - ZS))


def P(x, d, z):
    """Van space (x lateral, d back from the nose, z up) -> Blender."""
    return (x, d - L / 2, z)


# ------------------------------------------------------------------ materials

def material(name, colour, metal=0.0, rough=0.5, alpha=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*colour, 1.0)
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rough
    b.inputs["Alpha"].default_value = alpha
    return m


# ------------------------------------------------------------------ body

def body(mats):
    stations = np.unique(np.concatenate([np.linspace(0, 0.3, 13), np.linspace(0.3, L - 0.3, 110),
                                         np.linspace(L - 0.3, L, 10)]))
    tops = np.convolve(np.pad([interp(TOP, d) for d in stations], 1, mode="edge"), [1 / 3] * 3, "valid")
    tops[0], tops[-1] = interp(TOP, 0.0), interp(TOP, L)
    bm = bmesh.new()
    rings, kinds = [], []
    for si, d in enumerate(stations):
        t, b, w = float(tops[si]), interp(BOT, d), half_w(d)
        rb, rt = 0.05, min(0.15, (t - b) * 0.3)
        half = [(0.0, b, "bot")]
        for k in range(4):                                       # bottom corner
            a = -math.pi / 2 + k * math.pi / 2 / 4
            half.append((w - rb + rb * math.cos(a), b + rb + rb * math.sin(a), "bot"))
        lo, hi = b + rb, t - rt                                  # side, on fixed rows so the
        for k, z in enumerate(Z_ROWS):                           # bumper and cladding edges are lines
            z = min(max(z, lo + 0.001 * k), hi - 0.001 * (len(Z_ROWS) - 1 - k))
            half.append((side_x(d, z), z, "side"))
        xc = side_x(d, t - rt) - rt
        for k in range(1, 7):                                    # top corner
            a = k * math.pi / 2 / 7
            half.append((xc + rt * math.cos(a), t - rt + rt * math.sin(a), "corner"))
        for k in range(5):                                       # top, a touch of crown
            x = xc * (1 - k / 4)
            half.append((x, t + 0.012 * (1 - (x / max(xc, 1e-3)) ** 2), "top"))
        ring = [bm.verts.new(P(x, d, z)) for x, z, _ in half]
        ring += [bm.verts.new(P(-x, d, z)) for x, z, _ in reversed(half[1:-1])]
        rings.append(ring)
        kinds.append([k for _, _, k in half] + [k for _, _, k in reversed(half[1:-1])])
    n = len(rings[0])
    for si in range(len(rings) - 1):
        for j in range(n):
            j2 = (j + 1) % n
            bm.faces.new((rings[si][j], rings[si][j2], rings[si + 1][j2], rings[si + 1][j]))
    for ring in (rings[0], rings[-1]):
        bm.faces.new(ring)                                       # flat end caps (ngons)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("Body")
    bm.to_mesh(me)
    bm.free()
    for m in ("Paint", "Black", "Glass"):
        me.materials.append(mats[m])
    ob = bpy.data.objects.new("Body", me)
    bpy.context.scene.collection.objects.link(ob)

    # Materials by where a face is and which way it points.
    for p in me.polygons:
        c = p.center
        d, z, nx, ny, nz = c.y + L / 2, c.z, *p.normal
        idx = 0
        if z < CLAD or nz < -0.7 or (d < BUMPER[1] and z < BUMPER[0]):
            idx = 1                                              # cladding, underside, front bumper
        elif COWL + 0.05 < d < SCREEN_TOP - 0.04 and ny < -0.45 and abs(c.x) < side_x(d, z) - 0.12:
            idx = 2                                              # windscreen
        p.material_index = idx
        p.use_smooth = len(p.vertices) == 4

    # Wheel arches: a cylinder across the body at each axle; its faces stay black.
    for a in AXLES:
        bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=R + 0.075, depth=W + 0.4, location=P(0, a, R + 0.015),
                                            rotation=(0, math.pi / 2, 0))
        cut = bpy.context.active_object
        cut.data.materials.append(mats["Black"])
        mod = ob.modifiers.new("arch", "BOOLEAN")
        mod.operation, mod.object, mod.solver, mod.material_mode = "DIFFERENCE", cut, "EXACT", "TRANSFER"
        bpy.context.view_layer.objects.active = ob
        bpy.ops.object.modifier_apply(modifier="arch")
        bpy.data.objects.remove(cut, do_unlink=True)
    me.set_sharp_from_angle(angle=math.radians(35))
    return ob


# ------------------------------------------------------------------ bolt-ons

def poly(name, pts, mat, solidify=0.0):
    """A flat polygon through Blender-space points (in order)."""
    bm = bmesh.new()
    bm.faces.new([bm.verts.new(p) for p in pts])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    if solidify:
        mod = ob.modifiers.new("s", "SOLIDIFY")
        mod.thickness = solidify
    return ob


def on_side(sign, pts, out):
    """(d, z) outline on the van's side, `out` proud of it."""
    return [P(sign * (side_x(d, z) + out), d, z) for d, z in pts]


def grow(pts, by):
    """Push an outline out from its centre by `by` (a frame round a window)."""
    cd = sum(p[0] for p in pts) / len(pts)
    cz = sum(p[1] for p in pts) / len(pts)
    out = []
    for d, z in pts:
        vd, vz = d - cd, z - cz
        k = math.hypot(vd, vz)
        out.append((d + vd / k * by * 1.4, z + vz / k * by * 1.4))
    return out


def box(name, size, centre, mat, bevel=0.0, rot_z=0.0, rot_x=0.0):
    """size (x, d, z) in metres, centre in Blender space."""
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=centre, rotation=(rot_x, 0, rot_z))
    ob = bpy.context.active_object
    ob.name = name
    ob.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel:
        mod = ob.modifiers.new("b", "BEVEL")
        mod.width, mod.segments = bevel, 2
    ob.data.materials.append(mat)
    return ob


def ribbon(name, pts, width, mat):
    """A strip through Blender-space points, `width` wide along Y (shut lines)."""
    bm = bmesh.new()
    prev = None
    for x, y, z in pts:
        a, b = bm.verts.new((x, y + width / 2, z)), bm.verts.new((x, y - width / 2, z))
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


def lathe(name, profile, steps, mat, side):
    """Spin a (lateral, radius) profile round the X axis."""
    bm = bmesh.new()
    rings = []
    for k in range(steps):
        a = 2 * math.pi * k / steps
        rings.append([bm.verts.new((side * x, math.cos(a) * r, math.sin(a) * r)) for x, r in profile])
    for k in range(steps):
        r0, r1 = rings[k], rings[(k + 1) % steps]
        for i in range(len(profile) - 1):
            bm.faces.new((r0[i], r0[i + 1], r1[i + 1], r1[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def wheel(d, sign, mats):
    """Tyre, a steel wheel and a plastic hubcap with five slots; hub at the origin."""
    hw, rr = TYRE_W / 2, 0.205
    parts = [lathe("Tyre", [(-hw + 0.01, rr - 0.005), (-hw - 0.008, rr + 0.06), (-hw + 0.015, R - 0.03),
                            (-hw + 0.045, R - 0.003), (hw - 0.045, R - 0.003), (hw - 0.015, R - 0.03),
                            (hw + 0.008, rr + 0.06), (hw - 0.01, rr - 0.005)], 40, mats["Tyre"], sign)]
    parts.append(lathe("Steel", [(hw - 0.012, rr), (hw - 0.03, rr - 0.012), (-hw + 0.03, rr - 0.015)], 40,
                       mats["Black"], sign))
    parts.append(lathe("Cap", [(hw - 0.03, rr - 0.012), (hw - 0.012, rr - 0.03), (hw - 0.004, rr * 0.6),
                               (hw + 0.004, rr * 0.3), (hw + 0.006, 0.0)], 40, mats["Rim"], sign))
    for k in range(5):
        a = k * 2 * math.pi / 5
        s = box("Slot", (0.012, 0.05, 0.022), (sign * (hw - 0.001), math.cos(a) * rr * 0.66, math.sin(a) * rr * 0.66),
                mats["Black"], rot_x=a)
        parts.append(s)
    ob = join(parts, f"Wheel_{'F' if d < 2 else 'R'}{'L' if sign > 0 else 'R'}")
    ob.location = P(sign * (half_w(d) - hw - 0.035), d, R)
    return ob


def join(objs, name):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.convert(target="MESH")             # apply modifiers
    bpy.ops.object.join()
    ob = bpy.context.active_object
    ob.name = ob.data.name = name
    return ob


def arch_trim(d, sign, mat):
    """A black plastic lip round the top of the arch, standing a little off the side."""
    bm = bmesh.new()
    r0, r1, steps = R + 0.075, R + 0.125, 24
    prev = None
    for k in range(steps + 1):
        a = math.pi * (0.06 + 0.88 * k / steps)
        ca, sa = math.cos(a), math.sin(a)
        dd = d + ca * r0
        zz = R + 0.015 + sa * r0
        x = sign * (side_x(d, zz) + 0.012)
        v = [bm.verts.new(P(x, d + ca * r, R + 0.015 + sa * r)) for r in (r0, r1)]
        v += [bm.verts.new(P(x - sign * 0.03, d + ca * r, R + 0.015 + sa * r)) for r in (r1, r0)]
        if prev:
            for i in range(4):
                bm.faces.new((prev[i], prev[(i + 1) % 4], v[(i + 1) % 4], v[i]))
        prev = v
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("ArchTrim")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    ob = bpy.data.objects.new("ArchTrim", me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def bolt_ons(m):
    black, glass, trim = [], [], []
    for sign in (1, -1):
        # Cab side glass: front edge parallel to the windscreen, a pillar's width back.
        win = [(1.29, 1.17), (1.86, 1.80), (2.33, 1.80), (2.33, 1.17)]
        glass.append(poly("SideGlass", on_side(sign, win, 0.006), m["Glass"]))
        black.append(poly("SideFrame", on_side(sign, grow(win, 0.025), 0.004), m["Black"]))
        # Shut lines: front door's leading and trailing edges; on the nearside, the sliding door.
        edges = [[(1.06, CLAD), (1.06, 1.15)], [(2.42, CLAD), (2.42, 1.88)], [(2.42, 1.88), (1.95, 1.88)]]
        if sign > 0:
            edges += [[(3.52, CLAD), (3.52, 1.86)], [(2.42, 1.86), (3.52, 1.86)]]
        for e in edges:
            trim.append(ribbon("Shut", on_side(sign, e, 0.003), 0.008, m["Black"]))
        # Door handles, black.
        for dh in ([2.22] + ([2.62] if sign > 0 else [])):
            black.append(box("Handle", (0.03, 0.17, 0.035), P(sign * (side_x(dh, 1.06) + 0.01), dh, 1.06), m["Black"], 0.01))
        if sign > 0:   # the sliding door's rail along the back quarter
            black.append(box("Rail", (0.025, 1.30, 0.035), P(side_x(4.2, 1.27) + 0.01, 4.20, 1.27), m["Black"], 0.008))
        # Mirrors: arm off the door at the A-pillar foot, a tall housing, its glass facing back.
        mx = half_w(1.15) + 0.2
        black.append(box("MirrorArm", (0.22, 0.05, 0.04), P(sign * (mx - 0.12), 1.15, 1.22), m["Black"], 0.01))
        black.append(box("Mirror", (0.11, 0.2, 0.3), P(sign * mx, 1.17, 1.3), m["Black"], 0.03))
        glass.append(box("MirrorGlass", (0.09, 0.005, 0.26), P(sign * mx, 1.27, 1.3), m["Rim"]))
        trim.append(box("Repeater", (0.01, 0.06, 0.02), P(sign * (side_x(0.55, 0.92) + 0.004), 0.55, 0.92), m["Indicator"], 0.004))
        for a in AXLES:
            black.append(arch_trim(a, sign, m["Black"]))
        # Front: headlamps swept round the corners, indicators inboard; fog lamps low down.
        hx = half_w(0.1) - 0.26
        trim.append(box("Headlamp", (0.42, 0.1, 0.14), P(sign * hx, 0.065, 0.86), m["HeadLamp"], 0.03, rot_z=sign * 0.4))
        black.append(box("LampSurround", (0.47, 0.1, 0.18), P(sign * hx, 0.075, 0.86), m["Black"], 0.03, rot_z=sign * 0.4))
        trim.append(box("FrontInd", (0.09, 0.1, 0.04), P(sign * (hx - 0.21), 0.05, 0.83), m["Indicator"], 0.012))
        trim.append(box("Fog", (0.13, 0.04, 0.06), P(sign * 0.68, 0.035, 0.52), m["HeadLamp"], 0.015))
        # Back: tall lamp clusters on the corners, amber at the top, white for reversing.
        tx = half_w(L) - 0.075
        trim.append(box("TailLamp", (0.13, 0.05, 0.42), P(sign * tx, L + 0.005, 0.98), m["TailLamp"], 0.015))
        trim.append(box("TailInd", (0.13, 0.05, 0.1), P(sign * tx, L + 0.005, 1.25), m["Indicator"], 0.015))
        trim.append(box("Reverse", (0.13, 0.05, 0.07), P(sign * tx, L + 0.005, 0.73), m["HeadLamp"], 0.015))
        # Barn-door glass.
        rw = [(0.07, 1.33), (0.07, 1.80), (0.78, 1.80), (0.78, 1.33)]
        glass.append(poly("BackGlass", [P(sign * x, L + 0.006, z) for x, z in rw], m["Glass"]))
        black.append(poly("BackFrame", [P(sign * x, L + 0.004, z) for x, z in
                                        [(0.045, 1.305), (0.045, 1.825), (0.805, 1.825), (0.805, 1.305)]], m["Black"]))
        # Wipers.
        black.append(box("Wiper", (0.6, 0.02, 0.018), P(sign * 0.3 - 0.05, COWL + 0.07, 1.2), m["Black"], rot_x=-0.8))
    # Grille with a bright bar, both plates (plain), bumpers.
    black.append(box("Grille", (1.0, 0.1, 0.2), P(0, 0.035, 0.73), m["Black"], 0.03))
    trim.append(box("GrilleBar", (0.9, 0.02, 0.025), P(0, -0.012, 0.77), m["Rim"], 0.008))
    trim.append(box("PlateFront", (0.52, 0.01, 0.11), P(0, -0.008, 0.52), m["PlateW"]))
    black.append(box("RearBumper", (W * 0.97, 0.16, 0.24), P(0, L - 0.02, 0.43), m["Black"], 0.03))
    black.append(box("Step", (0.8, 0.16, 0.03), P(0, L + 0.06, 0.53), m["Black"], 0.01))
    trim.append(box("PlateRear", (0.52, 0.01, 0.11), P(0, L + 0.065, 0.42), m["PlateY"]))
    trim.append(ribbon("Split", [P(0, L + 0.003, 0.56), P(0, L + 0.003, 1.9)], 0.01, m["Black"]))
    black.append(box("BackHandle", (0.16, 0.03, 0.04), P(-0.13, L + 0.015, 1.12), m["Black"], 0.01))
    return black, glass, trim


# ------------------------------------------------------------------ preview

def preview(out_dir):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 24
    scene.cycles.use_denoising = True
    scene.render.resolution_x, scene.render.resolution_y = 1280, 720
    world = scene.world or bpy.data.worlds.new("W")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.65, 0.7, 0.78, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.8
    bpy.ops.object.light_add(type="SUN", rotation=(0.8, 0.2, 0.9))
    bpy.context.active_object.data.energy = 3.0
    bpy.ops.mesh.primitive_plane_add(size=40)
    bpy.context.active_object.data.materials.append(material("Ground", (0.25, 0.25, 0.25), 0, 0.9))
    bpy.ops.object.camera_add()
    cam = bpy.context.active_object
    cam.data.lens = 35
    scene.camera = cam
    for name, loc in (("front", (5.2, -6.3, 1.6)), ("back", (-4.6, 6.0, 1.9))):
        cam.location = loc
        d = -np.array(loc) + np.array([0, 0, 1.0])
        cam.rotation_euler = (math.atan2(math.hypot(d[0], d[1]), -d[2]), 0, math.atan2(d[1], d[0]) - math.pi / 2)
        scene.render.filepath = os.path.join(out_dir, f"van_{name}.png")
        bpy.ops.render.render(write_still=True)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    paint = (0.85, 0.85, 0.84)       # white van; build_area.py paints it in CAR_PAINT
    m = {"Paint": material("Paint", paint, 0.3, 0.3),
         "Black": material("Black", (0.025, 0.025, 0.027), 0.0, 0.7),
         "Glass": material("Glass", (0.02, 0.025, 0.03), 0.0, 0.05),
         "Rim": material("Rim", (0.62, 0.63, 0.65), 0.85, 0.3),
         "Tyre": material("Tyre", (0.03, 0.03, 0.03), 0.0, 0.85),
         "HeadLamp": material("HeadLamp", (0.85, 0.85, 0.85), 0.6, 0.1),
         "TailLamp": material("TailLamp", (0.5, 0.02, 0.02), 0.0, 0.15),
         "Indicator": material("Indicator", (0.9, 0.45, 0.05), 0.0, 0.15),
         "PlateW": material("PlateW", (0.9, 0.9, 0.88), 0.0, 0.4),
         "PlateY": material("PlateY", (0.95, 0.75, 0.05), 0.0, 0.4)}
    body(m)
    black, glass, trim = bolt_ons(m)
    join(black, "Black")
    join(glass, "Glass")
    join(trim, "Trim")
    for a in AXLES:
        for sign in (1, -1):
            wheel(a, sign, m)
    # build_area.py reads node translations only: everything else applied.
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB", use_selection=True, export_yup=True,
                              export_apply=True, export_animations=False, export_materials="EXPORT")
    print("VAN", OUT, os.path.getsize(OUT) // 1024, "KB")
    if PREVIEW:
        preview(PREVIEW)


main()
