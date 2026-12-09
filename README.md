# Mason Bee for Grasshopper

**Live area and fire-escape checks for architects working in Rhino and Grasshopper.**

Mason Bee reads a floor plan from Rhino layers, compares rooms against a client brief, and estimates walking distances to exits. The aim is to make the consequences of a design change visible while the plan is being developed.

**Computational Design Hackathon | IAAC | 9 December 2026**  
**Team:** Akshat Dayal and Sindhuja Davuluri  
**Presentation:** [View or download the presentation (PPTX)](CDHackathon_Final%20Presentation_AkshatSindhu.pptx)  
**Repository:** [iaac-maai/mason_bee_for_grasshopper](https://github.com/iaac-maai/mason_bee_for_grasshopper)

## Tool demo

[![Open the test-case demonstration video](graphics/test_office_preview.png)](graphics/tool_demo_on_test_case.mp4)

[Watch the tool demo on the test case](graphics/tool_demo_on_test_case.mp4) to see Mason Bee in use with the Rhino test model and Grasshopper definition. The thumbnail above was generated outside Rhino using the project's calculation logic.

[Watch the fire escape animation](graphics/fire_escape_gif.mp4) for a closer look at the evacuation simulation.

## What the tool does

- **Survey:** reads room outlines, names, floors, doors and exits from the Rhino document.
- **Area:** compares each room and room-type count with a CSV brief. Rooms are coloured green, orange or red for OK, under or over the target tolerance. Missing types are reported.
- **Fire Escape:** creates a distance heatmap, routes from rooms to exits and an evacuation simulation. Red people indicate an over-limit route or a room with no route; a person with no route stays in the room.
- **Move Wall:** slides a shared straight wall while updating the room outlines that meet it.
- **Build:** creates a cutaway model with walls, doors, windows, slabs and stairs from the same plan.
- **Trace:** helps turn wall lines and room labels from a CAD plan into Mason Bee layers. Its result needs manual review and correction; it is not guaranteed to work on every plan.

Area and escape results can be combined in an Excel-ready CSV report.

## Get started: original GhPython tool

The presentation's main workflow uses the original Grasshopper definition. It has been exercised in Rhino 8 on Windows; Rhino 7 support is intended but was not verified in the latest test. The original does not require the separate Hops server.

1. Open [the test Rhino model](rhino%20and%20gh/mason_bee_test_model.3dm) in Rhino.
2. Open [mason_bee_gh.gh](rhino%20and%20gh/mason_bee_gh.gh) in Grasshopper.
3. If Area cannot find its brief after the files were moved, connect a Grasshopper File Path parameter containing the full path to [tool/mason_bee_v1/data/brief.csv](tool/mason_bee_v1/data/brief.csv) to `brief_path`.
4. If Move Wall cannot find its command, connect the full path to [tool/mason_bee_v1/rhino/move_wall.py](tool/mason_bee_v1/rhino/move_wall.py) to `script_path`.
5. Use the Survey timer for live updates. Set the escape-distance limit for the project, enable the relevant Grasshopper previews, and use **Play evacuation** to show the walkers.

For component inputs, outputs, visualisation and export instructions, see the [original tool guide](tool/mason_bee_v1/README.md).

### Prepare another model

| Rhino layer | Required content |
|---|---|
| `ROOM::<Type>` | One closed, flat room outline per room. The sublayer name is its room type; the Rhino object name is its room name. |
| `DOOR` | A point at each connection between rooms. |
| `EXIT` | A point where people leave the floor, such as a street exit or protected stair. |
| `FLOORPLATE` | Optional closed floor outline for gross area and net-to-gross reporting. |

Floors are distinguished by their Z elevations. Survey reads the Rhino model units. Provide a CSV with the header `room_type,count,target_area_m2,tolerance_pct`; room types must match the layer names. See the [brief template](tool/mason_bee_v1/data/brief_template.csv). Trace can provide a starting point for an existing drawing, but check its room boundaries, doors, exits, units and floor alignment before using its output.

## How it works

```text
Rhino model -> Survey -> Area + CSV brief -> room status and report
                      -> Fire Escape      -> heatmap, routes and people
                      -> Build            -> cutaway model
```

Area measures the closed curves and checks each room against its type's target and tolerance. Fire Escape samples each floor on a grid, treats room boundaries as walls and door points as connections, then uses Dijkstra's algorithm to find distances to exits. The resolution and quality of the input geometry affect the result.

## Hybrid v2

The [v2 Grasshopper definition](rhino%20and%20gh/mason_bee_v2.gh) is an experimental hybrid: Survey, Area, Build and Move Wall remain local GhPython components, while Fire Escape and its simulation run through a Hops component and a local Python server. The split has been tested on the office model, but it has not been benchmarked against the original and is not guaranteed to be faster.

Trace was tested on a different [floor plan](rhino%20and%20gh/mason_bee_test_for_trace.3dm), producing a [review model](rhino%20and%20gh/trace_test_output.3dm) with compatible room, door, exit and floorplate layers. Some rooms were missed or merged and areas differed from their labels; the conversion used manual unit, floor-window and alignment choices. See the [test report](tool/mason_bee_v2/TRACE_TEST_REPORT.md) before relying on its output.

![Mason Bee v2 in Grasshopper with the different floor-plan test model in Rhino](graphics/trace_v2.jpeg)

V2 requires Rhino 8, the Hops plug-in and compatible Python dependencies. Follow the [v2 setup and component guide](tool/mason_bee_v2/README.md) to start the server and connect another model. The current v2 check marks a room `NO ROUTE` when any of its sampled walking cells is unreachable, so its result can differ from the original definition.

## Limitations

- **A design aid, not a fire-engineering or code-compliance check.** Select the travel-distance limit using the applicable project requirements and obtain a professional review.
- The escape analysis uses a grid and a single limit for the model. Grid size, missing door points, room geometry and exit placement affect routes and distances.
- Each floor is checked independently; a protected stair is treated as an exit and travel down the stair is not modelled.
- Area checks cover room sizes and counts, not adjacency, daylight or room shape.
- Trace needs suitable wall curves and room labels. On the supplied real-plan test, some rooms were missed or merged and some areas differed substantially from their labels. The [Trace test report](tool/mason_bee_v2/TRACE_TEST_REPORT.md) records the assumptions and results.

## Testing

From the repository root:

```powershell
python -m unittest discover -s tool/tests -v
```

The automated suite tests the calculation logic outside Rhino. It does not replace testing the Grasshopper definition, previews, interactive commands and model-specific inputs in Rhino. The most recent local run passed **42 tests**.

## Repository contents

- [`rhino and gh/`](rhino%20and%20gh/) - original and v2 definitions, test models, CAD templates and a review-only Trace output.
- [`tool/mason_bee_v1/`](tool/mason_bee_v1/) - original GhPython components, Rhino scripts, data and template generator.
- [`tool/mason_bee_v2/`](tool/mason_bee_v2/) - hybrid GhPython scripts, Hops server, Trace scripts, data and documentation.
- [`tool/mason_bee_hops/`](tool/mason_bee_hops/) - earlier Hops prototype and setup guide.
- [`graphics/`](graphics/) - project images and demonstration videos.
- [`tool/tests/`](tool/tests/) - automated logic tests.
- [Presentation (PPTX)](CDHackathon_Final%20Presentation_AkshatSindhu.pptx) - the hackathon deck, including its embedded media.

## Next steps

Test the hybrid on larger and more varied models; improve Trace and its handling of room boundaries and openings; compare grid routes with reference calculations; simplify setup; and develop clearer design feedback.

## AI usage

As disclosed in the presentation, Claude and Codex assisted with code error checks and test runs.
