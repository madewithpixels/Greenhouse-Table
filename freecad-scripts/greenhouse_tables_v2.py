"""Greenhouse work tables v2: real profile sections + hardware, built in FreeCAD.

Paste/run in FreeCAD (or send through the FreeCAD MCP). Reads sizes from the
"Params" spreadsheet in the "GreenhouseTables" document (creates it if missing),
rebuilds every object, and prints the hardware/BOM count.

Profile sections come from the supplier's DXF files (aluminium-profile.co.uk),
downloaded to /tmp/ghtables and parsed with the small reader below (no FreeCAD
import dialogs). Hardware shapes are simplified stand-ins sized from catalogue
data: no supplier CAD exists for them.
"""
import math, os, urllib.request
import FreeCAD as App
import Part

V = App.Vector

DEFAULTS = [
    ("room_len", 4267, "room internal length (14 ft), along the long walls"),
    ("room_w", 3048, "room internal width (10 ft)"),
    ("wall_gap", 75, "gap between a table at rest and its wall (room for end stops)"),
    ("table_len", 3050, "table length along the wall"),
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
    ("door_w", 760, "door width (on the long wall at Y = room_w, far end)"),
    ("post_len_set", 1500, "post length override (0 = auto from deck_top_max)"),
]

DXF = {
    45: ("p45.dxf", "https://www.aluminium-profile.co.uk/wp-content/uploads/downloadfiles/DXF_Files/ALUMINIUM%20PROFILE/10mm%20Slot/45x45L_KJN992425.dxf"),
    30: ("p30.dxf", "https://www.aluminium-profile.co.uk/wp-content/uploads/downloadfiles/DXF_Files/ALUMINIUM%20PROFILE/8mm%20Slot/30X30_KJN990720.dxf"),
}
CACHE = "/tmp/ghtables"


# ------------------------------------------------------------------ DXF reader
def _pairs(text):
    lines = text.splitlines()
    for i in range(0, len(lines) - 1, 2):
        yield lines[i].strip(), lines[i + 1].strip()


def dxf_edges(path):
    """LINE, ARC, CIRCLE, LWPOLYLINE (with bulges) from the ENTITIES section."""
    text = open(path, "r", errors="ignore").read()
    ents, cur, in_ent = [], None, False
    for code, val in _pairs(text):
        if code == "2" and val == "ENTITIES":
            in_ent = True
            continue
        if not in_ent:
            continue
        if code == "0":
            if cur:
                ents.append(cur)
            if val == "ENDSEC":
                break
            cur = {"type": val, "x": [], "y": [], "b": []}
            continue
        if cur is None:
            continue
        try:
            f = float(val)
        except ValueError:
            continue
        if cur["type"] == "LWPOLYLINE":
            if code == "10":
                cur["x"].append(f); cur["b"].append(0.0)
            elif code == "20":
                cur["y"].append(f)
            elif code == "42":
                cur["b"][-1] = f
            elif code == "70":
                cur["closed"] = int(f) & 1
        else:
            cur[code] = f
    edges = []

    def bulge_edge(p1, p2, b):
        if abs(b) < 1e-9 or (p1 - p2).Length < 1e-9:
            return Part.LineSegment(p1, p2).toShape()
        chord = p2 - p1
        mid = (p1 + p2) * 0.5
        sagitta = b * chord.Length / 2.0
        n = V(-chord.y, chord.x, 0); n.normalize()
        pm = mid - n * sagitta
        return Part.Arc(p1, pm, p2).toShape()

    for e in ents:
        t = e["type"]
        try:
            if t == "LINE":
                p1, p2 = V(e["10"], e["20"], 0), V(e["11"], e["21"], 0)
                if (p1 - p2).Length > 1e-6:
                    edges.append(Part.LineSegment(p1, p2).toShape())
            elif t == "CIRCLE":
                edges.append(Part.Circle(V(e["10"], e["20"], 0), V(0, 0, 1), e["40"]).toShape())
            elif t == "ARC":
                c = Part.Circle(V(e["10"], e["20"], 0), V(0, 0, 1), e["40"])
                a1, a2 = math.radians(e["50"]), math.radians(e["51"])
                if a2 <= a1:
                    a2 += 2 * math.pi
                edges.append(Part.ArcOfCircle(c, a1, a2).toShape())
            elif t == "LWPOLYLINE":
                pts = [V(x, y, 0) for x, y in zip(e["x"], e["y"])]
                n = len(pts)
                segs = n if e.get("closed") else n - 1
                for i in range(segs):
                    edges.append(bulge_edge(pts[i], pts[(i + 1) % n], e["b"][i]))
        except Exception:
            pass
    return edges


