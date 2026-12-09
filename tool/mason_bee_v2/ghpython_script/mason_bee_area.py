"""
MASON BEE | AREA  -  live area schedule, checked against the brief

Takes the rooms from Survey, measures them, compares them with brief.csv and
colours every room: green = within tolerance, red = bigger than the brief allows,
orange = smaller than the brief, grey = room type not in the brief. Brief types with no rooms are listed as MISSING.

brief.csv columns:  room_type, count, target_area_m2, tolerance_pct  (more columns, such as notes, are
ignored; lines starting with # are comments). data/brief_template.csv is a blank one to fill in.

Grasshopper Python script component (Rhino 8 Script/Python 3, or Rhino 7 GhPython).
INPUTS
  rooms        list of Curve   (from Survey)
  room_types   list of str     (from Survey)
  room_names   list of str     (from Survey)
  room_floors  list of float   (from Survey)
  unit_scale   float           (from Survey)
  brief_path   str             path to brief.csv (empty = brief.csv next to the .gh file, or ../data/)
  default_tol  float           tolerance in % when the brief has none (default 10)
  export       bool            True = write the report CSV (use a Button)
  report_path  str             where to write it (empty = area_report.csv next to the .gh file)
  escape_m     list of float   optional, from Mason Bee Fire Escape: worst walking distance to an exit per room (m)
  escape_status list of str    optional, from Mason Bee Fire Escape: OK / TOO FAR / NO ROUTE per room
  walk_s       list of float   optional, from Mason Bee Fire Escape: walking time to the exit per room (s)
  floorplates  list of Curve   optional, from Survey: slab outline per floor -> gross area and net:gross
OUTPUTS
  fills        list of Brep    filled rooms  -> Custom Preview "Geometry"
  colours      list of Colour  status colours -> Custom Preview "Material"
  label_pts    list of Point3d -> Text Tag 3D "Location"
  labels       list of str     -> Text Tag 3D "Text"
  room_report  list of str     one line per room   -> Panel
  type_report  list of str     one line per type   -> Panel
  summary      str             totals              -> Panel
  log          str
"""
import io
import os

NAME = "Mason Bee Area"

STATUS_COLOURS = {
    "OK": (90, 190, 110),
    "UNDER": (240, 165, 50),   # orange: too small
    "OVER": (225, 75, 65),     # red: area exceeded
    "NOT IN BRIEF": (165, 165, 165),
}


# ---------------------------------------------------------------- pure logic
# (no Rhino imports: tested outside Rhino in tests/test_tools.py)

def norm(text):
    return " ".join(str(text).replace("_", " ").strip().lower().split())


def parse_brief(lines, default_tol=10.0):
    """Parse brief CSV lines into {normalised type: row dict}."""
    import csv
    brief, problems = {}, []
    reader = csv.DictReader([l for l in lines if l.strip() and not l.lstrip().startswith("#")])
    for i, row in enumerate(reader, start=2):
        row = dict((" ".join(k.strip().lower().split()), (v or "").strip()) for k, v in row.items() if k)
        rtype = row.get("room_type", "")
        if not rtype or rtype.startswith("#"):
            continue
        try:
            count = int(float(row.get("count") or 0))
            target = float(row.get("target_area_m2") or 0)
            tol = float(row["tolerance_pct"]) if row.get("tolerance_pct") else float(default_tol)
        except ValueError:
            problems.append("brief line %d: could not read numbers" % i)
            continue
        brief[norm(rtype)] = {"type": rtype, "count": count, "target": target, "tol": tol}
    return brief, problems


def load_brief(path, default_tol=10.0):
    with io.open(path, "r", encoding="utf-8-sig") as f:
        return parse_brief(f.read().splitlines(), default_tol)


def floor_labels(elevations, tol=0.01):
    """Map each elevation to L00, L01 ... from lowest to highest."""
    levels = []
    for z in sorted(set(elevations)):
        if not levels or abs(z - levels[-1]) > tol:
            levels.append(z)

    def label(z):
        best = min(range(len(levels)), key=lambda i: abs(levels[i] - z))
        return "L%02d" % best
    return [label(z) for z in elevations]


