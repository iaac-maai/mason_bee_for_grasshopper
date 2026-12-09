"""
Mason Bee Trace outside Rhino, on a .3dm file (needs:  pip install rhino3dm).

  python trace_3dm.py plan.3dm out.3dm --floor "Ground:0:x0,y0,x1,y1" --floor "First:1:x0,y0,x1,y1"
         [--units inches] [--layers 0,WALLS] [--height 3.2]

Each --floor is a name, a level number and a window (in the file's units) around that floor's drawing.
--units overrides the file units when they are wrong (DWG imports). --layers lists the wall layers
(default: every layer except furniture, hatch, landscape, text, dimension and Mason Bee layers).
Writes out.3dm in metres with ROOM::<Type>, DOOR, EXIT and FLOORPLATE layers, the floors raised to
level x height, and prints what it found. Also writes out_brief.csv: a starting brief from the labels.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mason_bee_trace as T  # noqa: E402

UNITS = {"millimetres": 0.001, "mm": 0.001, "centimetres": 0.01, "cm": 0.01, "inches": 0.0254,
         "in": 0.0254, "feet": 0.3048, "ft": 0.3048, "metres": 1.0, "m": 1.0}
SKIP = ("FUR", "HAT", "LANDSCAP", "PLANTS", "TREE", "TEXT", "DEFPOINTS", "DEF", "A- ANOT", "A- TEMPLATE",
        "ROOM", "DOOR", "EXIT", "FLOORPLATE", "DIM", "FURN")


def read_floor(model, box, scale, layers):
    import rhino3dm as r
    x0, y0, x1, y1 = box
    segs, labels, swings = [], [], []
    for o in model.Objects:
        g = o.Geometry
        lname = model.Layers[o.Attributes.LayerIndex].FullPath
        if layers is not None:
            if lname not in layers and not isinstance(g, r.Text):
                continue
        elif lname.upper().startswith(SKIP) and not isinstance(g, r.Text):
            continue
        if isinstance(g, r.Text):
            p = g.Plane.Origin
            if x0 <= p.X <= x1 and y0 <= p.Y <= y1:
                labels.append((p.X * scale, p.Y * scale, g.PlainText))
            continue
        if not isinstance(g, r.Curve):
            continue
        b = g.GetBoundingBox()
        if b.Min.X < x0 or b.Max.X > x1 or b.Min.Y < y0 or b.Max.Y > y1:
            continue
        if isinstance(g, r.ArcCurve) and T.is_door_swing(g.Radius * scale, g.AngleRadians):
            c = g.Arc.Center
            ends = [(q.X * scale, q.Y * scale) for q in (g.PointAtStart, g.PointAtEnd)]
            swings.append((c.X * scale, c.Y * scale, g.Radius * scale, ends))
            continue
        if isinstance(g, r.LineCurve):
            pts = [g.PointAtStart, g.PointAtEnd]
        else:
            d = g.Domain
            n = 48
            if isinstance(g, r.PolylineCurve):
                pts = [g.Point(i) for i in range(g.PointCount)]
            else:
                pts = [g.PointAt(d.T0 + (d.T1 - d.T0) * i / n) for i in range(n + 1)]
        for a, b2 in zip(pts, pts[1:]):
            segs.append((a.X * scale, a.Y * scale, b2.X * scale, b2.Y * scale))
    return segs, labels, swings


def main(argv=None):
    import rhino3dm as r
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("out")
    ap.add_argument("--floor", action="append", required=True)
    ap.add_argument("--units")
    ap.add_argument("--layers")
    ap.add_argument("--height", type=float, default=3.2)
    ap.add_argument("--door", type=float, default=T.DEFAULT_DOOR)
    a = ap.parse_args(argv)
    m = r.File3dm.Read(a.plan)
    file_units = {r.UnitSystem.Millimeters: 0.001, r.UnitSystem.Centimeters: 0.01, r.UnitSystem.Inches: 0.0254,
                  r.UnitSystem.Feet: 0.3048, r.UnitSystem.Meters: 1.0}.get(m.Settings.ModelUnitSystem, 1.0)
    scale = UNITS[a.units] if a.units else file_units
    layers = set(a.layers.split(",")) if a.layers else None

    out = r.File3dm()
    out.Settings.ModelUnitSystem = r.UnitSystem.Meters
    lay = {}

    def layer(path, col):
        if path in lay:
            return lay[path]
        L = r.Layer()
        if "::" in path:
            parent, L.Name = path.rsplit("::", 1)
            L.ParentLayerId = out.Layers[layer(parent, (90, 90, 90))].Id
        else:
            L.Name = path
        L.Color = col + (255,)
        lay[path] = out.Layers.Add(L)
        return lay[path]

    results = []
    for spec in a.floor:
        name, level, box = spec.split(":")
        box = [float(v) for v in box.split(",")]
        segs, labels, swings = read_floor(m, box, scale, layers)
        res = T.trace_floor(segs, labels, door=a.door, ground=(int(level) == 0), swings=swings)
        pairs = [(x["labelled_area"], x["area"] / scale / scale) for x in res["rooms"] if x["labelled_area"]]
        guess = T.guess_unit(pairs)
        z = int(level) * a.height
        for x in res["rooms"]:
            at = r.ObjectAttributes()
            at.LayerIndex = layer("ROOM::" + x["type"], T.ROOM_COLOURS.get(x["type"], (160, 160, 160)))
            at.Name = x["name"]
            out.Objects.AddPolyline([r.Point3d(px, py, z) for px, py in x["poly"] + x["poly"][:1]], at)
        for lname, pts, col in (("DOOR", res["doors"], (40, 120, 220)), ("EXIT", res["exits"], (0, 170, 80))):
            at = r.ObjectAttributes()
            at.LayerIndex = layer(lname, col)
            for px, py in pts:
                out.Objects.AddPoint(r.Point3d(px, py, z), at)
        if res["plate"]:
            at = r.ObjectAttributes()
            at.LayerIndex = layer("FLOORPLATE", (60, 60, 60))
            out.Objects.AddPolyline([r.Point3d(px, py, z) for px, py in res["plate"] + res["plate"][:1]], at)
        print("%s (level %s): %d wall segments, %d labels -> %d rooms, %d doors, %d exits%s" % (
            name, level, len(segs), len(labels), len(res["rooms"]), len(res["doors"]), len(res["exits"]),
            "" if not guess else "; labels suggest the drawing is in %s" % guess[1]))
        for n in res["notes"]:
            print("   note: " + n)
        results.append((name, int(level), z, res))
    out.Write(a.out, 8)
    rooms = [x for _, _, _, res in results for x in res["rooms"]]
    with open(os.path.splitext(a.out)[0] + "_brief.csv", "w") as f:
        f.write("room_type,count,target_area_m2,tolerance_pct\n")
        for row in T.brief_rows(rooms):
            f.write("%s,%d,%.1f,%d\n" % row)
    return results


if __name__ == "__main__":
    main()
