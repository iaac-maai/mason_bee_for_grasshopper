"""
MASON BEE | FIRE ESCAPE  -  escape distance checker

For every room, finds the point that is furthest (by walking) from an exit,
draws its escape route and flags the room if the route is longer than the limit.

How walking works: each floor becomes a grid of cells. You can walk freely inside
a room. Room outlines act as walls: you can only cross from one room into another
near a DOOR point. Routes end at EXIT points (an external door, a protected stair).
Shortest routes come from Dijkstra's algorithm on the grid (8 directions).

Grasshopper Python script component (Rhino 8 Script/Python 3, or Rhino 7 GhPython).
INPUTS
  rooms         list of Curve   (from Survey)
  room_names    list of str     (from Survey)
  room_floors   list of float   (from Survey)
  doors         list of Point3d (from Survey)
  exits         list of Point3d (from Survey)
  unit_scale    float           (from Survey)
  max_distance  float  m        travel distance limit (default 25; set it from your fire code)
  cell          float  m        grid size (default 0.5; smaller = slower and more precise)
  door_radius   float  m        how close to a DOOR point you can cross a wall (default 0.6)
  play          bool            True = people walk and exit signs blink (wire a Timer of 50-100 ms)
  sim_time      float  s        time of the simulation when play is off (a slider, 0-40)
  walk_speed    float  m/s      walking speed of the people (default 1.2)
OUTPUTS
  heatmap       Mesh            walking distance to the nearest exit, green -> red
  routes        list of Curve   escape route from each room's worst point
  label_pts     list of Point3d -> Text Tag 3D
  labels        list of str
  colours       list of Colour  per room, for Custom Preview of the room outlines
  report        list of str     one line per room -> Panel
  people        list of Curve   one walking figure per room, on its escape route -> Custom Preview
  people_colours list of Colour green = reaches the exit within the limit, red = too far
  signs         list of Mesh    blinking EXIT boxes above every exit (coloured, show as they are)
  sign_pts      list of Point3d -> Text Tag 3D with sign_labels
  sign_labels   list of str     "EXIT"
  clock         str             simulation time -> Panel
  escape_m      list of float   worst walking distance to an exit per room, in metres (-1 = no route) -> Mason Bee Area
  escape_status list of str     OK / TOO FAR / NO ROUTE / NO EXIT ON FLOOR per room -> Mason Bee Area
  walk_s        list of float   walking time to the exit per room, in seconds (-1 = no route) -> Mason Bee Area
  log           str
"""
import heapq
import math

NAME = "Mason Bee Fire Escape"


# ---------------------------------------------------------------- pure logic
# (no Rhino imports: tested outside Rhino in tests/test_tools.py)

def point_in_poly(x, y, poly):
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def _group_floors(zs, tol):
    levels = []
    for z in sorted(zs):
        if not levels or z - levels[-1] > tol:
            levels.append(z)
    return levels


def _simplify(path):
    if len(path) < 3:
        return path
    out = [path[0]]
    for i in range(1, len(path) - 1):
        ax, ay = out[-1][0] - path[i][0], out[-1][1] - path[i][1]
        bx, by = path[i + 1][0] - path[i][0], path[i + 1][1] - path[i][1]
        if abs(ax * by - ay * bx) > 1e-9:
            out.append(path[i])
    out.append(path[-1])
    return out