def check_rooms(rooms, brief):
    """rooms: list of dicts with name, type, floor, area (m2).
    Returns (room_rows, type_rows, summary)."""
    room_rows = []
    for r in rooms:
        spec = brief.get(norm(r["type"]))
        row = dict(r)
        if spec is None:
            row.update(target=None, diff_pct=None, status="NOT IN BRIEF")
        else:
            diff = (r["area"] - spec["target"]) / spec["target"] * 100.0 if spec["target"] else 0.0
            status = "OK" if abs(diff) <= spec["tol"] + 1e-9 else ("UNDER" if diff < 0 else "OVER")
            row.update(target=spec["target"], diff_pct=diff, status=status)
        room_rows.append(row)

    type_rows = []
    for key, spec in sorted(brief.items(), key=lambda kv: kv[1]["type"]):
        mine = [r for r in room_rows if norm(r["type"]) == key]
        n = len(mine)
        status = "OK"
        if n < spec["count"]:
            status = "MISSING %d" % (spec["count"] - n)
        elif n > spec["count"]:
            status = "EXTRA %d" % (n - spec["count"])
        bad = len([r for r in mine if r["status"] != "OK"])
        if status == "OK" and bad:
            status = "%d OFF SIZE" % bad
        type_rows.append({
            "type": spec["type"], "required": spec["count"], "actual": n,
            "target_total": spec["count"] * spec["target"],
            "actual_total": sum(r["area"] for r in mine), "status": status,
        })
    for r in room_rows:
        if r["status"] == "NOT IN BRIEF" and not any(t["type"] == r["type"] for t in type_rows):
            mine = [x for x in room_rows if x["type"] == r["type"]]
            type_rows.append({"type": r["type"], "required": 0, "actual": len(mine), "target_total": 0.0,
                              "actual_total": sum(x["area"] for x in mine), "status": "NOT IN BRIEF"})

    per_floor = {}
    for r in room_rows:
        per_floor[r["floor"]] = per_floor.get(r["floor"], 0.0) + r["area"]
    counts = {}
    for r in room_rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    summary = {
        "net_area": sum(r["area"] for r in room_rows),
        "target_area": sum(t["target_total"] for t in type_rows),
        "per_floor": per_floor,
        "status_counts": counts,
        "types_ok": len([t for t in type_rows if t["status"] == "OK"]),
        "types_total": len(type_rows),
    }
    return room_rows, type_rows, summary


def add_floorplates(summary, plates):
    """plates: list of (floor label, gross area m2). Adds gross area and net-to-gross efficiency
    (net room area / gross floor plate area) per floor and in total."""
    gross = {}
    for fl, a in plates:
        gross[fl] = gross.get(fl, 0.0) + a
    summary["gross_per_floor"] = gross
    summary["gross_area"] = sum(gross.values())
    summary["efficiency"] = (summary["net_area"] / summary["gross_area"] * 100.0) if summary["gross_area"] else None
    summary["efficiency_per_floor"] = dict(
        (fl, summary["per_floor"].get(fl, 0.0) / g * 100.0) for fl, g in gross.items() if g)
    return summary


def fmt_room(r):
    tgt = "-" if r["target"] is None else "%.1f" % r["target"]
    diff = "" if r["diff_pct"] is None else " (%+.0f%%)" % r["diff_pct"]
    return "%s | %s | %s | %.1f m2 / %s m2%s | %s" % (r["floor"], r["name"], r["type"], r["area"], tgt, diff, r["status"])


def fmt_type(t):
    return "%s | %d of %d rooms | %.1f of %.1f m2 | %s" % (
        t["type"], t["actual"], t["required"], t["actual_total"], t["target_total"], t["status"])


