#! python3
"""
MASON BEE | MOVE WALL  -  slide a wall in plan, and every room that shares it follows.

Run in Rhino (Rhino 8: ScriptEditor or _-RunPythonScript, Rhino 7: _RunPythonScript), or make an alias:
  Options > Aliases > New:  MW   ->   ! _-RunPythonScript "C:\\path\\to\\tool\\rhino\\move_wall.py"

1. Click on a wall (a straight edge of a room outline on a ROOM::<Type> layer). Any view works;
   the Top view is easiest.
2. Move the mouse: the wall slides along an orthogonal guide (perpendicular to the wall), with a
   live preview of every room that changes. Osnaps and grid snap work. Type a number + Enter to
   move by an exact distance (in model units; a negative number moves the other way).
3. Click to place it. Undo (Ctrl+Z) restores everything in one step.

The whole straight run of the wall moves: the shared edge between two rooms moves for both rooms,
and the corners of rooms that meet it (T-junctions) stretch with it. Only rooms on the same floor
(same height) are touched.
"""
import math

ROOM_LAYER = "ROOM"


# ---------------------------------------------------------------- pure logic (tested outside Rhino)

def _closest_param(a, b, p):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    if L2 == 0:
        return 0.0, math.hypot(p[0] - a[0], p[1] - a[1])
    t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2
    tc = min(1.0, max(0.0, t))
    qx, qy = a[0] + dx * tc, a[1] + dy * tc
    return t, math.hypot(p[0] - qx, p[1] - qy)


def pick_segment(polys, p, tol):
    """polys: {key: [(x, y, z), ...] closed, without the repeated last point}.
    Returns (key, i) of the edge from vertex i to i+1 nearest to p (within tol), or None."""
    best = None
    for key, pts in polys.items():
        n = len(pts)
        for i in range(n):
            a, b = pts[i], pts[(i + 1) % n]
            if abs(a[2] - p[2]) > tol and abs(b[2] - p[2]) > tol:
                continue
            _, d = _closest_param(a, b, p)
            if d <= tol and (best is None or d < best[0]):
                best = (d, key, i)
    return None if best is None else (best[1], best[2])


def wall_run(polys, key, i, tol):
    """The straight wall picked as edge i of polys[key], extended to every collinear, overlapping or
    touching edge on the same floor. Returns (origin, direction, normal, lo, hi, moves) where moves is
    {key: [vertex indices]} of all vertices that sit on the run and must move with it."""
    pts = polys[key]
    a, b = pts[i], pts[(i + 1) % len(pts)]
    L = math.hypot(b[0] - a[0], b[1] - a[1])
    ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
    nx, ny = -uy, ux
    z = a[2]

    def along(q):
        return (q[0] - a[0]) * ux + (q[1] - a[1]) * uy

    def off(q):
        return (q[0] - a[0]) * nx + (q[1] - a[1]) * ny

    # every collinear edge on this floor, as an interval along the line
    spans = []
    for k, ps in polys.items():
        n = len(ps)
        for j in range(n):
            p0, p1 = ps[j], ps[(j + 1) % n]
            if abs(p0[2] - z) > tol or abs(p1[2] - z) > tol:
                continue
            if abs(off(p0)) <= tol and abs(off(p1)) <= tol:
                s0, s1 = sorted((along(p0), along(p1)))
                spans.append((s0, s1))
    # grow the run from the picked edge through touching / overlapping intervals
    lo, hi = sorted((along(a), along(b)))
    grown = True
    while grown:
        grown = False
        for s0, s1 in spans:
            if s0 <= hi + tol and s1 >= lo - tol and (s0 < lo - tol or s1 > hi + tol):
                lo, hi = min(lo, s0), max(hi, s1)
                grown = True
    moves = {}
    for k, ps in polys.items():
        idx = [j for j, q in enumerate(ps)
               if abs(q[2] - z) <= tol and abs(off(q)) <= tol and lo - tol <= along(q) <= hi + tol]
        if idx:
            moves[k] = idx
    return (a[0], a[1], z), (ux, uy), (nx, ny), lo, hi, moves


def moved(polys, moves, normal, dist):
    """New outlines with the run's vertices pushed `dist` along the wall's normal."""
    out = {}
    for k, idx in moves.items():
        pts = list(polys[k])
        for j in idx:
            x, y, z = pts[j]
            pts[j] = (x + normal[0] * dist, y + normal[1] * dist, z)
        out[k] = pts
    return out


# ---------------------------------------------------------------- Rhino command

