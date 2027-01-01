# -*- coding: utf-8 -*-
"""Presentation video: the VERA32 board in the bottom case of the Commodore 64
or of the Atari 130XE.

The bottom case alone; the VERA32 board comes down from above; the four
standoffs for the HDMI board and the screws of H5 and H6; the
VERA-HDMI-Expansion board; the four M3x6 screws; the top cover with the
original keyboard closes everything; the camera, 45 degrees above, turns once
round the computer. The times: vera32_timeline.py.

Run by the workflow (frames f0001.png ..., in chunks over many jobs) with
Blender (Cycles) inside the C64 or the XE project:

  VIDEO_MACHINE=c64|xe  blender -b --python-exit-code 1 -P tools/vera32_video.py

Environment (all optional):
  VIDEO_MACHINE   c64 or xe (default: from the name of the project folder)
  VERA32_DIR      the folder with the files of the bottom case (default enclosure/VERA32):
                  <Name>-bottom[-left|-right]-VERA32.stl, <Name>-top-right-VERA32.stl (C64),
                  <Name>-layout.json, VERA32-board.wrl.gz, vera32-board.json
  HDMI_DIR        the VERA-HDMI-Expansion project (default ../Vera-HDMI-Expansion); RENDER_HDMI_WRL: its VRML,
                  (its images/*.wrl are in Git LFS: the workflow fetches it, see the job hdmi)
  DESK_ASSETS     the 3D models of the 130XE (3DRepo/Atari/XE)
  DESK_SCREENS    the folder of tools/make_screens.py (default screens)
  RENDER_ENGINE   cycles (default), eevee or workbench (fast test)
  RENDER_SAMPLES  Cycles samples (64)       RENDER_RES  WxH (1920x1080)
  RENDER_FPS      24                         RENDER_SECONDS  35 (the timeline scales)
  RENDER_FRAMES   a-b, the frames of this job (default all); RENDER_LIST a,b,c: only these
  RENDER_FRAMES_DIR  where f%04d.png go (frames)
  RENDER_FLOOR    oak (default), pine or grey, the table
  RENDER_ELEVATION  the camera angle above the table in the last turn (45)

Computer coordinates, mm: X across (+X on the left of who types), Y from the
rear (0) to the front, Z up from the table (0) (tools/desk_scene.py).
"""
import colorsys
import glob
import gzip
import json
import math
import os
import re
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

env = os.environ.get
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
os.chdir(ROOT)
sys.path.insert(0, HERE)
import desk_scene                                        # noqa: E402  (the project's own)
import vera32_timeline as TL                             # noqa: E402

MM = 0.001
MACHINE = env("VIDEO_MACHINE") or ("xe" if "XE" in os.path.basename(ROOT).upper() else "c64")
ENC = os.path.abspath(env("VERA32_DIR") or os.path.join(ROOT, "enclosure", "VERA32"))
HDMI_DIR = os.path.abspath(env("HDMI_DIR") or os.path.join(ROOT, "..", "Vera-HDMI-Expansion"))
SCREENS = os.path.abspath(env("DESK_SCREENS", "screens"))
KEYBOARDS = os.path.join(ROOT, "tools", "keyboards")
FPS = int(env("RENDER_FPS", "24"))
SECONDS = float(env("RENDER_SECONDS", str(TL.BASE)))
TOTAL = int(round(FPS * SECONDS))
FIRST, LAST = (int(x) for x in env("RENDER_FRAMES", "1-%d" % TOTAL).split("-"))
LIST = [int(x) for x in env("RENDER_LIST", "").split(",") if x]       # single frames (a test)
FRAMES_DIR = os.path.abspath(env("RENDER_FRAMES_DIR", "frames"))
ELEVATION = float(env("RENDER_ELEVATION", "45"))
ENGINE = env("RENDER_ENGINE", "cycles").lower()
W, H = (int(x) for x in env("RENDER_RES", "1920x1080").split("x"))


def srgb_to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(srgb_to_linear(int(h[i:i + 2], 16) / 255.0) for i in (0, 2, 4))


# ---------------------------------------------------------------- VRML (as tools/render_enclosure.py)
TOKEN = re.compile(r'"[^"]*"|[{}\[\]]|[^\s,{}\[\]"#]+|#[^\n]*')
NUM = re.compile(r"^[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?$")


