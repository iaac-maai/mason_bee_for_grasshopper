# Mason Bee

*Why the name: a mason bee builds its nest as a row of separate cells, each one sized for its use, walled with mud and with a way out. Mason Bee checks the same two things in a plan: is every room the right size, and can everyone get out?*

Two live checks for architects working in Rhino / Grasshopper. Draw the rooms once, and the checks follow every change in the model:

| Component | What the designer gives it | What comes back | Why it earns a component |
|---|---|---|---|
| **Survey** | Room outlines on `ROOM::<Type>` layers, `DOOR` and `EXIT` points | Rooms, types, names, floors, doors and exits, read straight from the layers | One shared reader: draw on layers, never "Set multiple curves" again |
| **Mason Bee Area** | The rooms, plus the client's brief (`brief.csv`) | Every room coloured green (OK), red (area exceeded) or orange (too small), missing room types, area per floor, an Excel-ready report | Area schedules live in Excel and drift away from the model. Mason Bee Area keeps them in sync, live |
| **Mason Bee Fire Escape** | The rooms, doors, exits and a travel distance limit | A heatmap of walking distance to the nearest exit, the escape route from each room's worst point, rooms over the limit flagged | Escape distances are checked by hand, late. Mason Bee Fire Escape checks them while you draw. It can also suggest where a second stair core would help most |
| **Mason Bee Move Wall** | A button press, then a click on a wall in Rhino | The wall slides on an orthogonal guide; every room that shares it follows, and the checks update | Rooms share walls: moving one outline by hand leaves gaps or overlaps |
| **Mason Bee Build** | The same rooms, doors and exits | A cut-away model of the building: thick walls, doors with swings, windows, floor slabs and stairs | A plan you can show a client, not just a diagram, built from the same layers |

![Preview of Mason Bee Area and Mason Bee Fire Escape on the test office](preview/test_office_preview.png)

*The preview above was made outside Rhino, from the same code, to check the logic.*

---

## Folder

```
tool/
├── grasshopper/
│   ├── survey.py      # reads the Rhino model by layer (shared)
│   ├── mason_bee_area.py       # area check against the brief
│   ├── mason_bee_fire_escape.py      # escape distance check, evacuation, second-core suggestion
│   ├── mason_bee_build.py      # the plan as a model: walls, doors, windows, slabs, stairs
│   ├── mason_bee_move_wall.py  # a Grasshopper button for MoveWall (rhino/move_wall.py)
│   └── mason_bee.gh            # the Grasshopper definition with all four components
├── rhino/
│   ├── generate_test_model.py   # draws a 2-floor test office
│   ├── move_wall.py             # MoveWall: slide a shared wall, every room on it follows
│   ├── mason_bee_trace.py         # Mason Bee Trace: makes the Mason Bee layers from a plain CAD plan
│   └── trace_3dm.py             # Mason Bee Trace on a .3dm file, outside Rhino (rhino3dm)
├── data/
│   ├── brief.csv                # the test office brief: room_type, count, target_area_m2, tolerance_pct
│   ├── brief_template.csv       # blank brief to fill in for a new plan
│   └── project_questionnaire.csv  # questions to answer before testing a new plan
├── templates/
│   ├── mason_bee_template.3dm     # Rhino file with the Mason Bee layers and a floor plate per floor
│   ├── mason_bee_template.dxf     # the same for AutoCAD (Save As DWG); rooms on ROOM-<Type>
│   └── make_templates.py        # rebuilds both
├── tests/
│   └── test_tools.py  # tests of the logic, outside Rhino
└── preview/           # images for the README and slides
```

---

## The brief (`data/brief.csv`)

The brief is a plain **CSV** table, so you can write it in **Excel** or Google Sheets. One row per room type:

| room_type | count | target_area_m2 | tolerance_pct |
|---|---|---|---|
| Office | 4 | 60 | 10 |
| Meeting | 4 | 30 | 10 |

