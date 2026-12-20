#!/usr/bin/env python3
"""Two-shell enclosure for the VERA module, with room for
the VERA-HDMI-Expansion stacked on top. Runs in FreeCAD without GUI:

  freecadcmd tools/make_enclosure.py      (settings from the environment)

Environment:
  ENC_DATA    JSON from tools/enclosure_data.py
  ENC_STEP    STEP of this board (images/VERA-MODULE-RBL.step)
  ENC_HDMI    STEP of the VERA-HDMI-Expansion (optional)
  ENC_CUT     KiCad y (mm) where the case ends: the board comes out there, with
              the card edge fingers (the outer face of the wall is at ENC_CUT + 2,
              so put it 2 mm before the first gold finger)
  ENC_NAME    output name, ENC_OUT output folder

Only the Part module is used (boxes, extrusions, 2D offsets, booleans,
Part.read, exportStep, exportStl), so it runs on FreeCAD 0.19 (Debian 11),
0.20/0.21 (Debian 12 and backports) and 1.0 (Debian 13).

Back panel variant (-backpanel): the panel is held like a guillotine blade,
in slots (no snap parts: they delaminate along the print layers). It is
screwed to the flange of the DB15 VGA connector with the two screws of the
connector, so the shells come down over the board with the panel already on
it: the lower shell holds it in the slot of its sill, the upper one in the slot
of its lintel (where there is room over the parts; not over the HDMI connector,
which goes down into the open top of the panel), and in the slots of the two
jambs. The back wall of that variant is a little thicker, to hold the slots:
see PANEL_* below.

Coordinates: X = KiCad x, Y = -KiCad y, Z = 0 on the bottom face of the PCB.
The shells split at Z = 0: the lower one holds the board on four bosses
under the M3 holes, its outer half wall rises 2 mm as a lip into the upper
one. Every part that crosses the side wall in the STEP (connectors, the
card edge fingers, the HDMI connector of the add-on) gets an opening.
"""
import json
import math
import os
import types

import FreeCAD as App
import Part

V = App.Vector
WALL = 1.5          # wall, floor and roof thickness
GAP = 0.5           # board edge to inner wall
LIP = 2.0           # lip height of the lower shell
CLEAR = 1.0         # tallest part to roof / floor
STANDOFF = 14.0     # M3 F/F standoff between the module and the HDMI board
BOSS_D = 7.0        # boss diameter
SCREW_D = 3.2       # M3 clearance hole
VENT_W, VENT_PITCH, VENT_SIZE = 1.6, 3.6, 24.0
PIN_HOLE = 3.0      # access to RESET and BOOT0

# Back panel (variant -backpanel), held in slots like a guillotine blade
PANEL_T = 1.6           # panel thickness
PANEL_SLOT_W = 2.0      # slot width: 0.2 mm of play on each side of the panel
PANEL_SLOT_D = 1.5      # slot depth into the jambs, the sill and the lintel
PANEL_SKIN_OUT = 0.8    # wall between the slot and the outside
PANEL_SKIN_Z = 1.0      # material under the bottom slot and over the top one
PANEL_SIDE_CLR = 0.3    # panel edge to the bottom of a side slot, each side
PANEL_Z_TOL = 0.3       # panel top to the top slot: the upper shell closes flush
PANEL_CHAMFER = 0.5     # chamfer of the leading (bottom) edge of the panel
BOSS_CLEARANCE = 3.5    # screw bosses at least this far from the plane of the panel
PORT_TOL = 0.5          # around each port, in the panel
NO_MODEL_H = 6.0        # height over the board of a port without a 3D model
MIN_RIB = 1.2           # thinnest strip of the panel beside a hole
TOP_CLEAR = 0.8         # a part this close to the lintel leaves no top slot over it
SCREW_PLAY = 0.2        # radius play of the screw holes of the panel

env = os.environ.get
data = json.load(open(env("ENC_DATA")))
name = env("ENC_NAME", "enclosure")
out = env("ENC_OUT", ".")
ycut = float(env("ENC_CUT"))
os.makedirs(out, exist_ok=True)
T = data["thickness"]


def kc(p):
    """KiCad point -> case XY"""
    return V(p[0], -p[1], 0)