class Parser:
    def __init__(self, text):
        self.toks = [t for t in TOKEN.findall(text) if not t.startswith("#")]
        self.i = 0
        self.defs = {}

    def peek(self):
        return self.toks[self.i] if self.i < len(self.toks) else None

    def next(self):
        t = self.toks[self.i]
        self.i += 1
        return t

    def node(self):
        t = self.next()
        if t == "USE":
            return self.defs.get(self.next())
        name = None
        if t == "DEF":
            name = self.next()
            t = self.next()
        if t == "NULL":
            return None
        n = {"type": t, "f": {}}
        if name:
            self.defs[name] = n
        assert self.next() == "{", "expected { after " + t
        while self.peek() != "}":
            field = self.next()
            if field in ("ROUTE", "PROTO", "EXTERNPROTO"):
                raise ValueError("unsupported VRML: " + field)
            n["f"][field] = self.value()
        self.next()
        return n

    def value(self):
        t = self.peek()
        if t == "[":
            self.next()
            if self.peek() == "]":
                self.next()
                return []
            if NUM.match(self.peek()):
                vals = []
                while self.peek() != "]":
                    vals.append(float(self.next()))
                self.next()
                return vals
            items = []
            while self.peek() != "]":
                items.append(self.node())
            self.next()
            return items
        if NUM.match(t):
            vals = []
            while self.peek() is not None and NUM.match(self.peek()):
                vals.append(float(self.next()))
            return vals
        if t in ("TRUE", "FALSE") or t.startswith('"'):
            return self.next()
        return self.node()

    def scene(self):
        nodes = []
        while self.peek() is not None:
            nodes.append(self.node())
        return nodes


def children(n):
    c = n["f"].get("children", [])
    return c if isinstance(c, list) else [c]


def transform(n):
    f = n["f"]
    t = Vector(f.get("translation", [0, 0, 0]))
    c = Vector(f.get("center", [0, 0, 0]))
    r = f.get("rotation", [0, 0, 1, 0])
    s = f.get("scale", [1, 1, 1])
    return (Matrix.Translation(t) @ Matrix.Translation(c) @ Matrix.Rotation(r[3], 4, Vector(r[:3]))
            @ Matrix.Diagonal((s[0], s[1], s[2], 1)) @ Matrix.Translation(-c))


def read_vrml(path):
    """[(material key, vertices, faces)] in file units, transforms applied"""
    shapes = []

    def walk(n, m):
        if n is None:
            return
        if n["type"] == "Transform":
            m = m @ transform(n)
        if n["type"] in ("Transform", "Group", "Collision", "Anchor", "Billboard"):
            for c in children(n):
                walk(c, m)
        elif n["type"] == "Shape":
            g = n["f"].get("geometry")
            if not g or g["type"] != "IndexedFaceSet" or not g["f"].get("coord"):
                return
            mat = ((n["f"].get("appearance") or {"f": {}})["f"].get("material") or {"f": {}})["f"]
            key = (tuple(round(x, 3) for x in mat.get("diffuseColor", [0.8, 0.8, 0.8])),
                   round(mat.get("shininess", [0.2])[0], 2), round(mat.get("transparency", [0])[0], 2))
            p = g["f"]["coord"]["f"]["point"]
            verts = [tuple(m @ Vector(p[i:i + 3])) for i in range(0, len(p) - 2, 3)]
            faces, cur = [], []
            for k in g["f"].get("coordIndex", []):
                k = int(k)
                if k < 0:
                    if len(cur) >= 3:
                        faces.append(cur)
                    cur = []
                else:
                    cur.append(k)
            if len(cur) >= 3:
                faces.append(cur)
            if faces:
                shapes.append((key, verts, faces))

    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    for n in Parser(text).scene():
        walk(n, Matrix.Identity(4))
    return shapes


def bbox(verts):
    xs, ys, zs = zip(*verts)
    return min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)


