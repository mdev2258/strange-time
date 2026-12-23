"""Shopfronts for build_area.py's shopping streets: what each shop is, its sign, and its joinery.

A shop's trade is the map's (the named place standing in it, or a likely one where the map has
none), but its name is made up: no real businesses (ROADMAP.md, the licensing risk). A sign is a
strip in the area's sign atlas, painted by sign().
"""
import math

# Trade -> (the POI kinds it covers, how likely where the map doesn't say, made-up names).
TRADES = {
    "cafe": ({"cafe", "ice_cream"}, 5, ["The Copper Kettle", "Saltbox Coffee", "Two Sugars", "Marlow's Cafe", "Crumb & Co", "The Corner Table"]),
    "takeaway": ({"fast_food"}, 5, ["Golden Fry", "Pompey Grill House", "Lucky Dragon", "Oven & Ember", "Spice Harbour", "Dough Bros Pizza",
                                      "Skipper's Supper", "Wok This Way", "Charcoal Corner", "Tikka Junction"]),
    "restaurant": ({"restaurant"}, 4, ["Lantern House", "Casa Molino", "The Blue Olive", "Saffron Table", "Little Bosphorus", "Basil & Vine",
                                     "The Tamarind Room"]),
    "pub": ({"pub", "bar", "nightclub"}, 1, ["The Anchor & Rope", "The Lamplighter", "The Quiet Gull", "The Old Capstan"]),
    "barber": ({"hairdresser", "beauty", "massage", "tattoo"}, 5, ["Sharp & Son", "Fade Yard", "Curl Up & Dye", "Number Nine Hair",
                                                                 "Bay Rum Barbers", "Halo Nails", "Black Tide Tattoo"]),
    "grocer": ({"convenience", "supermarket", "greengrocer", "health_food", "alcohol", "butcher", "bakery", "newsagent"}, 4,
               ["Kettering Stores", "Harbour Food & Wine", "Daily News", "Green's Grocers", "Island Mini Market",
                "Bottle & Basket", "The Daily Loaf"]),
    "chemist": ({"pharmacy", "chemist", "optician", "dentist"}, 1, ["Fairway Pharmacy", "Southern Eyecare"]),
    "services": ({"bookmaker", "post_office", "bank", "estate_agent", "dry_cleaning", "laundry"}, 3,
                 ["Whitlock Lettings", "Spin Cycle Launderette", "Keystone Estates", "Press & Fold", "Phone Fix",
                  "Harbour Travel"]),
    "goods": ({"gift", "florist", "bicycle", "clothes", "antiques", "music", "books", "charity", "furniture"}, 5,
              ["Petal & Stem", "Second Chapter Books", "The Wheel Shed", "Odds & Sods", "Vinyl Tide", "Attic Antiques",
               "Paws & Claws", "The Frame Shop", "Retro Rail", "Moth & Moon"]),
}
KINDS = {k: t for t, (kinds, _, _) in TRADES.items() for k in kinds}
# Joinery paint (build_area.py's DOOR_PAINT), the board's sRGB and the lettering's.
LIVERY = [("navy", (18, 33, 76), (240, 225, 180)), ("green", (18, 51, 31), (235, 220, 175)), ("maroon", (90, 16, 18), (240, 230, 205)),
          ("black", (20, 20, 20), (236, 236, 230)), ("white", (228, 226, 216), (30, 34, 44)), ("wood", (96, 62, 26), (245, 232, 200))]
FONTS = ["georgiab.ttf", "arialbd.ttf", "timesbd.ttf", "trebucbd.ttf", "verdanab.ttf", "comicbd.ttf"]
SIGN_PX = (720, 84)
SQUARE_PX = 200                 # and its square one, for the hanging sign and the A-board
FRONT_H, FASCIA_H, DEPTH = 256.0, 56.0, 24.0          # cm: the opening, the board over it, the joinery's recess
TOP = FRONT_H + FASCIA_H + 13.5                       # of the cornice's lead


