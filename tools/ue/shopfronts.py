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
FRONT_H, FASCIA_H, DEPTH = 256.0, 56.0, 14.0          # cm: the opening, the board over it, the joinery's recess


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


def front(m, box, cell, at, u, out, s0, s1, z, paint, door_left, inside=0, awning=None):
    """One shop's front between s0 and s1 along the wall, standing on z: pilasters, a stallriser, plate
    glass with mullions and a transom, a glazed door, the board's box and its cornice, and maybe an awning (its
    paint, striped with white if it ends in *). inside (0..15) picks what's behind the glass. Returns the hole
    to cut in the wall and the board's face (s0, s1, z0, z1, how far out)."""
    from shapely.geometry import Polygon
    mat = "paint_" + paint
    rect = lambda a, b, o0, o1: Polygon([at(a, o0), at(b, o0), at(b, o1), at(a, o1)])         # noqa: E731
    pil, top = 20.0, z + FRONT_H
    a, b = s0 + pil, s1 - pil
    for p0, p1 in ((s0 + 2.0, a), (b, s1 - 2.0)):
        box(m, cell, mat, rect(p0, p1, -1.0, 7.0), z, top)
        box(m, cell, mat, rect(p0 - 1.5, p1 + 1.5, -1.0, 9.0), z, z + 18.0)
    # The opening's own sides, head and floor, back to the joinery.
    m.wall_out(cell, mat, at(a, 0.0), at(a, -DEPTH), z, top, u)
    m.wall_out(cell, mat, at(b, 0.0), at(b, -DEPTH), z, top, (-u[0], -u[1]))
    for zz, nz in ((top, -1.0), (z + 1.0, 1.0)):
        c = [(*at(a, 0.0), zz), (*at(b, 0.0), zz), (*at(b, -DEPTH), zz), (*at(a, -DEPTH), zz)]
        m.quad(cell, mat if nz < 0 else "lead", *c, (0.0, 0.0, nz), [(0, 0), (1, 0), (1, 1), (0, 1)])
    door = 100.0
    d0, d1 = (a, a + door) if door_left else (b - door, b)
    w0, w1 = (d1, b) if door_left else (a, d0)
    riser, head = z + 48.0, z + 205.0
    # The glass's UVs: metres along the front (plus 16 x inside) and up from the pavement.
    k, w, h = 16.0 * inside, (b - a) / 100.0, FRONT_H / 100.0
    m.quad(cell, "shopglass", (*at(a, -DEPTH), z), (*at(b, -DEPTH), z), (*at(b, -DEPTH), top), (*at(a, -DEPTH), top),
           (*out, 0.0), [(k, 0.0), (k + w, 0.0), (k + w, h), (k, h)])
    bar = lambda x0, x1, z0, z1, o=5.0: box(m, cell, mat, rect(x0, x1, -DEPTH - 1.0, -DEPTH + o), z0, z1)      # noqa: E731
    bar(w0, w1, z, riser, DEPTH - 1.0)                      # flush with the wall, or its foot shows as a white line
    bar(a, b, head, head + 7.0)
    bar(a, b, top - 7.0, top)
    n = max(1, round((w1 - w0) / 135.0))
    for i in range(n + 1):
        x = w0 + (w1 - w0) * i / n
        bar(max(a, x - 3.0), min(b, x + 3.0), z, top)
    bar(d0, d1, z, z + 28.0, 3.0)                           # the door: kick plate, stiles, rail
    bar(d0, d0 + 10.0, z, head, 3.0)
    bar(d1 - 10.0, d1, z, head, 3.0)
    h = d1 - 15.0 if door_left else d0 + 12.0
    box(m, cell, "alu", rect(h, h + 3.0, -DEPTH + 3.0, -DEPTH + 8.0), z + 90.0, z + 125.0)
    f0, f1 = top, top + FASCIA_H
    box(m, cell, mat, rect(s0 + 2.0, s1 - 2.0, -1.0, 9.0), f0, f1)
    box(m, cell, mat, rect(s0, s1, -1.0, 16.0), f1, f1 + 6.0)
    box(m, cell, mat, rect(s0, s1, -1.0, 21.0), f1 + 6.0, f1 + 11.0)
    if awning:
        stripe, n = awning.endswith("*"), max(4, round((b - a) / 32.0))
        (o0, z0), (o1, z1), drop = (8.0, top - 2.0), (115.0, top - 34.0), 18.0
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
    return (a, b, z, top), (s0 + 8.0, s1 - 8.0, f0 + 4.0, f1 - 4.0, 9.6)


if __name__ == "__main__":        # self-check: every trade has names, every kind one trade, choices are stable
    from build_area import h01
    assert all(names and w > 0 for _, w, names in TRADES.values())
    assert sum(len(k) for k, _, _ in TRADES.values()) == len(KINDS)
    assert choose(h01, (1, 2), [("pub", 0, 0)], (100, 0))[1] in TRADES["pub"][2]
    first = choose(h01, (1, 2), [], (0, 0))
    assert choose(h01, (1, 2), [], (0, 0), [(first[1], 0, 0)])[1] != first[1]
    assert choose(h01, (1, 2), [], (0, 0)) == choose(h01, (1, 2), [], (0, 0))
    print("shopfronts ok")
