# Trace test report — supplied architectural plan

Source: `../../rhino and gh/mason_bee_test_for_trace.3dm`. The source was read without editing it. The review output is `../../rhino and gh/trace_test_output.3dm`; the generated starting schedule is `data/trace_test_brief.csv`. The schedule is a draft based on labels and measured outlines, not a client-approved brief.

## Method

The file declares millimetres, while room dimensions and model coordinates suggest the geometry may be drawn in inches. For this test only, the geometry was interpreted as inches (1 unit = 0.0254 m). Three rectangular floor windows were selected from the drawing; relevant layer `0` and `Doors` curves and annotation texts were extracted using RhinoCommon. The reusable `trace_floor` algorithm was run on each window. Floors were shifted in Y by 900 and 1800 drawing units and placed at Z = 0, 3.2 and 6.4 m for review. These manual window, unit and alignment choices are specific to this file; they are not inferred automatically by the general Trace command.

| Floor | Rooms | Doors | Exits | Floorplate |
|---|---:|---:|---:|---|
| Ground | 14 | 5 | 1 | Yes |
| First | 11 | 8 | 1 | Yes |
| Second | 12 | 8 | 1 | Yes |

The review file contains 37 closed room polylines, 21 door points, 3 exit points and 3 floorplates. A read-back check confirmed `ROOM::<Type>`, `DOOR`, `EXIT` and `FLOORPLATE` layer names. This confirms structural compatibility with Survey's input conventions; it does not prove that these locations are architecturally correct.

## Material findings

- Ground-floor Living & Dining traced at about 12.8 m², while its label implies about 35.1 m². Other ground-floor room discrepancies include Kitchen, about 9.5 m² versus 22.1 m², and Elders Bedroom, about 11.2 m² versus 20.2 m².
- Ground-floor Sitout and Utility were skipped as open to the exterior. Verandah and Drawing Room were merged. First-floor Family Lounge and Library/Home Office were merged.
- Smaller rooms also show large discrepancies. The detected doors and exits must be checked against the drawing, and missing openings or stairs added manually.
- The inch assumption must be confirmed against a known dimension. The trace's own unit guess was inconclusive on two of the three floors.
- The test runs the shared conversion algorithm on extracted geometry, rather than performing the interactive window-selection workflow in Rhino. The separate `trace_3dm.py` command-line reader/writer was not tested end to end because the available `rhino3dm` native module would not load on this computer.

The v2 Rhino Trace script fixes a RhinoCommon arc API error found during this test (`Arc.Angle` is used instead of the nonexistent `Arc.AngleRadians`). This does not resolve the room segmentation discrepancies above. Trace should be treated as a starting point for manual review; it cannot yet be claimed to convert arbitrary plans reliably.