def place_board(shapes, outline, z0):
    """scale and move the VRML so its board lies on the KiCad outline (board
    coordinates: X = KiCad x, Y = -KiCad y, mm) with its bottom at z0"""
    boxes = [bbox(v) for k, v, f in shapes]
    area = [(b[1] - b[0]) * (b[3] - b[2]) for b in boxes]
    big = max(area)
    i = max((j for j in range(len(shapes)) if area[j] > 0.98 * big), key=lambda j: boxes[j][5] - boxes[j][4])
    b = boxes[i]
    xs = [p[0] for p in outline]
    ys = [-p[1] for p in outline]
    s = (max(xs) - min(xs)) / (b[1] - b[0])
    sy = (max(ys) - min(ys)) / (b[3] - b[2])
    print("  board VRML scale %.4f (across %.4f)" % (s, sy))
    off = Vector((min(xs) - b[0] * s, min(ys) - b[2] * s, z0 - b[4] * s))
    out = [(k, [tuple(Vector(p) * s + off) for p in v], f) for k, v, f in shapes]
    return out, i


# ---------------------------------------------------------------- materials and objects
def principled(name, rgb, rough, metal=0.0, alpha=1.0):
    m = bpy.data.materials.new(name)
    m.diffuse_color = rgb + (alpha,)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = rgb + (1,)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if alpha < 1:
        b.inputs["Alpha"].default_value = alpha
    return m


def vrml_material(key, cache={}):
    """KiCad/FreeCAD colours to PBR: greys and golds that look like metal
    become metal, the solder mask glossy, the rest plastic"""
    if key in cache:
        return cache[key]
    rgb, shin, tr = key
    h, s, v = colorsys.rgb_to_hsv(*rgb)
    lin = tuple(srgb_to_linear(c) for c in rgb)
    if s < 0.10 and 0.55 < v < 0.86:
        m = principled("metal", lin, 0.28, 1.0)
    elif 0.07 < h < 0.17 and s > 0.35 and v > 0.6:
        m = principled("gold", lin, 0.22, 1.0)
    elif 0.2 < h < 0.5 and s > 0.3:
        m = principled("mask", lin, 0.25, 0.0)
    else:
        m = principled("plastic", lin, 0.45 if v > 0.3 else 0.35, 0.0, 1 - tr)
    cache[key] = m
    return m


def smooth_by_angle(ob, angle=0.6):
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    try:
        bpy.ops.object.shade_smooth_by_angle(angle=angle)
    except Exception:
        bpy.ops.object.shade_smooth()


def mesh_object(name, verts, faces, mat, parent, smooth=True, location=(0, 0, 0)):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.validate()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.data.materials.append(mat)
    ob.parent = parent
    ob.location = location
    if smooth:
        smooth_by_angle(ob)
    return ob


def board_objects(name, shapes, parent):
    """one object per material, so a big board stays a few objects"""
    groups = {}
    for key, v, f in shapes:
        g = groups.setdefault(key, ([], []))
        base = len(g[0])
        g[0].extend(v)
        g[1].extend([[base + k for k in face] for face in f])
    obs = []
    for j, (key, (v, f)) in enumerate(groups.items()):
        obs.append(mesh_object("%s_%d" % (name, j), v, f, vrml_material(key), parent))
    return obs


def prism(poly, z0, z1, cx, cy):
    """a prism on the polygon (x, y), from z0 to z1, around (cx, cy): vertices, faces"""
    pts = list(poly)
    area = sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))
    if area < 0:
        pts.reverse()
    n = len(pts)
    verts = [(x - cx, y - cy, z0) for x, y in pts] + [(x - cx, y - cy, z1) for x, y in pts]
    faces = [list(range(n - 1, -1, -1)), list(range(n, 2 * n))]
    faces += [[i, (i + 1) % n, n + (i + 1) % n, n + i] for i in range(n)]
    return verts, faces