def _room_polys(doc, tol):
    import Rhino
    polys, objs = {}, {}
    root = ROOM_LAYER.lower()
    for obj in doc.Objects:
        if obj.IsDeleted or obj.IsLocked or not obj.Visible:
            continue
        path = doc.Layers[obj.Attributes.LayerIndex].FullPath.lower()
        if not (path == root or any(path.startswith(root + sep) for sep in ("::", "-", "_", " ", "$"))):
            continue
        crv = obj.Geometry
        if not isinstance(crv, Rhino.Geometry.Curve) or not crv.IsClosed:
            continue
        ok, pl = crv.TryGetPolyline()
        if not ok:
            continue
        pts = [(p.X, p.Y, p.Z) for p in pl]
        if len(pts) > 1 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) <= tol:
            pts = pts[:-1]
        key = str(obj.Id)
        polys[key], objs[key] = pts, obj
    return polys, objs


def run():
    import Rhino
    import scriptcontext as sc
    import System.Drawing as sd
    rg = Rhino.Geometry
    doc = sc.doc
    tol = max(doc.ModelAbsoluteTolerance * 10, 1e-6)
    polys, objs = _room_polys(doc, tol)
    if not polys:
        print("MoveWall: no straight-edged room outlines on ROOM::<Type> layers.")
        return

    gp = Rhino.Input.Custom.GetPoint()
    gp.SetCommandPrompt("Click a wall to move")
    if gp.Get() != Rhino.Input.GetResult.Point:
        return
    pick = gp.Point()
    # tolerance for picking: a few pixels' worth, at least 1 % of the room size
    pick_tol = max(tol, 0.3 * Rhino.RhinoMath.UnitScale(Rhino.UnitSystem.Meters, doc.ModelUnitSystem))
    hit = pick_segment(polys, (pick.X, pick.Y, pick.Z), pick_tol)
    if hit is None:
        # the click may be in the CPlane at z=0 of another floor: try ignoring height
        flat = dict((k, [(x, y, 0.0) for x, y, _ in v]) for k, v in polys.items())
        hit = pick_segment(flat, (pick.X, pick.Y, 0.0), pick_tol)
    if hit is None:
        print("MoveWall: no room wall there. Click closer to a room edge.")
        return
    origin, u, n, lo, hi, moves = wall_run(polys, hit[0], hit[1], tol)
    mid = rg.Point3d(origin[0] + u[0] * (lo + hi) / 2, origin[1] + u[1] * (lo + hi) / 2, origin[2])
    normal = rg.Vector3d(n[0], n[1], 0)
    guide = rg.Line(mid - normal * 1e6, mid + normal * 1e6)   # the orthogonal guide

    def dist_of(pt):
        return (pt.X - mid.X) * n[0] + (pt.Y - mid.Y) * n[1]

    preview_col = sd.Color.FromArgb(220, 60, 50)
    wall_col = sd.Color.FromArgb(31, 78, 140)

    def draw(sender, e):
        d = dist_of(e.CurrentPoint)
        for k, pts in moved(polys, moves, n, d).items():
            pl = rg.Polyline([rg.Point3d(*q) for q in pts + [pts[0]]])
            e.Display.DrawPolyline(pl, preview_col, 2)
        a = rg.Point3d(origin[0] + u[0] * lo + n[0] * d, origin[1] + u[1] * lo + n[1] * d, origin[2])
        b = rg.Point3d(origin[0] + u[0] * hi + n[0] * d, origin[1] + u[1] * hi + n[1] * d, origin[2])
        e.Display.DrawLine(rg.Line(a, b), wall_col, 5)
        e.Display.DrawDottedLine(mid, mid + normal * d, wall_col)

    gp2 = Rhino.Input.Custom.GetPoint()
    gp2.SetCommandPrompt("New wall position (or type a distance)")
    gp2.SetBasePoint(mid, True)
    gp2.Constrain(guide)
    gp2.AcceptNumber(True, True)
    gp2.DynamicDraw += draw
    res = gp2.Get()
    if res == Rhino.Input.GetResult.Number:
        d = gp2.Number()
    elif res == Rhino.Input.GetResult.Point:
        d = dist_of(gp2.Point())
    else:
        doc.Views.Redraw()
        return
    if abs(d) < 1e-9:
        return
    undo = doc.BeginUndoRecord("Mason Bee MoveWall")
    for k, pts in moved(polys, moves, n, d).items():
        crv = rg.PolylineCurve([rg.Point3d(*q) for q in pts + [pts[0]]])
        doc.Objects.Replace(objs[k].Id, crv)
    doc.EndUndoRecord(undo)
    doc.Views.Redraw()
    unit = doc.GetUnitSystemName(True, True, False, False)
    print("MoveWall: moved the wall %.3f %s; %d room(s) updated." % (d, unit, len(moves)))


if __name__ == "__main__":
    run()
