"""Greenhouse work tables: parametric model, cut list and costing.

Run inside FreeCAD (Macro > Macros... > Execute, or paste into the Python console):
    builds/rebuilds the 3D model from the "Params" spreadsheet (created on first run),
    and writes cutlist_<variant>.csv next to the saved document (or the macro).
    Edit a value in Params, then run the macro again to rebuild.

Run with plain Python (python3 greenhouse_tables.py):
    prints the cut list and costs for both variants (castors and floor rails).

Coordinates: X along the long walls (room length), Y across the room, Z up. mm.
Table A sits against the wall at Y=0, table B against the wall at Y=room_w.
"""
import csv
import math
import os

# ---------------------------------------------------------------- parameters
DEFAULTS = [
    # name, value, note
    ("room_len", 4267, "room internal length (14 ft), along the long walls"),
    ("room_w", 3048, "room internal width (10 ft)"),
    ("wall_gap", 50, "gap between a table at rest and its wall"),
    ("table_len", 3050, "table length along the wall (2440 + 2 ft)"),
    ("table_depth", 1000, "table depth from wall into the room"),
    ("prof", 45, "main profile size (45x45L, 10 mm slot)"),
    ("lip", 30, "lip profile size (30x30, 8 mm slot)"),
    ("deck_t", 18, "deck board thickness"),
    ("deck_top", 750, "current height of the deck surface above floor"),
    ("deck_top_max", 900, "highest deck setting wanted (sets post length)"),
    ("n_cross", 3, "base cross members = post pairs = floor rails"),
    ("n_top_cross", 4, "top frame cross members (deck supports)"),
    ("castor_h", 155, "castor height (KJN259791 125 mm braked swivel)"),
    ("rail_foot_h", 30, "levelling foot height under floor rails"),
    ("rail_wheel_h", 45, "rail wheel height below base frame (check on delivery)"),
    ("use_rails", 1, "1 = floor rails, 0 = castors"),
    ("pull_out_A", 0, "how far table A is pulled out from its wall (model only)"),
    ("pull_out_B", 0, "how far table B is pulled out from its wall (model only)"),
]

PRICES = {  # GBP ex VAT, from aluminium-profile.co.uk product pages, Dec 2026
    "45x45L per m": 14.30,
    "30x30 per m": 9.00,
    "cut": 0.99,
    "bracket 45x45 with fixings (KJN523561)": 3.63,
    "end cap 45x45 (KJN502674)": 0.99,
    "castor 125 braked swivel (KJN259791)": 13.44,
    "support wheel 10 slot (KJN218940)": 10.82,
    "install pack for support wheel (KJN218940A)": 0.94,
    "M8 T-nut 10 slot (KJN530287)": 0.36,
    # estimates, not supplier-confirmed
    "levelling foot (ESTIMATE)": 6.00,
    "M8 bolt + washer for height lock (ESTIMATE)": 0.40,
    "exterior ply 2440x1220x18 (ESTIMATE, merchant)": 50.00,
    "PVC liner 0.5 mm, per table (ESTIMATE)": 30.00,
    "25 L tank, outlet, hose (ESTIMATE)": 30.00,
}


def derived(p):
    d = {}
    P = p["prof"]
    d["travel_flush"] = p["room_w"] - 2 * p["wall_gap"] - 2 * p["table_depth"]
    d["base_z"] = (p["rail_foot_h"] + P + p["rail_wheel_h"]) if p["use_rails"] else p["castor_h"]
    d["top_z"] = p["deck_top"] - p["deck_t"] - P            # underside of top frame
    top_z_max = p["deck_top_max"] - p["deck_t"] - P
    d["post_len"] = int(math.ceil((top_z_max + P - (d["base_z"] + P)) / 50.0) * 50)
    d["deck_top_min"] = d["base_z"] + P + p["deck_t"] + P
    d["deck_top_max_real"] = d["base_z"] + P + d["post_len"] + p["deck_t"]
    d["x0"] = p["wall_gap"]  # tables pushed to the end wall away from the door
    d["door_end_clear"] = p["room_len"] - p["wall_gap"] - p["table_len"]
    return d


