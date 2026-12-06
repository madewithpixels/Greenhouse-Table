"""Crank lift add-on for greenhouse_tables_v2.py (run v2 first, in the same FreeCAD session).

Per table: steel m2 20x20 rack on one x-face of each of the 6 posts, steel z15 pinions on
three 12 mm cross shafts (pillow blocks under the top rails), a 3/8in chain linking the
three shafts under the deck, and a 20:1 worm gearbox with hand crank on the door-end shaft.
Travel comes from the `lift_travel` parameter (default 600).
"""
import Part
import FreeCAD as App


def add_lift_steel(doc, p):
    d = derived(p)  # noqa: F821  (from greenhouse_tables_v2.py)
    P, L, D = p["prof"], p["table_len"], p["table_depth"]
    n = int(p["n_cross"])
    xs = [i * (L - P) / (n - 1) for i in range(n)]
    zb, zt, x0 = d["base_z"], d["top_z"], d["x0"]
    travel = p.get("lift_travel", 600)
    rack_len = round(travel + 100)
    RT, RW, PR, PW = 20, 20, 15, 20
    zs = zt - 22
    bom = {}

    def hw(k, q=1):
        bom[k] = bom.get(k, 0) + q

    def feat(label, grp, shape, color):
        o = doc.addObject("Part::Feature", "Lift"); o.Label = label; o.Shape = shape
        o.ViewObject.ShapeColor = color; grp.addObject(o)

    for t, pull in (("A", p["pull_out_A"]), ("B", p["pull_out_B"])):
        parent = doc.getObject(f"Table_{t}")
        grp = doc.addObject("App::DocumentObjectGroup", f"Table_{t}_lift")
        grp.Label = f"Table {t} crank lift (steel)"
        parent.addObject(grp)
        sy = 1 if t == "A" else -1
        y_wall = p["wall_gap"] + pull if t == "A" else p["room_w"] - p["wall_gap"] - pull
        Yw = lambda y: y_wall + sy * y
        ylo, yhi = min(Yw(-30), Yw(D + 30)), max(Yw(-30), Yw(D + 30))
        sx_list = []
        rack_z0 = max(zb + P, zs - 50 - (travel / 2))
        for i, x in enumerate(xs):
            face_x, sgn = (x0 + x + P, 1) if i < n - 1 else (x0 + x, -1)
            sx = face_x + sgn * (RT - 2 + PR)
            sx_list.append(sx)
            for yl in (0, D - P):
                yc = Yw(yl + P / 2)
                rx = face_x if sgn == 1 else face_x - RT
                feat(f"steel rack m2 20x20 x {rack_len}", grp,
                     Part.makeBox(RT, RW, rack_len, App.Vector(rx, yc - RW / 2, rack_z0)), (0.35, 0.35, 0.38))
                hw(f"steel gear rack m2 20x20, cut to {rack_len} mm (from 1 m)")
                hw("M6 cap screw + 10-slot T-nut for rack", 4)
                feat("steel pinion m2 z15", grp,
                     Part.makeCylinder(PR + 2, PW, App.Vector(sx, yc - PW / 2, zs), App.Vector(0, 1, 0)), (0.7, 0.7, 0.72))
                hw("steel spur gear m2 z15, 12 bore (RS 521-6553)")
            feat("cross shaft 12 mm", grp,
                 Part.makeCylinder(6, yhi - ylo, App.Vector(sx, ylo, zs), App.Vector(0, 1, 0)), (0.6, 0.6, 0.65))
            hw(f"silver steel shaft 12 mm, cut to {round(yhi - ylo)} mm")
            for yl in (P, D - 2 * P):
                yc = Yw(yl + P / 2)
                feat("pillow block bearing 12 mm", grp,
                     Part.makeBox(30, 40, 26, App.Vector(sx - 15, yc - 20, zs - 13)), (0.2, 0.35, 0.6))
                hw("pillow block bearing 12 mm bore")
            ym = Yw(D / 2)
            feat("sprocket", grp, Part.makeCylinder(32, 6, App.Vector(sx, ym - 3, zs), App.Vector(0, 1, 0)), (0.4, 0.4, 0.4))
            hw("sprocket 3/8in z19, 12 bore")
        ym = Yw(D / 2)
        xa, xb = min(sx_list), max(sx_list)
        for dz in (32, -32):
            feat("sync chain", grp, Part.makeBox(xb - xa, 6, 6, App.Vector(xa, ym - 3, zs + dz - 3)), (0.3, 0.3, 0.3))
        hw("roller chain 3/8in (m)", round(2 * (xb - xa) / 1000 + 0.3, 1))
        ymc = Yw(D * 0.5 + 60); sx = sx_list[-1]; xend = x0 + L
        feat("worm gearbox 20:1 (self-locking)", grp,
             Part.makeBox(70, 70, 70, App.Vector(sx - 35, ymc - 35, zs - 35)), (0.15, 0.45, 0.25))
        feat("crank input shaft", grp,
             Part.makeCylinder(6, xend + 90 - (sx + 35), App.Vector(sx + 35, ymc, zs), App.Vector(1, 0, 0)), (0.6, 0.6, 0.65))
        feat("crank arm", grp, Part.makeBox(12, 12, 150, App.Vector(xend + 90, ymc - 6, zs - 150)), (0.8, 0.1, 0.1))
        feat("crank handle", grp,
             Part.makeCylinder(10, 90, App.Vector(xend + 102, ymc, zs - 145), App.Vector(1, 0, 0)), (0.8, 0.1, 0.1))
        hw("worm gearbox 20:1 with hand crank")
    doc.recompute()
    return bom