def profile_face(size):
    """Real section from the supplier DXF, centred on the origin. Falls back to a
    generic T-slot section if the DXF can't be read."""
    name, url = DXF[size]
    path = os.path.join(CACHE, name)
    try:
        if not os.path.exists(path):
            os.makedirs(CACHE, exist_ok=True)
            data = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read()
            open(path, "wb").write(data)
        edges = dxf_edges(path)
        wires = [Part.Wire(es) for es in Part.sortEdges(edges)]
        closed = [w for w in wires if w.isClosed()]
        closed.sort(key=lambda w: w.BoundBox.DiagonalLength, reverse=True)
        outer = closed[0]
        ob = outer.BoundBox
        # the section is the largest closed loop about `size` across; keep loops inside it
        if not (0.8 * size < ob.XLength < 1.25 * size):
            # drawing frame or dimensions present: pick the loop closest to the size
            closed.sort(key=lambda w: abs(w.BoundBox.XLength - size))
            outer = closed[0]; ob = outer.BoundBox
        inner = [w for w in closed if w is not outer and ob.isInside(w.BoundBox)]
        face = Part.makeFace([outer] + inner, "Part::FaceMakerBullseye")
        c = ob.Center
        face.translate(V(-c.x, -c.y, 0))
        if abs(face.BoundBox.XLength - size) > 1.5:
            raise ValueError(f"section is {face.BoundBox.XLength:.1f} mm, expected {size}")
        return face, "supplier DXF"
    except Exception as e:
        print(f"profile {size}: DXF not usable ({e}); using generic section")
        return generic_face(size), "generic"


def generic_face(s):
    slot = 10.0 if s >= 40 else 8.0
    sq = Part.makePlane(s, s, V(-s / 2, -s / 2, 0))
    cut = None
    for ang in (0, 90, 180, 270):
        b = Part.makeBox(slot, s * 0.25, 1, V(-slot / 2, s / 2 - s * 0.25, -0.5))
        b.rotate(V(0, 0, 0), V(0, 0, 1), ang)
        cut = b if cut is None else cut.fuse(b)
    bore = Part.makeCylinder(s * 0.12, 1, V(0, 0, -0.5))
    return sq.cut(cut).cut(bore)


# ------------------------------------------------------------------ hardware shapes
def bracket_shape(s=45):
    """Die-cast angle bracket stand-in: legs s-2 long, width s-5, 5 mm thick, gusset.
    Local frame: corner at origin, leg 1 on the z=0 plane along +X, leg 2 on the
    x=0 plane along +Z, centred on Y."""
    L, W, T = s - 2.0, s - 5.0, 5.0
    a = Part.makeBox(L, W, T, V(0, -W / 2, 0))
    b = Part.makeBox(T, W, L, V(0, -W / 2, 0))
    tri = Part.makePolygon([V(T, -2.5, T), V(L - 4, -2.5, T), V(T, -2.5, L - 4), V(T, -2.5, T)])
    g = Part.Face(tri).extrude(V(0, 5, 0))
    return a.fuse(b).fuse(g).removeSplitter()


