#! python3
"""
MASON BEE | TRACE  -  makes the Mason Bee layers for you from an ordinary CAD plan.

A plan from AutoCAD / a DWG is usually loose wall lines plus room-name texts. Mason Bee needs closed
room outlines on ROOM::<Type> layers, DOOR and EXIT points. Trace builds them:

  1. Window-select ONE floor of the plan: its wall lines and its room-name texts. Furniture,
     hatches and dimensions can be included; hatches, blocks and dimensions are skipped.
  2. Give the floor number (0 = ground) and the floor height.
  3. Trace finds every enclosed space that carries a room label (e.g. "Bedroom 17'-1 1/2" x 13'-6"",
     "Kitchen", "Toilet"), draws its outline on ROOM::<Type>, puts a DOOR point in every opening
     between two rooms, EXIT points where the ground floor opens to the outside and at the stair
     (a text "UP", "DN", "STAIR" or "EXIT"), and the floor's outline on FLOORPLATE.
     Run it once per floor. Rooms keep their x/y position and are raised to floor x height, so
     floors drawn side by side still read as separate floors in Survey.
  4. It checks the units: when the label sizes say the drawing is in inches but the file says
     millimetres (common with DWG imports), it tells you and offers to fix the file units.

Run in Rhino 8 (ScriptEditor or _-RunPythonScript) or make an alias, e.g. TT. Undo restores all.
Outside Rhino:  python mason_bee_trace.py plan.3dm out.3dm  (needs rhino3dm; see trace_file()).

How it works (pure Python, tested in tests/test_tools.py): the floor is rasterised into small cells
(5 cm); wall lines block cells. Openings narrower than a door (default 1.0 m) are closed by growing
the walls, each room label floods its space, then the rooms grow back into their doorways. Where two
rooms meet in an opening there is a door. Outlines are traced from the cells and simplified.
"""
import math
import re

DEFAULT_CELL = 0.05        # m
DEFAULT_DOOR = 1.0         # m: widest opening still treated as a door (closed while flooding)
MIN_ROOM_M2 = 0.8          # unlabelled spaces smaller than this are ignored

# label words -> room type (first match wins). A label not listed here is still a room when it carries
# a size ("12' x 10'", "3.5 x 4.2"); its type is then its own first line.
TYPE_WORDS = [
    ("master bedroom", "Bedroom"), ("elders bedroom", "Bedroom"), ("bedroom", "Bedroom"),
    ("servants' toilet", "Toilet"), ("servant toilet", "Toilet"), ("powder room", "Toilet"),
    ("toilet", "Toilet"), ("bath", "Toilet"), ("wc", "Toilet"),
    ("servant room", "Staff Room"), ("pantry", "Kitchen"), ("kitchen", "Kitchen"),
    ("living", "Living"), ("drawing room", "Living"), ("family lounge", "Living"), ("lounge", "Living"),
    ("multipurpose", "Living"), ("library", "Study"), ("home office", "Study"), ("study", "Study"),
    ("dresser", "Dresser"), ("storage", "Storage"), ("store", "Storage"), ("utility", "Utility"),
    ("pooja", "Pooja"), ("balcony", "Balcony"), ("terrace", "Terrace"), ("sitout", "Outdoor"),
    ("verandah", "Outdoor"), ("veranda", "Outdoor"), ("corridor", "Circulation"),
    ("lobby", "Circulation"), ("foyer", "Circulation"), ("passage", "Circulation"),
    ("office", "Office"), ("meeting", "Meeting"), ("kitchenette", "Kitchen"),
]
# labels that are never rooms (furniture, levels, notes)
NOT_ROOM = re.compile(r"(tv unit|wardrobe|swing|lvl|above|below|screen|cutlery|slope|ramp|"
                      r"shower|lift|floor plan|wide walkway|walkway|^n$)", re.I)
EXIT_WORDS = re.compile(r"^\s*(up|dn|down|stair|stairs|staircase|exit)\s*$", re.I)


# ---------------------------------------------------------------- labels

def _feet(text):
    """"17'-4 1/2\"" -> metres. Also 8', 7'-6", 9" ."""
    m = re.match(r"\s*(?:(\d+(?:\.\d+)?)\s*')?\s*-?\s*(?:(\d+)(?:\s+(\d+)/(\d+))?\s*\")?\s*$", text)
    if not m or (m.group(1) is None and m.group(2) is None):
        return None
    ft = float(m.group(1) or 0)
    inch = float(m.group(2) or 0) + (float(m.group(3)) / float(m.group(4)) if m.group(3) else 0.0)
    return (ft * 12 + inch) * 0.0254