- `room_type` must match the layer name after `ROOM::` (case doesn't matter).
- `tolerance_pct` is optional; empty means `default_tol` (10 %).
- In Excel: **File → Save As → "CSV UTF-8 (Comma delimited) (*.csv)"**. Keep the header row exactly as above. Mason Bee Area does not read `.xlsx` directly. CSV works in Rhino 7 and 8 without any extra library.
- A brief from a client often comes as a room schedule: copy its type, number and area columns into this format.

## How to draw a model for Mason Bee

| Layer | What goes on it |
|---|---|
| `ROOM::Office`, `ROOM::Meeting`, ... | One **closed, flat curve** per room. The sublayer name is the room type and must match `room_type` in the brief. The object name (Properties panel) is the room name. |
| `DOOR` | A **point** where you can walk from one room into the next, on the shared wall |
| `EXIT` | A **point** where people leave the floor: the street door, or inside a protected stair |

Rooms on different floors are told apart by their height (Z). Units can be metres or millimetres: Survey reads the model units.

**Quick start:** run `rhino/generate_test_model.py` in Rhino (Rhino 8: `ScriptEditor`, then open and run the file. Rhino 7: `_RunPythonScript`). It draws the test office above, in the document's units (metres or millimetres both work).

From a terminal, with Rhino 8 open (run `ScriptEditor` once in Rhino first if `rhinocode list` shows nothing):

```bash
# Windows: "C:\Program Files\Rhino 8\System\RhinoCode.exe"   macOS: "/Applications/Rhino 8.app/Contents/Resources/bin/rhinocode"
rhinocode list
rhinocode script rhino/generate_test_model.py
```

If `rhinocode list` stays empty (Rhino only connects after `ScriptEditor` has been opened once in that session), start a new Rhino that runs the script directly. This was tested on Windows with Rhino 8; note there are **no** quotes around the script path:

```bash
"C:\Program Files\Rhino 8\System\Rhino.exe" /nosplash /runscript="_-RunPythonScript C:\path\to\tool\rhino\generate_test_model.py"
```

If the path contains spaces, this form won't work: open `ScriptEditor` in Rhino and run the file from there instead.

---

## Testing a new plan

1. **Fill in** `data/project_questionnaire.csv` (units, floor height, fire code limit, where the exits are) and `data/brief_template.csv` (one row per room type). Both open in Excel; save as **CSV UTF-8**.
2. **Get the plan into Mason Bee layers**, one of three ways:
   - **Draw it** in `../rhino and gh/mason_bee_template.3dm` (or `.dxf` in AutoCAD): replace the floor-plate rectangles, trace rooms on the `ROOM::<Type>` sublayers, add `DOOR` and `EXIT` points.
   - **Let Mason Bee Trace make the layers** (below) from an imported DWG/DXF.
   - Name your own layers `ROOM::<Type>` (or `ROOM-<Type>` in a DWG), `DOOR`, `EXIT`, `FLOORPLATE`.
3. Open the Grasshopper definition, point Mason Bee Area's `brief_path` at your brief, set `max_distance` from the questionnaire.

## Mason Bee Trace: let Mason Bee make the layers

A DWG plan is loose wall lines plus room-name texts. **Mason Bee Trace** turns one floor of it into Mason Bee layers:

1. Import the DWG/DXF into Rhino. Run `rhino/mason_bee_trace.py` (alias `TT`: `! _-RunPythonScript "C:\...\tool\rhino\mason_bee_trace.py"`).
2. **Window-select one floor**: its wall lines and room labels (furniture can come along; hatches, blocks and dimensions are skipped). Set `Floor` (0 = ground), `FloorHeight_m` and `MaxDoor_m`, press Enter.
3. Trace draws every **labelled** space as a closed outline on `ROOM::<Type>` (the type comes from the label: "Master Bedroom 17'-4½" x 13'-6"" → `Bedroom`), puts a `DOOR` point where two spaces meet in an opening, `EXIT` points where the ground floor opens to the outside, on ground-floor verandahs/terraces and at `UP`/`DN`/`STAIR`/`EXIT` texts, and the floor outline on `FLOORPLATE`. Unlabelled spaces that link rooms become `Circulation`.
4. **Units check:** if the label sizes say the drawing is in inches but the file says millimetres (a common DWG import problem), Trace offers to fix the file units.
5. Repeat for each floor. Then fix by hand what Trace got wrong (see its notes in the command line): add missing `DOOR` points, split merged rooms, delete scraps.

Outside Rhino (batch, or to check a file): `python rhino/trace_3dm.py plan.3dm out.3dm --units inches --layers 0 --floor "Ground:0:x0,y0,x1,y1" --floor "First:1:..."` writes a Mason Bee-ready `out.3dm` in metres and `out_brief.csv`, a starting brief from the labels.

How it works: the floor is rasterised into 5 cm cells; wall lines block cells. Openings up to `MaxDoor_m` are closed by growing the walls, each room label floods its space, small rooms (toilets, stores) get a seed at their label, then all spaces grow back at the same pace into doorways and corners. Where two spaces meet there is a door. X symbols across voids and lifts are ignored, door leaves are removed where the swing arc is drawn, and outlines are traced from the cells and simplified.

---

## Editing walls: MoveWall

Rooms share walls, so moving one outline by hand leaves gaps or overlaps. **MoveWall** moves the wall itself:

1. **In Grasshopper:** press the **Move a wall** button in `mason_bee.gh` (the **Mason Bee Move Wall** component, `grasshopper/mason_bee_move_wall.py`). It starts the command in Rhino as soon as Grasshopper has finished solving.
   **Or in Rhino:** run `rhino/move_wall.py` (Rhino 8: `_-RunPythonScript` + the path, or from the ScriptEditor). Better, make an alias once: **Options → Aliases → New**, alias `MW`, macro `! _-RunPythonScript "C:\...\tool\rhino\move_wall.py"`.
2. **Click a wall** in any view (the Top view is easiest).
3. **Move the mouse:** the wall slides on an orthogonal guide (perpendicular to the wall), with a red live preview of every room that changes. Snaps work. Or **type a distance** + Enter (negative = the other way).
4. **Click to place.** Every room sharing that straight wall updates, and rooms meeting it at a T-junction stretch with it. Only that floor changes. **Ctrl+Z** undoes it in one step.

With Survey's Timer running, Mason Bee Area and Mason Bee Fire Escape update right after the click. On the test office, slide the L01 wall between Meeting 1 and Meeting 2 two metres west: both become 30 m², and red and orange turn green.

## Set up the Grasshopper definition

Make the script components (or open `../rhino and gh/mason_bee.gh`, which has all five wired): Rhino 8: **Maths > Script > Python 3 Script**. Rhino 7: **Maths > Script > GhPython Script**. Paste a file into each, then add the inputs and outputs below (zoom in on the component to get the + / − buttons; right-click an input to set its **access** and **type hint**).

⚠️ **The two settings that matter:** every input marked *List* must be set to **List Access**, and the geometry inputs need the **type hint** shown (`Curve`, `Point3d`). Otherwise the component runs once per room, or receives IDs instead of geometry.

### Survey (`survey.py`)

| Inputs (all optional) | Outputs |
|---|---|
| `refresh`, `room_layer`, `door_layer`, `exit_layer`, `plate_layer` | `rooms`, `room_types`, `room_names`, `room_floors`, `doors`, `exits`, `floorplates`, `unit_scale`, `log` |

**Live updates:** Survey reads the Rhino document, but Grasshopper does not know when you edit Rhino objects. Add a **Timer** (Params > Util > Timer), set it to 500 ms, and drag its wire onto Survey. Now every change in Rhino shows up within half a second.

### Mason Bee Area (`mason_bee_area.py`)

| Input | Access / type hint | Connect to |
|---|---|---|
| `rooms` | List / Curve | Survey `rooms` |
| `room_types`, `room_names`, `room_floors` | List | Survey |
| `unit_scale` | Item / float | Survey |
| `brief_path` | Item / str | optional, a **File Path** param for another brief. Empty = `brief.csv` next to the `.gh` file, or `../data/brief.csv` (for relocated legacy definitions, connect `tool/data/brief.csv` explicitly) |
| `default_tol` | Item / float | optional, default 10 % |
| `export` | Item / bool | a **Button**: writes the report |
| `report_path` | Item / str | optional, default `area_report.csv` next to the `.gh` file |
| `escape_m`, `escape_status`, `walk_s` | List | optional: Mason Bee Fire Escape's outputs of the same names. They add escape distance, escape status and walking time per room to the export |
| `floorplates` | List / Curve | optional: Survey `floorplates`. Adds gross area per floor and **net-to-gross efficiency** to the summary and the export |

Outputs: `fills`, `colours`, `label_pts`, `labels`, `room_report`, `type_report`, `summary`, `log`.

Display: **Custom Preview** (Display > Preview) with `fills` → Geometry and `colours` → Material. **Text Tag 3D** (Display > Dimensions) with `label_pts` → Location, `labels` → Text, size about 0.3. **Panels** for `summary`, `type_report`, `room_report`.

### Mason Bee Fire Escape (`mason_bee_fire_escape.py`)

| Input | Access / type hint | Connect to |
|---|---|---|
| `rooms` | List / Curve | Survey `rooms` |
| `room_names`, `room_floors` | List | Survey |
| `doors`, `exits` | List / Point3d | Survey |
| `unit_scale` | Item / float | Survey |
| `max_distance` | Item / float | a Number Slider, metres (default 25) |
| `cell` | Item / float | optional, grid size in metres (default 0.5) |
| `door_radius` | Item / float | optional, metres (default 0.6) |
| `play` | Item / bool | optional, a **Boolean Toggle**: people walk out and exit signs blink |
| `sim_time` | Item / float | optional, a Number Slider 0–40 (seconds) to scrub the simulation when `play` is off |
| `walk_speed` | Item / float | optional, metres per second (default 1.2) |
| `second_core` | Item / bool | optional, a **Boolean Toggle**: suggest where a second stair core helps most |
| `core_step` | Item / float | optional, metres between tested spots (default 2) |
| `core_size` | Item / float | optional, side of the square drawn for the core, metres (default 5) |

Outputs: `heatmap`, `routes`, `label_pts`, `labels`, `colours`, `report`, `people`, `people_colours`, `signs`, `sign_pts`, `sign_labels`, `clock`, `escape_m`, `escape_status`, `walk_s`, `core`, `core_pt`, `core_report`, `log`.

**One Excel report for both checks:** wire Mason Bee Fire Escape's `escape_m`, `escape_status` and `walk_s` into Mason Bee Area's inputs of the same names. Mason Bee Area's `area_report.csv` then lists, per room, its area, target, status, **escape distance (m), escape status and walking time (s)**. The summary also counts rooms over the travel limit and gives the longest escape route.

Display: `heatmap` and `signs` show their own colours (use a Shaded viewport). Show `routes` with a Custom Preview in a strong colour, and the labels with Text Tag 3D.

**Evacuation simulation.** A person walks every escape route at `walk_speed`, from the room's furthest point to its exit. Green people reach the exit within the limit; red people don't. Above every exit, a green EXIT box blinks once a second.
- Show `people` with a **Custom Preview** (`people` → Geometry, `people_colours` → Material). `sign_pts` + `sign_labels` go to a Text Tag 3D, and `clock` goes to a Panel.
- **Live:** set `play` to True and drag a **Timer** (set to 50–100 ms) onto Mason Bee Fire Escape. The walking grid is cached, so only the people are redrawn each frame.
- **For a video:** leave `play` off, right-click the `sim_time` slider → **Animate…**, and Grasshopper saves one image per frame.
- `report` also gives each room's walking time to the exit at that speed.

**Second core.** With `second_core` on, Mason Bee Fire Escape tries a new stair at every spot on a `core_step` grid and finds the one that cuts the longest escape route the most.
- A spot is only tried if it is inside a room on **every** floor (a stair goes through the whole building), and not in a corridor, circulation, stair or lobby room.
- Each spot is tested as an extra exit on every floor. Spots are ranked by the longest remaining route, then by the number of rooms still too far.
- Show `core` (one square per floor) with a Custom Preview in a strong colour, `core_pt` with a Text Tag 3D, and `core_report` in a Panel. The report gives the route before and after for every room that improves, and two other good spots.
- The result is cached, so it runs once (about 6 s in Rhino on the test office), not on every Timer frame.
- **To accept it**, draw the stair there and put an `EXIT` point inside it. Mason Bee Fire Escape then checks the new layout.

### Mason Bee Move Wall (`mason_bee_move_wall.py`)

| Input | Access / type hint | Connect to |
|---|---|---|
| `move` | Item / bool | a **Button** (Params > Input > Button) |
| `script_path` | Item / str | optional, path to `move_wall.py`. For relocated legacy definitions, provide the full path to `tool/rhino/move_wall.py` |

Output: `log`. Press the button, then click a wall in Rhino and slide it (see *Editing walls: MoveWall* above). The command cannot run while Grasshopper is solving, so the button books it for the moment Rhino is idle.

### Mason Bee Build (`mason_bee_build.py`): the building, for screenshots

Turns the same room outlines into a cut-away model, so the plan reads like a building and not a diagram:
- **Walls:** 0.30 m on the outside, 0.12 m inside. A wall that two rooms share is built once.
- **Doors and windows:** an opening with a door leaf and its swing at every `DOOR` point, and at `EXIT` points that sit on a wall. Doors swing into rooms, not into the corridor, and outside doors swing outwards. Windows run along the outside walls.
- **Slabs and stairs:** a floor slab under every floor, with a hole where the stair comes up. Rooms whose type or name says "stair" get a dog-leg stair up to the next floor.
- Walls are cut at `wall_height` (default 1.2 m), like a plan. Set it to 3 for full-height walls.

Inputs: `rooms`, `room_types`, `room_names`, `room_floors`, `doors`, `exits`, `unit_scale` (all from Survey) and `wall_height`.
Outputs: `walls`, `glass`, `slabs`, `stairs`, `door_leaves`, `plan_lines` (door swings), `outlines` (wall edges: the dark double lines) and `log`. Give each output its own Custom Preview colour.

In `mason_bee.gh`, Mason Bee Fire Escape's own preview is off, so the heatmap is hidden behind the building. The blinking EXIT boxes have their own preview. To see the heatmap, right-click Mason Bee Fire Escape and turn Preview back on.

### If something is wrong

| What you see | Fix |
|---|---|
| Mason Bee Area or Mason Bee Fire Escape runs many times (one result per room) | Set `rooms`, `room_types`, `room_names`, `room_floors`, `doors`, `exits` to **List Access** |
| `'Guid' object has no attribute ...` | Set the type hint to `Curve` (`rooms`) or `Point3d` (`doors`, `exits`) |
| Survey says `0 rooms` | Check the layer names (`ROOM::Office`, not `Rooms::Office`) and that the layers are on |
| Every room is UNDER | Rooms drawn in metres in a millimetre file (or the other way). Check `unit_scale` and the log line `units:` |
| `brief_path does not exist` | Point the File Path param at `data/brief.csv` |
| Changes in Rhino do not show | Wire a Timer onto Survey (see above) |
| Phone Booth `MISSING 4` on the test office | Expected: the test model has no phone booths, so Mason Bee Area has something to flag |

---

## How it works (system architecture)

```
Rhino model (layers)                       brief.csv
  ROOM::<Type>, DOOR, EXIT                      │
        │                                       │
        ▼                                       ▼
    SURVEY ── rooms, types, floors ──────►  MASON BEE AREA ──► coloured rooms, labels, report panels, area_report.csv
        │
        └── rooms, doors, exits ─────────►  MASON BEE FIRE ESCAPE ──► distance heatmap, escape routes, flagged rooms
```

- **Mason Bee Area** measures each outline (`AreaMassProperties`), converts to m², matches the room type to the brief (case does not matter) and compares the area with the target ± tolerance. Then it counts rooms per type against the brief.
- **Mason Bee Fire Escape** turns each floor into a grid of cells. A cell belongs to the room it is in. You can walk freely inside a room, but you can cross into another room only near a `DOOR` point: room outlines act as walls. **Dijkstra's shortest-path algorithm** spreads out from all `EXIT` points at once and gives every cell its walking distance to the nearest exit. The furthest cell of each room is its worst point, and its route is traced back to the exit.

## Limits

- Rooms must be **closed, flat curves** on the right layers. A wrong layer name means a wrong room type.
- Mason Bee Fire Escape walks on a grid in 8 directions: distances can be a few percent longer than the true shortest route. Cell centres are half a cell away from walls.
- Room outlines are the walls. Furniture, columns and internal partitions without their own outline are ignored.
- Each floor is checked on its own: stairs count as exits, travel down the stair is not measured.
- One distance limit for the whole model. Real fire codes vary with use, sprinklers, and one-way vs two-way escape (for example 18 m vs 45 m for offices in England). **This is a design aid, not a fire engineering check.**
- The brief compares areas per room type. It does not check adjacencies, daylight or shapes.
- **Mason Bee Trace** needs room labels and walls drawn as lines; on a real house plan (3 floors, 38 rooms traced) the large rooms came out close to their labelled sizes, but small rooms split by shower or counter lines came out too small, open-plan spaces merge into one room, and doorways drawn as closed lines (no swing arc) give no `DOOR` point. Check its result and fix it by hand before trusting the numbers.

## Checked in Rhino 8

All four scripts were run inside Rhino 8 (Windows, Python 3) on the test office, with no errors:

| Tool | Result |
|---|---|
| Survey | 18 rooms, 16 doors, 3 exits, 2 floors, metres |
| Mason Bee Area | Net area 900 m² of 904 m² in the brief. L01 Meeting 1 OVER (42 / 30 m², +40 %), L01 Meeting 2 UNDER (18 / 30 m², −40 %), Phone Booth MISSING 4. Room types OK: 6 of 8 |
| Mason Bee Fire Escape | 18 rooms checked, 3 over 25 m, all on L01 (stair is the only exit): Office A 30.1 m, Open Office 29.6 m, Corridor 27.3 m. Heatmap of 3,602 cells |
| Mason Bee Fire Escape, second core | Best of 84 spots: x 9, y 9, in the Open Office on both floors. Longest route 30.1 m → 14.6 m, rooms over 25 m 3 → 0 |
| Mason Bee Build | 2 floors: 116 wall pieces, 17 door openings, 43 windows, a 20-step stair, 2 slabs |

## Run the tests (outside Rhino)

From the `tool/` folder:

```bash
python -m unittest discover -s tests -v
```

**Relocated legacy definitions:** `.gh`, `.3dm` and CAD template files are in `../rhino and gh/`. Their embedded scripts retain the original lookup rules; connect `tool/data/brief.csv` and `tool/rhino/move_wall.py` explicitly if their default paths are not found. The v2 definition and setup are described in [mason_bee_v2/README.md](mason_bee_v2/README.md).
