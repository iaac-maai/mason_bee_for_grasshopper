"""Mason Bee Hops server, using the existing Rhino/Grasshopper component scripts.

Run with a Windows CPython environment containing rhinoinside, pythonnet and
 ghhops-server. Start Rhino.Inside BEFORE importing ghhops_server. See README.
The server binds to loopback only. Survey and Move Wall remain in Rhino.
"""
from pathlib import Path
import threading
import sys
import types
import json

import rhinoinside
rhinoinside.load()
import Rhino
import ghhops_server as hs
# ghhops-server 1.5.5 prints complete geometry inputs on every solve.
hs.params.pprint = lambda *_args, **_kwargs: None

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "mason_bee_v1" / "grasshopper"
# RhinoCommon needs a document for tolerance and area mass properties.
# Retain a reference for the lifetime of the server.
DOC = Rhino.RhinoDoc.CreateHeadless(None)
if DOC is None:
    raise RuntimeError("Could not create Rhino's headless document")
# The standalone CPython host may not have Rhino's embedded scriptcontext module.
try:
    import scriptcontext
except ImportError:
    scriptcontext = types.ModuleType("scriptcontext")
    scriptcontext.doc = DOC
    scriptcontext.sticky = {}
    sys.modules["scriptcontext"] = scriptcontext
LOCK = threading.RLock()
hops = hs.Hops(rhinoinside)
# Grasshopper Hops can send list branches such as {0;0}; ghhops-server 1.5.5
# assumes exactly {0}. Flatten branches while retaining their incoming order.
_prepare_original = hops._prepare_inputs
def _prepare_flat_inputs(self, component, payload):
    data = json.loads(payload)
    provided = {item["ParamName"]: item for item in data["values"]}
    for param in component.inputs:
        item = provided.get(param.name)
        if item is None:
            if not param.optional:
                return False, "Missing value for required input {}".format(param.name)
            item = {"ParamName": param.name, "InnerTree": {"{0}": []}}
            data["values"].append(item)
        tree = item.get("InnerTree", {})
        item["InnerTree"] = {"{0}": [v for branch in tree.values() for v in branch]}
        if not item["InnerTree"]["{0}"] and param.access != hs.HopsParamAccess.LIST:
            return False, "Missing value for input {}".format(param.name)
    return _prepare_original(component, json.dumps(data))
hops._prepare_inputs = types.MethodType(_prepare_flat_inputs, hops)
L = hs.HopsParamAccess.LIST


def p(kind, name, desc, access=None, optional=False):
    return getattr(hs, "Hops" + kind)(name, name, desc, access=access, optional=optional)


class _Component:
    NickName = ""
    def OnPingDocument(self):
        return None


class _Environment:
    Component = _Component()


def _run(script, inputs, outputs):
    # The existing GH scripts use ghenv only to set a nickname and locate the GH
    # file. Explicit paths are supplied here; no caller's GH document is accessed.
    scope = {"__name__": "mason_bee_hops_component", "ghenv": _Environment(), "_hops_doc": DOC}
    import System
    scope["_System"] = System
    scope.update(inputs)
    with LOCK:
        import scriptcontext
        old_doc = scriptcontext.doc
        try:
            scriptcontext.doc = DOC
            source = (SCRIPTS / script).read_text(encoding="utf-8-sig")
            source = source.replace("Rhino.RhinoDoc.ActiveDoc.ModelAbsoluteTolerance", "(Rhino.RhinoDoc.ActiveDoc or _hops_doc).ModelAbsoluteTolerance")
            # Python.NET needs explicit typed arrays where GhPython accepts lists.
            source = source.replace("rg.PolylineCurve([rg.Point3d(*p) for p in pts])", "rg.PolylineCurve(_System.Array[rg.Point3d]([rg.Point3d(*p) for p in pts]))")
            source = source.replace("rg.PolylineCurve([rg.Point3d(x, y, z + 2 * lift) for x, y, z in r[\"route\"]])", "rg.PolylineCurve(_System.Array[rg.Point3d]([rg.Point3d(x, y, z + 2 * lift) for x, y, z in r[\"route\"]]))")
            source = source.replace("rg.Curve.CreateBooleanUnion(crvs, tol)", "rg.Curve.CreateBooleanUnion(_System.Array[rg.Curve](crvs), tol)")
            source = source.replace("rg.Curve.CreateBooleanDifference(o, cut, tol)", "rg.Curve.CreateBooleanDifference(o, _System.Array[rg.Curve](cut), tol)")
            exec(compile(source, str(SCRIPTS / script), "exec"), scope)
        finally:
            scriptcontext.doc = old_doc
    values = []
    for name in outputs:
        value = scope.get(name)
        if name in ("colours", "people_colours"):
            value = ["{},{},{}".format(c.R, c.G, c.B) for c in value]
        if name == "core_pt":
            value = [] if value is None else [value]
        if name == "heatmap":
            value = [] if value is None else [value]
        values.append(value)
    return tuple(values)