# What's to be seen through the glass, by trade: M_ShopGlass's four sorts (make_area_level.py).
INSIDE = {"grocer": 1, "chemist": 1, "goods": 2, "services": 2, "cafe": 3, "restaurant": 3, "pub": 3}      # else 0, a counter
AWNINGS = {"cafe": 0.5, "grocer": 0.55, "takeaway": 0.25, "goods": 0.35, "restaurant": 0.3}


def choose(h01, seed, pois, at, used=()):
    """(trade, name, livery) of the shop whose front is centred on at (2D, cm): pois are (kind, x, y),
    used the shops already named, (name, x, y): the name is the one of the trade's furthest from its last use."""
    near = [(math.dist(at, (x, y)), k) for k, x, y in pois if k in KINDS and math.dist(at, (x, y)) < 1100.0]
    if near:
        trade = KINDS[min(near)[1]]
    else:
        r = h01("trade", *seed) * sum(v[1] for v in TRADES.values())
        for trade, (_, w, _) in TRADES.items():
            r -= w
            if r < 0:
                break
    names = TRADES[trade][2]
    gap = {n: min([math.dist(at, (x, y)) for m, x, y in used if m == n], default=math.inf) for n in names}
    name = max(names, key=lambda n: (gap[n], h01("sname", n, *seed)))
    return trade, name, LIVERY[int(h01("livery", name) * len(LIVERY))]       # a name always looks the same


def sign(draw, box, name, livery, h01):
    """Paint a sign board into box (x0, y0, x1, y1) of the atlas."""
    from PIL import ImageFont
    x0, y0, x1, y1 = box
    _, back, ink = livery
    draw.rectangle((x0, y0, x1 - 1, y1 - 1), fill=back)
    if h01("line", name) < 0.5:
        draw.rectangle((x0 + 7, y0 + 7, x1 - 8, y1 - 8), outline=ink, width=2)
    text = name.upper() if h01("caps", name) < 0.4 else name
    size = 54
    while True:
        font = ImageFont.truetype(FONTS[int(h01("font", name) * len(FONTS))], size)
        if draw.textlength(text, font=font) < (x1 - x0) * 0.86:
            break
        size -= 3
    draw.text(((x0 + x1) / 2, (y0 + y1) / 2), text, font=font, fill=ink, anchor="mm")


def square(draw, box, name, livery, h01):
    """The same sign, square: a word to a line."""
    from PIL import ImageFont
    x0, y0, x1, y1 = box
    _, back, ink = livery
    draw.rectangle((x0, y0, x1 - 1, y1 - 1), fill=back, outline=ink, width=5)
    words = name.replace(" & ", " &\n").replace(" ", "\n").replace("The\n", "The ")
    size = 60
    while True:
        font = ImageFont.truetype(FONTS[int(h01("font", name) * len(FONTS))], size)
        l, t, r, b = draw.multiline_textbbox((0, 0), words, font=font, align="center", spacing=2)
        if r - l < (x1 - x0) * 0.84 and b - t < (y1 - y0) * 0.84:
            break
        size -= 3
    draw.multiline_text(((x0 + x1 - l - r) / 2, (y0 + y1 - t - b) / 2), words, font=font, fill=ink, align="center", spacing=2)


