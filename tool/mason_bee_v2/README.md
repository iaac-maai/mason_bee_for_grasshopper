# Mason Bee v2

This version keeps **Survey**, **Area**, **Build** and **Move Wall** as local GhPython components in Rhino/Grasshopper. **Fire Escape**, including the heatmap, routes, evacuation simulation and optional second-core search, runs through one Hops component against a local Python server. The geometry is sent to the server by Survey; it does not read the open Rhino model directly. This split moves the heavy calculation to a separate process, but has not been benchmarked and does not guarantee faster performance or a smaller memory footprint.

## Files

- `../../rhino and gh/mason_bee_v2.gh` — v2 definition; open it with your Rhino model.
- `ghpython_script/` — Survey, Area, Build, Move Wall component and the Rhino wall command.
- `hops_component/` — Fire Escape Hops server, Fire Escape script, requirements and startup script.
- `trace/` — Rhino Trace command and the separate command-line 3DM converter.
- `data/brief.csv` — example brief; `brief_template.csv` is the starting template.
- `../../rhino and gh/trace_test_output.3dm` — **review-only** output from the supplied Trace test; see `TRACE_TEST_REPORT.md`.

The earlier implementations are retained in `../mason_bee_v1/grasshopper`, `../mason_bee_v1/rhino` and `../mason_bee_hops`. Their `.gh` files and models are in `../../rhino and gh/`. Their embedded path lookup is unchanged: connect `../mason_bee_v1/data/brief.csv` and `../mason_bee_v1/rhino/move_wall.py` explicitly if those files cannot be found.

## Start v2

1. Install Hops in Rhino 8 using PackageManager. You also need a licensed Rhino 8 installation and a compatible 64-bit CPython with `rhinoinside`, `pythonnet` and `ghhops-server`. Hops and Rhino.Inside use a separate Rhino process. The server is local to this computer and listens on `127.0.0.1:5001`, leaving the older server's port 5000 available.
2. Install the packages in your preferred Python environment with `python -m pip install -r "tool/mason_bee_v2/hops_component/requirements.txt"`. Alternatively, install them into `tool/mason_bee_v2/hops_component/.dependencies` with `--target`; the startup script detects that directory. On this computer it can also reuse the earlier Hops version's local dependencies.
3. From the repository root run `& "tool/mason_bee_v2/hops_component/start_server.ps1"` in PowerShell and keep that window running. If script execution is restricted, use the commands in that file directly rather than changing security settings. A different machine must install compatible dependencies first.
4. Open your model in Rhino and open `rhino and gh/mason_bee_v2.gh` in Grasshopper. Survey reads the active Rhino document. The Fire Hops path should be `http://127.0.0.1:5001/fire`. Recompute if the server started after the definition opened. Keep the server running during use.

The definition resolves the example brief at `tool/mason_bee_v2/data/brief.csv` and the wall command at `tool/mason_bee_v2/ghpython_script/move_wall.py` relative to the repository layout. For another project, connect a File Path parameter with its CSV to Area's `brief_path`. Keep the prescribed CSV headers and use the exact room types from your model. The report path may also be connected explicitly; otherwise the local Area component writes beside the `.gh` file when `export` is pressed.

## Prepare a model

Draw one closed planar room curve per room on `ROOM::<Type>` layers, with object names for room names; put connection points on `DOOR`, exits on `EXIT`, and optional closed floor outlines on `FLOORPLATE`. The sublayer type must match the brief. Floors are identified by their Z elevation. Survey outputs the room curves, types, names, elevations, doors, exits, floorplates, unit scale and log. Keep the room lists in matching order. The one-second Survey timer is enabled so the checks follow changes to Rhino. It also triggers Hops requests while the model is idle; right-click the timer and lock it to pause live updates, or increase its interval for a large model.

Area's fills and room colours feed a Custom Preview; `label_pts` and `labels` feed Text Tag 3D; `room_report`, `type_report`, `summary` and `log` feed Panels. Build returns walls, glass, slabs, stairs, door leaves and linework to Custom Previews. Move Wall uses the local button and Rhino command: click a straight room boundary, then set the position. It is not a Hops operation.