def wood_material(kind):
    """procedural wood for the table: grain along X, two tones, varnish-like roughness"""
    tones = {"oak": ("6E4A2C", "A47A50", 0.0070), "pine": ("B8834E", "E2BC86", 0.0110)}
    dark, light, period = tones[kind]
    m = principled("wood_" + kind, hex_rgb(light), 0.42)
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.04, 1.0, 1.0)
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 3.0
    noise.inputs["Detail"].default_value = 4.0
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.bands_direction = "Y"
    wave.inputs["Scale"].default_value = 2 * math.pi / (20 * period)
    wave.inputs["Distortion"].default_value = 0.8
    wave.inputs["Detail"].default_value = 2.0
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.30
    ramp.color_ramp.elements[0].color = hex_rgb(dark) + (1,)
    ramp.color_ramp.elements[1].position = 0.75
    ramp.color_ramp.elements[1].color = hex_rgb(light) + (1,)
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.05
    bump.inputs["Distance"].default_value = 0.0002
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Color"], wave.inputs["Vector"])
    nt.links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    nt.links.new(wave.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    return m


def ease(x):
    x = min(max(x, 0.0), 1.0)
    return 1 - (1 - x) ** 3                 # fast in, slow at the end


def smooth(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


# ---------------------------------------------------------------- the scene
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
NAME = "C64" if MACHINE == "c64" else "Atari130XE"
layout = json.load(open(os.path.join(ENC, NAME + "-layout.json")))
bd = json.load(open(os.path.join(ENC, "vera32-board.json")))
A, B, ZB = layout["board"]["a"], layout["board"]["b"], layout["board"]["zb"]
print("%s: board at a=%.2f b=%.2f zb=%.2f" % (NAME, A, B, ZB))

# the computer and its keyboard (tools/desk_scene.py), with the bottom case of
# the VERA32 in place of the original one
if MACHINE == "xe":
    comp, info = desk_scene.build_xe(env("DESK_ASSETS"), SCREENS, KEYBOARDS)
    case_mat = bpy.data.materials["xe_case"]
    old = [o for o in comp.children if o.type == "MESH" and "bottom" in o.name.lower()]
    top_group = next(o for o in comp.children if o.name.startswith("xe_top"))
    mine_bottom = [os.path.join(ENC, n) for n in layout["stl"]]
    mine_top = []
else:
    comp, info = desk_scene.build_c64(SCREENS, KEYBOARDS)
    case_mat = bpy.data.materials["c64_case"]
    old, keep = [], []
    for o in list(comp.children):
        n = o.name.lower()
        if o.type == "MESH" and "commodore case" in n:
            if "bottom" in n or "top right" in n:
                old.append(o)
            else:
                keep.append(o)                     # top left: as it is
        elif n == "c64_inside":
            old.append(o)                          # the dark block would hide the boards
        else:
            keep.append(o)                         # keys, legends, key bed, LED
    top_group = bpy.data.objects.new("vera32_top", None)
    scene.collection.objects.link(top_group)
    top_group.parent = comp
    for o in keep:
        o.parent = top_group
    mine_bottom = [os.path.join(ENC, n) for n in layout["stl"]]
    mine_top = [os.path.join(ENC, n) for n in layout["stl_top"] if "right" in n]
print("  replaced: %s" % ", ".join(o.name for o in old))
for o in old:
    bpy.data.objects.remove(o)
bottom_objs = [desk_scene.import_stl(p, case_mat, comp) for p in mine_bottom]
for p in mine_top:
    if os.path.isfile(p):
        desk_scene.import_stl(p, case_mat, top_group)
    else:
        print("  NOTE: %s is missing, the original top half stays" % p)
top_home = top_group.location.copy()

# the VERA32 group: the board frame (X = KiCad x, Y = -KiCad y, Z up from the bottom of the PCB)
# turned half round and moved by the layout
vera = bpy.data.objects.new("vera32", None)
scene.collection.objects.link(vera)
vera.parent = comp
vera.location = (A, B, ZB)
vera.rotation_euler = (0, 0, math.pi)

print("reading the VERA32 VRML")
wrl = glob.glob(os.path.join(ENC, "VERA32-board.wrl*"))[0]
shapes, pcb = place_board(read_vrml(wrl), bd["outline"], 0.0)
board_obs = board_objects("board", shapes, vera)
print("  %d shapes, %d objects" % (len(shapes), len(board_obs)))
hdmi_obs = []
hdmi_wrl = env("RENDER_HDMI_WRL") or os.path.join(HDMI_DIR, "images", "VERA-HDMI-Expansion.wrl")
print("reading the HDMI VRML")
hs, _ = place_board(read_vrml(hdmi_wrl), bd["hdmi_outline"], bd["hdmi_z0"])
hdmi_obs = board_objects("hdmi", hs, vera)
print("  %d shapes, %d objects" % (len(hs), len(hdmi_obs)))

# the hardware of the layout: standoffs, the six screws from below, the four
# M3x6 on top; every part with its origin on its own axis (it turns about it)
steel = principled("steel", hex_rgb("B8BCC2"), 0.30, 1.0)
brass = principled("brass", hex_rgb("C9A44C"), 0.30, 1.0)
hw = {"standoff": {}, "below": {}, "above": {}}
for p in layout["prims"]:
    if p.get("role") != "hw":
        continue
    m = re.match(r"(standoff|screw) (\d+)(?: from (below|above))?", p["name"])
    kind = "standoff" if m.group(1) == "standoff" else m.group(3)
    hw[kind].setdefault(int(m.group(2)), []).append(p)
parts = {"board": board_obs, "hdmi": hdmi_obs, "standoff": [], "below": [], "above": []}
for kind, items in hw.items():
    for num in sorted(items):
        ps = items[num]
        cx = sum(x for p in ps for x, y in p["poly"]) / sum(len(p["poly"]) for p in ps)
        cy = sum(y for p in ps for x, y in p["poly"]) / sum(len(p["poly"]) for p in ps)
        verts, faces = [], []
        for p in ps:
            v, f = prism(p["poly"], p["a0"], p["a1"], cx, cy)
            faces += [[i + len(verts) for i in fc] for fc in f]
            verts += v
        ob = mesh_object("%s_%d" % (kind, num), verts, faces, brass if kind == "standoff" else steel,
                         vera, smooth=(kind != "standoff"), location=(cx, cy, 0))
        parts[kind].append(ob)
print("  hardware: %d standoffs, %d screws below, %d above" % (len(parts["standoff"]), len(parts["below"]), len(parts["above"])))
parts["top"] = [top_group]

# ---------------------------------------------------------------- floor, light, camera
bpy.context.view_layer.update()


def world_box(obs):
    pts = []
    for o in obs:
        for c in o.bound_box:
            pts.append(o.matrix_world @ Vector(c))
        for ch in o.children_recursive:
            if ch.type == "MESH":
                pts += [ch.matrix_world @ Vector(c) for c in ch.bound_box]
    return (np.array([min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)]),
            np.array([max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)]))