def face(points):
    pts = [kc(p) for p in points]
    return Part.Face(Part.makePolygon(pts + [pts[0]]))


def prism(f, z0, z1):
    return f.translated(V(0, 0, z0)).extrude(V(0, 0, z1 - z0))


def box(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))


def place(shape, outline, dx=0.0, dy=0.0, z=0.0):
    """Move a KiCad STEP so that its board sits on `outline` (KiCad mm)
    shifted by dx, dy, with the bottom of the board at z. The board is the
    solid whose plan matches the outline."""
    xs = [p[0] + dx for p in outline]
    ys = [-(p[1] + dy) for p in outline]
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    pcb = None
    for s in shape.Solids:
        b = s.BoundBox
        if abs(b.XLength - w) < 0.3 and abs(b.YLength - h) < 0.3 and b.ZLength < T + 0.5:
            pcb = b
            break
    if pcb is None:
        raise RuntimeError("board solid not found in the STEP")
    return shape.translated(V(min(xs) - pcb.XMin, min(ys) - pcb.YMin, z - pcb.ZMin))


# ---------------------------------------------------------------- the boards
board = place(Part.read(env("ENC_STEP")), data["outline"])
parts = list(board.Solids)
hdmi_top = None
if env("ENC_HDMI") and "hdmi" in data:
    hd = data["hdmi"]
    hdmi = place(Part.read(env("ENC_HDMI")), hd["outline"], 0, 0, T + STANDOFF)
    parts += list(hdmi.Solids)
    hdmi_top = T + STANDOFF + hd["thickness"]
zmax = max(s.BoundBox.ZMax for s in parts)
zmin = min(s.BoundBox.ZMin for s in board.Solids)
z_floor = zmin - CLEAR - WALL          # bottom of the case
z_roof = zmax + CLEAR + WALL           # top of the case