def parse_label(text):
    """Room label -> (name, type, labelled area m2 or None, is_room, is_exit)."""
    lines = [l.strip() for l in text.replace("\r", "\n").split("\n") if l.strip()]
    if not lines:
        return None, None, None, False, False
    name = lines[0].rstrip("/").strip()
    full = " ".join(lines)
    if EXIT_WORDS.match(full):
        return name, None, None, False, True
    area = None
    for l in lines[1:]:
        parts = re.split(r"\s+x\s+", l, flags=re.I)
        if len(parts) == 2:
            a, b = _feet(parts[0]), _feet(parts[1])
            if a is None or b is None:   # metric "3.5 x 4.2"
                try:
                    a, b = float(parts[0]), float(parts[1])
                except ValueError:
                    a = b = None
            if a and b:
                area = a * b
    low = full.lower()
    if re.search(r"\b(lift|elevator|shaft|duct|void)\b", low):
        return name, None, None, False, False
    if NOT_ROOM.search(low) and area is None:
        return name, None, None, False, False
    rtype = None
    for word, t in TYPE_WORDS:
        if word in low:
            rtype = t
            break
    if rtype is None and area is None:
        return name, None, None, False, False
    if rtype is None:
        rtype = name.title()
    # names with a slash ("Library/Home Office") keep the full first line
    return name, rtype, area, True, False


UNIT_CANDIDATES = [(0.001, "millimetres"), (0.01, "centimetres"), (0.0254, "inches"),
                   (0.3048, "feet"), (1.0, "metres")]