SURVEY = [
    p("Curve", "rooms", "Closed room outlines from local Survey", L),
    p("String", "room_types", "Room types in Survey order", L),
    p("String", "room_names", "Room names in Survey order", L),
    p("Number", "room_floors", "Elevations in model units", L),
]
POINTS = [p("Point", "doors", "Door points", L, True), p("Point", "exits", "Exit points", L, True)]
SCALE = p("Number", "unit_scale", "Metres per model unit: 1 for metres, 0.001 for millimetres")


def register(route, script, inputs, outputs):
    # Explicit signatures allow ghhops_server to check input order and arity.
    names = [item.name for item in inputs]
    output_names = [item.name for item in outputs]
    namespace = {"_run": _run, "_script": script, "_outputs": output_names}
    source = "def endpoint({}):\n    return _run(_script, locals(), _outputs)\n".format(", ".join(names))
    exec(source, namespace)
    hops.component(route, name="Mason Bee " + route[1:].title(),
                   description="Mason Bee analysis using the shared project scripts",
                   inputs=inputs, outputs=outputs)(namespace["endpoint"])


area_in = SURVEY + [SCALE,
    p("String", "brief_path", "Absolute path to CSV on the server computer"),
    p("Number", "default_tol", "Tolerance percentage, normally 10"),
    p("Boolean", "export", "Write report CSV on the server computer"),
    p("String", "report_path", "Absolute report destination on server", optional=True),
    p("Number", "escape_m", "Escape distances in Survey order; -1 means no route", L, True),
    p("String", "escape_status", "Escape statuses in Survey order", L, True),
    p("Number", "walk_s", "Walking seconds in Survey order", L, True),
    p("Curve", "floorplates", "Optional floorplate outlines", L, True)]
area_out = [p("Brep", "fills", "Room fills", L), p("String", "colours", "RGB strings", L),
    p("Point", "label_pts", "Label positions", L), p("String", "labels", "Room labels", L),
    p("String", "room_report", "Per-room results", L), p("String", "type_report", "Per-type results", L),
    p("String", "summary", "Area totals"), p("String", "log", "Messages")]
register("/area", "mason_bee_area.py", area_in, area_out)
# Basic endpoint avoids optional-input collection issues in some Hops versions.
register("/area-basic", "mason_bee_area.py", area_in[:9], area_out)

fire_in = [SURVEY[0], SURVEY[2], SURVEY[3]] + POINTS + [SCALE,
    p("Number", "max_distance", "Maximum distance in metres"), p("Number", "cell", "Grid size in metres"),
    p("Number", "door_radius", "Door radius in metres"), p("Boolean", "play", "Use server time for animation"),
    p("Number", "sim_time", "Animation time in seconds"), p("Number", "walk_speed", "Metres per second"),
    p("Boolean", "second_core", "Calculate candidate second core"),
    p("Number", "core_step", "Candidate spacing in metres"), p("Number", "core_size", "Core square side in metres")]
fire_out = [p("Mesh", "heatmap", "Coloured distance mesh", L), p("Curve", "routes", "Escape routes", L),
    p("Point", "label_pts", "Worst-point label locations", L), p("String", "labels", "Worst-point labels", L),
    p("String", "colours", "Room status RGB strings", L), p("String", "report", "Room escape report", L),
    p("Curve", "people", "Animated people", L), p("String", "people_colours", "People RGB strings", L),
    p("Mesh", "signs", "Exit sign meshes", L), p("Point", "sign_pts", "Exit label positions", L),
    p("String", "sign_labels", "Exit labels", L), p("String", "clock", "Simulation clock"),
    p("Number", "escape_m", "Distance by room, -1 if unavailable", L),
    p("String", "escape_status", "Status by room", L), p("Number", "walk_s", "Seconds by room", L),
    p("Curve", "core", "Suggested core outlines", L), p("Point", "core_pt", "Suggested core position", L),
    p("String", "core_report", "Second core report", L), p("String", "log", "Messages")]
register("/fire", "mason_bee_fire_escape.py", fire_in, fire_out)

build_in = SURVEY + POINTS + [SCALE, p("Number", "wall_height", "Wall cut height in metres")]
build_out = [p("Brep", n, n, L) for n in ("walls", "glass", "slabs", "stairs", "door_leaves")] + [
    p("Curve", n, n, L) for n in ("plan_lines", "outlines")] + [p("String", "log", "Messages")]
register("/build", "mason_bee_build.py", build_in, build_out)

if __name__ == "__main__":
    print("Mason Bee Hops: http://127.0.0.1:5000/area, /fire, /build", flush=True)
    hops.start(address="127.0.0.1", port=5000)