# ---------------------------------------------------------------- plan, walls, bosses
def make_shells(ext):
    """lower and upper shell with the back wall thicker by ext (0: as in the open variant)"""
    pl = face(data["outline"])
    bb = pl.BoundBox
    clip = Part.makePlane(bb.XLength + 40, bb.YLength + 40, V(bb.XMin - 20, -ycut, 0))
    plan = pl.common(clip).Faces[0]                       # board up to the fingers
    inner = plan.makeOffset2D(GAP, 0)
    plan_ext = plan
    if ext > 0:
        # the back wall (port side) thicker by ext: a strip behind the board edge
        # joined to the plan, only for the outer faces; the cavity stays as it is
        pb = plan.BoundBox
        strip = Part.makePlane(pb.XLength, ext + 1.0, V(pb.XMin, pb.YMax - 1.0, 0))
        plan_ext = plan.fuse(strip).removeSplitter().Faces[0]
    mid = plan_ext.makeOffset2D(GAP + WALL / 2, 0)
    outer = plan_ext.makeOffset2D(GAP + WALL, 0)


    def ring(fa, fb, z0, z1):
        return prism(fb, z0, z1).cut(prism(fa, z0 - 1, z1 + 1))


    lower = prism(outer, z_floor, 0).cut(prism(inner, z_floor + WALL, 1))
    lower = lower.fuse(ring(mid, outer, 0, LIP))
    upper = prism(outer, LIP, z_roof).cut(prism(inner, LIP - 1, z_roof - WALL))
    upper = upper.fuse(ring(inner, mid, 0, LIP))

    # ---------------------------------------------------------------- openings
    openings = []
    # Port side (the board edge at the smallest KiCad y): one open window from
    # the lowest to the highest part that reaches the wall there (connectors of
    # the module and the HDMI connector of the add-on), with a frame of WALL
    # left at the sides and at the roof
    y_edge = -min(p[1] for p in data["outline"])          # case Y of that edge
    # parts within 2 mm of the board edge (recessed jacks included), boards excluded
    reach = [s.BoundBox for s in parts if s.BoundBox.YMax > y_edge - 2.0 and s.BoundBox.XLength < 60]
    if reach:
        # footprint boxes too: a part without STEP model is missing from `reach`
        pp = data.get("port_parts", {}).values()
        wx0 = min([b.XMin for b in reach] + [p["x0"] for p in pp]) - 1.0
        wx1 = max([b.XMax for b in reach] + [p["x1"] for p in pp]) + 1.0
        wz0 = max(min(b.ZMin for b in reach) - 1.0, z_floor + WALL)
        wz1 = min(max(b.ZMax for b in reach) + 1.0, z_roof - WALL)
        print("port window: x %.1f..%.1f (KiCad), z %.1f..%.1f mm" % (wx0, wx1, wz0, wz1))
    # Card edge fingers: a slot where the board crosses the wall at ENC_CUT
    fingers = pl.cut(clip)
    for f in fingers.Faces:
        fb = f.BoundBox
        openings.append(box(fb.XMin - 0.5, fb.XMax + 0.5, -ycut - 20, -ycut + 1, -0.6, T + 0.6))
    for o in openings:
        lower = lower.cut(o)
        upper = upper.cut(o)
    # the port window is cut at the end: it differs in the two variants
    z_in_floor = z_floor + WALL         # floor and roof, inner faces
    z_in_roof = z_roof - WALL
    y_in = y_edge + GAP                 # port wall, inner and outer face
    y_out = y_in + WALL
    win_open = box(wx0, wx1, y_in - 0.1, y_edge + 20, wz0, wz1) if reach else None

    # ---------------------------------------------------------------- bosses
    z_boss_top = z_roof - WALL
    for h in data["holes"]:
        c = kc(h)
        boss = Part.makeCylinder(BOSS_D / 2, 0 - (z_floor + WALL) + 0.01, V(c.x, c.y, z_floor + WALL - 0.01))
        lower = lower.fuse(boss)
        lower = lower.cut(Part.makeCylinder(SCREW_D / 2, 100, V(c.x, c.y, z_floor - 10)))
        top_of_stack = hdmi_top if hdmi_top else T + STANDOFF
        tb = Part.makeCylinder(BOSS_D / 2, z_boss_top - top_of_stack + 0.01, V(c.x, c.y, top_of_stack))
        upper = upper.fuse(tb)
        upper = upper.cut(Part.makeCylinder(SCREW_D / 2, 100, V(c.x, c.y, top_of_stack - 50)))


    # ---------------------------------------------------------------- supports near the fingers
    # The M3 holes are all near the port side: near the card edge fingers the
    # board is held by a column under it (lower shell) and a peg pressing on it
    # from the roof (upper shell), where no part is under / over the board.
    SUP_N = 3           # support points across the board width
    SUP_COL_D = 6.0     # column under the board
    SUP_PEG_D = 5.0     # peg from the roof
    SUP_CLEAR = 1.0     # free ring around them
    SUP_EDGE = 5.0      # distance from the board edge
    SUP_BAND = (3.0, 35.0)   # KiCad y band before ENC_CUT
    small = [s.BoundBox for s in parts if s.BoundBox.XLength < 60]   # parts, not boards
    below = [b for b in small if b.ZMin < -0.01]
    above = [b for b in small if b.ZMax > T + 0.01]
    safe = plan.makeOffset2D(-SUP_EDGE, 0)


    def free(x, y):
        if not safe.isInside(V(x, y, 0), 0.01, True):
            return False
        r = max(SUP_COL_D, SUP_PEG_D) / 2 + SUP_CLEAR
        for b in below + above:
            if b.XMin - r < x < b.XMax + r and b.YMin - r < y < b.YMax + r:
                return False
        return True


    cand = []
    for yk in range(int(ycut - SUP_BAND[1]), int(ycut - SUP_BAND[0]) + 1):
        for xk in range(int(bb.XMin), int(bb.XMax) + 1):
            if free(xk, -yk):
                cand.append((xk, -yk))
    supports = []
    if cand:
        x0 = min(c[0] for c in cand)
        x1 = max(c[0] for c in cand)
        for k in range(SUP_N):
            tx = x0 + (x1 - x0) * (k + 0.5) / SUP_N
            best = min(cand, key=lambda c: (c[0] - tx) ** 2 + (c[1] + ycut) ** 2 * 0.25)
            if all((best[0] - s[0]) ** 2 + (best[1] - s[1]) ** 2 > 15 ** 2 for s in supports):
                supports.append(best)
    for x, y in supports:
        col = Part.makeCylinder(SUP_COL_D / 2, 0 - (z_floor + WALL) + 0.01, V(x, y, z_floor + WALL - 0.01))
        lower = lower.fuse(col)
        peg = Part.makeCylinder(SUP_PEG_D / 2, z_roof - WALL - T + 0.01, V(x, y, T))
        upper = upper.fuse(peg)
    print("supports near the fingers (KiCad x, y): %s" % ", ".join("(%.0f, %.0f)" % (x, -y) for x, y in supports)
          if supports else "supports near the fingers: no free spot found")
    return types.SimpleNamespace(**{k: v for k, v in locals().items() if not k.startswith("_") and k != "ext"})