def outside(m, box, cell, at, u, out, s0, s1, z, trade, r):
    """What a shop puts out: a sign on a bracket, an A-board, a cafe's tables, a grocer's crates; all within
    a metre and a half of the wall. Returns the lettered faces, (4 corners, normal), for the sign atlas."""
    from shapely.geometry import Polygon
    rect = lambda a, b, o0, o1: Polygon([at(a, o0), at(b, o0), at(b, o1), at(a, o1)])         # noqa: E731
    put = lambda mat, a, b, o0, o1, z0, z1: box(m, cell, mat, rect(a, b, o0, o1), z + z0, z + z1)      # noqa: E731
    faces = []

    def face(p, q, z0, z1, way, lean=0.0):
        """A lettered face from p to q (left to right, seen from way), its top leaning back by lean."""
        if (q[1] - p[1]) * way[0] - (q[0] - p[0]) * way[1] < 0:
            p, q = q, p
        tilt = [(c[0] - way[0] * lean, c[1] - way[1] * lean) for c in (q, p)]
        faces.append((((*p, z + z0), (*q, z + z0), (*tilt[0], z + z1), (*tilt[1], z + z1)), (*way, 0.0)))

    if r("hang") < 0.4:
        s, z0 = s1 - 12.0, FRONT_H - 10.0
        put("iron", s - 2.0, s + 2.0, 44.0, 106.0, z0, z0 + 62.0)
        put("iron", s - 1.5, s + 1.5, 0.0, 108.0, z0 + 66.0, z0 + 69.0)
        for way, x in ((u, s + 2.4), ((-u[0], -u[1]), s - 2.4)):
            face(at(x, 45.0), at(x, 105.0), z0 + 1.0, z0 + 61.0, way)
    if trade in ("cafe", "restaurant", "pub") and r("tables") < 0.7:
        for i in range(2):
            c = s0 + (s1 - s0) * (0.28 + 0.44 * i) + 30.0 * (r("t", i) - 0.5)
            put("wood", c - 30.0, c + 30.0, 62.0, 122.0, 71.0, 74.0)
            put("iron", c - 3.0, c + 3.0, 89.0, 95.0, 3.0, 71.0)
            put("iron", c - 20.0, c + 20.0, 72.0, 112.0, 0.0, 3.0)
            for side in (-1.0, 1.0):
                x = c + side * (58.0 + 14.0 * r("c", i, side))
                put("wood", x - 19.0, x + 19.0, 73.0, 111.0, 43.0, 46.0)
                put("wood", x + side * 17.0 - 2.0, x + side * 17.0 + 2.0, 73.0, 111.0, 62.0, 86.0)
                for ax in (-17.0, 17.0):
                    for ao in (75.0, 109.0):
                        put("iron", x + ax - 1.5, x + ax + 1.5, ao - 1.5, ao + 1.5, 0.0, 86.0 if ax * side > 0 else 43.0)
    elif trade == "grocer":
        n = int((s1 - s0 - 190.0) // 62.0)
        first = s0 + 30.0 if r("end") < 0.5 else s1 - 30.0 - 62.0 * n
        for i in range(n):
            x = first + 62.0 * i
            for k, (o0, o1, h) in enumerate(((18.0, 54.0, 74.0), (55.0, 91.0, 50.0))):
                put("wood", x, x + 58.0, o0, o1, h - 18.0, h)
                put("binbody", x + 3.0, x + 55.0, o0 + 3.0, o1 - 3.0, 0.0, h - 18.0)
                goods = ("foliage", "terracotta", "taillamp", "brass", "foliage", "paint_wood")[int(6 * r("goods", i, k))]
                for a in range(5):
                    for b in range(3):
                        c, d, e = x + 7.0 + 11.0 * a, o0 + 7.0 + 11.0 * b, 4.0 + 4.0 * r("heap", i, k, a, b)
                        turn = 6.28 * r("turn", i, k, a, b)
                        ring = lambda q: Polygon([at(c + q * math.cos(turn + 1.047 * w), d + q * math.sin(turn + 1.047 * w)) for w in range(6)])      # noqa: E731
                        box(m, cell, goods, ring(6.0), z + h - 1.0, z + h + e * 0.6)
                        box(m, cell, goods, ring(3.8), z + h + e * 0.6, z + h + e)
    if trade != "grocer" and r("aboard") < 0.45:
        s, o = s0 + (s1 - s0) * (0.35 + 0.3 * r("as")), 150.0
        for way, k in ((u, 1.0), ((-u[0], -u[1]), -1.0)):
            face(at(s + 24.0 * k, o - 28.0), at(s + 24.0 * k, o + 28.0), 4.0, 88.0, way, 22.0)
        for d in (-29.5, 28.0):
            put("iron", s - 3.0, s + 3.0, o + d, o + d + 1.5, 0.0, 90.0)
    return faces


def front(m, box, cell, at, u, out, s0, s1, z, paint, door_left, inside=0, awning=None, r=lambda k: 0.0):
    """One shop's front between s0 and s1 along the wall, standing on z: pilasters, a stallriser under its
    sill, plate glass with mullions and a transom, a glazed door (often back in a lobby), and over them either
    the old sort of board, between brackets under a deep cornice, or a modern box with the shutter's housing
    beneath. Maybe an awning (its paint, striped with white if it ends in *). inside (0..15) picks what's behind
    the glass; r(key) is the shop's own dice. Returns the hole to cut in the wall and the board's face
    (s0, s1, z0, z1, how far out)."""
    from shapely.geometry import Polygon
    mat = "paint_" + paint
    rect = lambda a, b, o0, o1: Polygon([at(a, o0), at(b, o0), at(b, o1), at(a, o1)])         # noqa: E731
    old, pil, top = r("old") < 0.65, 24.0, z + FRONT_H
    proud = 13.0 if old else 7.0
    a, b = s0 + pil, s1 - pil
    for p0, p1 in ((s0 + 2.0, a), (b, s1 - 2.0)):
        box(m, cell, mat, rect(p0, p1, -1.0, proud), z, top)
        box(m, cell, mat, rect(p0 - 1.5, p1 + 1.5, -1.0, proud + 4.0), z, z + 24.0)
    door, D = 100.0, DEPTH
    lobby = 85.0 if b - a > 330.0 and r("lobby") < 0.6 else 0.0           # how far behind the window the door is
    d0, d1 = (a, a + door) if door_left else (b - door, b)
    w0, w1 = (d1, b) if door_left else (a, d0)
    dd, inner = D + lobby, d1 if door_left else d0
    # The opening's own sides, head and floor, back to the joinery.
    for s, way in ((a, u), (b, (-u[0], -u[1]))):
        m.wall_out(cell, mat, at(s, 0.0), at(s, -dd if s in (d0, d1) else -D), z, top, way)
    for e0, e1, back in ((w0, w1, D), (d0, d1, dd)):
        c = [(*at(e0, -back), top), (*at(e1, -back), top), (*at(e1, 0.0), top), (*at(e0, 0.0), top)]
        m.quad(cell, mat, *c, (0.0, 0.0, -1.0), [(0, 0), (1, 0), (1, 1), (0, 1)])
        box(m, cell, "concrete", rect(e0, e1, -back - 1.0, 0.5), z - 6.0, z + 1.5)
    riser, head = z + 52.0, z + 205.0

    def pane(p, q, way, side):
        """Glass from p to q. Its UVs: metres along (plus 16 x inside) and up from the pavement."""
        if (q[1] - p[1]) * way[0] - (q[0] - p[0]) * way[1] < 0:
            p, q = q, p
        k, w, h = 16.0 * inside + side, math.dist(p, q) / 100.0, FRONT_H / 100.0
        m.quad(cell, "shopglass", (*p, z), (*q, z), (*q, top), (*p, top), (*way, 0.0), [(k, 0.0), (k + w, 0.0), (k + w, h), (k, h)])

    pane(at(w0, -D), at(w1, -D), out, 0.0)
    pane(at(d0, -dd), at(d1, -dd), out, 10.0)
    bar = lambda x0, x1, z0, z1, o=6.0, back=D: box(m, cell, mat, rect(x0, x1, -back - 1.0, -back + o), z0, z1)      # noqa: E731
    if lobby:                                               # the window's return, down the side of the lobby
        pane(at(inner, -D), at(inner, -dd), (-u[0], -u[1]) if door_left else u, 12.0)
        x0, x1 = (inner - 3.0, inner + 1.0) if door_left else (inner - 1.0, inner + 3.0)
        for z0, z1 in ((z, riser), (head, head + 7.0), (top - 7.0, top)):
            box(m, cell, mat, rect(x0, x1, -dd, -D), z0, z1)
    bar(w0, w1, z, riser - 5.0, D * 0.55)                   # the stallriser, and its sill standing out over it
    bar(w0, w1, riser - 5.0, riser, D * 0.55 + 6.0)
    for e0, e1, back in ((w0, w1, D), (d0, d1, dd)):
        bar(e0, e1, head, head + 7.0, 8.0, back)
        bar(e0, e1, top - 9.0, top, 8.0, back)
    n = max(1, round((w1 - w0) / (135.0 if old else 200.0)))
    for i in range(n + 1):
        x = w0 + (w1 - w0) * i / n
        bar(max(a, x - 3.0), min(b, x + 3.0), z, top)
    bar(d0, d1, z, z + 28.0, 4.0, dd)                       # the door: kick plate, stiles, rail
    bar(d0, d0 + 10.0, z, head, 4.0, dd)
    bar(d1 - 10.0, d1, z, head, 4.0, dd)
    h = d1 - 15.0 if door_left else d0 + 12.0
    box(m, cell, "alu", rect(h, h + 3.0, -dd + 4.0, -dd + 9.0), z + 90.0, z + 125.0)
    f0, f1 = top, top + FASCIA_H
    if old:
        face = 9.0
        box(m, cell, mat, rect(a, b, -1.0, face), f0, f1)
        box(m, cell, mat, rect(a, b, -1.0, face + 5.0), f0, f0 + 4.0)
        for p0, p1 in ((s0 + 2.0, a), (b, s1 - 2.0)):       # the brackets at the board's ends, stepping out to the cornice
            box(m, cell, mat, rect(p0, p1, -1.0, 17.0), f0 - 2.0, f0 + 22.0)
            box(m, cell, mat, rect(p0, p1, -1.0, 25.0), f0 + 22.0, f1)
        box(m, cell, mat, rect(s0, s1, -1.0, 29.0), f1, f1 + 7.0)
        box(m, cell, mat, rect(s0, s1, -1.0, 37.0), f1 + 7.0, f1 + 12.0)
        box(m, cell, "lead", rect(s0, s1, -1.0, 38.0), f1 + 12.0, f1 + 13.5)
        board = (a + 3.0, b - 3.0, f0 + 5.0, f1 - 2.0, face + 0.6)
    else:
        face = 20.0 + 12.0 * r("box")
        box(m, cell, mat, rect(s0 + 2.0, s1 - 2.0, -1.0, face), f0, f1)
        box(m, cell, "alu", rect(a, b, -1.0, 16.0), f0 - 24.0, f0)
        board = (s0 + 8.0, s1 - 8.0, f0 + 4.0, f1 - 4.0, face + 0.6)
    if awning:
        stripe, n = awning.endswith("*"), max(4, round((b - a) / 32.0))
        (o0, z0), (o1, z1), drop = (8.0, top - (2.0 if old else 26.0)), (125.0, top - 42.0), 18.0
        k = math.hypot(o1 - o0, z0 - z1)
        for i in range(n):
            c = "paint_white" if stripe and i % 2 else "paint_" + awning.rstrip("*")
            x0, x1 = a + (b - a) * i / n, a + (b - a) * (i + 1) / n
            for (p, zp), (q, zq), nrm in (((o0, z0), (o1, z1), ((z0 - z1) / k, (o1 - o0) / k)),
                                          ((o1, z1), (o1, z1 - drop), (1.0, 0.0))):
                top_, low = [(*at(x0, p), zp), (*at(x1, p), zp)], [(*at(x1, q), zq), (*at(x0, q), zq)]
                uvs, v = [(0, 0), (1, 0), (1, 1), (0, 1)], (out[0] * nrm[0], out[1] * nrm[0], nrm[1])
                m.quad(cell, c, low[1], low[0], top_[1], top_[0], v, uvs)              # seen from above or outside
                m.quad(cell, c, *top_, *low, tuple(-x for x in v), uvs)                 # and from beneath
    return (a, b, z, top), board


if __name__ == "__main__":        # self-check: every trade has names, every kind one trade, choices are stable
    from build_area import h01
    assert all(names and w > 0 for _, w, names in TRADES.values())
    assert sum(len(k) for k, _, _ in TRADES.values()) == len(KINDS)
    assert choose(h01, (1, 2), [("pub", 0, 0)], (100, 0))[1] in TRADES["pub"][2]
    first = choose(h01, (1, 2), [], (0, 0))
    assert choose(h01, (1, 2), [], (0, 0), [(first[1], 0, 0)])[1] != first[1]
    assert choose(h01, (1, 2), [], (0, 0)) == choose(h01, (1, 2), [], (0, 0))
    print("shopfronts ok")