# ---------------------------------------------------------------- parts list
def parts(p):
    """Return (profile_parts, other_parts).
    profile_parts: list of dicts: table, name, profile, length, axis, pos(x,y,z) of min corner.
    other_parts: list of (item, qty)."""
    d = derived(p)
    P, L, D = p["prof"], p["table_len"], p["table_depth"]
    n, nt = int(p["n_cross"]), int(p["n_top_cross"])
    xs = [i * (L - P) / (n - 1) for i in range(n)]
    xt = [i * (L - P) / (nt - 1) for i in range(nt)]
    prof_parts, other = [], {}

    def add(item, q):
        other[item] = other.get(item, 0) + q

    for t, pull in (("A", p["pull_out_A"]), ("B", p["pull_out_B"])):
        # local y -> room y: table A grows from its wall, table B is mirrored
        def Y(y_local, size):
            if t == "A":
                return p["wall_gap"] + pull + y_local
            return p["room_w"] - p["wall_gap"] - pull - y_local - size

        x0, zb, zt = d["x0"], d["base_z"], d["top_z"]

        def pp(name, prof, length, axis, x, yl, z, ysize):
            prof_parts.append(dict(table=t, name=name, profile=prof, length=round(length),
                                   axis=axis, pos=(x0 + x, Y(yl, ysize), z)))

        # base frame
        for yl in (0, D - P):
            pp("base long rail", "45x45L", L, "x", 0, yl, zb, P)
        for x in xs:
            pp("base cross", "45x45L", D - 2 * P, "y", x, P, zb, D - 2 * P)
        # posts on the long rails, over each cross member
        for x in xs:
            for yl in (0, D - P):
                pp("post", "45x45L", d["post_len"], "z", x, yl, zb + P, P)
        # top frame (inboard of posts, slides up/down on them)
        for yl in (P, D - 2 * P):
            pp("top long rail", "45x45L", L, "x", 0, yl, zt, P)
        for x in xt:
            pp("top cross", "45x45L", D - 4 * P, "y", x, 2 * P, zt, D - 4 * P)
        # lip around the deck (30x30)
        lz = zt + P + p["deck_t"]
        Lp = p["lip"]
        for yl in (P, D - P - Lp):
            pp("lip long", "30x30", L, "x", 0, yl, lz, Lp)
        for x in (0, L - Lp):
            pp("lip end", "30x30", D - 2 * P - 2 * Lp, "y", x, P + Lp, lz, D - 2 * P - 2 * Lp)

        # brackets: base cross ends, posts to base (2 each), top cross ends, top rail to posts (2 each)
        add("bracket 45x45 with fixings (KJN523561)", 2 * n + 2 * (2 * n) + 2 * nt + 2 * (2 * n))
        add("end cap 45x45 (KJN502674)", 2 * n + 4 + 4)   # post tops, base rail ends, top rail ends
        add("M8 T-nut 10 slot (KJN530287)", 2 * n)         # height-lock stop under each post bracket
        add("M8 bolt + washer for height lock (ESTIMATE)", 2 * n)
        add("exterior ply 2440x1220x18 (ESTIMATE, merchant)", 1 if (L <= 2440 and D - 2 * P <= 1220) else 2)
        add("PVC liner 0.5 mm, per table (ESTIMATE)", 1)
        add("25 L tank, outlet, hose (ESTIMATE)", 1)
        if p["use_rails"]:
            add("support wheel 10 slot (KJN218940)", 2 * n)
            add("install pack for support wheel (KJN218940A)", 2 * n)
        else:
            add("castor 125 braked swivel (KJN259791)", 2 * n)

    if p["use_rails"]:
        rail_len = p["room_w"] - 2 * p["wall_gap"]
        x0 = d["x0"]
        for x in xs:
            prof_parts.append(dict(table="floor", name="floor rail", profile="45x45L",
                                   length=round(rail_len), axis="y",
                                   pos=(x0 + x, p["wall_gap"], p["rail_foot_h"])))
        gap = xs[1] - xs[0] - P
        for i in range(n - 1):
            for y in (p["wall_gap"], p["wall_gap"] + rail_len - P):
                prof_parts.append(dict(table="floor", name="rail tie", profile="45x45L",
                                       length=round(gap), axis="x",
                                       pos=(x0 + xs[i] + P, y, p["rail_foot_h"])))
        add("bracket 45x45 with fixings (KJN523561)", 2 * 2 * (n - 1) + 2 * n)  # ties + end stops
        add("levelling foot (ESTIMATE)", 4 * n)
        add("end cap 45x45 (KJN502674)", 2 * n)
    return prof_parts, other


