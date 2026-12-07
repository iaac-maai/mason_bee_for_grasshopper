"""
MASON BEE | BUILD  -  turns the room outlines into a building you can look at

Builds a cut-away architectural model from the same layers Survey reads:
  - walls on every room outline: thick on the outside, thin inside, a wall shared by two rooms is built once
  - an opening with a door leaf and its swing at every DOOR point (and at EXIT points that sit on a wall)
  - windows along the outside walls (low wall + glass)
  - a floor slab under every floor, with a hole where a stair comes up from below
  - a dog-leg stair with real steps in every room whose type or name says "stair"
Walls are cut at `wall_height` (default 1.2 m), like a plan, so you can still see into the rooms.

Grasshopper Python script component (Rhino 8 Script/Python 3, or Rhino 7 GhPython).
INPUTS
  rooms         list of Curve   (from Survey)
  room_types    list of str     (from Survey)
  room_names    list of str     (from Survey)
  room_floors   list of float   (from Survey)
  doors         list of Point3d (from Survey)
  exits         list of Point3d (from Survey)
  unit_scale    float           (from Survey)
  wall_height   float  m        where the walls are cut (default 1.2; 3 for full height)
OUTPUTS
  walls         list of Brep  -> Custom Preview, white
  glass         list of Brep  -> Custom Preview, light blue
  slabs         list of Brep  -> Custom Preview, grey
  stairs        list of Brep  -> Custom Preview
  door_leaves   list of Brep  -> Custom Preview, wood
  plan_lines    list of Curve door swings, drawn on the floor -> Custom Preview, dark
  outlines      list of Curve edges of the walls, steps and slabs: the dark double lines of the plan
  log           str
"""
import math

NAME = "Mason Bee Build"

EXT_WALL, INT_WALL = 0.30, 0.12      # m
DOOR_W, LEAF_T, DOOR_H = 0.9, 0.04, 2.1
WIN_W, WIN_EVERY, SILL = 1.6, 3.0, 0.9
SLAB_T = 0.25
RISER, LANDING, ENTRY = 0.175, 1.2, 1.0


# ---------------------------------------------------------------- pure logic
# (no Rhino imports: tested outside Rhino in tests/test_tools.py)

def _group_floors(zs, tol):
    levels = []
    for z in sorted(zs):
        if not levels or z - levels[-1] > tol:
            levels.append(z)
    return levels


def _is(room, word):
    return word in (room.get("type") or "").lower() or word in (room.get("name") or "").lower()


def point_in_poly(x, y, poly):
    inside = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def wall_pieces(rooms, idx, eps):
    """Split every room edge at the corners of the other rooms on the same floor, so a wall that two
    rooms share becomes identical pieces; keep each piece once with the rooms it belongs to."""
    verts = [p for i in idx for p in rooms[i]["poly"]]
    pieces = {}
    for i in idx:
        poly = rooms[i]["poly"]
        for a, b in zip(poly, poly[1:] + poly[:1]):
            dx, dy = b[0] - a[0], b[1] - a[1]
            L = math.hypot(dx, dy)
            if L < eps:
                continue
            ux, uy = dx / L, dy / L
            ts = [0.0, L]
            for v in verts:
                t = (v[0] - a[0]) * ux + (v[1] - a[1]) * uy
                off = abs((v[0] - a[0]) * uy - (v[1] - a[1]) * ux)
                if eps < t < L - eps and off < eps:
                    ts.append(t)
            ts = sorted(ts)
            for t0, t1 in zip(ts, ts[1:]):
                if t1 - t0 < eps:
                    continue
                p = (a[0] + ux * t0, a[1] + uy * t0)
                q = (a[0] + ux * t1, a[1] + uy * t1)
                r = max(1, int(round(-math.log10(eps))))
                key = tuple(sorted([(round(p[0], r), round(p[1], r)), (round(q[0], r), round(q[1], r))]))
                if key not in pieces:
                    pieces[key] = {"a": p, "b": q, "rooms": []}
                if i not in pieces[key]["rooms"]:
                    pieces[key]["rooms"].append(i)
    return list(pieces.values())