def fmt_summary(s):
    lines = ["NET AREA  %.1f m2 of %.1f m2 in brief (%+.1f m2)" % (s["net_area"], s["target_area"], s["net_area"] - s["target_area"])]
    for fl in sorted(s["per_floor"]):
        lines.append("  %s  %.1f m2" % (fl, s["per_floor"][fl]))
    if s.get("gross_area"):
        lines.append("GROSS AREA  %.1f m2 (floor plates)   NET:GROSS  %.0f %%" % (s["gross_area"], s["efficiency"]))
        for fl in sorted(s["gross_per_floor"]):
            lines.append("  %s  %.1f m2 gross, %.0f %% net" % (fl, s["gross_per_floor"][fl], s["efficiency_per_floor"].get(fl, 0.0)))
    lines.append("ROOMS  " + ", ".join("%s %d" % (k, v) for k, v in sorted(s["status_counts"].items())))
    lines.append("ROOM TYPES OK  %d of %d" % (s["types_ok"], s["types_total"]))
    return "\n".join(lines)


def _csv_cell(v):
    v = "" if v is None else (("%.2f" % v) if isinstance(v, float) else str(v))
    return '"%s"' % v.replace('"', '""') if ("," in v or '"' in v) else v


def report_csv(room_rows, type_rows, summary):
    """Excel-ready CSV. When Mason Bee Fire Escape is connected, each room also gets its escape distance,
    escape status and walking time, and the summary counts rooms over the travel limit."""
    esc = any(r.get("escape_status") for r in room_rows)
    head = ["floor", "name", "type", "area_m2", "target_m2", "diff_pct", "status"]
    if esc:
        head += ["escape_distance_m", "escape_status", "walk_time_s"]
    out = [["ROOMS"], head]
    for r in room_rows:
        row = [r["floor"], r["name"], r["type"], r["area"], r["target"], r["diff_pct"], r["status"]]
        if esc:
            row += [r.get("escape_m"), r.get("escape_status"), r.get("walk_s")]
        out.append(row)
    out += [[], ["ROOM TYPES"], ["type", "required", "actual", "target_total_m2", "actual_total_m2", "status"]]
    for t in type_rows:
        out.append([t["type"], t["required"], t["actual"], t["target_total"], t["actual_total"], t["status"]])
    out += [[], ["SUMMARY"], ["net_area_m2", summary["net_area"]], ["brief_area_m2", summary["target_area"]]]
    for fl in sorted(summary["per_floor"]):
        out.append(["area_" + fl + "_m2", summary["per_floor"][fl]])
    if summary.get("gross_area"):
        out.append(["gross_area_m2", summary["gross_area"]])
        out.append(["net_to_gross_pct", summary["efficiency"]])
        for fl in sorted(summary["gross_per_floor"]):
            out.append(["gross_" + fl + "_m2", summary["gross_per_floor"][fl]])
    if esc:
        out.append(["rooms_over_travel_limit", len([r for r in room_rows if r.get("escape_status") not in (None, "", "OK")])])
        known = [r["escape_m"] for r in room_rows if isinstance(r.get("escape_m"), (int, float))]
        if known:
            out.append(["longest_escape_m", max(known)])
    return "\n".join(",".join(_csv_cell(c) for c in row) for row in out) + "\n"


