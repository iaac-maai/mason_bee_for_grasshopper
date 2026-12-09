#! python3
"""
Generate a test office model in Rhino for both tools.

Run in Rhino:  ScriptEditor (Rhino 8) or _RunPythonScript (Rhino 7), then pick this file.

It creates (sizes in metres, drawn in the document's own units, so a
millimetre template gets a 30 000 mm building, not a 30 mm one):
  ROOM::<Type>   closed room outlines, object name = room name
  DOOR           points on the walls where you can walk between rooms
  EXIT           points where people leave the floor (external door, stair)

Two floors of a 30 x 15 m office. Floor L01 has deliberately wrong meeting
room sizes and only one exit, so both tools have something to flag.

WARNING: re-running deletes every object on the ROOM, DOOR and EXIT layers first.
"""

FLOOR_HEIGHT = 3.5


def _rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def office_layout():
    """The test model as plain data: rooms, doors and exits per floor."""
    floors = []
    for level in (0, 1):
        z = level * FLOOR_HEIGHT
        tag = "L%02d" % level
        if level == 0:
            meeting = [("Meeting 1", _rect(20, 0, 25, 6)), ("Meeting 2", _rect(25, 0, 30, 6))]
            meeting_doors = [(22.5, 6), (27.5, 6)]
            exits = [(0.0, 7.0), (24.0, 11.5)]          # west street door + stair
        else:
            meeting = [("Meeting 1", _rect(20, 0, 27, 6)), ("Meeting 2", _rect(27, 0, 30, 6))]
            meeting_doors = [(23.5, 6), (28.5, 6)]
            exits = [(24.0, 11.5)]                       # stair only
        rooms = [
            ("Office", "Office A", _rect(0, 0, 10, 6)),
            ("Office", "Office B", _rect(10, 0, 20, 6)),
            ("Meeting", meeting[0][0], meeting[0][1]),
            ("Meeting", meeting[1][0], meeting[1][1]),
            ("Circulation", "Corridor", _rect(0, 6, 30, 8)),
            ("Open Office", "Open Office", _rect(0, 8, 18, 15)),
            ("WC", "WC", _rect(18, 8, 22, 15)),
            ("Stair", "Stair", _rect(22, 8, 26, 15)),
            ("Kitchen", "Kitchen", _rect(26, 8, 30, 15)),
        ]
        doors = [(5, 6), (15, 6)] + meeting_doors + [(9, 8), (20, 8), (24, 8), (28, 8)]
        floors.append({
            "z": z,
            "rooms": [{"type": t, "name": "%s %s" % (tag, n), "poly": p} for t, n, p in rooms],
            "doors": doors,
            "exits": exits,
        })
    return floors


LAYER_COLOURS = {
    "Office": (120, 170, 230), "Meeting": (240, 170, 90), "Circulation": (180, 180, 180),
    "Open Office": (110, 200, 160), "WC": (200, 140, 220), "Stair": (230, 90, 90),
    "Kitchen": (230, 210, 90),
}


def build_in_rhino():
    import Rhino
    import rhinoscriptsyntax as rs
    import scriptcontext as sc

    # metres -> document units (1.0 in a metre file, 1000.0 in a millimetre file)
    u = Rhino.RhinoMath.UnitScale(Rhino.UnitSystem.Meters, sc.doc.ModelUnitSystem)

    for root in ("ROOM", "DOOR", "EXIT"):
        if rs.IsLayer(root):
            for sub in [root] + (rs.LayerChildren(root) or []):
                objs = rs.ObjectsByLayer(sub)
                if objs:
                    rs.DeleteObjects(objs)
    if not rs.IsLayer("ROOM"):
        rs.AddLayer("ROOM", (90, 90, 90))
    if not rs.IsLayer("DOOR"):
        rs.AddLayer("DOOR", (40, 40, 40))
    if not rs.IsLayer("EXIT"):
        rs.AddLayer("EXIT", (0, 160, 0))

    rs.EnableRedraw(False)
    for floor in office_layout():
        z = floor["z"] * u
        for room in floor["rooms"]:
            layer = "ROOM::" + room["type"]
            if not rs.IsLayer(layer):
                rs.AddLayer(room["type"], LAYER_COLOURS.get(room["type"], (0, 0, 0)), parent="ROOM")
            pts = [(x * u, y * u, z) for x, y in room["poly"]]
            crv = rs.AddPolyline(pts + [pts[0]])
            rs.ObjectLayer(crv, layer)
            rs.ObjectName(crv, room["name"])
        for x, y in floor["doors"]:
            rs.ObjectLayer(rs.AddPoint((x * u, y * u, z)), "DOOR")
        for x, y in floor["exits"]:
            rs.ObjectLayer(rs.AddPoint((x * u, y * u, z)), "EXIT")
    rs.EnableRedraw(True)
    rs.ZoomExtents()
    print("Test model created: 2 floors, 18 rooms (%s, 1 m = %g units)." % (sc.doc.ModelUnitSystem, u))


if __name__ == "__main__":
    build_in_rhino()