def cutlist(prof_parts):
    rows = {}
    for q in prof_parts:
        k = (q["profile"], q["length"], q["name"])
        rows[k] = rows.get(k, 0) + 1
    return sorted(((k[0], k[2], k[1], v) for k, v in rows.items()), key=lambda r: (r[0], -r[2]))


def costing(p):
    prof_parts, other = parts(p)
    lines = []
    for prof, name, length, qty in cutlist(prof_parts):
        rate = PRICES["45x45L per m"] if prof == "45x45L" else PRICES["30x30 per m"]
        cost = qty * (length / 1000.0 * rate + PRICES["cut"])
        lines.append((f"{prof} {name} @ {length} mm", qty, cost))
    for item, qty in other.items():
        lines.append((item, qty, qty * PRICES[item]))
    return lines


def report(p):
    d = derived(p)
    out = []
    lines = costing(p)
    total = sum(c for _, _, c in lines)
    supplier = sum(c for i, _, c in lines if "ESTIMATE" not in i)
    out.append(f"Variant: {'floor rails' if p['use_rails'] else 'castors'}")
    out.append(f"  post length {d['post_len']} mm, deck height range {d['deck_top_min']}-{d['deck_top_max_real']} mm, "
               f"travel to flush {d['travel_flush']} mm, clear floor at door end {d['door_end_clear']} mm")
    for item, qty, cost in lines:
        out.append(f"  {qty:3d} x {item:<60s} £{cost:8.2f}")
    m45 = sum(q['length'] for q in parts(p)[0] if q['profile'] == '45x45L') / 1000
    m30 = sum(q['length'] for q in parts(p)[0] if q['profile'] == '30x30') / 1000
    out.append(f"  profile: 45x45L {m45:.1f} m, 30x30 {m30:.1f} m")
    out.append(f"  supplier items £{supplier:.2f} ex VAT (£{supplier*1.2:.2f} inc VAT); "
               f"with estimates £{total:.2f} ex VAT")
    return "\n".join(out)


def write_csv(p, path):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["item", "qty", "cost_gbp_ex_vat"])
        for item, qty, cost in costing(p):
            w.writerow([item, qty, f"{cost:.2f}"])


