"""
Tests for the pure logic of Mason Bee Area and Mason Bee Fire Escape, run outside Rhino:
    python -m unittest discover -s tests -v      (from the tool/ folder)
"""
import importlib.util
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(os.path.dirname(HERE), "mason_bee_v1")


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


area = _load("mason_bee_area", "grasshopper/mason_bee_area.py")
fire_escape = _load("mason_bee_fire_escape", "grasshopper/mason_bee_fire_escape.py")
model = _load("model", "rhino/generate_test_model.py")
movewall = _load("movewall", "rhino/move_wall.py")
trace = _load("mason_bee_trace", "rhino/mason_bee_trace.py")
build = _load("mason_bee_build", "grasshopper/mason_bee_build.py")
movebutton = _load("mason_bee_move_wall", "grasshopper/mason_bee_move_wall.py")


def shoelace(poly):
    return abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]))) / 2.0


def flat_rooms():
    out = []
    for f in model.office_layout():
        for r in f["rooms"]:
            out.append(dict(r, z=f["z"]))
    return out


def all_points(key):
    return [(x, y, f["z"]) for f in model.office_layout() for x, y in f[key]]


class MasonBeeAreaTest(unittest.TestCase):
    def setUp(self):
        self.brief, problems = area.load_brief(os.path.join(ROOT, "data", "brief.csv"))
        self.assertEqual(problems, [])
        rooms = flat_rooms()
        floors = area.floor_labels([r["z"] for r in rooms])
        data = [{"name": r["name"], "type": r["type"], "floor": fl, "area": shoelace(r["poly"])}
                for r, fl in zip(rooms, floors)]
        self.rows, self.types, self.summary = area.check_rooms(data, self.brief)

    def status(self, name):
        return [r["status"] for r in self.rows if r["name"] == name][0]

    def test_room_statuses(self):
        self.assertEqual(self.status("L00 Office A"), "OK")
        self.assertEqual(self.status("L00 Open Office"), "OK")       # 126 vs 120, within 10 %
        self.assertEqual(self.status("L01 Meeting 1"), "OVER")       # 42 vs 30
        self.assertEqual(self.status("L01 Meeting 2"), "UNDER")      # 18 vs 30

    def test_type_summary(self):
        by = dict((t["type"], t) for t in self.types)
        self.assertEqual(by["Phone Booth"]["status"], "MISSING 4")
        self.assertEqual(by["Meeting"]["status"], "2 OFF SIZE")
        self.assertEqual(by["Office"]["status"], "OK")

    def test_totals(self):
        self.assertAlmostEqual(self.summary["net_area"], 900.0)
        self.assertAlmostEqual(self.summary["per_floor"]["L00"], 450.0)
        csv_text = area.report_csv(self.rows, self.types, self.summary)
        self.assertIn("L01 Meeting 2", csv_text)

    def test_unknown_type(self):
        rows, types, _ = area.check_rooms(
            [{"name": "X", "type": "Gym", "floor": "L00", "area": 50.0}], self.brief)
        self.assertEqual(rows[0]["status"], "NOT IN BRIEF")
        self.assertIn("NOT IN BRIEF", [t["status"] for t in types])


class MasonBeeFireEscapeTest(unittest.TestCase):
    def run_model(self, doors=None, limit=25.0):
        return fire_escape.escape_analysis(flat_rooms(), doors if doors is not None else all_points("doors"),
                                      all_points("exits"), max_distance=limit, cell=0.5)

    def test_single_room_matches_straight_line(self):
        room = [{"name": "Hall", "poly": [(0, 0), (20, 0), (20, 10), (0, 10)], "z": 0.0}]
        res = fire_escape.escape_analysis(room, [], [(0.0, 5.0, 0.0)], cell=0.25)
        r = res["rooms"][0]
        straight = ((20 - 0.125) ** 2 + (5 - 0.125) ** 2) ** 0.5
        self.assertAlmostEqual(r["worst"], straight, delta=0.08 * straight + 1.0)
        self.assertEqual(r["status"], "OK")

    def test_walls_block_and_doors_open(self):
        res = self.run_model()
        by = dict((r["name"], r) for r in res["rooms"])
        for r in res["rooms"]:
            self.assertIsNotNone(r["worst"], r["name"])
        # the upper floor has only the stair, so its far rooms are worse than downstairs
        self.assertGreater(by["L01 Office A"]["worst"], by["L00 Office A"]["worst"] + 5)
        self.assertEqual(by["L01 Office A"]["status"], "TOO FAR")
        self.assertEqual(by["L00 Kitchen"]["status"], "OK")
        # the route must go through the office door at x = 5 (walls are respected)
        route = by["L01 Office A"]["route"]
        self.assertTrue(any(abs(x - 5) < 1.0 and abs(y - 6) < 1.0 for x, y, z in route))

    def test_removing_a_door_cuts_the_room_off(self):
        doors = [d for d in all_points("doors") if not (d == (28, 8, 3.5))]  # L01 kitchen door
        by = dict((r["name"], r) for r in self.run_model(doors)["rooms"])
        self.assertEqual(by["L01 Kitchen"]["status"], "NO ROUTE")
        self.assertEqual(by["L00 Kitchen"]["status"], "OK")
        people = fire_escape.simulation_people(list(by.values()), 0.0, speed=1.2)
        disconnected = next(p for p in people if p["name"] == "L01 Kitchen")
        self.assertEqual(disconnected["status"], "NO ROUTE")
        self.assertEqual(disconnected["colour"], (220, 50, 50))

    def test_heat_colour(self):
        self.assertEqual(fire_escape.heat_colour(0, 25), (40, 170, 90))
        self.assertEqual(fire_escape.heat_colour(30, 25), (120, 20, 35))
        self.assertEqual(fire_escape.heat_colour(None, 25), (150, 150, 150))