base = make_shells(0.0)
globals().update(vars(base))

# ---------------------------------------------------------------- back panel (second variant)
# The same shells, but the port window is closed by a separate panel that is
# screwed to the board and held like a guillotine blade.
#
# Assembly: the panel goes from outside onto the connectors of the board and
# is fixed to the flange of the biggest one (the DB15 VGA) with its two
# screws; the board with the panel goes down into the lower shell, the panel
# into its slots; then the standoffs, the HDMI board (its connector goes down
# into the open top of the panel) and the upper shell, which comes down over
# the panel and catches it in its own slots; at last the screws.
#
# The slots are in the middle of the panel plane: on each side of the window
# (in the jambs), in the sill under it (in the lower shell, up to the split
# plane Z = 0) and in the lintel over it, where there is room above the parts
# (not over the HDMI connector). Only the outer wall of a slot is material
# where the slot opens into the cavity: the board holds the panel on the
# inside. The panel plane is the front face of the connector flange, so the
# case gets a little longer on the port side (EXT) for the outer wall of the
# slots.


def is_board(b):
    return b.ZLength < T + 0.2 and b.XLength > 20 and b.YLength > 20


def merge_spans(spans, gap=0.0):
    out = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1] + gap:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [tuple(s) for s in out]


def find_flange():
    """The front face of the flange of the biggest connector that crosses the
    port edge (a DB15, a DB9...) and its screw holes:
    (y, [(x, z, radius)], z of the middle, (x0, x1, z0, z1) of the flange)."""
    best = None
    for s in parts:
        b = s.BoundBox
        if is_board(b) or not 20 < b.XLength < 60 or b.YMin > y_edge or b.YMax < y_edge + 2.0:
            continue
        for f in s.Faces:
            if f.Surface.__class__.__name__ != "Plane":
                continue
            fb = f.BoundBox
            if f.normalAt(0, 0).y > 0.99 and f.Area > 50 and y_edge - 1.5 < fb.YMin < y_edge + 1.5:
                if best is None or f.Area > best[0]:
                    best = (f.Area, fb.YMin, s, fb)
    if best is None:
        return None
    _, yf, s, fb = best
    zmid = (fb.ZMin + fb.ZMax) / 2
    found = {}
    for f in s.Faces:
        if f.Surface.__class__.__name__ == "Cylinder" and abs(abs(f.Surface.Axis.y) - 1) < 0.05:
            r, c, b = f.Surface.Radius, f.Surface.Center, f.BoundBox
            if 1.3 < r < 1.9 and yf - 0.7 < b.YMin and b.YMax < yf + 0.1 and abs(c.z - zmid) < 2.0:
                k = (round(c.x, 1), round(c.z, 1))
                found[k] = min(r, found.get(k, r))      # the hole of the flange, not the rim around it
    holes = [(x, z, round(r, 2)) for (x, z), r in sorted(found.items())]
    return yf, holes, zmid, (fb.XMin, fb.XMax, fb.ZMin, fb.ZMax)


