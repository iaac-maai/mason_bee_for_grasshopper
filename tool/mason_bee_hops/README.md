# Mason Bee via Hops

This is an experimental Hops interface for the existing Mason Bee scripts. It exposes **Area**, **Fire Escape**, and **Build** as three Hops URLs. It reuses the scripts in `../mason_bee_v1/grasshopper` so keep the whole `tool` folder together. It does not replace the original Grasshopper definition.

**Tested with the supplied model:** `../../rhino and gh/Mason_Bee_Hops_Test.gh` connects a local Survey to Hops Area, Fire Escape and Build. The Area check returned 18 fills and 980 m?, Fire Escape returned 18 room results with 2 failures, and Build returned 181 walls and 2 slabs. Animation, report export, second-core calculation, and custom preview styling have not been verified through Hops.

## Architecture and requirements

- Windows, Rhino 8 and Grasshopper, Hops installed via Rhino PackageManager, plus a working Rhino license.
- A separate 64-bit CPython environment compatible with Rhino.Inside, `rhinoinside`, `pythonnet`, and `ghhops-server`. Hops and Rhino.Inside package versions must be compatible with your Python and Rhino installation. McNeel's guidance: https://developer.rhino3d.com/guides/rhinocommon/rhino-inside-cpython/ and https://developer.rhino3d.com/guides/compute/hops-component/ .
- The server runs a separate headless Rhino instance on the same computer. It does **not** see your open model. The local Survey component reads the active Rhino document and sends copies of the geometry and metadata to Hops. The original Move Wall component runs locally: clicking, previewing and editing the active model cannot be done on the Hops server.
- The server binds to `127.0.0.1:5000` only. It is not a public web service. Keep it running while using the components. Avoid using it for untrusted requests: it accepts local file paths for reading a brief and writing a report.

In a terminal with the compatible environment active, install the packages using its Python:

```powershell
python -m pip install rhinoinside pythonnet ghhops-server
$env:PYTHONPATH = (Resolve-Path "tool/mason_bee_hops/.dependencies").Path
python "tool/mason_bee_hops/mason_bee_hops.py"
```

Run from the repository root or use the script's full path. The server should print its three URLs. Dependencies are not bundled, and Rhino.Inside startup can take a while. If port 5000 is occupied, stop the other service or change the port in the server and use that port in the URLs below.

## Local Survey and Move Wall

Open the existing `../../rhino and gh/mason_bee_gh.gh`, or set up `../mason_bee_v1/grasshopper/survey.py` as described in `../mason_bee_v1/README.md`. The Survey Python component remains **local** in Grasshopper. It outputs room curves, room types, names, elevations, doors, exits, optional floorplates and model unit scale. Connect its Timer for model updates. Keep the lists in their original order; flatten each Survey output when connecting to Hops so all room items arrive as one list. Do not separately reorder names, types or floors.

Move Wall remains the original local `../mason_bee_v1/grasshopper/mason_bee_move_wall.py` component. Set its `script_path` to the full path of `../mason_bee_v1/rhino/move_wall.py`; use the button and click the wall in Rhino. Survey then updates and sends the changed geometry to Hops. This is a hybrid setup, not one single Hops component.

## Make the three Hops components

In Grasshopper, add three **Hops** components. Double-click each and enter its URL:

- Area: `http://127.0.0.1:5000/area-basic` (the tested basic version) or `/area` (includes escape and floorplate inputs)
- Fire Escape: `http://127.0.0.1:5000/fire`
- Build: `http://127.0.0.1:5000/build`

When Hops retrieves the endpoint definition, its inputs and outputs appear. Connect the values below. Supply every non-optional input explicitly; Hops does not inherit the original GH components' default inputs. For lists, flatten the wires and preserve ordering. The installed `ghhops-server` version may still require optional inputs to be present in the request: connect all inputs, using an empty list where applicable and a text value for `report_path` even when export is off. Handling of empty lists needs verification with your Hops version. Check the Hops component error message if it does not solve.

### Common inputs

| Input | Connection |
|---|---|
| `rooms` | Survey `rooms`; closed planar room curves |
| `room_types` | Survey `room_types` (Area and Build only) |
| `room_names` | Survey `room_names` |
| `room_floors` | Survey `room_floors`, in model units |
| `doors`, `exits` | Survey points (Fire and Build); Fire needs at least one exit |
| `unit_scale` | Survey `unit_scale`: 1 for metres, 0.001 for millimetres |

### Area inputs

| Input | Connection |
|---|---|
| `brief_path` | Text panel with the **full server-side path** to `tool/mason_bee_v1/data/brief.csv` or another brief. The server reads this path, not the Grasshopper file's folder. |
| `default_tol` | Number, 10 for 10% |
| `export` | Boolean toggle; false normally. When true each solve can write the report. |
| `report_path` | Full writable server-side CSV path; required when export is true. Do not leave this empty when exporting. |
| `escape_m`, `escape_status`, `walk_s` (full `/area` only) | Corresponding Fire outputs, aligned with Survey rooms. -1 means no route. Use an empty list if not combining checks, subject to Hops empty-list support. |
| `floorplates` | Survey `floorplates` for gross area / net-to-gross; supply an empty list when there are none, subject to Hops empty-list support. |