Fire Hops receives rooms, names, floors, doors, exits and scale from Survey. Supply `max_distance`, `cell`, `door_radius`, `play`, `sim_time`, `walk_speed`, `second_core`, `core_step` and `core_size`. The example values are 25 m, 0.5 m, 0.6 m, false, 0 s, 1.2 m/s, false, 2 m and 5 m respectively. Use the actual project travel limit; the sample value is not a code determination. Fire returns the `heatmap`, `routes`, worst-point `label_pts` and `labels`, `report`, animated `people` and RGB `people_colours`, exit `signs` and labels, `clock`, per-room `escape_m`, `escape_status`, `walk_s`, suggested `core` and `core_report`, and `log`. The three per-room escape outputs feed local Area for the combined report. Colour text outputs use the included local RGB-to-colour component in the definition.

The viewport previews are connected: area colours, building, routes, people, exit signs and labels are visible. Local component previews are hidden to prevent Grasshopper's default red geometry overlay; named Custom Preview components control the display. Use Shaded mode for the optional heatmap.

The **Play evacuation** toggle controls the Hops animation trigger. When on, the half-second trigger updates the walking people and exit signs; turn it off to stop that trigger. The **Simulation time (s)** slider remains connected for manual scrubbing when Play is off, but slider animation needs further investigation. The separate Survey timer remains enabled for model updates. Both timers can increase load; lock the Survey timer if live model updates are not needed. Enable **Suggest second core** to calculate its suggestion. Simulation and a suggested core are design aids and require review.

## Trace

The shared Trace algorithm was tested on a [different floor plan](../../rhino%20and%20gh/mason_bee_test_for_trace.3dm), producing a [review model](../../rhino%20and%20gh/trace_test_output.3dm) with compatible room, door, exit and floorplate layers. Some rooms were missed or merged and areas differed from the drawing labels. Units, floor windows and alignment were selected manually for the test. Review the [test report](TRACE_TEST_REPORT.md) and correct the output before using it.

![Mason Bee v2 in Grasshopper with the different floor-plan test model in Rhino](../../graphics/trace_v2.jpeg)

`trace/mason_bee_trace.py` is a Rhino command, not a Grasshopper or Hops component. In Rhino 8 run it with ScriptEditor or `_RunPythonScript`, select one floor's **relevant wall curves and room-name text**, and set floor number, floor height and maximum door opening. Inspect the inferred rooms, doors, exits, floorplate, names and units before running checks. Furniture, blocks, hatches, poor linework, wide or missing openings, unlabelled rooms, curved walls and plans drawn at different XY positions can all require manual correction. Run one floor at a time; when floors are drawn at different XY locations in the original plan, align them before stacking if using the second-core feature.

The test source declares millimetres but appears to use inch-sized coordinates. The supplied output was generated for review using an inch assumption and manually chosen floor windows and alignment. The conversion is **not verified for arbitrary plans**. See `TRACE_TEST_REPORT.md` for the real-plan results and discrepancies. `trace_3dm.py` is a separate optional headless path requiring a functioning `rhino3dm` installation; it was not run end to end on this machine because that library failed to load its native DLL.

## Verification

The new hybrid was checked against the supplied test office: Survey returned 18 rooms, 16 doors and 3 exits; local Area returned 18 fills and 980 m² net; Fire Hops returned a heatmap and 18 room reports, including three rooms with no complete route on the analysis grid; local Build returned 179 wall Breps and two slabs. The Move Wall component located its local command, but an interactive wall move was not exercised in this v2 run. The Play toggle starts the Hops animation trigger, and two completed frames showed different walker positions. The second-core calculation returned two core outlines and a report. Slider animation needs further testing. A temporary door point was detected by the live timer and then removed. V2 reports `NO ROUTE` when any grid cell belonging to a room cannot reach an exit, matching the second-core baseline; grid resolution can affect this conservative result. The report export button, long-running animation performance and other Rhino versions require further testing. Run `python -m unittest discover -s tool/tests -v` from the repository root for the original logic suite.