# ---------------------------------------------------------------- Grasshopper
if "ghenv" in globals():
    import Rhino
    import Rhino.Geometry as rg
    import System.Drawing as sd

    try:
        ghenv.Component.NickName = NAME
    except Exception:
        pass

    _g = globals()
    rooms = _g.get("rooms") or []
    room_types, room_names, room_floors = _g.get("room_types"), _g.get("room_names"), _g.get("room_floors")
    unit_scale, brief_path, default_tol = _g.get("unit_scale"), _g.get("brief_path"), _g.get("default_tol")
    export, report_path = _g.get("export"), _g.get("report_path")
    escape_m, escape_status, walk_s = _g.get("escape_m"), _g.get("escape_status"), _g.get("walk_s")
    floorplates = _g.get("floorplates") or []

    def _nth(seq, i):
        """Item i of an optional list from Mason Bee Fire Escape (same order as Survey's rooms), or None."""
        try:
            v = seq[i] if seq is not None and i < len(seq) else None
        except Exception:
            return None
        if v is None or (isinstance(v, float) and v < 0):
            return None
        return v

    def _here():
        try:
            fp = ghenv.Component.OnPingDocument().FilePath
            return os.path.dirname(fp) if fp else None
        except Exception:
            return None

    def _find_brief(path):
        if path and os.path.isfile(path):
            return path
        here = _here()
        if here:
            for cand in (os.path.join(here, "brief.csv"), os.path.join(here, "..", "data", "brief.csv"),
                         os.path.join(here, "data", "brief.csv"),
                         os.path.join(here, "..", "tool", "mason_bee_v2", "data", "brief.csv")):
                if os.path.isfile(cand):
                    return cand
        return None

    notes = []
    tol_default = float(default_tol) if default_tol else 10.0
    scale = float(unit_scale) if unit_scale else 1.0
    fills, colours, label_pts, labels, room_report, type_report, summary = [], [], [], [], [], [], ""

    bp = _find_brief(brief_path)
    if brief_path and not bp:
        log = "brief_path does not exist: %s" % brief_path
    elif not bp:
        log = "No brief found. Connect a File Path to brief_path (data/brief.csv)."
    elif not rooms:
        log = "No rooms. Connect Survey, and check the ROOM::<Type> layers."
    else:
        brief, problems = load_brief(bp, tol_default)
        notes += problems
        elevs = [float(z) for z in room_floors] if room_floors else [0.0] * len(rooms)
        plate_amps = [(c, rg.AreaMassProperties.Compute(c)) for c in floorplates if c is not None]
        plate_amps = [(c, a) for c, a in plate_amps if a is not None]
        plate_z = [round(c.GetBoundingBox(True).Min.Z, 3) for c, _ in plate_amps]
        fl_all = floor_labels(elevs + plate_z, tol=0.01 / scale)
        fl, plate_fl = fl_all[:len(elevs)], fl_all[len(elevs):]
        data, geo = [], []
        rtol = Rhino.RhinoDoc.ActiveDoc.ModelAbsoluteTolerance
        for i, crv in enumerate(rooms):
            amp = rg.AreaMassProperties.Compute(crv)
            if amp is None:
                notes.append("Could not measure room %d" % i)
                continue
            data.append({"name": room_names[i] if room_names else "Room %d" % (i + 1),
                         "type": room_types[i] if room_types else "Unassigned",
                         "floor": fl[i], "area": amp.Area * scale * scale,
                         "escape_m": _nth(escape_m, i), "escape_status": _nth(escape_status, i),
                         "walk_s": _nth(walk_s, i)})
            geo.append((crv, amp.Centroid))

        room_rows, type_rows, s = check_rooms(data, brief)
        if plate_amps:
            add_floorplates(s, [(f, a.Area * scale * scale) for f, (_, a) in zip(plate_fl, plate_amps)])
        for row, (crv, c) in zip(room_rows, geo):
            breps = rg.Brep.CreatePlanarBreps(crv, rtol)
            if breps:
                fills.append(breps[0])
                colours.append(sd.Color.FromArgb(*STATUS_COLOURS[row["status"]]))
            label_pts.append(c)
            tgt = "" if row["target"] is None else " / %.0f" % row["target"]
            labels.append("%s\n%.1f%s m2\n%s" % (row["name"], row["area"], tgt, row["status"]))
        room_report = [fmt_room(r) for r in room_rows]
        type_report = [fmt_type(t) for t in type_rows]
        summary = fmt_summary(s)

        if export:
            out = report_path
            if not out:
                here = _here()
                out = os.path.join(here, "area_report.csv") if here else None
            if out:
                with io.open(out, "w", encoding="utf-8-sig", newline="") as f:
                    f.write(u"" + report_csv(room_rows, type_rows, s))
                notes.append("Report written to " + out)
            else:
                notes.append("Save the .gh file first, or give report_path, to export.")
        log = "Brief: %s\n%s" % (bp, "\n".join(notes))