class SimulationTest(unittest.TestCase):
    route = [(0.0, 0.0, 0.0), (4.0, 0.0, 0.0), (4.0, 3.0, 0.0)]

    def test_route_length(self):
        self.assertAlmostEqual(fire_escape.route_length(self.route), 7.0)

    def test_walker_moves_along_the_route_and_stops_at_the_exit(self):
        x, y, z, hx, hy, arrived = fire_escape.walker_at(self.route, 2.0)
        self.assertEqual((round(x, 6), round(y, 6), hx, hy, arrived), (2.0, 0.0, 1.0, 0.0, False))
        x, y, z, hx, hy, arrived = fire_escape.walker_at(self.route, 5.0)   # turned the corner
        self.assertEqual((round(x, 6), round(y, 6), round(hx, 6), round(hy, 6)), (4.0, 1.0, 0.0, 1.0))
        x, y, z, hx, hy, arrived = fire_escape.walker_at(self.route, 99.0)  # clamped at the exit
        self.assertEqual((x, y, arrived), (4.0, 3.0, True))

    def test_stick_figure_is_a_person_sized_figure(self):
        fig = fire_escape.stick_figure(0, 0, 0, 1, 0, walked=0.4)
        top = max(max(p[2], q[2]) for p, q in fig["lines"])
        self.assertEqual(len(fig["lines"]), 5)
        self.assertAlmostEqual(top, 1.45)
        self.assertAlmostEqual(fig["head"][0][2] + fig["head"][1], 1.77)
        mm = fire_escape.stick_figure(0, 0, 0, 1, 0, walked=0.4, unit=1000.0)  # millimetre model
        self.assertAlmostEqual(mm["head"][0][2], 1620.0)

    def test_no_route_room_has_a_stationary_red_person(self):
        room = [{"name": "Disconnected", "poly": [(0, 0), (4, 0), (4, 4), (0, 4)], "z": 0.0}]
        # An exit on another floor leaves this room without a route.
        result = fire_escape.escape_analysis(room, [], [(1, 1, 3.5)], cell=0.5)["rooms"]
        self.assertEqual(result[0]["status"], "NO EXIT ON FLOOR")
        first = fire_escape.simulation_people(result, 0, speed=1.2)
        later = fire_escape.simulation_people(result, 10, speed=1.2)
        self.assertEqual(len(first), 1)
        self.assertEqual(first[0]["colour"], (220, 50, 50))
        self.assertEqual(first[0]["figure"], later[0]["figure"])
        self.assertEqual(first[0]["status"], "NO EXIT ON FLOOR")

    def test_too_far_person_is_red_and_follows_route(self):
        results = [{"name": "Far", "status": "TOO FAR", "worst": 7.0, "route": self.route}]
        first = fire_escape.simulation_people(results, 0, speed=1.0)[0]
        later = fire_escape.simulation_people(results, 2, speed=1.0)[0]
        self.assertEqual(first["colour"], (220, 50, 50))
        self.assertNotEqual(first["figure"], later["figure"])

    def test_signs_blink_once_a_second(self):
        self.assertEqual([fire_escape.sign_on(t) for t in (0.0, 0.4, 0.6, 1.0, 1.6)], [True, True, False, True, False])


