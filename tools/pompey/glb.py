"""Tiny glTF 2.0 binary writer: just enough for static meshes with named materials.

    m = Mesh()                                  # one mesh = one node in the scene
    m.add(material, positions, normals, uv0, uv1=None, colours=None, indices=...)
    write_glb(path, {"node_name": mesh, ...}, ["road", "walls", ...])
"""
import json
import struct

import numpy as np


class Prim:
    def __init__(self):
        self.pos, self.nrm, self.uv0, self.uv1, self.col, self.idx = [], [], [], [], [], []
        self.count = 0
        self.extra = False  # only write UV2/COLOR when something used them


class Mesh:
    def __init__(self):
        self.prims = {}  # material name -> Prim

    def prim(self, material):
        if material not in self.prims:
            self.prims[material] = Prim()
        return self.prims[material]

    def add(self, material, pos, nrm, uv0, idx, uv1=None, col=None):
        p = self.prim(material)
        base = p.count
        p.pos.append(np.asarray(pos, np.float32).reshape(-1, 3))
        p.nrm.append(np.asarray(nrm, np.float32).reshape(-1, 3))
        p.uv0.append(np.asarray(uv0, np.float32).reshape(-1, 2))
        n = p.pos[-1].shape[0]
        p.extra = p.extra or uv1 is not None or col is not None
        p.uv1.append(np.zeros((n, 2), np.float32) if uv1 is None else np.asarray(uv1, np.float32).reshape(-1, 2))
        p.col.append(np.ones((n, 4), np.float32) if col is None else np.asarray(col, np.float32).reshape(-1, 4))
        p.idx.append(np.asarray(idx, np.uint32).reshape(-1) + base)
        p.count += n

    def empty(self):
        return all(p.count == 0 for p in self.prims.values())


def write_glb(path, meshes, materials):
    blob = bytearray()
    views, accessors, gl_meshes, nodes = [], [], [], []
    mat_index = {m: i for i, m in enumerate(materials)}

    def view(arr, target):
        nonlocal blob
        while len(blob) % 4:
            blob.append(0)
        data = arr.tobytes()
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(data), "target": target})
        blob += data
        return len(views) - 1

    def accessor(arr, kind, comp, minmax=False, target=34962, normalized=False):
        a = {"bufferView": view(arr, target), "componentType": comp, "count": int(arr.shape[0]), "type": kind}
        if normalized:
            a["normalized"] = True
        if minmax:
            a["min"] = arr.min(axis=0).tolist()
            a["max"] = arr.max(axis=0).tolist()
        accessors.append(a)
        return len(accessors) - 1

    for name, mesh in meshes.items():
        if mesh.empty():
            continue
        prims = []
        for mat, p in mesh.prims.items():
            if p.count == 0:
                continue
            pos = np.concatenate(p.pos)
            attrs = {
                "POSITION": accessor(pos, "VEC3", 5126, True),
                "NORMAL": accessor(np.concatenate(p.nrm), "VEC3", 5126),
            }
            if p.extra:  # only walls use UVs; everything else is world-space textured
                attrs["TEXCOORD_0"] = accessor(np.concatenate(p.uv0), "VEC2", 5126)
                attrs["TEXCOORD_1"] = accessor(np.concatenate(p.uv1), "VEC2", 5126)
                col = np.clip(np.round(np.concatenate(p.col) * 255.0), 0, 255).astype(np.uint8)
                attrs["COLOR_0"] = accessor(col, "VEC4", 5121, normalized=True)
            idx = np.concatenate(p.idx)
            if p.count < 65536:
                idx_acc = accessor(idx.astype(np.uint16), "SCALAR", 5123, target=34963)
            else:
                idx_acc = accessor(idx.astype(np.uint32), "SCALAR", 5125, target=34963)
            prims.append({"attributes": attrs, "indices": idx_acc,
                          "material": mat_index[mat]})
        gl_meshes.append({"name": name, "primitives": prims})
        nodes.append({"name": name, "mesh": len(gl_meshes) - 1})

    gltf = {
        "asset": {"version": "2.0", "generator": "strange-time pompey builder"},
        "scene": 0,
        "scenes": [{"nodes": list(range(len(nodes)))}],
        "nodes": nodes,
        "meshes": gl_meshes,
        "materials": [{"name": m, "pbrMetallicRoughness": {"metallicFactor": 0.0, "roughnessFactor": 0.9}}
                      for m in materials],
        "accessors": accessors,
        "bufferViews": views,
        "buffers": [{"byteLength": len(blob)}],
    }
    js = json.dumps(gltf, separators=(",", ":")).encode()
    while len(js) % 4:
        js += b" "
    while len(blob) % 4:
        blob.append(0)
    total = 12 + 8 + len(js) + 8 + len(blob)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, total))
        f.write(struct.pack("<II", len(js), 0x4E4F534A))
        f.write(js)
        f.write(struct.pack("<II", len(blob), 0x004E4942))
        f.write(blob)