panel = None
back = None
win_back = None
grooves = []
panel_screws = []
if reach:
    fl = find_flange()
    py0 = fl[0] if fl else y_edge + GAP                  # inner face of the panel
    print("panel plane: %s, y %.2f" % ("front face of the connector flange" if fl else "inner face of the wall", py0))
    py1 = py0 + PANEL_T
    yc = (py0 + py1) / 2
    ys0, ys1 = yc - PANEL_SLOT_W / 2, yc + PANEL_SLOT_W / 2
    EXT = max(ys1 + PANEL_SKIN_OUT - (y_edge + GAP + WALL), 0.0)    # the case gets this much longer
    back = make_shells(EXT)
    y_in2 = back.y_in                              # inner face of the back wall
    y_out2 = y_in2 + WALL + EXT                    # outer face
    z_lt = 0.0                                     # top of the sill: the split plane of the shells
    z_gb = z_lt - PANEL_SLOT_D                     # bottom of the bottom slot
    z_tg = z_roof - PANEL_SKIN_Z                   # top of the top slot
    z_ltb = z_tg - PANEL_SLOT_D                    # underside of the lintel
    z_in_roof2 = back.z_in_roof
    sx0, sx1 = wx0 - PANEL_SLOT_D, wx1 + PANEL_SLOT_D      # outer ends of the side slots
    px0, px1 = sx0 + PANEL_SIDE_CLR, sx1 - PANEL_SIDE_CLR
    pz0, pz1 = z_gb, z_tg - PANEL_Z_TOL            # panel: from the bottom slot floor to the top slot, less the play
    zone_parts = [s.BoundBox for s in parts if s.BoundBox.YMax > y_in2 - 0.5 and s.BoundBox.XLength < 60
                  and not is_board(s.BoundBox)]
    low = [b.ZMin for b in zone_parts]
    if low and min(low) < z_lt + 0.5:
        print("WARNING: a part in the back wall is lower than the sill: %.1f mm" % min(low))
    # where a part leaves no room for a top slot: the panel is shorter there, open at the top
    notch = merge_spans([(max(b.XMin - 1.0, wx0), min(b.XMax + 1.0, wx1)) for b in zone_parts if b.ZMax > z_ltb - TOP_CLEAR])
    lintel = []                                    # x spans with a top slot
    cur = sx0
    for a, b in notch:
        if a - cur > 6.0:
            lintel.append((cur, a))
        cur = b
    if sx1 - cur > 6.0:
        lintel.append((cur, sx1))
    # the window: through the back wall, from the sill to the lintel; higher, to the roof, where a part is tall
    win_back = box(wx0, wx1, y_in2 - 0.1, y_out2 + 20, z_lt, z_ltb)
    for a, b in notch:
        win_back = win_back.fuse(box(a, b, y_in2 - 0.1, y_out2 + 20, z_lt, z_in_roof2))
    # the slots: bottom (all the width), sides (all the height), top (where there is a lintel)
    # (the whole slab of the panel is empty below the lintel: no corner or rib of the wall is left in it)
    grooves = [box(sx0, sx1, ys0, ys1, z_gb, z_ltb + 0.01),
               box(sx0, wx0, ys0, ys1, z_gb, z_tg), box(wx1, sx1, ys0, ys1, z_gb, z_tg)]
    grooves += [box(a, b, ys0, ys1, z_ltb - 0.01, z_tg) for a, b in lintel]
    # the panel
    panel = box(px0, px1, py0, py1, pz0, pz1)
    for a, b in notch:
        panel = panel.cut(box(a, b, py0 - 1, py1 + 1, z_in_roof2 - PANEL_Z_TOL, pz1 + 1))
    ptop = lambda x0, x1: (z_in_roof2 - PANEL_Z_TOL) if any(a < x1 and b > x0 for a, b in notch) else pz1
    # port holes: what of each part stands in front of the panel plane (for the DB15, the D shell, not the flange)
    rects = []
    for s in parts:
        b = s.BoundBox
        if is_board(b) or b.YMax < y_edge - 2.0 or b.XLength > 60:
            continue
        if fl and b.YMax < py0 + 0.05 and b.XMin > fl[3][0] - 0.5 and b.XMax < fl[3][1] + 0.5 \
                and b.ZMin > fl[3][2] - 0.5 and b.ZMax < fl[3][3] + 0.5:
            continue            # behind the flange (the body of the DB15, its screw posts): the panel covers it
        yc0 = min(py0 + 0.05, b.YMax - 1.5)
        try:
            p = s.common(box(b.XMin - 1, b.XMax + 1, yc0, b.YMax + 1, b.ZMin - 1, b.ZMax + 1)).BoundBox
        except Exception:
            p = b
        if not p.isValid() or p.XLength < 1.0 or p.ZLength < 1.0 or p.ZMax < T + 0.3:
            continue            # small parts at the edge (passives, pins)
        rects.append((p.XMin, p.XMax, p.ZMin, p.ZMax))
    for ref, pp in sorted(data.get("port_parts", {}).items()):
        if not any(r[0] < pp["x1"] and r[1] > pp["x0"] and r[3] > T for r in rects):
            rects.append((pp["x0"], pp["x1"], T, T + NO_MODEL_H))
            print("port %s without a 3D model: hole %.0f mm high" % (ref, NO_MODEL_H))
    cut = []
    for x0, x1, z0, z1 in rects:
        x0, x1, z0, z1 = x0 - PORT_TOL, x1 + PORT_TOL, z0 - PORT_TOL, z1 + PORT_TOL
        x0 = x0 if x0 - px0 >= MIN_RIB else px0 - 0.1
        x1 = x1 if px1 - x1 >= MIN_RIB else px1 + 0.1
        z0 = z0 if z0 - pz0 >= MIN_RIB else pz0 - 0.1
        z1 = z1 if ptop(x0, x1) - z1 >= MIN_RIB else pz1 + 0.1
        cut.append((x0, x1, z0, z1))
    for x0, x1, z0, z1 in cut:
        panel = panel.cut(box(x0, x1, py0 - 1, py1 + 1, z0, z1))
    # the screws of the connector: holes in the panel on the screw holes of the flange
    for x, z, r in (fl[1] if fl else []):
        panel = panel.cut(Part.makeCylinder(r + SCREW_PLAY, PANEL_T + 2, V(x, py0 - 1, z), V(0, 1, 0)))
        panel_screws.append((x, z, r))
    # chamfer on the leading (bottom) edge, both faces: it eases the entry and
    # takes the first layer spread of the print
    for yf, d in ((py0, 1.0), (py1, -1.0)):
        prof = [V(px0 - 1, yf, pz0), V(px0 - 1, yf + d * PANEL_CHAMFER, pz0), V(px0 - 1, yf, pz0 + PANEL_CHAMFER)]
        panel = panel.cut(Part.Face(Part.makePolygon(prof + [prof[0]])).extrude(V(px1 - px0 + 2, 0, 0)))
    panel = panel.removeSplitter()
    # the bosses of the screws must stay clear of the slots
    near = min(abs(kc(h).y - py0) for h in data["holes"])
    print("back panel: %.1f mm thick, slots %.1f x %.1f mm, %d port holes, %d screw holes, %d piece(s), height %.1f mm" % (
        PANEL_T, PANEL_SLOT_W, PANEL_SLOT_D, len(cut), len(panel_screws), len(panel.Solids), pz1 - pz0))
    print("back wall: the case is %.2f mm longer; top slots over x: %s; open top over x: %s" % (
        EXT, ", ".join("%.0f..%.0f" % s for s in lintel) or "none", ", ".join("%.0f..%.0f" % s for s in notch) or "none"))
    print("screw bosses: the nearest centre is %.1f mm from the plane of the panel (wanted at least %.1f)%s" % (
        near, BOSS_CLEARANCE, "" if near >= BOSS_CLEARANCE else "  <-- TOO CLOSE"))