def wheel_shape(d):
    """Slot support wheel stand-in, rolling along Y: tyre + hub."""
    r = d / 2.0
    tyre = Part.makeCylinder(r, 16, V(-8, 0, 0), V(1, 0, 0))
    hub = Part.makeCylinder(r * 0.45, 26, V(-13, 0, 0), V(1, 0, 0))
    return tyre.fuse(hub)


def castor_shape(h):
    plate = Part.makeBox(80, 99, 4, V(-40, -49.5, h - 4))
    fork = Part.makeBox(40, 30, h * 0.45, V(-20, -15, h * 0.55 - 4))
    wheel = Part.makeCylinder(h * 0.4, 30, V(-15, 0, h * 0.4), V(1, 0, 0))
    return plate.fuse(fork).fuse(wheel)


def foot_shape(h):
    pad = Part.makeCylinder(20, 8, V(0, 0, 0))
    stem = Part.makeCylinder(5, h - 8, V(0, 0, 8))
    return pad.fuse(stem)


def frame(n_surface, n_face):
    """Rotation whose local Z = n_surface, local X = n_face."""
    z = V(*n_surface); x = V(*n_face)
    y = z.cross(x)
    m = App.Matrix(x.x, y.x, z.x, 0, x.y, y.y, z.y, 0, x.z, y.z, z.z, 0, 0, 0, 0, 1)
    return App.Placement(m).Rotation


# ------------------------------------------------------------------ geometry
def derived(p):
    d = {}
    P = p["prof"]
    d["travel_flush"] = p["room_w"] - 2 * p["wall_gap"] - 2 * p["table_depth"]
    d["base_z"] = (p["rail_foot_h"] + P + p["rail_wheel_h"]) if p["use_rails"] else p["castor_h"]
    d["top_z"] = p["deck_top"] - p["deck_t"] - P
    top_z_max = p["deck_top_max"] - p["deck_t"] - P
    d["post_len"] = int(math.ceil((top_z_max + P - (d["base_z"] + P)) / 50.0) * 50)
    d["deck_top_min"] = d["base_z"] + P + p["deck_t"] + P
    d["deck_top_max_real"] = d["base_z"] + P + d["post_len"] + p["deck_t"]
    d["x0"] = p["wall_gap"]
    d["door_end_clear"] = p["room_len"] - p["wall_gap"] - p["table_len"]
    if p.get("post_len_set", 0) > 0:
        d["post_len"] = int(p["post_len_set"])
        d["deck_top_max_real"] = d["base_z"] + P + d["post_len"] + p["deck_t"]
    return d