def _subtract(intervals, cut):
    out = []
    for a, b in intervals:
        if cut[1] <= a or cut[0] >= b:
            out.append((a, b))
            continue
        if cut[0] > a:
            out.append((a, cut[0]))
        if cut[1] < b:
            out.append((cut[1], b))
    return out


def build_model(rooms, doors, exits, unit=1.0, wall_height=1.2, z_tol=None):
    """rooms: dicts with name, type, poly [(x, y)], z. doors / exits: (x, y, z). unit = model units per metre.
    Returns boxes (dicts: kind, origin, dir, u, v, w = intervals along the wall, across it and up),
    plan_lines (lists of (x, y, z)), slabs (one per floor: z, rooms, holes) and counts."""
    m = float(unit)
    eps = 0.01 * m
    z_tol = 0.5 * m if z_tol is None else z_tol
    h = wall_height * m
    levels = _group_floors([r["z"] for r in rooms], z_tol)
    boxes, lines, slabs = [], [], []
    count = {"walls": 0, "openings": 0, "windows": 0, "steps": 0}

    def box(kind, origin, d, u, v, w):
        boxes.append({"kind": kind, "origin": origin, "dir": d, "u": u, "v": v, "w": w})

    for li, z in enumerate(levels):
        idx = [i for i, r in enumerate(rooms) if abs(r["z"] - z) <= z_tol]
        fpts = [p for p in list(doors) + list(exits) if abs(p[2] - z) <= z_tol]
        above = levels[li + 1] if li + 1 < len(levels) else None
        holes = [i for i in idx if _is(rooms[i], "stair")] if li > 0 else []
        slabs.append({"z": z, "rooms": idx, "holes": holes})

        for pc in wall_pieces(rooms, idx, eps):
            (ax, ay), (bx, by) = pc["a"], pc["b"]
            L = math.hypot(bx - ax, by - ay)
            d = ((bx - ax) / L, (by - ay) / L)
            n = (-d[1], d[0])
            outside = len(pc["rooms"]) == 1
            t = (EXT_WALL if outside else INT_WALL) * m
            solid = [(0.0, L)]
            for p in fpts:                                          # door openings
                s = (p[0] - ax) * d[0] + (p[1] - ay) * d[1]
                off = abs((p[0] - ax) * n[0] + (p[1] - ay) * n[1])
                if off > max(t, 0.5 * m) or s < -eps or s > L + eps:
                    continue
                g0 = max(0.0, s - DOOR_W * m / 2)
                g1 = min(L, g0 + DOOR_W * m)
                g0 = max(0.0, g1 - DOOR_W * m)
                solid = _subtract(solid, (g0, g1))
                count["openings"] += 1
                # which way it swings: out of the building for an outside door, else into the room
                # that is not a corridor (or circulation)
                side = 1.0
                cx, cy = ax + d[0] * (g0 + g1) / 2, ay + d[1] * (g0 + g1) / 2
                probe = 0.4 * m
                rooms_plus = [i for i in pc["rooms"] if point_in_poly(cx + n[0] * probe, cy + n[1] * probe, rooms[i]["poly"])]
                if outside:
                    side = -1.0 if rooms_plus else 1.0
                else:
                    plus_is_circ = any(_is(rooms[i], "corridor") or _is(rooms[i], "circulation") for i in rooms_plus)
                    side = -1.0 if (plus_is_circ or not rooms_plus) else 1.0
                hx = ax + d[0] * g0 + n[0] * side * t / 2
                hy = ay + d[1] * g0 + n[1] * side * t / 2
                w = g1 - g0
                box("leaf", (hx, hy, z), (n[0] * side, n[1] * side), (0.0, w), (0.0, LEAF_T * m),
                    (0.0, min(DOOR_H * m, max(h, 1.0 * m))))
                lines.append([(hx + w * (math.cos(a) * n[0] * side + math.sin(a) * d[0]),
                               hy + w * (math.cos(a) * n[1] * side + math.sin(a) * d[1]), z + 0.01 * m)
                              for a in [k * math.pi / 2 / 12 for k in range(13)]])
            windows = []
            room = rooms[pc["rooms"][0]]
            if outside and not _is(room, "stair") and L / m >= WIN_W + 0.8:
                k = int((L / m - 0.8) // WIN_EVERY) or 1
                for j in range(k):
                    c = (j + 0.5) * L / k
                    w0, w1 = c - WIN_W * m / 2, c + WIN_W * m / 2
                    if any(a <= w0 and w1 <= b for a, b in solid):        # only where the wall is solid
                        windows.append((w0, w1))
            for a, b in solid:
                a2 = a - t / 2 if a <= eps else a
                b2 = b + t / 2 if b >= L - eps else b
                cuts = [(a2, b2)]
                for w0, w1 in windows:
                    if a <= w0 and w1 <= b:
                        cuts = _subtract(cuts, (w0, w1))
                for c0, c1 in cuts:
                    box("wall", (ax, ay, z), d, (c0, c1), (-t / 2, t / 2), (0.0, h))
                    count["walls"] += 1
            for w0, w1 in windows:
                sill = min(SILL * m, h)
                box("wall", (ax, ay, z), d, (w0, w1), (-t / 2, t / 2), (0.0, sill))
                if h > sill:
                    top = min(h, DOOR_H * m)
                    box("glass", (ax, ay, z), d, (w0, w1), (-0.015 * m, 0.015 * m), (sill, top))
                    if h > top:
                        box("wall", (ax, ay, z), d, (w0, w1), (-t / 2, t / 2), (top, h))
                count["windows"] += 1

        # stairs: a dog-leg up to the next floor, in the room's bounding box
        if above is None:
            continue
        rise = above - z
        for i in idx:
            if not _is(rooms[i], "stair"):
                continue
            xs = [p[0] for p in rooms[i]["poly"]]
            ys = [p[1] for p in rooms[i]["poly"]]
            x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
            pad = INT_WALL * m / 2
            long_y = (y1 - y0) >= (x1 - x0)
            # work in a local frame: s along the flights, q across them
            # boxes use origin (0, 0, z): u runs along d, v along (-d.y, d.x)
            if long_y:   # d = +y, so v = -x
                d, s0, s1, q0, q1, sgn = (0.0, 1.0), y0 + pad, y1 - pad, x0 + pad, x1 - pad, -1.0
            else:        # d = +x, so v = +y
                d, s0, s1, q0, q1, sgn = (1.0, 0.0), x0 + pad, x1 - pad, y0 + pad, y1 - pad, 1.0
            risers = max(2, int(round(rise / (RISER * m))))
            per = risers // 2
            r = rise / risers
            land = min(LANDING * m, (s1 - s0) * 0.25)
            run = (s1 - s0) - land - min(ENTRY * m, (s1 - s0) * 0.2)
            tread = run / per
            mid = (q0 + q1) / 2
            start = s1 - land - run
            def qv(qa, qb, sgn=sgn):
                return tuple(sorted((sgn * qa, sgn * qb)))
            for k in range(per):                                   # flight 1, up towards the landing
                box("stair", (0.0, 0.0, z), d, (start + k * tread, start + (k + 1) * tread),
                    qv(q0, mid - 0.05 * m), (0.0, (k + 1) * r))
                count["steps"] += 1
            box("stair", (0.0, 0.0, z), d, (s1 - land, s1), qv(q0, q1), (per * r - 0.2 * m, per * r))
            for k in range(risers - per):                          # flight 2, back towards the entry
                top = (per + k + 1) * r
                box("stair", (0.0, 0.0, z), d, (s1 - land - (k + 1) * tread, s1 - land - k * tread),
                    qv(mid + 0.05 * m, q1), (top - 0.3 * m, top))
                count["steps"] += 1
            box("stair", (0.0, 0.0, z), d, (start, s1 - land), qv(mid - 0.05 * m, mid + 0.05 * m),
                (0.0, rise))                                       # the wall between the flights
    return {"boxes": boxes, "plan_lines": lines, "slabs": slabs, "count": count, "levels": levels}


# ---------------------------------------------------------------- Grasshopper
if "ghenv" in globals():
    import Rhino
    import Rhino.Geometry as rg

    try:
        ghenv.Component.NickName = NAME
    except Exception:
        pass

    _g = globals()
    rooms, doors, exits = _g.get("rooms") or [], _g.get("doors") or [], _g.get("exits") or []
    room_types, room_names, room_floors = _g.get("room_types"), _g.get("room_names"), _g.get("room_floors")
    unit_scale, wall_height = _g.get("unit_scale"), _g.get("wall_height")
    walls, glass, slabs, stairs, door_leaves, plan_lines, outlines = [], [], [], [], [], [], []

    def _poly(crv, tol):
        ok, pl = crv.TryGetPolyline()
        if not ok:
            ok, pl = crv.ToPolyline(tol, 0.1, 0, 0).TryGetPolyline()
        pts = [(p.X, p.Y) for p in pl]
        if len(pts) > 1 and pts[0] == pts[-1]:
            pts = pts[:-1]
        return pts

    if not rooms:
        log = "Need rooms. Connect Survey."
    else:
        scale = float(unit_scale) if unit_scale else 1.0
        u = 1.0 / scale
        tol = Rhino.RhinoDoc.ActiveDoc.ModelAbsoluteTolerance if Rhino.RhinoDoc.ActiveDoc else 0.001 * u
        rdata = [{"name": room_names[i] if room_names else "",
                  "type": room_types[i] if room_types else "",
                  "poly": _poly(c, 0.05 * u),
                  "z": float(room_floors[i]) if room_floors else c.GetBoundingBox(True).Min.Z}
                 for i, c in enumerate(rooms)]
        res = build_model(rdata, [(p.X, p.Y, p.Z) for p in doors], [(p.X, p.Y, p.Z) for p in exits],
                          unit=u, wall_height=float(wall_height) if wall_height else 1.2)
        out = {"wall": walls, "glass": glass, "stair": stairs, "leaf": door_leaves}
        for b in res["boxes"]:
            ox, oy, oz = b["origin"]
            dx, dy = b["dir"]
            pl = rg.Plane(rg.Point3d(ox, oy, oz), rg.Vector3d(dx, dy, 0), rg.Vector3d(-dy, dx, 0))
            bx = rg.Box(pl, rg.Interval(*b["u"]), rg.Interval(*b["v"]), rg.Interval(*b["w"]))
            if bx.IsValid:
                out[b["kind"]].append(bx.ToBrep())
        for pts in res["plan_lines"]:
            plan_lines.append(rg.PolylineCurve([rg.Point3d(*p) for p in pts]))
        for s in res["slabs"]:
            crvs = [rooms[i].DuplicateCurve() for i in s["rooms"]]
            for c in crvs:
                c.Translate(0, 0, s["z"] - c.GetBoundingBox(True).Min.Z - 0.02 * u)
            outline = list(rg.Curve.CreateBooleanUnion(crvs, tol) or crvs)
            if s["holes"]:
                cut = [rooms[i].DuplicateCurve() for i in s["holes"]]
                for c in cut:
                    c.Translate(0, 0, s["z"] - c.GetBoundingBox(True).Min.Z - 0.02 * u)
                diff = []
                for o in outline:
                    diff.extend(rg.Curve.CreateBooleanDifference(o, cut, tol) or [o])
                outline = diff
            for o in outline:
                if o.ClosedCurveOrientation(rg.Vector3d.ZAxis) == rg.CurveOrientation.Clockwise:
                    o.Reverse()
                ext = rg.Extrusion.Create(o, -SLAB_T * u, True)
                if ext:
                    slabs.append(ext.ToBrep())
        for b in walls + stairs + slabs:
            outlines.extend(b.DuplicateEdgeCurves(False))
        c = res["count"]
        log = "%d floors: %d wall pieces, %d door openings, %d windows, %d stair steps, %d slabs. Walls cut at %.1f m." % (
            len(res["levels"]), c["walls"], c["openings"], c["windows"], c["steps"], len(slabs),
            float(wall_height) if wall_height else 1.2)