class MoveWallTest(unittest.TestCase):
    def office(self, level):
        floor = model.office_layout()[level]
        return dict((r["name"], [(x, y, floor["z"]) for x, y in r["poly"]]) for r in floor["rooms"])

    def area(self, pts):
        return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))) / 2

    def test_shared_wall_moves_for_both_rooms(self):
        polys = self.office(1)                                  # L01: Meeting 1 (42 m2) | Meeting 2 (18 m2) at x = 27
        hit = movewall.pick_segment(polys, (27.0, 3.0, 3.5), 0.3)
        self.assertIsNotNone(hit)
        origin, u, n, lo, hi, moves = movewall.wall_run(polys, hit[0], hit[1], 1e-6)
        self.assertEqual(sorted(moves), ["L01 Meeting 1", "L01 Meeting 2"])
        d = -2.0 if n[0] > 0 else 2.0                           # move the wall 2 m west, to x = 25
        new = movewall.moved(polys, moves, n, d)
        self.assertAlmostEqual(self.area(new["L01 Meeting 1"]), 30.0)
        self.assertAlmostEqual(self.area(new["L01 Meeting 2"]), 30.0)

    def test_long_wall_moves_every_room_along_it(self):
        polys = self.office(0)                                  # corridor wall at y = 6, x 0..30
        hit = movewall.pick_segment(polys, (12.0, 6.0, 0.0), 0.3)
        origin, u, n, lo, hi, moves = movewall.wall_run(polys, hit[0], hit[1], 1e-6)
        self.assertEqual(len(moves), 5)                         # 2 offices, 2 meeting rooms, corridor
        self.assertAlmostEqual(hi - lo, 30.0)
        self.assertIn("L00 Corridor", moves)

    def test_other_floor_is_not_touched(self):
        polys = self.office(0)
        polys.update(self.office(1))
        hit = movewall.pick_segment(polys, (27.0, 3.0, 3.5), 0.3)
        moves = movewall.wall_run(polys, hit[0], hit[1], 1e-6)[5]
        self.assertTrue(all(k.startswith("L01") for k in moves))


class ExportTest(unittest.TestCase):
    def test_csv_includes_escape_columns_when_fire_escape_is_connected(self):
        brief, _ = area.parse_brief(["room_type,count,target_area_m2,tolerance_pct", "Office,2,60,10"])
        rooms = [{"name": "Office A", "type": "Office", "floor": "L00", "area": 60.0,
                  "escape_m": 12.5, "escape_status": "OK", "walk_s": 10.4},
                 {"name": "Office B", "type": "Office", "floor": "L01", "area": 60.0,
                  "escape_m": 30.1, "escape_status": "TOO FAR", "walk_s": 25.1}]
        rows, types, summary = area.check_rooms(rooms, brief)
        text = area.report_csv(rows, types, summary)
        self.assertIn("escape_distance_m,escape_status,walk_time_s", text)
        self.assertIn("L01,Office B,Office,60.00,60.00,0.00,OK,30.10,TOO FAR,25.10", text)
        self.assertIn("rooms_over_travel_limit,1", text)
        self.assertIn("longest_escape_m,30.10", text)

    def test_csv_unchanged_without_fire_escape(self):
        brief, _ = area.parse_brief(["room_type,count,target_area_m2,tolerance_pct", "Office,1,60,10"])
        rows, types, summary = area.check_rooms([{"name": "A", "type": "Office", "floor": "L00", "area": 60.0}], brief)
        text = area.report_csv(rows, types, summary)
        self.assertNotIn("escape", text)


class BriefAndFloorplateTest(unittest.TestCase):
    def test_brief_template_comments_and_notes_are_ignored(self):
        brief, problems = area.parse_brief([
            "room_type,count,target_area_m2,tolerance_pct,notes",
            "# fill in one row per room type",
            "Office,4,60,10,cellular offices",
            "#Example,1,1,1,"])
        self.assertEqual(problems, [])
        self.assertEqual(list(brief), ["office"])

    def test_the_shipped_brief_template_reads(self):
        brief, problems = area.load_brief(os.path.join(ROOT, "data", "brief_template.csv"))
        self.assertEqual(problems, [])
        self.assertGreater(len(brief), 3)

    def test_net_to_gross(self):
        rows, types, s = area.check_rooms([{"name": "A", "type": "Office", "floor": "L00", "area": 300.0}],
                                          {"office": {"type": "Office", "count": 1, "target": 300.0, "tol": 10.0}})
        area.add_floorplates(s, [("L00", 400.0)])
        self.assertAlmostEqual(s["efficiency"], 75.0)
        self.assertIn("NET:GROSS  75 %", area.fmt_summary(s))
        self.assertIn("net_to_gross_pct,75.00", area.report_csv(rows, types, s))