# ---------------------------------------------------------------- vents (45 degrees)
def vent(ref):
    p = data["parts"][ref]
    c = kc([p["x"], p["y"]])
    sq = box(c.x - VENT_SIZE / 2, c.x + VENT_SIZE / 2, c.y - VENT_SIZE / 2, c.y + VENT_SIZE / 2,
             z_roof - WALL - 1, z_roof + 1)
    slots = None
    n = int(VENT_SIZE * 1.5 / VENT_PITCH)
    for k in range(-n, n + 1):
        s = Part.makeBox(VENT_SIZE * 2, VENT_W, WALL + 2, V(-VENT_SIZE, -VENT_W / 2 + k * VENT_PITCH, z_roof - WALL - 1))
        s.rotate(V(0, 0, 0), V(0, 0, 1), 45)
        s.translate(V(c.x, c.y, 0))
        slots = s if slots is None else slots.fuse(s)
    return slots.common(sq)


def roof_cuts(u):
    """vents over the FPGA and the ESP32, access to RESET and BOOT0"""
    for ref in ("U7", "U2"):
        if ref in data["parts"]:
            u = u.cut(vent(ref))
    for ref in ("SW1", "SW3"):
        if ref in data["parts"]:
            c = kc([data["parts"][ref]["x"], data["parts"][ref]["y"]])
            u = u.cut(Part.makeCylinder(PIN_HOLE / 2, WALL + 2, V(c.x, c.y, z_roof - WALL - 1)))
    return u


