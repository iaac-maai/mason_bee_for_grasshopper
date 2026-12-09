"""
Builds the Mason Bee drawing templates (run once; needs  pip install rhino3dm ezdxf):
    python templates/make_templates.py
  mason_bee_template.3dm  Rhino, metres: Mason Bee layers + a floor plate per floor + notes
  mason_bee_template.dxf  the same for AutoCAD (open it and Save As DWG). DXF/DWG layer names cannot
                        contain "::", so rooms use ROOM-<Type> (Survey reads both).
Room-type sublayers come from data/brief_template.csv plus a few common types.
Change FLOORS / PLATE below for another floor plate.
"""
import csv
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR = os.path.abspath(os.path.join(HERE, "..", "..", "..", "rhino and gh"))
BRIEF = os.path.join(HERE, "..", "data", "brief_template.csv")
FLOORS = [("L00", 0.0), ("L01", 3.2)]        # name, height (m)
PLATE = (30.0, 15.0)                          # floor plate width x depth (m), corner at 0,0
EXTRA_TYPES = ["Bedroom", "Living", "Toilet", "Stair", "Lobby"]
COLOURS = [(120, 150, 210), (230, 170, 90), (110, 190, 200), (220, 120, 100), (140, 200, 120),
           (200, 160, 210), (170, 130, 90), (190, 190, 190), (90, 160, 160), (210, 200, 110)]
NOTES = [
    "MASON BEE TEMPLATE (units: metres)",
    "FLOORPLATE: one closed outline per floor (slab edge). Replace the 30 x 15 m rectangles.",
    "ROOM::<Type>: one closed flat outline per room. Object name = room name. Type = sublayer.",
    "   New type? Add a sublayer under ROOM with the same name as in the brief CSV.",
    "DOOR: a point in each opening between two rooms.   EXIT: a point at each exit / stair.",
    "Floors are read by height: draw each floor at its floor height (L00 = 0 m, L01 = 3.2 m).",
    "REFERENCE: put the imported plan / image here (Mason Bee ignores it).",
    "Or skip the drawing: import a CAD plan and run Mason Bee Trace (rhino/mason_bee_trace.py).",
]


def room_types():
    types = []
    with open(BRIEF, encoding="utf-8-sig") as f:
        for row in csv.DictReader(l for l in f if not l.startswith("#")):
            if row.get("room_type") and row["room_type"] not in types:
                types.append(row["room_type"])
    return types + [t for t in EXTRA_TYPES if t not in types]


def make_3dm(path):
    import rhino3dm as r
    m = r.File3dm()
    m.Settings.ModelUnitSystem = r.UnitSystem.Meters
    m.Settings.ModelAbsoluteTolerance = 0.001

    def layer(name, col, parent=None):
        L = r.Layer()
        L.Name = name
        L.Color = col + (255,)
        if parent is not None:
            L.ParentLayerId = m.Layers[parent].Id
        return m.Layers.Add(L)

    ref = layer("REFERENCE", (180, 180, 180))
    plate = layer("FLOORPLATE", (60, 60, 60))
    room = layer("ROOM", (90, 90, 90))
    for i, t in enumerate(room_types()):
        layer(t, COLOURS[i % len(COLOURS)], room)
    layer("DOOR", (40, 120, 220))
    layer("EXIT", (0, 170, 80))
    notes = layer("NOTES", (150, 60, 40))
    w, d = PLATE
    for name, z in FLOORS:
        a = r.ObjectAttributes()
        a.LayerIndex = plate
        a.Name = "Floor plate " + name
        m.Objects.AddPolyline([r.Point3d(x, y, z) for x, y in ((0, 0), (w, 0), (w, d), (0, d), (0, 0))], a)
    a = r.ObjectAttributes()
    a.LayerIndex = notes
    for k, line in enumerate(NOTES):
        m.Objects.AddTextDot(line, r.Point3d(0, -2.0 - k * 0.9, 0), a)
    del ref
    m.Write(path, 7)


def make_dxf(path):
    import ezdxf
    doc = ezdxf.new("R2013", setup=True)
    doc.units = ezdxf.units.M
    doc.header["$INSUNITS"] = 6
    aci = {"REFERENCE": 8, "FLOORPLATE": 250, "DOOR": 5, "EXIT": 3, "NOTES": 1}
    for n, c in aci.items():
        doc.layers.add(n, color=c)
    for i, t in enumerate(room_types()):
        doc.layers.add("ROOM-" + t.replace(" ", "_"), color=10 + 20 * (i % 12))
    msp = doc.modelspace()
    w, d = PLATE
    for name, z in FLOORS:
        msp.add_lwpolyline([(0, 0), (w, 0), (w, d), (0, d)], close=True,
                           dxfattribs={"layer": "FLOORPLATE", "elevation": z})
    for k, line in enumerate(NOTES):
        msp.add_text(line.replace("::<Type>", "-<Type> (ROOM::<Type> in Rhino)"), height=0.35,
                     dxfattribs={"layer": "NOTES"}).set_placement((0, -2.0 - k * 0.9))
    doc.saveas(path)


if __name__ == "__main__":
    make_3dm(os.path.join(OUTPUT_DIR, "mason_bee_template.3dm"))
    make_dxf(os.path.join(OUTPUT_DIR, "mason_bee_template.dxf"))
    print("written mason_bee_template.3dm and mason_bee_template.dxf")