def guess_unit(pairs):
    """pairs: [(labelled area m2, traced area in model units^2)]. Returns (metres per unit, name)
    of the unit that best explains the labels, or None."""
    ratios = sorted(math.sqrt(a / t) for a, t in pairs if a and t)
    if not ratios:
        return None
    med = ratios[len(ratios) // 2]
    best = min(UNIT_CANDIDATES, key=lambda u: abs(math.log(med / u[0])))
    return best if abs(math.log(med / best[0])) < math.log(1.3) else None


# ---------------------------------------------------------------- raster

class Grid(object):
    def __init__(self, x0, y0, x1, y1, cell):
        self.cell = cell
        self.x0, self.y0 = x0, y0
        self.nx = int(math.ceil((x1 - x0) / cell)) + 1
        self.ny = int(math.ceil((y1 - y0) / cell)) + 1

    def idx(self, x, y):
        i, j = int((x - self.x0) / self.cell), int((y - self.y0) / self.cell)
        if 0 <= i < self.nx and 0 <= j < self.ny:
            return j * self.nx + i
        return None

    def centre(self, c):
        return self.x0 + (c % self.nx + 0.5) * self.cell, self.y0 + (c // self.nx + 0.5) * self.cell

    def n4(self, c):
        i, j = c % self.nx, c // self.nx
        if i > 0:
            yield c - 1
        if i < self.nx - 1:
            yield c + 1
        if j > 0:
            yield c - self.nx
        if j < self.ny - 1:
            yield c + self.nx


def rasterise(grid, segments):
    wall = bytearray(grid.nx * grid.ny)
    step = grid.cell * 0.4
    for (ax, ay, bx, by) in segments:
        n = max(1, int(math.hypot(bx - ax, by - ay) / step))
        for k in range(n + 1):
            c = grid.idx(ax + (bx - ax) * k / n, ay + (by - ay) * k / n)
            if c is not None:
                wall[c] = 1
    return wall


def _dilate(grid, mask, steps):
    """Cells within `steps` (chessboard) of a set cell."""
    out = bytearray(mask)
    frontier = [c for c in range(len(mask)) if mask[c]]
    nx = grid.nx
    for _ in range(steps):
        nxt = []
        for c in frontier:
            i = c % nx
            for d in (-1, 1, -nx, nx, -nx - 1, -nx + 1, nx - 1, nx + 1):
                n = c + d
                if n < 0 or n >= len(out):
                    continue
                if abs((n % nx) - i) > 1:
                    continue
                if not out[n]:
                    out[n] = 1
                    nxt.append(n)
        frontier = nxt
    return out


def _flood(grid, ok, seed, owner, rid):
    stack = [seed]
    owner[seed] = rid
    n = 0
    while stack:
        c = stack.pop()
        n += 1
        for m in grid.n4(c):
            if owner[m] == -1 and ok[m]:
                owner[m] = rid
                stack.append(m)
    return n


def _nearest_ok(grid, c, ok, radius):
    if ok[c]:
        return c
    best, seen, frontier = None, {c}, [c]
    for _ in range(radius):
        nxt = []
        for f in frontier:
            for m in grid.n4(f):
                if m not in seen:
                    seen.add(m)
                    if ok[m]:
                        return m
                    nxt.append(m)
        frontier = nxt
    return best


def outline(grid, cells):
    """Boundary of a set of cells as closed loops of corner points (x, y). Largest loop first."""
    nx, cs = grid.nx, grid.cell
    s = set((c % nx, c // nx) for c in cells)
    out = {}
    for (i, j) in s:
        # counter-clockwise edges of the cell, kept where the neighbour is not in the set
        if (i, j - 1) not in s:
            out.setdefault((i, j), []).append((i + 1, j))
        if (i + 1, j) not in s:
            out.setdefault((i + 1, j), []).append((i + 1, j + 1))
        if (i, j + 1) not in s:
            out.setdefault((i + 1, j + 1), []).append((i, j + 1))
        if (i - 1, j) not in s:
            out.setdefault((i, j + 1), []).append((i, j))
    loops = []
    while out:
        start = next(iter(out))
        loop, p = [start], start
        while True:
            nxts = out.get(p)
            if not nxts:
                break
            q = nxts.pop()
            if not nxts:
                del out[p]
            if q == start:
                break
            loop.append(q)
            p = q
        if len(loop) >= 4:
            loops.append([(grid.x0 + a * cs, grid.y0 + b * cs) for a, b in loop])
    loops.sort(key=lambda l: -abs(poly_area(l)))
    return loops


def poly_area(pts):
    a = 0.0
    for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
        a += x0 * y1 - x1 * y0
    return a / 2.0


def simplify(pts, tol):
    """Drop collinear corners, then Douglas-Peucker on the closed loop (removes cell staircases)."""
    def dp(seq):
        if len(seq) < 3:
            return seq
        (ax, ay), (bx, by) = seq[0], seq[-1]
        L = math.hypot(bx - ax, by - ay) or 1e-12
        far, fi = -1, 0
        for k in range(1, len(seq) - 1):
            x, y = seq[k]
            d = abs((bx - ax) * (ay - y) - (ax - x) * (by - ay)) / L
            if d > far:
                far, fi = d, k
        if far <= tol:
            return [seq[0], seq[-1]]
        return dp(seq[:fi + 1])[:-1] + dp(seq[fi:])
    if len(pts) < 4:
        return pts
    # split the loop at its two most distant corners
    k = max(range(len(pts)), key=lambda i: (pts[i][0] - pts[0][0]) ** 2 + (pts[i][1] - pts[0][1]) ** 2)
    a = dp(pts[:k + 1])
    b = dp(pts[k:] + [pts[0]])
    out = a[:-1] + b[:-1]
    return out if len(out) >= 3 else pts


# ---------------------------------------------------------------- trace one floor

def is_door_swing(radius_m, angle_rad):
    """A door swing is a quarter-ish arc about a door leaf long."""
    return 0.5 <= radius_m <= 1.3 and math.radians(60) <= abs(angle_rad) <= math.radians(120)


def drop_door_leaves(segments, swings, tol=0.04):
    """Remove the door leaf lines, so the opening reads as an opening. A leaf runs from the hinge (the
    swing's centre) to one end of the swing arc. swings: [(cx, cy, r, [(x, y) of the two arc ends])]."""
    def near(p, q):
        return math.hypot(p[0] - q[0], p[1] - q[1]) <= tol
    keep, n = [], 0
    for sg in segments:
        a, b = (sg[0], sg[1]), (sg[2], sg[3])
        leaf = False
        for cx, cy, rad, ends in swings:
            h = (cx, cy)
            if (near(a, h) and any(near(b, e) for e in ends)) or (near(b, h) and any(near(a, e) for e in ends)):
                leaf = True
                break
        if leaf:
            n += 1
        else:
            keep.append(sg)
    return keep, n


def drop_cross_symbols(segments, tol=0.02):
    """Remove the X drawn across voids, lifts and shafts: two diagonal lines that cross at their middles.
    Left in, they cut the space into four triangles."""
    diag = []
    for k, (ax, ay, bx, by) in enumerate(segments):
        L = math.hypot(bx - ax, by - ay)
        if L > 0.5 and abs(bx - ax) > 0.2 * L and abs(by - ay) > 0.2 * L:
            diag.append((k, (ax + bx) / 2.0, (ay + by) / 2.0))
    drop = set()
    for i in range(len(diag)):
        for j in range(i + 1, len(diag)):
            if abs(diag[i][1] - diag[j][1]) < tol and abs(diag[i][2] - diag[j][2]) < tol:
                drop.update((diag[i][0], diag[j][0]))
    return [sg for k, sg in enumerate(segments) if k not in drop], len(drop) // 2


def trace_floor(segments, labels, cell=DEFAULT_CELL, door=DEFAULT_DOOR, ground=True, pad=1.0, swings=()):
    """
    segments: [(x0, y0, x1, y1)] wall lines of one floor, in metres.
    labels:   [(x, y, text)] texts of the floor (room names, "UP" ...), in metres.
    Returns {"rooms": [{"name", "type", "poly", "area", "labelled_area"}], "doors": [(x, y)],
             "exits": [(x, y)], "plate": [(x, y)] or None, "notes": [...]}
    """
    notes = []
    if swings:
        segments, leaves = drop_door_leaves(segments, swings)
        notes.append("read %d door swing(s), removed %d door leaf line(s)" % (len(swings), leaves))
    segments, crosses = drop_cross_symbols(segments)
    if crosses:
        notes.append("ignored %d X symbol(s) (voids / lifts)" % crosses)
    xs = [v for s in segments for v in (s[0], s[2])] + [l[0] for l in labels]
    ys = [v for s in segments for v in (s[1], s[3])] + [l[1] for l in labels]
    if not segments:
        return {"rooms": [], "doors": [], "exits": [], "plate": None, "notes": ["no wall lines"]}
    grid = Grid(min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad, cell)
    total = grid.nx * grid.ny
    wall = rasterise(grid, segments)
    free = bytearray(1 - w for w in wall)
    k = max(1, int(round(door / 2.0 / cell)))
    closed = _dilate(grid, wall, k)
    ok = bytearray(1 if (free[c] and not closed[c]) else 0 for c in range(total))

    owner = [-1] * total
    rooms, exits_txt = [], []
    # outside: flood from the border
    OUT = 0
    for c in list(range(grid.nx)) + list(range(total - grid.nx, total)):
        if ok[c] and owner[c] == -1:
            _flood(grid, ok, c, owner, OUT)
    small = []   # labels of spaces too small to survive closing the doorways (toilets, stores)
    for (x, y, text) in labels:
        name, rtype, area, is_room, is_exit = parse_label(text)
        if is_exit:
            exits_txt.append((x, y))
            continue
        if not is_room:
            continue
        c0 = grid.idx(x + 0.15, y + 0.1)     # text insertion is its lower-left corner
        c = _nearest_ok(grid, c0, ok, int(0.4 / cell)) if c0 is not None else None
        if c is None:
            c = _nearest_ok(grid, c0, free, int(0.3 / cell)) if c0 is not None else None
            if c is None:
                notes.append("label '%s' sits on a wall" % name)
            else:
                small.append((c, name, rtype, area))
            continue
        if owner[c] == OUT:
            notes.append("label '%s' is in a space open to the outside: skipped" % name)
            continue
        if owner[c] >= 1:
            other = rooms[owner[c] - 1]
            notes.append("'%s' and '%s' are one open space: kept as '%s'" % (name, other["name"], other["name"]))
            if area and other["labelled_area"]:
                other["labelled_area"] += area
            continue
        rid = len(rooms) + 1
        _flood(grid, ok, c, owner, rid)
        rooms.append({"name": name, "type": rtype, "labelled_area": area})
    # unlabelled closed spaces that connect rooms (corridors, landings) become Circulation; one much
    # bigger than any labelled room is the site around the building (a drawn site boundary): outside
    sizes = {}
    for c in range(total):
        if owner[c] >= 1:
            sizes[owner[c]] = sizes.get(owner[c], 0) + 1
    biggest = max(sizes.values()) if sizes else 0
    for c in range(total):
        if ok[c] and owner[c] == -1:
            rid = len(rooms) + 1
            n = _flood(grid, ok, c, owner, rid)
            rooms.append({"name": None, "type": "Circulation", "labelled_area": None})
            if biggest and n > 1.5 * biggest:
                for m in range(total):
                    if owner[m] == rid:
                        owner[m] = OUT
                notes.append("a large unlabelled space (%.0f m2) was taken as the site outside" % (n * cell * cell))

    # small rooms: seed at the label and give them a head start of k steps
    for c, name, rtype, area in small:
        if owner[c] != -1:
            if owner[c] >= 1:
                notes.append("label '%s' fell inside '%s'" % (name, rooms[owner[c] - 1]["name"] or "a corridor"))
            continue
        rid = len(rooms) + 1
        rooms.append({"name": name, "type": rtype, "labelled_area": area})
        owner[c] = rid
        front = [c]
        for _ in range(k):
            nxt = []
            for f in front:
                for m in grid.n4(f):
                    if owner[m] == -1 and free[m]:
                        owner[m] = rid
                        nxt.append(m)
            front = nxt
    # grow every space back into its doorway and corners, all at the same pace, until the free
    # space is shared out (where two spaces meet in an opening there is a door)
    frontier = [c for c in range(total) if owner[c] >= 0]
    while frontier:
        nxt = []
        for c in frontier:
            for m in grid.n4(c):
                if owner[m] == -1 and free[m]:
                    owner[m] = owner[c]
                    nxt.append(m)
        frontier = nxt
    # pockets left over (cupboards, closed furniture) join the space around them
    for c in range(total):
        if free[c] and owner[c] == -1:
            pocket, stack, touch = [c], [c], {}
            owner[c] = -2
            while stack:
                p = stack.pop()
                for m in grid.n4(p):
                    if owner[m] == -1 and free[m]:
                        owner[m] = -2
                        pocket.append(m)
                        stack.append(m)
            for p in pocket:
                for m in _ring(grid, p, 3):
                    if owner[m] >= 0:
                        touch[owner[m]] = touch.get(owner[m], 0) + 1
            if len(touch) == 1:
                rid = next(iter(touch))
                for p in pocket:
                    owner[p] = rid
    # contacts between spaces -> doors / exits
    contact = {}
    for c in range(total):
        a = owner[c]
        if a < 0:
            continue
        for m in (c + 1, c + grid.nx):
            if m < total and owner[m] >= 0 and owner[m] != a and (m != c + 1 or (c + 1) % grid.nx):
                key = (min(a, owner[m]), max(a, owner[m]))
                contact.setdefault(key, []).append(c)
    # drop unlabelled scraps: tiny, or touching fewer than two rooms
    cells_of = {}
    for c in range(total):
        if owner[c] >= 1:
            cells_of.setdefault(owner[c], []).append(c)
    keep = {}
    for rid, r in enumerate(rooms, start=1):
        cells = cells_of.get(rid, [])
        area = len(cells) * cell * cell
        if r["name"] is None:
            nbrs = set(b if a == rid else a for (a, b) in contact if rid in (a, b) and 0 not in (a, b))
            if area < MIN_ROOM_M2 * 2 or len(nbrs) < 2:
                continue
        elif area < 0.2:
            notes.append("'%s' traced as almost nothing: check its walls" % r["name"])
            continue
        keep[rid] = cells
    out_rooms, rid_map, counter = [], {}, {}
    for rid, cells in keep.items():
        r = rooms[rid - 1]
        loops = outline(grid, cells)
        poly = simplify(loops[0], cell * 1.01)
        if r["name"] is None:
            counter["Circulation"] = counter.get("Circulation", 0) + 1
            r["name"] = "Circulation %d" % counter["Circulation"]
        rid_map[rid] = len(out_rooms)
        out_rooms.append({"name": r["name"], "type": r["type"], "poly": poly,
                          "area": abs(poly_area(poly)), "labelled_area": r["labelled_area"]})
    doors, exits = [], []
    for (a, b), cells in contact.items():
        if (a not in keep and a != 0) or b not in keep:
            continue
        for cl in _clusters(grid, cells):
            if len(cl) * cell < 0.4:
                continue
            x = sum(grid.centre(c)[0] for c in cl) / len(cl)
            y = sum(grid.centre(c)[1] for c in cl) / len(cl)
            if a == 0:
                if ground:
                    exits.append((x, y))
            else:
                doors.append((x, y))
    exits += exits_txt
    if ground:   # a ground-floor verandah / sitout / terrace is already outside
        for r in out_rooms:
            if r["type"] in OUTDOOR_TYPES:
                xs_, ys_ = [p[0] for p in r["poly"]], [p[1] for p in r["poly"]]
                exits.append((sum(xs_) / len(xs_), sum(ys_) / len(ys_)))
    # floor plate: everything that is not outside
    inside = [c for c in range(total) if owner[c] != OUT and (owner[c] >= 1 or wall[c] or owner[c] == -2)]
    plate = None
    if inside:
        loops = outline(grid, inside)
        plate = simplify(loops[0], cell * 2.01)
    return {"rooms": out_rooms, "doors": doors, "exits": exits, "plate": plate, "notes": notes}


def _ring(grid, c, r):
    i, j = c % grid.nx, c // grid.nx
    for dj in range(-r, r + 1):
        for di in range(-r, r + 1):
            ii, jj = i + di, j + dj
            if 0 <= ii < grid.nx and 0 <= jj < grid.ny:
                yield jj * grid.nx + ii


def _clusters(grid, cells):
    s, out = set(cells), []
    while s:
        c = s.pop()
        cl, stack = [c], [c]
        while stack:
            p = stack.pop()
            for m in _ring(grid, p, 2):
                if m in s:
                    s.discard(m)
                    cl.append(m)
                    stack.append(m)
        out.append(cl)
    return out


OUTDOOR_TYPES = ("Outdoor", "Terrace")

ROOM_COLOURS = {"Bedroom": (120, 150, 210), "Toilet": (110, 190, 200), "Kitchen": (230, 170, 90),
                "Living": (220, 120, 100), "Circulation": (190, 190, 190), "Balcony": (140, 200, 120),
                "Dresser": (200, 160, 210), "Study": (170, 130, 90)}


def brief_rows(rooms, tolerance=10):
    """A starting brief from the labels: one row per type, target = mean labelled area."""
    by = {}
    for r in rooms:
        by.setdefault(r["type"], []).append(r)
    rows = []
    for t in sorted(by):
        lab = [r["labelled_area"] for r in by[t] if r["labelled_area"]]
        tgt = sum(lab) / len(lab) if lab else sum(r["area"] for r in by[t]) / len(by[t])
        rows.append((t, len(by[t]), round(tgt, 1), tolerance))
    return rows


# ---------------------------------------------------------------- Rhino command

def run():
    import Rhino
    import scriptcontext as sc
    import System
    import System.Drawing as sd
    rg, doc = Rhino.Geometry, sc.doc
    go = Rhino.Input.Custom.GetObject()
    go.SetCommandPrompt("Window-select ONE floor: wall lines and room-name texts")
    go.GeometryFilter = Rhino.DocObjects.ObjectType.Curve | Rhino.DocObjects.ObjectType.Annotation
    go.GroupSelect = True
    go.SubObjectSelect = False
    level = Rhino.Input.Custom.OptionInteger(0, 0, 200)
    height = Rhino.Input.Custom.OptionDouble(3.2, 1.0, 50.0)
    door = Rhino.Input.Custom.OptionDouble(DEFAULT_DOOR, 0.5, 3.0)
    go.AddOptionInteger("Floor", level)
    go.AddOptionDouble("FloorHeight_m", height)
    go.AddOptionDouble("MaxDoor_m", door)
    while True:
        res = go.GetMultiple(1, 0)
        if res == Rhino.Input.GetResult.Option:
            continue
        if res != Rhino.Input.GetResult.Object:
            return
        break
    u = Rhino.RhinoMath.UnitScale(doc.ModelUnitSystem, Rhino.UnitSystem.Meters)
    segs, labels, swings = [], [], []
    for k in range(go.ObjectCount):
        obj = go.Object(k).Object()
        g = obj.Geometry
        lname = doc.Layers[obj.Attributes.LayerIndex].FullPath.upper()
        if lname.split("::")[0] in ("ROOM", "DOOR", "EXIT", "FLOORPLATE"):
            continue
        if isinstance(g, rg.TextEntity):
            p = g.Plane.Origin
            labels.append((p.X * u, p.Y * u, g.PlainText))
        elif isinstance(g, rg.Curve):
            isarc, arc = g.TryGetArc()
            if isarc and is_door_swing(arc.Radius * u, arc.Angle):
                ends = [(q.X * u, q.Y * u) for q in (arc.StartPoint, arc.EndPoint)]
                swings.append((arc.Center.X * u, arc.Center.Y * u, arc.Radius * u, ends))
                continue
            ok, pl = g.TryGetPolyline()
            pts = list(pl) if ok else [g.PointAt(t) for t in g.DivideByCount(max(2, int(g.GetLength() * u / 0.1)), True) or []]
            for a, b in zip(pts, pts[1:]):
                segs.append((a.X * u, a.Y * u, b.X * u, b.Y * u))
    res = trace_floor(segs, labels, door=door.CurrentValue, ground=(level.CurrentValue == 0), swings=swings)
    # unit check: do the label sizes agree with the model units?
    pairs = [(r["labelled_area"], r["area"] / (u * u)) for r in res["rooms"] if r["labelled_area"]]
    g = guess_unit(pairs)
    if g and abs(math.log(g[0] / u)) > math.log(1.3):
        msg = ("The room labels say this drawing is in %s, but the file is set to %s.\n"
               "Change the file units to %s (geometry is not scaled) and run Trace again?") % (
            g[1], doc.ModelUnitSystem, g[1])
        if Rhino.UI.Dialogs.ShowMessage(msg, "Mason Bee Trace", Rhino.UI.ShowMessageButton.YesNo,
                                         Rhino.UI.ShowMessageIcon.Warning) == Rhino.UI.ShowMessageResult.Yes:
            unit = {0.001: Rhino.UnitSystem.Millimeters, 0.01: Rhino.UnitSystem.Centimeters,
                    0.0254: Rhino.UnitSystem.Inches, 0.3048: Rhino.UnitSystem.Feet,
                    1.0: Rhino.UnitSystem.Meters}[g[0]]
            doc.AdjustModelUnitSystem(unit, False)
            print("Mason Bee Trace: file units set to %s. Run Trace again." % g[1])
        return
    z = level.CurrentValue * height.CurrentValue / u

    def layer(path, col):
        idx = doc.Layers.FindByFullPath(path, -1)
        if idx >= 0:
            return idx
        parent = None
        if "::" in path:
            ppath, name = path.rsplit("::", 1)
            parent = doc.Layers[layer(ppath, (90, 90, 90))]
        else:
            name = path
        L = Rhino.DocObjects.Layer()
        L.Name = name
        L.Color = sd.Color.FromArgb(*col)
        if parent:
            L.ParentLayerId = parent.Id
        return doc.Layers.Add(L)

    undo = doc.BeginUndoRecord("Mason Bee Trace")
    for r in res["rooms"]:
        pts = [rg.Point3d(x / u, y / u, z) for x, y in r["poly"]]
        crv = rg.PolylineCurve(System.Collections.Generic.List[rg.Point3d](pts + [pts[0]]))
        a = Rhino.DocObjects.ObjectAttributes()
        a.LayerIndex = layer("ROOM::" + r["type"], ROOM_COLOURS.get(r["type"], (160, 160, 160)))
        a.Name = r["name"]
        doc.Objects.AddCurve(crv, a)
    for lay, pts, col in (("DOOR", res["doors"], (40, 120, 220)), ("EXIT", res["exits"], (0, 170, 80))):
        a = Rhino.DocObjects.ObjectAttributes()
        a.LayerIndex = layer(lay, col)
        for x, y in pts:
            doc.Objects.AddPoint(rg.Point3d(x / u, y / u, z), a)
    if res["plate"]:
        a = Rhino.DocObjects.ObjectAttributes()
        a.LayerIndex = layer("FLOORPLATE", (60, 60, 60))
        pts = [rg.Point3d(x / u, y / u, z) for x, y in res["plate"]]
        doc.Objects.AddCurve(rg.PolylineCurve(System.Collections.Generic.List[rg.Point3d](pts + [pts[0]])), a)
    doc.EndUndoRecord(undo)
    doc.Views.Redraw()
    print("Mason Bee Trace: floor %d -> %d rooms, %d doors, %d exits." % (
        level.CurrentValue, len(res["rooms"]), len(res["doors"]), len(res["exits"])))
    for n in res["notes"]:
        print("  " + n)


if __name__ == "__main__":
    try:
        import scriptcontext  # noqa: F401  (inside Rhino)
        run()
    except ImportError:
        print(__doc__)
