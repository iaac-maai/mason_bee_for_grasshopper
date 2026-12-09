"""Regression tests for the v2 hybrid Fire Escape logic."""
import importlib.util
import pathlib
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / 'mason_bee_v2' / 'hops_component' / 'mason_bee_fire_escape.py'
spec = importlib.util.spec_from_file_location('mason_bee_v2_fire', SCRIPT)
fire = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fire)


class V2EscapeRegression(unittest.TestCase):
    def test_partially_unreachable_room_is_not_reported_ok(self):
        # Two large lobes joined by a 0.2 m neck disappear as a connection on
        # the 0.5 m analysis grid. One lobe has an exit; the other cannot reach it.
        rooms = [{'name': 'Narrow room', 'z': 0.0,
                  'poly': [(0, 0), (4, 0), (4, 1.9), (6, 1.9), (6, 0),
                           (10, 0), (10, 4), (6, 4), (6, 2.1),
                           (4, 2.1), (4, 4), (0, 4)]}]
        exits = [(0.0, 2.0, 0.0)]
        result = fire.escape_analysis(rooms, [], exits, cell=0.5)['rooms'][0]
        self.assertGreater(result['unreached_cells'], 0)
        self.assertEqual(result['status'], 'NO ROUTE')
        self.assertIsNone(result['worst'])
        core = fire.suggest_core(rooms, [], exits, cell=0.5, step=2.0)
        self.assertEqual(core['before']['fails'], 1)


class V2PathRegression(unittest.TestCase):
    def test_move_wall_resolves_from_relocated_definition(self):
        root = pathlib.Path(__file__).resolve().parents[2]
        module_path = root / 'tool' / 'mason_bee_v2' / 'ghpython_script' / 'mason_bee_move_wall.py'
        spec = importlib.util.spec_from_file_location('v2_move_button', module_path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        gh = root / 'rhino and gh' / 'mason_bee_v2.gh'
        expected = root / 'tool' / 'mason_bee_v2' / 'ghpython_script' / 'move_wall.py'
        self.assertEqual(pathlib.Path(mod.find_script(None, str(gh))).resolve(), expected.resolve())


if __name__ == '__main__':
    unittest.main()