home = {}
for kind, obs in parts.items():
    for o in obs:
        home[o.name] = o.location.copy()
home_rot = {o.name: o.rotation_euler.copy() for obs in parts.values() for o in obs}
boxes = {k: world_box(v) for k, v in parts.items()}
boxes["case"] = world_box(bottom_objs)
for k, (lo_, hi_) in boxes.items():
    print("  box %-8s %s .. %s mm" % (k, np.round(lo_ / MM).astype(int), np.round(hi_ / MM).astype(int)))
lo, hi = boxes["case"]
centre0 = Vector(((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, 0.04))

bpy.ops.mesh.primitive_plane_add(size=40, location=(centre0.x, centre0.y, 0.0))
floor = bpy.context.active_object
FLOOR = env("RENDER_FLOOR", "oak")
floor.data.materials.append(wood_material(FLOOR) if FLOOR in ("oak", "pine")
                            else principled("floor", (0.55, 0.55, 0.56), 0.6))
world = bpy.data.worlds.new("studio")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.60, 0.61, 0.63, 1)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.12

# the lights turn with the camera (the same light from every side)
rig = bpy.data.objects.new("rig", None)
scene.collection.objects.link(rig)
rig.location = centre0
LIGHT = float(env("RENDER_LIGHT", "1.0"))


def area_light(name, power, size, direction, dist):
    d = Vector(direction).normalized()
    li = bpy.data.lights.new(name, "AREA")
    li.energy = power
    li.size = size
    ob = bpy.data.objects.new(name, li)
    scene.collection.objects.link(ob)
    ob.parent = rig
    ob.location = d * dist
    ob.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    return ob


# local +X: towards the camera
area_light("key", 110 * LIGHT, 2.0, (0.9, 0.7, 1.1), 2.6)
area_light("fill", 40 * LIGHT, 2.5, (0.9, -0.9, 0.6), 2.8)
area_light("rim", 60 * LIGHT, 1.6, (-0.8, 0.5, 0.9), 2.6)

