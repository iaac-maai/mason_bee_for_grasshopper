"""
MASON BEE | MOVE WALL  -  a button in Grasshopper for the MoveWall command

Press the button, then click a wall in Rhino and slide it: every room that shares the wall follows
(see rhino/move_wall.py). Survey's Timer picks up the change, so Mason Bee Area and Mason Bee Fire
Escape update right after the click.

The command cannot run while Grasshopper is solving, so the button only books it: it starts as soon
as Rhino is idle, outside the solution.

Grasshopper Python script component (Rhino 8 Script/Python 3, or Rhino 7 GhPython).
INPUTS
  move          bool    a Button (Params > Input > Button)
  script_path   str     optional, path to move_wall.py (empty = ../rhino/move_wall.py next to the .gh file)
OUTPUTS
  log           str
"""
import os

NAME = "Mason Bee Move Wall"
STICKY = "mason_bee_move_wall"


def find_script(script_path, gh_file):
    """The move_wall.py to run: the given path, else next to the .gh file, else in ../rhino/."""
    if script_path:
        return script_path if os.path.isfile(script_path) else None
    if gh_file:
        here = os.path.dirname(gh_file)
        for cand in (os.path.join(here, "move_wall.py"), os.path.join(here, "..", "rhino", "move_wall.py"),
                     os.path.join(here, "..", "tool", "rhino", "move_wall.py"),
                     os.path.join(here, "..", "tool", "mason_bee_v1", "rhino", "move_wall.py")):
            if os.path.isfile(cand):
                return os.path.normpath(cand)
    return None


if "ghenv" in globals():
    import Rhino
    import scriptcontext as sc

    try:
        ghenv.Component.NickName = NAME
    except Exception:
        pass

    _g = globals()
    move, script_path = _g.get("move"), _g.get("script_path")
    gh_file = ghenv.Component.OnPingDocument().FilePath if ghenv.Component.OnPingDocument() else None
    path = find_script(script_path, gh_file)

    def _load(p):
        try:
            import importlib.util
            spec = importlib.util.spec_from_file_location("mason_bee_move_wall_cmd", p)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
        except ImportError:                      # Rhino 7 (IronPython 2.7)
            import imp
            return imp.load_source("mason_bee_move_wall_cmd", p)

    def _on_idle(sender, e):
        handler = sc.sticky.pop(STICKY, None)
        if handler is not None:
            Rhino.RhinoApp.Idle -= handler
        gh_doc = sc.doc
        try:
            sc.doc = Rhino.RhinoDoc.ActiveDoc    # the command edits the Rhino model, not Grasshopper's
            _load(path).run()
        except Exception as ex:
            Rhino.RhinoApp.WriteLine("Mason Bee Move Wall: %s" % ex)
        finally:
            sc.doc = gh_doc

    if path is None:
        log = "move_wall.py not found. Save the .gh next to the Mason Bee folder, or set script_path."
    elif move:
        if STICKY not in sc.sticky:              # one booking at a time
            sc.sticky[STICKY] = _on_idle
            Rhino.RhinoApp.Idle += _on_idle
        log = "Click a wall in Rhino and slide it (or type a distance). Esc cancels."
    else:
        log = "Press the button, then click a wall in Rhino. Uses %s" % os.path.basename(path)