class TraceTest(unittest.TestCase):
    """Mason Bee Trace: rooms, doors and exits from loose wall lines and room labels."""
    # a 7 x 3 m box, a partition at x = 4 with a 0.9 m door, an opening in the left wall
    SEGS = [(0, 0, 7, 0), (7, 0, 7, 3), (7, 3, 0, 3), (0, 3, 0, 2), (0, 1, 0, 0),
            (4, 0, 4, 1.0), (4, 1.9, 4, 3)]

    def test_labels(self):
        name, rtype, a, is_room, _ = trace.parse_label("Master Bedroom\r\n17'-4 1/2\" x 13'-6\"")
        self.assertEqual((name, rtype, is_room), ("Master Bedroom", "Bedroom", True))
        self.assertAlmostEqual(a, (17 * 12 + 4.5) * (13 * 12 + 6) * 0.0254 ** 2, places=3)
        self.assertTrue(trace.parse_label("UP")[4])
        for text in ("TV Unit", "Living Room\nBelow", "Lift\n5'-6\" x 5'-6\"", "+2'-0\" lvl"):
            self.assertFalse(trace.parse_label(text)[3], text)
        self.assertEqual(trace.parse_label("Studio\n3.5 x 4")[1:4], ("Studio", 14.0, True))

    def test_two_rooms_a_door_and_an_exit(self):
        res = trace.trace_floor(self.SEGS, [(1, 1.5, "Office"), (5, 1.5, "Meeting")])
        areas = dict((r["name"], r["area"]) for r in res["rooms"])
        self.assertAlmostEqual(areas["Office"], 4 * 3, delta=0.6)
        self.assertAlmostEqual(areas["Meeting"], 3 * 3, delta=0.6)
        self.assertEqual(len(res["doors"]), 1)
        self.assertAlmostEqual(res["doors"][0][0], 4.0, delta=0.1)
        self.assertAlmostEqual(res["doors"][0][1], 1.45, delta=0.1)
        self.assertEqual(len(res["exits"]), 1)          # the opening in the outside wall
        self.assertAlmostEqual(res["exits"][0][0], 0.0, delta=0.1)
        self.assertAlmostEqual(abs(trace.poly_area(res["plate"])), 21.0, delta=0.6)

    def test_upper_floor_openings_are_not_exits_but_the_stair_is(self):
        res = trace.trace_floor(self.SEGS, [(1, 1.5, "Office"), (5, 1.5, "Meeting"), (6, 2, "UP")], ground=False)
        self.assertEqual(res["exits"], [(6, 2)])

    def test_void_cross_does_not_split_the_room(self):
        segs = self.SEGS + [(4.5, 0.5, 6.5, 2.5), (4.5, 2.5, 6.5, 0.5)]
        res = trace.trace_floor(segs, [(1, 1.5, "Office"), (5, 1.5, "Meeting")])
        self.assertAlmostEqual(dict((r["name"], r["area"]) for r in res["rooms"])["Meeting"], 9.0, delta=0.6)

    def test_door_leaf_is_removed_so_the_door_opens(self):
        closed = [(0, 0, 7, 0), (7, 0, 7, 3), (7, 3, 0, 3), (0, 3, 0, 0), (4, 0, 4, 1.0), (4, 1.9, 4, 3),
                  (4, 1.0, 4, 1.9)]           # the leaf drawn shut across the opening, hinge at (4, 1)
        shut = trace.trace_floor(closed, [(1, 1.5, "Office"), (5, 1.5, "Meeting")])
        self.assertEqual(len(shut["doors"]), 0)         # without the swing the door is a wall
        res = trace.trace_floor(closed, [(1, 1.5, "Office"), (5, 1.5, "Meeting")], swings=[(4, 1.0, 0.9, [(4, 1.9), (4.9, 1.0)])])
        self.assertEqual(len(res["doors"]), 1)

    def test_units_from_labels(self):
        inch2 = 0.0254 ** 2
        self.assertEqual(trace.guess_unit([(20.0, 20.0 / inch2), (5.0, 5.2 / inch2)])[1], "inches")
        self.assertEqual(trace.guess_unit([(20.0, 20e6)])[1], "millimetres")
        self.assertIsNone(trace.guess_unit([]))


class SecondCoreTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.res = fire_escape.suggest_core(flat_rooms(), all_points("doors"), all_points("exits"),
                                      max_distance=25.0, cell=0.5, step=2.0)

    def test_before_matches_the_escape_check(self):
        self.assertAlmostEqual(self.res["before"]["worst"], 30.1, delta=0.1)   # L01 Office A
        self.assertEqual(self.res["before"]["fails"], 3)

    def test_best_core_fixes_every_room(self):
        b = self.res["best"]
        self.assertEqual(b["fails"], 0)
        self.assertLess(b["worst"], 20.0)
        self.assertGreater(self.res["tried"], 20)

    def test_core_is_stacked_in_a_room_on_every_floor_and_not_in_circulation(self):
        b = self.res["best"]
        self.assertEqual(len(b["rooms_hit"]), 2)                    # one room per floor
        for name in b["rooms_hit"]:
            self.assertFalse(any(w in name.lower() for w in fire_escape.CORE_AVOID), name)

    def test_candidates_are_ranked(self):
        worst = [c["worst"] for c in self.res["ranked"]]
        self.assertEqual(worst, sorted(worst))

    def test_a_second_exit_never_makes_a_route_longer(self):
        for name, before, after in self.res["best"]["per_room"]:
            self.assertLessEqual(after, before + 1e-9, name)


class MasonBeeBuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.res = build.build_model(flat_rooms(), all_points("doors"), all_points("exits"), unit=1.0, wall_height=1.2)
        cls.walls = [b for b in cls.res["boxes"] if b["kind"] == "wall"]

    @staticmethod
    def covers(b, x, y, z):
        ox, oy, oz = b["origin"]
        dx, dy = b["dir"]
        u = (x - ox) * dx + (y - oy) * dy
        v = (x - ox) * -dy + (y - oy) * dx
        return b["u"][0] < u < b["u"][1] and b["v"][0] <= v <= b["v"][1] and b["w"][0] <= z - oz < b["w"][1]
    def test_every_door_and_the_street_exit_gets_an_opening(self):
        c = self.res["count"]
        self.assertEqual(c["openings"], 17)                          # 8 doors per floor + the street door
        for x, y, z in all_points("doors") + [(0.0, 7.0, 0.0)]:
            self.assertFalse(any(self.covers(b, x, y, z + 0.5) for b in self.walls), (x, y, z))

    def test_shared_walls_are_built_once_and_walls_stand_between_rooms(self):
        pieces = build.wall_pieces(flat_rooms(), list(range(9)), 0.01)   # ground floor
        keys = [tuple(sorted([p["a"], p["b"]])) for p in pieces]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertTrue(any(self.covers(b, 2.0, 6.0, 0.5) for b in self.walls))      # Office A | Corridor
        self.assertFalse(any(self.covers(b, 2.0, 3.0, 0.5) for b in self.walls))     # middle of Office A

    def test_doors_swing_into_rooms_and_exits_swing_out(self):
        leaves = [b for b in self.res["boxes"] if b["kind"] == "leaf"]
        office_a = [b for b in leaves if abs(b["origin"][1] - 6) < 0.3 and b["origin"][0] < 6 and b["origin"][2] == 0]
        self.assertEqual(office_a[0]["dir"][1], -1.0)                 # into Office A, not the corridor
        street = [b for b in leaves if b["origin"][0] < 0]
        self.assertEqual(len(street), 1)                               # the west street door opens outwards

    def test_stair_rises_one_floor_and_the_upper_slab_has_a_hole(self):
        steps = [b for b in self.res["boxes"] if b["kind"] == "stair"]
        self.assertEqual(self.res["count"]["steps"], 20)              # 3.5 m / 0.175 m
        self.assertAlmostEqual(max(b["w"][1] for b in steps), 3.5)
        self.assertEqual(self.res["slabs"][0]["holes"], [])
        self.assertEqual(len(self.res["slabs"][1]["holes"]), 1)

    def test_windows_only_on_outside_walls(self):
        self.assertGreater(self.res["count"]["windows"], 20)
        for b in self.res["boxes"]:
            if b["kind"] == "glass":
                ox, oy = b["origin"][:2]
                self.assertTrue(ox in (0.0, 30.0) or oy in (0.0, 15.0), (ox, oy))


class MoveWallButtonTest(unittest.TestCase):
    def test_finds_move_wall_from_the_gh_file(self):
        gh_file = os.path.join(ROOT, "..", "..", "rhino and gh", "mason_bee.gh")
        found = movebutton.find_script(None, gh_file)
        self.assertEqual(os.path.normcase(found), os.path.normcase(os.path.join(ROOT, "rhino", "move_wall.py")))

    def test_a_given_path_wins_and_a_wrong_one_is_reported(self):
        own = os.path.join(ROOT, "rhino", "move_wall.py")
        self.assertEqual(movebutton.find_script(own, None), own)
        self.assertIsNone(movebutton.find_script(os.path.join(ROOT, "nope.py"), None))
        self.assertIsNone(movebutton.find_script(None, None))


if __name__ == "__main__":
    unittest.main()