# ---------------------------------------------------------------- FreeCAD
def run_freecad():
    import FreeCAD as App
    import Part

    # only ever touch our own document, never whatever else is open
    doc = None
    for dd in App.listDocuments().values():
        if dd.Name.startswith("GreenhouseTables") or dd.getObject("Params") is not None and dd.getObject("Params").Label == "Params" and dd.Label.startswith("GreenhouseTables"):
            doc = dd
            break
    if doc is None:
        doc = App.newDocument("GreenhouseTables")
    App.setActiveDocument(doc.Name)
    sheet = doc.getObject("Params")
    if sheet is None:
        sheet = doc.addObject("Spreadsheet::Sheet", "Params")
        sheet.set("A1", "parameter"); sheet.set("B1", "value"); sheet.set("C1", "note")
        for i, (k, v, note) in enumerate(DEFAULTS, start=2):
            sheet.set(f"A{i}", k); sheet.set(f"B{i}", str(v)); sheet.set(f"C{i}", note)
            sheet.setAlias(f"B{i}", k)
        doc.recompute()
    p = {}
    for k, v, _ in DEFAULTS:
        try:
            p[k] = float(sheet.get(k))
        except Exception:
            p[k] = v
    for k in ("n_cross", "n_top_cross", "use_rails"):
        p[k] = int(p[k])

    # clear previous geometry
    for o in list(doc.Objects):
        if o.Name != "Params":
            doc.removeObject(o.Name)

    groups = {}

    def group(name):
        if name not in groups:
            groups[name] = doc.addObject("App::DocumentObjectGroup", name)
        return groups[name]

    def box(label, grp, size, pos, color):
        o = doc.addObject("Part::Box", "Part")
        o.Label = label
        o.Length, o.Width, o.Height = size
        o.Placement.Base = App.Vector(*pos)
        try:
            o.ViewObject.ShapeColor = color
        except Exception:
            pass
        group(grp).addObject(o)
        return o

    prof_parts, _ = parts(p)
    for q in prof_parts:
        s = 45 if q["profile"] == "45x45L" else 30
        size = {"x": (q["length"], s, s), "y": (s, q["length"], s), "z": (s, s, q["length"])}[q["axis"]]
        color = (0.75, 0.77, 0.8) if q["profile"] == "45x45L" else (0.55, 0.6, 0.65)
        box(f"{q['table']} {q['name']} {q['length']}", f"Table_{q['table']}", size, q["pos"], color)

    # decks, bags, tanks (visual only)
    d = derived(p)
    P, L, D = p["prof"], p["table_len"], p["table_depth"]
    for t, pull in (("A", p["pull_out_A"]), ("B", p["pull_out_B"])):
        if t == "A":
            y0 = p["wall_gap"] + pull + P
        else:
            y0 = p["room_w"] - p["wall_gap"] - pull - D + P
        z = d["top_z"] + P
        box(f"{t} deck", f"Table_{t}", (L, D - 2 * P, p["deck_t"]), (d["x0"], y0, z), (0.8, 0.65, 0.4))
        # 8 bags: two staggered lines of 4
        r, h = 150, 280
        pitch = L / 4.0
        for row, frac, off in ((0, 0.3, 0.25), (1, 0.7, 0.75)):
            for i in range(4):
                cx = d["x0"] + pitch * (i + off)
                cy = y0 + (D - 2 * P) * frac
                c = doc.addObject("Part::Cylinder", "Bag")
                c.Label = f"{t} bag"
                c.Radius, c.Height = r, h
                c.Placement.Base = App.Vector(cx, cy, z + p["deck_t"])
                try:
                    c.ViewObject.ShapeColor = (0.15, 0.15, 0.15)
                except Exception:
                    pass
                group(f"Table_{t}").addObject(c)
    # room outline (floor and walls as thin boxes)
    box("floor", "Room", (p["room_len"], p["room_w"], 1), (0, 0, -1), (0.55, 0.4, 0.25))
    try:
        for o in group("Room").Group:
            o.ViewObject.Transparency = 60
    except Exception:
        pass

    doc.recompute()
    try:
        here = os.path.dirname(os.path.abspath(__file__))
    except NameError:
        here = os.path.expanduser("~")
    folder = os.path.dirname(doc.FileName) if doc.FileName else here
    variant = "rails" if p["use_rails"] else "castors"
    try:
        write_csv(p, os.path.join(folder, f"cutlist_{variant}.csv"))
    except Exception as e:
        App.Console.PrintWarning(f"could not write cut list: {e}\n")
    App.Console.PrintMessage(report(p) + "\n")
    try:
        import FreeCADGui as Gui
        Gui.SendMsgToActiveView("ViewFit")
        Gui.activeDocument().activeView().viewIsometric()
    except Exception:
        pass


def default_params(**over):
    p = {k: v for k, v, _ in DEFAULTS}
    p.update(over)
    return p


if __name__ == "__main__":
    try:
        import FreeCAD  # noqa: F401
        IN_FREECAD = True
    except ImportError:
        IN_FREECAD = False
    if IN_FREECAD:
        run_freecad()
    else:
        for rails in (0, 1):
            print(report(default_params(use_rails=rails)))
            print()
else:
    # executed as a FreeCAD macro (FreeCAD runs macros with __name__ == "__main__" too,
    # but guard anyway for exec/import from the console)
    pass