# ---------------------------------------------------------------- output
def light(shape):
    """A light stand-in of a board, for a document that opens fast on a
    small machine: the PCB outline without holes, a box for each part."""
    solids = shape.Solids
    pcb = max(solids, key=lambda s: s.BoundBox.XLength * s.BoundBox.YLength)
    top = max((f for f in pcb.Faces if abs(f.normalAt(0, 0).z) > 0.99), key=lambda f: f.BoundBox.ZMax)
    boxes = [Part.Face(top.OuterWire).extrude(V(0, 0, -pcb.BoundBox.ZLength))]
    for s in solids:
        b = s.BoundBox
        if s is pcb or b.XLength * b.YLength < 0.5 or min(b.XLength, b.YLength, b.ZLength) < 0.05:
            continue
        boxes.append(box(b.XMin, b.XMax, b.YMin, b.YMax, b.ZMin, b.ZMax))
    return Part.makeCompound(boxes)


board_light = light(board)
hdmi_light = light(hdmi) if hdmi_top else None

# two variants: the open port window (name) and the back panel (name-backpanel)
variants = [(name, roof_cuts(lower.cut(win_open) if win_open is not None else lower),
             roof_cuts(upper.cut(win_open) if win_open is not None else upper), None)]
if panel is not None:
    lo2, up2 = back.lower.cut(win_back), roof_cuts(back.upper).cut(win_back)
    for g in grooves:
        lo2, up2 = lo2.cut(g), up2.cut(g)
    variants.append((name + "-backpanel", lo2, up2, panel))
for vname, lo, up, vpanel in variants:
    lo, up = lo.removeSplitter(), up.removeSplitter()
    pieces = [("bottom", lo), ("top", up)] + ([("panel", vpanel)] if vpanel else [])
    for label, shape in pieces:
        shape.exportStep(os.path.join(out, "%s-%s.step" % (vname, label)))
        shape.exportStl(os.path.join(out, "%s-%s.stl" % (vname, label)))
    # the full document, and a light one (boards as outline and part boxes)
    for suffix, bd, hd in (("", board, hdmi if hdmi_top else None), ("-light", board_light, hdmi_light)):
        doc = App.newDocument((vname + suffix).replace("-", "_"))
        for label, shape in [("Bottom", lo), ("Top", up), ("Board", bd)] + ([("Panel", vpanel)] if vpanel else []):
            doc.addObject("Part::Feature", label).Shape = shape
        if hd is not None:
            doc.addObject("Part::Feature", "HDMI").Shape = hd
        doc.saveAs(os.path.join(out, vname + suffix + ".FCStd"))
        App.closeDocument(doc.Name)
    print("variant %s: %s" % (vname, ", ".join(p[0] for p in pieces)))

ob = outer.BoundBox
screw_low = WALL + (0 - z_floor - WALL) + T + 4
screw_up = WALL + (z_boss_top - (hdmi_top or T + STANDOFF)) + (hdmi_top and (hdmi_top - T - STANDOFF) or 0) + 4
print("%s: %.1f x %.1f x %.1f mm (floor %.1f, roof %.1f), %d openings" % (
    name, ob.XLength, ob.YLength, z_roof - z_floor, z_floor, z_roof, len(openings) + (1 if reach else 0)))
if back is not None:
    ob2 = back.outer.BoundBox
    print("%s-backpanel: %.1f x %.1f x %.1f mm" % (name, ob2.XLength, ob2.YLength, z_roof - z_floor))
print("screws: 4 x M3 from below about %.0f mm, 4 x M3 from above about %.0f mm, 4 standoffs M3 F/F %.0f mm" % (
    screw_low, screw_up, STANDOFF))
print("written to", out)