def build(doc, p):
    d = derived(p)
    P, L, D = p["prof"], p["table_len"], p["table_depth"]
    n, nt = int(p["n_cross"]), int(p["n_top_cross"])
    xs = [i * (L - P) / (n - 1) for i in range(n)]
    xt = [i * (L - P) / (nt - 1) for i in range(nt)]
    zb, zt, x0 = d["base_z"], d["top_z"], d["x0"]

    face45, src45 = profile_face(45)
    face30, src30 = profile_face(30)
    br_shape = bracket_shape(45)
    groups, bom_prof, bom_hw = {}, [], {}

    def group(name, parent=None):
        if name not in groups:
            g = doc.addObject("App::DocumentObjectGroup", name.replace(" ", "_"))
            g.Label = name
            if parent:
                group(parent).addObject(g)
            groups[name] = g
        return groups[name]

    def feature(label, grp, shape, color, transp=0):
        o = doc.addObject("Part::Feature", "Part")
        o.Label = label
        o.Shape = shape
        try:
            o.ViewObject.ShapeColor = color
            o.ViewObject.Transparency = transp
        except Exception:
            pass
        group(grp).addObject(o)
        return o

    def hw(item, qty=1):
        bom_hw[item] = bom_hw.get(item, 0) + qty

    def profile(label, grp, size, length, axis, pos):
        """pos = min corner of the member's bounding box (world)."""
        f = face45 if size == 45 else face30
        sh = f.extrude(V(0, 0, length))
        h = size / 2.0
        if axis == "z":
            pl = App.Placement(V(pos[0] + h, pos[1] + h, pos[2]), App.Rotation())
        elif axis == "x":
            pl = App.Placement(V(pos[0], pos[1] + h, pos[2] + h), App.Rotation(V(0, 1, 0), 90))
        else:
            pl = App.Placement(V(pos[0] + h, pos[1], pos[2] + h), App.Rotation(V(1, 0, 0), -90))
        sh.Placement = pl
        color = (0.78, 0.8, 0.83) if size == 45 else (0.55, 0.6, 0.65)
        feature(f"{label} {round(length)}", grp, sh, color)
        bom_prof.append(("45x45L" if size == 45 else "30x30", label, round(length)))

    def cap(grp, pt, axis):
        s = 45.0
        if axis == "z":
            b = Part.makeBox(s, s, 4, V(pt[0] - s / 2, pt[1] - s / 2, pt[2]))
        elif axis == "x":
            b = Part.makeBox(4, s, s, V(pt[0], pt[1] - s / 2, pt[2] - s / 2))
        else:
            b = Part.makeBox(s, 4, s, V(pt[0] - s / 2, pt[1], pt[2] - s / 2))
        feature("end cap", grp, b, (0.15, 0.15, 0.15))
        hw("end cap 45x45 (KJN502674)")

    def bracket(grp, corner, n_surface, n_face, item="bracket 45x45 with fixings (KJN523561)"):
        sh = br_shape.copy()
        sh.Placement = App.Placement(V(*corner), frame(n_surface, n_face))
        feature("angle bracket", grp, sh, (0.25, 0.27, 0.3))
        hw(item)

    for t, pull in (("A", p["pull_out_A"]), ("B", p["pull_out_B"])):
        g = f"Table {t}"
        gh = f"Table {t} hardware"
        group(g); group(gh, g)
        sy = 1 if t == "A" else -1
        y_wall = p["wall_gap"] + pull if t == "A" else p["room_w"] - p["wall_gap"] - pull

        def W(x, y, z):          # local table point -> world
            return (x0 + x, y_wall + sy * y, z)

        def box_y(yl, size):      # min-corner world y for a member spanning local yl..yl+size
            return y_wall + yl if t == "A" else y_wall - yl - size

        def dy(v):                # local direction -> world
            return (v[0], sy * v[1], v[2])

        # base frame
        for yl in (0, D - P):
            profile("base long rail", g, 45, L, "x", (x0, box_y(yl, P), zb))
            cap(gh, W(-4, yl + P / 2, zb + P / 2), "x"); cap(gh, W(L, yl + P / 2, zb + P / 2), "x")
        for i, x in enumerate(xs):
            profile("base cross", g, 45, D - 2 * P, "y", (x0 + x, box_y(P, D - 2 * P), zb))
            side = (x + P, 1) if i < n - 1 else (x, -1)
            for yl, ny in ((P, 1), (D - P, -1)):
                bracket(gh, W(side[0], yl, zb + P / 2), dy((0, ny, 0)), (side[1], 0, 0))
        # posts: 2 brackets each to the base
        for i, x in enumerate(xs):
            for yl, ny in ((0, 1), (D - P, -1)):
                profile("post", g, 45, d["post_len"], "z", (x0 + x, box_y(yl, P), zb + P))
                cap(gh, W(x + P / 2, yl + P / 2, zb + P + d["post_len"]), "z")
                side = (x + P, 1) if i < n - 1 else (x, -1)
                bracket(gh, W(side[0], yl + P / 2, zb + P), (0, 0, 1), (side[1], 0, 0))
                face_y = P if ny == 1 else D - P
                bracket(gh, W(x + P / 2, face_y, zb + P), (0, 0, 1), dy((0, ny, 0)))
                # height adjustment: shelf bracket under the top rail + clamp bolt + stop
                bracket(gh, W(x + P / 2, face_y, zt), (0, 0, -1), dy((0, ny, 0)))
                hw("M8 T-bolt + flange nut, rail-to-post clamp (KJN T-bolt)", 2)
                hw("M8 T-nut 10 slot (KJN530287), height stop", 1)
                hw("M8 bolt + washer for height stop (ESTIMATE)", 1)
        # top frame
        for yl in (P, D - 2 * P):
            profile("top long rail", g, 45, L, "x", (x0, box_y(yl, P), zt))
            cap(gh, W(-4, yl + P / 2, zt + P / 2), "x"); cap(gh, W(L, yl + P / 2, zt + P / 2), "x")
        for i, x in enumerate(xt):
            profile("top cross", g, 45, D - 4 * P, "y", (x0 + x, box_y(2 * P, D - 4 * P), zt))
            side = (x + P, 1) if i < nt - 1 else (x, -1)
            for yl, ny in ((2 * P, 1), (D - 2 * P, -1)):
                bracket(gh, W(side[0], yl, zt + P / 2), dy((0, ny, 0)), (side[1], 0, 0))
        # deck + lip
        dz = zt + P
        deck = Part.makeBox(L, D - 2 * P, p["deck_t"], V(x0, box_y(P, D - 2 * P), dz))
        feature("deck (ply + liner)", g, deck, (0.8, 0.65, 0.4))
        Lp = p["lip"]; lz = dz + p["deck_t"]
        for yl in (P, D - P - Lp):
            profile("lip long", g, 30, L, "x", (x0, box_y(yl, Lp), lz))
        for x in (0, L - Lp):
            profile("lip end", g, 30, D - 2 * P - 2 * Lp, "y", (x0 + x, box_y(P + Lp, D - 2 * P - 2 * Lp), lz))
        hw("lip corner connector 30x30 (choose at order)", 4)
        # bags
        pitch = L / 4.0
        for frac, off in ((0.3, 0.25), (0.7, 0.75)):
            for i in range(4):
                c = Part.makeCylinder(150, 280, V(*W(pitch * (i + off), P + (D - 2 * P) * frac, lz)))
                feature("20 L grow bag", g, c, (0.12, 0.12, 0.12))
        # running gear
        for x in xs:
            for yl in (0, D - P):
                if p["use_rails"]:
                    r = p["rail_wheel_h"] / 2.0
                    w = wheel_shape(p["rail_wheel_h"])
                    w.translate(V(*W(x + P / 2, yl + P / 2, zb - r)))
                    feature("support wheel (KJN218940)", gh, w, (0.1, 0.1, 0.1))
                    hw("support wheel 10 slot (KJN218940)"); hw("install pack (KJN218940A)")
                else:
                    c = castor_shape(p["castor_h"]); c.translate(V(*W(x + P / 2, yl + P / 2, 0)))
                    feature("castor 125 braked (KJN259791)", gh, c, (0.1, 0.1, 0.1))
                    hw("castor 125 braked swivel (KJN259791)")

    # floor rails
    if p["use_rails"]:
        g = "Floor rails"; group(g)
        rl = min(p["room_w"] - 20, 2990)          # stay under 3 m (supplier long-length charge)
        y0 = (p["room_w"] - rl) / 2.0; y1 = y0 + rl
        zr = p["rail_foot_h"]
        for x in xs:
            profile("floor rail", g, 45, rl, "y", (x0 + x, y0, zr))
            cap(g, (x0 + x + P / 2, y0 - 4, zr + P / 2), "y"); cap(g, (x0 + x + P / 2, y1, zr + P / 2), "y")
            for fy in (y0 + 150, y0 + rl / 3, y0 + 2 * rl / 3, y1 - 150):
                f = foot_shape(zr); f.translate(V(x0 + x + P / 2, fy, 0))
                feature("levelling foot", g, f, (0.2, 0.2, 0.2)); hw("levelling foot M10 (ESTIMATE)")
            # end stops: bracket on rail top, upright leg where each table rests
            bracket(g, (x0 + x + P / 2, p["wall_gap"], zr + P), (0, 0, 1), (0, -1, 0))
            bracket(g, (x0 + x + P / 2, p["room_w"] - p["wall_gap"], zr + P), (0, 0, 1), (0, 1, 0))
        for i in range(n - 1):
            gap = xs[i + 1] - xs[i] - P
            for yy, ny in ((y0, 1), (y1 - P, -1)):
                profile("rail tie", g, 45, gap, "x", (x0 + xs[i] + P, yy, zr))
                face_y = yy + P if ny == 1 else yy
                bracket(g, (x0 + xs[i] + P, face_y, zr + P / 2), (0, ny, 0), (1, 0, 0))
                bracket(g, (x0 + xs[i + 1], face_y, zr + P / 2), (0, ny, 0), (-1, 0, 0))

    # room
    g = "Room"; group(g)
    feature("floor", g, Part.makeBox(p["room_len"], p["room_w"], 2, V(0, 0, -2)), (0.55, 0.4, 0.25), 50)
    dw = p["door_w"]
    feature("door", g, Part.makeBox(dw, 40, 1980, V(p["room_len"] - dw - 40, p["room_w"], 0)), (0.3, 0.5, 0.8), 60)
    return d, bom_prof, bom_hw, (src45, src30)