def escape_analysis(rooms, doors, exits, max_distance=25.0, cell=0.5, door_radius=0.6,
                    exit_radius=None, z_tol=0.5):
    """
    rooms: list of {"name", "poly": [(x, y), ...], "z"}
    doors, exits: lists of (x, y, z)
    All lengths in the same units. Returns {"rooms": [...], "cells": [(x, y, z, dist|None)]}.
    """
    if exit_radius is None:
        exit_radius = max(cell * 1.5, door_radius)
    levels = _group_floors([r["z"] for r in rooms], z_tol)
    results = [None] * len(rooms)
    all_cells = []
    SQ2 = math.sqrt(2.0)
    steps = [(1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
             (1, 1, SQ2), (1, -1, SQ2), (-1, 1, SQ2), (-1, -1, SQ2)]

    for z in levels:
        idx = [i for i, r in enumerate(rooms) if abs(r["z"] - z) <= z_tol]
        fdoors = [(d[0], d[1]) for d in doors if abs(d[2] - z) <= z_tol]
        fexits = [(e[0], e[1]) for e in exits if abs(e[2] - z) <= z_tol]
        xs = [p[0] for i in idx for p in rooms[i]["poly"]]
        ys = [p[1] for i in idx for p in rooms[i]["poly"]]
        pad = max(door_radius, exit_radius)
        # snap the grid to multiples of the cell size, so cell centres sit between
        # walls drawn on round numbers instead of exactly on them
        x0 = math.floor((min(xs) - pad) / cell) * cell
        y0 = math.floor((min(ys) - pad) / cell) * cell
        nx = int(math.ceil((max(xs) + pad - x0) / cell))
        ny = int(math.ceil((max(ys) + pad - y0) / cell))

        def centre(c):
            return x0 + (c % nx + 0.5) * cell, y0 + (c // nx + 0.5) * cell

        # which room each cell belongs to: -1 = wall/outside, -2 = door/exit opening
        owner = [-1] * (nx * ny)
        for i in idx:
            poly = rooms[i]["poly"]
            px = [p[0] for p in poly]
            py = [p[1] for p in poly]
            i0 = max(0, int((min(px) - x0) / cell))
            i1 = min(nx - 1, int((max(px) - x0) / cell))
            j0 = max(0, int((min(py) - y0) / cell))
            j1 = min(ny - 1, int((max(py) - y0) / cell))
            for j in range(j0, j1 + 1):
                for k in range(i0, i1 + 1):
                    c = j * nx + k
                    if owner[c] == -1:
                        cx, cy = centre(c)
                        if point_in_poly(cx, cy, poly):
                            owner[c] = i

        def near(points, x, y, r):
            r2 = r * r
            for px, py in points:
                if (px - x) ** 2 + (py - y) ** 2 <= r2:
                    return True
            return False

        # openings: let thick walls be crossed at doors and exits
        for pts, rad in ((fdoors, door_radius), (fexits, exit_radius)):
            for px, py in pts:
                for j in range(max(0, int((py - rad - y0) / cell)), min(ny, int((py + rad - y0) / cell) + 1)):
                    for k in range(max(0, int((px - rad - x0) / cell)), min(nx, int((px + rad - x0) / cell) + 1)):
                        c = j * nx + k
                        cx, cy = centre(c)
                        if owner[c] == -1 and (cx - px) ** 2 + (cy - py) ** 2 <= rad * rad:
                            owner[c] = -2

        # Dijkstra from all exit cells at once
        dist = [None] * (nx * ny)
        parent = [-1] * (nx * ny)
        heap = []
        for c in range(nx * ny):
            if owner[c] != -1:
                cx, cy = centre(c)
                if near(fexits, cx, cy, exit_radius):
                    dist[c] = 0.0
                    heap.append((0.0, c))
        heapq.heapify(heap)
        while heap:
            d, c = heapq.heappop(heap)
            if d > dist[c]:
                continue
            ci, cj = c % nx, c // nx
            oc = owner[c]
            for di, dj, w in steps:
                ni, nj = ci + di, cj + dj
                if ni < 0 or nj < 0 or ni >= nx or nj >= ny:
                    continue
                n = nj * nx + ni
                on = owner[n]
                if on == -1:
                    continue
                if on != oc and on != -2 and oc != -2:
                    ax, ay = centre(c)
                    bx, by = centre(n)
                    if not near(fdoors, (ax + bx) / 2.0, (ay + by) / 2.0, door_radius):
                        continue
                nd = d + w * cell
                if dist[n] is None or nd < dist[n] - 1e-12:
                    dist[n] = nd
                    parent[n] = c
                    heapq.heappush(heap, (nd, n))

        for c in range(nx * ny):
            if owner[c] >= 0 or (owner[c] == -2 and dist[c] is not None):
                cx, cy = centre(c)
                all_cells.append((cx, cy, z, dist[c]))

        for i in idx:
            mine = [c for c in range(nx * ny) if owner[c] == i]
            reach = [c for c in mine if dist[c] is not None]
            r = {"name": rooms[i]["name"], "z": z, "worst": None, "worst_pt": None,
                 "route": [], "status": "NO ROUTE", "unreached_cells": len(mine) - len(reach)}
            if not fexits:
                r["status"] = "NO EXIT ON FLOOR"
            if reach:
                w = max(reach, key=lambda c: dist[c])
                path, c = [], w
                while c != -1:
                    path.append(centre(c))
                    c = parent[c]
                wx, wy = centre(w)
                r.update(worst=dist[w], worst_pt=(wx, wy, z),
                         route=[(x, y, z) for x, y in _simplify(path)],
                         status="OK" if dist[w] <= max_distance else "TOO FAR")
            results[i] = r
    return {"rooms": results, "cells": all_cells, "cell": cell}


def heat_colour(d, limit):
    """Green (0) -> yellow (60% of limit) -> red (limit) -> dark red (over)."""
    if d is None:
        return (150, 150, 150)
    t = d / limit if limit else 0.0
    if t > 1.0:
        return (120, 20, 35)
    stops = [(0.0, (40, 170, 90)), (0.6, (245, 205, 60)), (1.0, (220, 60, 50))]
    for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
        if t <= t1:
            f = (t - t0) / (t1 - t0)
            return tuple(int(round(a + (b - a) * f)) for a, b in zip(c0, c1))
    return stops[-1][1]


STATUS_COLOURS = {"OK": (90, 190, 110), "TOO FAR": (225, 75, 65),
                  "NO ROUTE": (60, 60, 60), "NO EXIT ON FLOOR": (60, 60, 60)}


def fmt_room(r, scale=1.0):
    if r["worst"] is None:
        return "%s | %s" % (r["name"], r["status"])
    return "%s | worst point %.1f m to exit | %s" % (r["name"], r["worst"] * scale, r["status"])


# ---------------------------------------------------------------- simulation (pure, tested)
WALK_SPEED = 1.2          # m/s, a usual walking speed for evacuation
STRIDE = 0.75             # m, one step


def route_length(route):
    """2D length of a route [(x, y, z), ...]."""
    return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(route, route[1:]))


def walker_at(route, dist):
    """Point and walking direction at `dist` along the route (clamped to its ends).
    Returns (x, y, z, hx, hy, arrived)."""
    if len(route) < 2:
        x, y, z = route[0]
        return x, y, z, 1.0, 0.0, True
    left = max(0.0, dist)
    for a, b in zip(route, route[1:]):
        seg = math.hypot(b[0] - a[0], b[1] - a[1])
        if seg <= 1e-12:
            continue
        hx, hy = (b[0] - a[0]) / seg, (b[1] - a[1]) / seg
        if left <= seg:
            f = left / seg
            return a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2], hx, hy, False
        left -= seg
    x, y, z = route[-1]
    return x, y, z, hx, hy, True