cam = bpy.data.cameras.new("cam")
cam.lens = 70
cam.sensor_width = 36
cam.clip_start = 0.05
cam.clip_end = 30
cam_ob = bpy.data.objects.new("cam", cam)
scene.collection.objects.link(cam_ob)
scene.camera = cam_ob
TAN_W = cam.sensor_width / 2 / cam.lens
TAN_H = TAN_W * H / W
MARGIN = 1.06
FRAME_CAP = 150.0             # mm: the camera frames the parts from this height (they come in from above)

# ---------------------------------------------------------------- the animation
T_SWING = TL.phase("hold", SECONDS)[1]             # the slow swing of the camera lasts to the end of the closing
T_TURN0, T_TURN1 = TL.phase("turn", SECONDS)
T_TOP0 = TL.phase("top", SECONDS)[0]
T_TOP1 = TL.phase("top", SECONDS)[1]


def offsets(t):
    """{kind: [dz mm of every part]} at time t (s)"""
    out = {}
    for kind in ("board", "standoff", "below", "hdmi", "above", "top"):
        n = len(parts[kind])
        p = TL.PARTS[kind]
        out[kind] = []
        for i in range(n):
            t0, t1 = TL.part_times(kind, i, SECONDS)
            out[kind].append(p["dz"] * (1 - ease((t - t0) / (t1 - t0))))
    return out


def camera_angles(t):
    """azimuth (rad) and elevation (rad) of the camera at time t"""
    swing = 110.0 * smooth(t / (T_SWING + 4.0 * TL.scale(SECONDS)))
    turn = TL.TURN_DEG * smooth((t - T_TURN0) / (T_TURN1 - T_TURN0))
    az = math.radians(28.0 + swing + turn)
    el_a = 33.0
    el = el_a + (ELEVATION - el_a) * smooth((t - T_TOP0) / (T_TOP1 - T_TOP0))
    return az, math.radians(el)


def frame_box(t, off):
    """the box (lo, hi) of all that shows at time t: the case and the parts
    that have arrived or are on their way (the screws below are hidden by the case)"""
    blo, bhi = boxes["case"]
    blo, bhi = blo.copy(), bhi.copy()
    for kind in ("board", "standoff", "hdmi", "above", "top"):
        lo_, hi_ = boxes[kind]
        if max(off[kind]) > FRAME_CAP:                   # still above the frame: not framed
            continue
        d = max(off[kind]) * MM
        blo = np.minimum(blo, lo_ + np.array([0, 0, d]))
        bhi = np.maximum(bhi, hi_ + np.array([0, 0, d]))
    return blo, bhi


def fit_distance(blo, bhi, centre, el):
    corners = np.array([[x, y, z] for x in (blo[0], bhi[0]) for y in (blo[1], bhi[1]) for z in (blo[2], bhi[2])]) - centre
    best = 0.0
    for k in range(36):                                  # from every side: no jump while it turns
        a = 2 * math.pi * k / 36
        d = np.array([math.cos(el) * math.cos(a), math.cos(el) * math.sin(a), math.sin(el)])
        right = np.cross([0, 0, 1], d)
        right /= np.linalg.norm(right)
        up = np.cross(d, right)
        depth = corners @ d
        best = max(best, float(np.max(depth + np.maximum(np.abs(corners @ right) / TAN_W, np.abs(corners @ up) / TAN_H))))
    return best * MARGIN


def smooth_series(a, width):
    """rolling maximum (only for the distance) is done by the caller; this: a gaussian"""
    n = int(width * 3) + 1
    k = np.exp(-0.5 * (np.arange(-n, n + 1) / width) ** 2)
    k /= k.sum()
    pad = np.pad(a, ((n, n),) + ((0, 0),) * (a.ndim - 1), mode="edge")
    return np.stack([np.convolve(pad[:, j], k, mode="valid") for j in range(a.shape[1])], axis=1)


# the path of the camera, whole (every job computes it: the same in all)
times = np.array([f / FPS for f in range(TOTAL)])
cen, dst = [], []
for t in times:
    az, el = camera_angles(t)
    blo, bhi = frame_box(t, offsets(t))
    c = (blo + bhi) / 2
    cen.append(c)
    dst.append(fit_distance(blo, bhi, c, el))