Area outputs: `fills` to **Custom Preview Geometry**; `colours` through the RGB conversion below to that preview's **Material**; `label_pts` and `labels` to a **Text Tag 3D** Location and Text. Connect `room_report`, `type_report`, `summary` and `log` to Panels. The export path is on the server computer and overwrites that report when export is true.

### Fire Escape inputs

| Input | Connection / typical value |
|---|---|
| `max_distance` | Slider: 25 metres, or the project-specific travel-distance limit |
| `cell` | Number: 0.5 m grid |
| `door_radius` | Number: 0.6 m |
| `play` | Boolean: true uses the server clock. The Hops component must be re-solved by a local timer to animate. |
| `sim_time` | Seconds; used when `play` is false |
| `walk_speed` | 1.2 m/s |
| `second_core` | Boolean toggle; true calculates a suggested core |
| `core_step` | 2 m candidate spacing |
| `core_size` | 5 m drawn square side |

Fire outputs: `heatmap` to a **Mesh** parameter with preview on (Shaded Rhino viewport); `routes` to **Custom Preview Geometry** and use a colour swatch for Material. Connect `label_pts`/`labels`, `sign_pts`/`sign_labels`, and `core_pt`/a suitable text label to **Text Tag 3D** components. Show `people` with Custom Preview and the converted `people_colours`; show `signs` with a Mesh parameter; show `core` with Custom Preview and a colour swatch. Connect `report`, `clock`, `core_report`, and `log` to Panels. `escape_m`, `escape_status` and `walk_s` connect to Area for combined export. `colours` contains one status colour per room and can be converted as below.

The simulation sends geometry over Hops on every solve and may be slower than the original local component. Use a timer with a conservative interval and disable second-core calculation if it is too slow. The second-core result is a design suggestion, not proof of code compliance.

### Build inputs and outputs

Connect the common inputs plus `wall_height` (1.2 metres for a cutaway, 3 for full-height walls). Connect each of `walls`, `glass`, `slabs`, `stairs` and `door_leaves` to a separate **Custom Preview** Geometry input and a colour swatch to its Material input. Connect `plan_lines` and `outlines` to separate Custom Preview components with dark colour swatches. Connect `log` to a Panel.

### Convert RGB outputs for Custom Preview

The Python Hops server interface does not expose a native colour parameter. `colours` and `people_colours` are text strings such as `90,190,110`. Create a local Grasshopper Python component, paste `rgb_to_colours.py`, name its input `rgb` and set it to **List Access**; name its output `colours`. Connect the Hops colour output to `rgb` and the resulting `colours` to Custom Preview Material. Use a separate converter for each colour list.

## Troubleshooting

- **No component inputs appear / connection refused:** start the server, check its console for errors, confirm the URL and port, then reload the Hops component.
- **Rhino.Inside import or license failure:** use a supported 64-bit CPython and Rhino.Inside installation, and verify Rhino is licensed. Do not assume Rhino's embedded Python and your terminal Python are the same environment.
- **No brief or report:** use absolute paths valid on the machine running the server. Provide `report_path` when exporting.
- **No rooms / unexpected routes:** inspect Survey's log and lists, flatten them, and verify layer names, closed room curves, doors and exits. A `NO ROUTE` result needs investigation; it is not automatically a software error.
- **List matching or type errors:** ensure the room metadata lists have the same item count and order as the room curves, and connect correctly typed numbers, booleans and geometry.
- **Cached core result looks inconsistent:** turn the core toggle off/on and re-solve; compare against the Fire report. The existing analysis uses an in-process cache and its behavior across Hops requests needs integration testing.

The saved test file uses absolute paths for its brief and report; update those panels if you move the project. Its local dependencies are in `.dependencies`, ignored by Git; install them again on another computer.

## Preview controls in the supplied test file

The test definition connects Hops outputs to named Custom Preview, Mesh, Text Tag 3D and Panel components. Building geometry, escape routes and escape labels have their preview on by default. Area colours and labels, the heatmap, walking people, exit signs and the suggested core are connected but initially hidden to avoid overlapping displays. In Grasshopper, right-click a named component marked `(enable)` and turn **Preview** on; turn off another preview if it obscures the result. Use a Shaded Rhino viewport for the coloured heatmap. The second-core input must also be set to True before any core geometry is generated. The simulation requires the Fire component to be re-solved to advance.

The previous Hops definition and models are now in `../../rhino and gh/`. Existing absolute paths inside legacy definitions may need updating after relocation.
