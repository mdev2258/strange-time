"""Load OpenStreetMap features for a lat/lon box from either a Geofabrik .osm.pbf
(via pyosmium) or an Overpass JSON dump ("out body geom"). Returns plain Python:

    ways:  [{"tags": {...}, "coords": [(lon, lat), ...], "closed": bool}]
    areas: [{"tags": {...}, "rings": [[(lon, lat), ...], ...]}]   # multipolygon outers
    nodes: [{"tags": {...}, "lon": x, "lat": y}]
"""
import json

INTERESTING_WAY_KEYS = ("highway", "building", "railway", "natural", "leisure", "landuse",
                        "man_made", "amenity", "historic", "tourism", "waterway", "barrier")
INTERESTING_NODE = {"amenity", "tourism", "shop", "historic", "railway", "man_made", "name"}


def _in_box(lon, lat, box):
    s, w, n, e = box
    return s <= lat <= n and w <= lon <= e


def load_overpass(path, box):
    data = json.load(open(path))
    ways, areas, nodes = [], [], []
    for el in data["elements"]:
        tags = el.get("tags", {})
        if el["type"] == "way" and "geometry" in el:
            coords = [(p["lon"], p["lat"]) for p in el["geometry"]]
            ways.append({"tags": tags, "coords": coords,
                         "closed": len(coords) > 3 and coords[0] == coords[-1]})
        elif el["type"] == "relation":
            rings, cur = [], []
            for m in el.get("members", []):
                if m.get("role") == "outer" and "geometry" in m:
                    rings.append([(p["lon"], p["lat"]) for p in m["geometry"]])
            if rings:
                areas.append({"tags": tags, "rings": rings})
        elif el["type"] == "node" and tags:
            nodes.append({"tags": tags, "lon": el["lon"], "lat": el["lat"]})
    return ways, areas, nodes


def load_pbf(path, box):
    import osmium

    class H(osmium.SimpleHandler):
        def __init__(self):
            super().__init__()
            self.ways, self.areas, self.nodes = [], [], []

        def node(self, n):
            if not n.tags or not n.location.valid():
                return
            if not _in_box(n.location.lon, n.location.lat, box):
                return
            tags = {t.k: t.v for t in n.tags}
            if INTERESTING_NODE & set(tags):
                self.nodes.append({"tags": tags, "lon": n.location.lon, "lat": n.location.lat})

        def way(self, w):
            if not any(k in w.tags for k in INTERESTING_WAY_KEYS) and w.tags.get("natural") != "coastline":
                return
            try:
                coords = [(nd.lon, nd.lat) for nd in w.nodes]
            except osmium.InvalidLocationError:
                return
            if not any(_in_box(lon, lat, box) for lon, lat in coords):
                return
            tags = {t.k: t.v for t in w.tags}
            self.ways.append({"tags": tags, "coords": coords,
                              "closed": len(coords) > 3 and w.nodes[0].ref == w.nodes[-1].ref})

        def area(self, a):
            if a.from_way():
                return  # closed ways are already in self.ways
            tags = {t.k: t.v for t in a.tags}
            if not any(k in tags for k in ("leisure", "landuse", "natural", "building", "amenity", "man_made")):
                return
            rings = []
            for outer in a.outer_rings():
                ring = [(nd.lon, nd.lat) for nd in outer]
                if any(_in_box(lon, lat, box) for lon, lat in ring):
                    rings.append(ring)
            if rings:
                self.areas.append({"tags": tags, "rings": rings})

    h = H()
    h.apply_file(path, locations=True)
    return h.ways, h.areas, h.nodes


def load_osm_xml(paths, box):
    """Merge OSM API /map downloads (one .osm XML file per tile)."""
    import xml.etree.ElementTree as ET
    node_xy, node_tags, way_nodes, way_tags, rels = {}, {}, {}, {}, {}
    for path in paths:
        for _, el in ET.iterparse(path):
            if el.tag == "node":
                nid = el.get("id")
                node_xy[nid] = (float(el.get("lon")), float(el.get("lat")))
                tags = {t.get("k"): t.get("v") for t in el.findall("tag")}
                if tags:
                    node_tags[nid] = tags
                el.clear()
            elif el.tag == "way":
                wid = el.get("id")
                way_nodes[wid] = [nd.get("ref") for nd in el.findall("nd")]
                way_tags[wid] = {t.get("k"): t.get("v") for t in el.findall("tag")}
                el.clear()
            elif el.tag == "relation":
                tags = {t.get("k"): t.get("v") for t in el.findall("tag")}
                members = [(m.get("type"), m.get("ref"), m.get("role")) for m in el.findall("member")]
                rid = el.get("id")
                if rid in rels:
                    members = rels[rid][1] if len(rels[rid][1]) >= len(members) else members
                rels[rid] = (tags, members)
                el.clear()

    def coords(wid):
        refs = way_nodes.get(wid)
        if not refs or any(r not in node_xy for r in refs):
            return None
        return [node_xy[r] for r in refs]

    ways = []
    for wid, tags in way_tags.items():
        if not any(k in tags for k in INTERESTING_WAY_KEYS):
            continue
        c = coords(wid)
        if c is None or not any(_in_box(lon, lat, box) for lon, lat in c):
            continue
        refs = way_nodes[wid]
        ways.append({"tags": tags, "coords": c, "closed": len(refs) > 3 and refs[0] == refs[-1], "refs": refs})

    areas = []
    for rid, (tags, members) in rels.items():
        if tags.get("type") != "multipolygon":
            continue
        segs = [coords(ref) for typ, ref, role in members if typ == "way" and role in ("outer", "")]
        segs = [s for s in segs if s]
        rings = _join_rings(segs)
        if rings:
            areas.append({"tags": tags, "rings": rings})

    nodes = [{"tags": t, "lon": node_xy[n][0], "lat": node_xy[n][1]} for n, t in node_tags.items()
             if INTERESTING_NODE & set(t) and _in_box(*node_xy[n], box)]
    return ways, areas, nodes


def _join_rings(segs):
    """Stitch multipolygon member ways into closed rings (best effort)."""
    rings, open_ = [], [list(s) for s in segs]
    while open_:
        cur = open_.pop()
        changed = True
        while cur[0] != cur[-1] and changed:
            changed = False
            for i, s in enumerate(open_):
                if s[0] == cur[-1]:
                    cur += s[1:]
                elif s[-1] == cur[-1]:
                    cur += s[::-1][1:]
                elif s[-1] == cur[0]:
                    cur = s + cur[1:]
                elif s[0] == cur[0]:
                    cur = s[::-1] + cur[1:]
                else:
                    continue
                open_.pop(i)
                changed = True
                break
        if cur[0] == cur[-1] and len(cur) > 3:
            rings.append(cur)
    return rings


def load(paths, box):
    if isinstance(paths, str):
        paths = [paths]
    if paths[0].endswith(".pbf"):
        return load_pbf(paths[0], box)
    if paths[0].endswith(".osm"):
        return load_osm_xml(paths, box)
    return load_overpass(paths[0], box)