cen, dst = np.array(cen), np.array(dst)
win = int(0.8 * FPS)
dmax = np.array([dst[max(0, i - win):i + win + 1].max() for i in range(len(dst))])
cen_s = smooth_series(cen, 0.6 * FPS)
dst_s = smooth_series(dmax[:, None], 0.7 * FPS)[:, 0]
print("camera: distance %.2f .. %.2f m" % (dst_s.min(), dst_s.max()))


part_meshes = {o.name: [m for m in [o] + list(o.children_recursive) if m.type == "MESH"] for obs in parts.values() for o in obs}


def pose(f):
    """parts and camera of frame f (0-based)"""
    t = f / FPS
    off = offsets(t)
    for kind, obs in parts.items():
        for o, dz in zip(obs, off[kind]):
            o.location = home[o.name] + Vector((0, 0, dz))
            for m in part_meshes[o.name]:                # no shadow while it is above the frame
                m.visible_shadow = dz <= FRAME_CAP
            if kind in ("above", "below"):               # the screws turn as they go in, one turn per 15 mm
                o.rotation_euler = (0, 0, home_rot[o.name].z + dz / 15.0 * 2 * math.pi)
    az, el = camera_angles(t)
    d = Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)))
    c = Vector(cen_s[f])
    cam_ob.location = c + d * dst_s[f]
    cam_ob.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    rig.rotation_euler = (0, 0, az)
    rig.location = Vector((c.x, c.y, centre0.z))


# ---------------------------------------------------------------- render settings
if ENGINE == "cycles":
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = int(env("RENDER_SAMPLES", "64"))
    # fewer bounces and no caustics: a computer on a table does not need more, and a frame costs minutes on a runner
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 2
    scene.cycles.volume_bounces = 0
    scene.cycles.transparent_max_bounces = 4
    scene.cycles.caustics_reflective = False
    scene.cycles.caustics_refractive = False
    scene.cycles.sample_clamp_indirect = 8.0
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.02
    try:
        import _cycles
        oidn = _cycles.with_openimagedenoise
    except (ImportError, AttributeError):
        oidn = False
    if oidn:
        scene.cycles.use_denoising = True
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
    else:
        scene.cycles.use_denoising = False
        scene.cycles.samples *= 4
        print("no OpenImageDenoise in this Blender: %d samples, no denoiser" % scene.cycles.samples)
    try:
        scene.view_settings.view_transform = "AgX"
    except TypeError:
        scene.view_settings.view_transform = "Filmic"
elif ENGINE in ("eevee", "eevee_next"):
    scene.render.engine = "BLENDER_EEVEE_NEXT"
    scene.eevee.taa_render_samples = int(env("RENDER_SAMPLES", "64"))
    scene.view_settings.view_transform = "AgX"
else:
    scene.render.engine = "BLENDER_WORKBENCH"
    sh = scene.display.shading
    sh.light = "STUDIO"
    sh.color_type = "MATERIAL"
    sh.show_shadows = env("RENDER_SHADOWS", "1") != "0"
    sh.show_cavity = False
    sh.show_specular_highlight = True
    sh.background_type = "VIEWPORT"
    sh.background_color = (0.60, 0.61, 0.63)
    scene.display.render_aa = env("RENDER_AA", "FXAA")
    scene.view_settings.view_transform = "Standard"
    # the viewport colour of every material: the base colour of its shader
    for m in bpy.data.materials:
        if m.use_nodes and "Principled BSDF" in m.node_tree.nodes:
            m.diffuse_color = tuple(m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value)
scene.render.resolution_x, scene.render.resolution_y = W, H
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"

os.makedirs(FRAMES_DIR, exist_ok=True)
print("rendering frames %d-%d of %d (%d fps), %dx%d, %s, to %s" % (FIRST, LAST, TOTAL, FPS, W, H, ENGINE, FRAMES_DIR))
for n in (LIST or range(FIRST, LAST + 1)):
    pose(n - 1)
    scene.render.filepath = os.path.join(FRAMES_DIR, "f%04d.png" % n)
    bpy.ops.render.render(write_still=True)
    print("frame", n, "written")