def stick_figure(x, y, z, hx, hy, walked, unit=1.0):
    """A 1.75 m walking person facing (hx, hy), legs and arms swinging with the distance walked.
    Returns {"lines": [(p, q), ...], "head": (centre, radius)} with 3D tuples, in model units."""
    swing = math.sin(2 * math.pi * walked / (2 * STRIDE))
    def at(fwd, up):
        return (x + hx * fwd * unit, y + hy * fwd * unit, z + up * unit)
    hip, neck = at(0, 0.95), at(0, 1.45)
    lines = [
        (hip, neck),                                   # body
        (hip, at(0.32 * swing, 0.0)),                  # leg forward / back
        (hip, at(-0.32 * swing, 0.0)),                 # other leg
        (at(0, 1.40), at(-0.28 * swing, 1.00)),        # arm (opposite to the leg)
        (at(0, 1.40), at(0.28 * swing, 1.00)),         # other arm
    ]
    return {"lines": lines, "head": (at(0, 1.62), 0.15 * unit)}


def sign_on(t):
    """Exit signs blink once a second: on for half a second, off for half a second."""
    return int(math.floor(t * 2.0)) % 2 == 0


# ---------------------------------------------------------------- Grasshopper
if "ghenv" in globals():
    import Rhino.Geometry as rg
    import System.Drawing as sd

    try:
        ghenv.Component.NickName = NAME
    except Exception:
        pass

    _g = globals()
    rooms, exits, doors = _g.get("rooms") or [], _g.get("exits") or [], _g.get("doors") or []
    room_names, room_floors, unit_scale = _g.get("room_names"), _g.get("room_floors"), _g.get("unit_scale")
    max_distance, cell, door_radius = _g.get("max_distance"), _g.get("cell"), _g.get("door_radius")
    play, sim_time, walk_speed = _g.get("play"), _g.get("sim_time"), _g.get("walk_speed")
    import time as _clock
    try:
        import scriptcontext as _sc
        _sticky = _sc.sticky
    except Exception:
        _sticky = {}

    def _poly(crv, tol):
        ok, pl = crv.TryGetPolyline()
        if not ok:
            plc = crv.ToPolyline(tol, 0.1, 0, 0)
            ok, pl = plc.TryGetPolyline()
        pts = [(p.X, p.Y) for p in pl]
        if len(pts) > 1 and pts[0] == pts[-1]:
            pts = pts[:-1]
        return pts

    scale = float(unit_scale) if unit_scale else 1.0
    limit_m = float(max_distance) if max_distance else 25.0
    cell_m = float(cell) if cell else 0.5
    door_m = float(door_radius) if door_radius else 0.6
    heatmap, routes, label_pts, labels, colours, report = None, [], [], [], [], []
    people, people_colours, signs, sign_pts, sign_labels, clock = [], [], [], [], [], ""
    escape_m, escape_status, walk_s = [], [], []

    if not rooms or not exits:
        log = "Need rooms and at least one EXIT point. Connect Survey."
    else:
        u = 1.0 / scale  # metres -> model units
        tol = 0.05 * u
        rdata = [{"name": room_names[i] if room_names else "Room %d" % (i + 1),
                  "poly": _poly(c, tol),
                  "z": float(room_floors[i]) if room_floors else c.GetBoundingBox(True).Min.Z}
                 for i, c in enumerate(rooms)]
        dpts = [(p.X, p.Y, p.Z) for p in doors]
        epts = [(p.X, p.Y, p.Z) for p in exits]
        # the walking grid only changes with the geometry: cache it, so animation frames stay fast
        key = repr((rdata, dpts, epts, limit_m, cell_m, door_m, scale))
        cache = _sticky.get("mason_bee_fire_escape")
        fresh = not (cache and cache[0] == key)
        if fresh:
            res = escape_analysis(rdata, dpts, epts,
                                  max_distance=limit_m * u, cell=cell_m * u, door_radius=door_m * u,
                                  z_tol=0.5 * u)
        else:
            res, heatmap = cache[1], cache[2]

        mesh = rg.Mesh() if fresh else None
        h = res["cell"] / 2.0
        lift = 0.02 * u
        for x, y, z, d in (res["cells"] if fresh else []):
            col = sd.Color.FromArgb(*heat_colour(None if d is None else d * scale, limit_m))
            v = mesh.Vertices.Count
            for dx, dy in ((-h, -h), (h, -h), (h, h), (-h, h)):
                mesh.Vertices.Add(x + dx, y + dy, z + lift)
                mesh.VertexColors.Add(col)
            mesh.Faces.AddFace(v, v + 1, v + 2, v + 3)
        if fresh:
            mesh.Normals.ComputeNormals()
            heatmap = mesh
            _sticky["mason_bee_fire_escape"] = (key, res, heatmap)

        for r in res["rooms"]:
            colours.append(sd.Color.FromArgb(*STATUS_COLOURS.get(r["status"], (60, 60, 60))))
            report.append(fmt_room(r, scale))
            if r["worst"] is None:
                continue
            if len(r["route"]) >= 2:  # a room whose worst point is on an exit has no route
                routes.append(rg.PolylineCurve([rg.Point3d(x, y, z + 2 * lift) for x, y, z in r["route"]]))
            label_pts.append(rg.Point3d(*r["worst_pt"]))
            labels.append("%s\n%.1f m  %s" % (r["name"], r["worst"] * scale, r["status"]))
        # ---- simulation: people walking out, blinking exit signs
        speed = (float(walk_speed) if walk_speed else WALK_SPEED) * u     # model units per second
        walks = [r for r in res["rooms"] if r["worst"] is not None and len(r["route"]) >= 2]
        cycle = (max([route_length(r["route"]) for r in walks]) / speed if walks else 10.0) + 3.0
        t = (_clock.time() % cycle) if play else (float(sim_time) if sim_time else 0.0)
        clock = "t = %.1f s" % t
        for r in walks:
            walked = min(t * speed, route_length(r["route"]))
            x, y, z, hx, hy, arrived = walker_at(r["route"], walked)
            fig = stick_figure(x, y, z + lift, hx, hy, walked / u, unit=u)
            col = sd.Color.FromArgb(*((46, 160, 90) if r["status"] == "OK" else (220, 50, 50)))
            for a, b in fig["lines"]:
                people.append(rg.LineCurve(rg.Point3d(*a), rg.Point3d(*b)))
                people_colours.append(col)
            c, rad = fig["head"]
            people.append(rg.ArcCurve(rg.Circle(rg.Plane(rg.Point3d(*c), rg.Vector3d(-hy, hx, 0)), rad)))
            people_colours.append(col)
        lit = sign_on(t)
        on_col, off_col = sd.Color.FromArgb(0, 200, 90), sd.Color.FromArgb(15, 70, 40)
        for p in exits:
            h = 0.25 * u
            c = rg.Point3d(p.X, p.Y, p.Z + 2.3 * u)
            box = rg.BoundingBox(rg.Point3d(c.X - h, c.Y - h, c.Z - 0.12 * u), rg.Point3d(c.X + h, c.Y + h, c.Z + 0.12 * u))
            m = rg.Mesh.CreateFromBox(box, 1, 1, 1)
            if m:
                m.VertexColors.CreateMonotoneMesh(on_col if lit else off_col)
                signs.append(m)
            sign_pts.append(rg.Point3d(c.X, c.Y, c.Z + 0.3 * u))
            sign_labels.append("EXIT")
        report = [ln + " | walk %.0f s" % (r["worst"] / speed) if r["worst"] is not None else ln
                  for ln, r in zip(report, res["rooms"])]

        # per room, in Survey's order, for Mason Bee Area's Excel export
        for r in res["rooms"]:
            ok = r["worst"] is not None
            escape_m.append(round(r["worst"] * scale, 2) if ok else -1.0)
            escape_status.append(r["status"])
            walk_s.append(round(r["worst"] / speed, 1) if ok else -1.0)

        bad = len([r for r in res["rooms"] if r["status"] != "OK"])
        log = "%d rooms checked, %d fail. Limit %.1f m, grid %.2f m." % (len(res["rooms"]), bad, limit_m, cell_m)