def run():
    doc = None
    for dd in App.listDocuments().values():
        if dd.Name.startswith("GreenhouseTables"):
            doc = dd
            break
    if doc is None:
        doc = App.newDocument("GreenhouseTables")
    App.setActiveDocument(doc.Name)
    sheet = doc.getObject("Params")
    if sheet is None:
        sheet = doc.addObject("Spreadsheet::Sheet", "Params")
        sheet.set("A1", "parameter"); sheet.set("B1", "value"); sheet.set("C1", "note")
    names = []
    for r in range(2, 60):
        try:
            names.append(sheet.getContents(f"A{r}"))
        except Exception:
            names.append("")
    for k, v, note in DEFAULTS:
        if k not in names:
            r = names.index("") + 2 if "" in names else len(names) + 2
            sheet.set(f"A{r}", k); sheet.set(f"B{r}", str(v)); sheet.set(f"C{r}", note)
            sheet.setAlias(f"B{r}", k)
            names[r - 2] = k
    doc.recompute()
    p = {}
    for k, v, _ in DEFAULTS:
        try:
            p[k] = float(sheet.get(k))
        except Exception:
            p[k] = v
    for k in ("n_cross", "n_top_cross", "use_rails"):
        p[k] = int(p[k])
    if p["wall_gap"] < 50:
        print("warning: wall_gap under 50 mm leaves no room for the end stops")
    for o in list(doc.Objects):
        if o.Name != "Params" and doc.getObject(o.Name) is not None:
            doc.removeObject(o.Name)
    d, bom_prof, bom_hw, src = build(doc, p)
    doc.recompute()
    try:
        import FreeCADGui as Gui
        Gui.activeDocument().activeView().viewIsometric()
        Gui.SendMsgToActiveView("ViewFit")
    except Exception:
        pass
    cut = {}
    for prof, label, length in bom_prof:
        cut[(prof, label, length)] = cut.get((prof, label, length), 0) + 1
    print("sections:", src)
    print("derived:", {k: d[k] for k in ("post_len", "deck_top_min", "deck_top_max_real", "travel_flush", "door_end_clear")})
    for k, q in sorted(cut.items()):
        print("CUT", q, "x", k)
    for k, q in sorted(bom_hw.items()):
        print("HW ", q, "x", k)
    print(len(doc.Objects), "objects")
    return doc


if __name__ == "__main__" or True:
    run()
