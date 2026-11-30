#!/usr/bin/env python3
"""One PNG for each copper layer of a board, from its production Gerber files.

As the hand-made screenshots of Pcbnew: the outline (Edge.Cuts) and Cmts.User
always on, then only the copper layer, one at a time, in its own colour:

    images/<layer>-L<n>.png      e.g. F.Cu-L1.png, POWER-L2.png, GND-L3.png, B.Cu-L4.png

The layers, their order and names come from the Gerber job file (*.gbrjob) in
the production folder, so it works for any number of copper layers. The layer
name is the one of its Gerber file (VERA-MODULE-RBL-POWER.g2 -> POWER,
...-F_Cu.gtl -> F.Cu). Drawn with gerbv, so the images show exactly what is
sent to the manufacturer; the board area inside the outline is dark grey where
the layer has no copper, the holes are black.

Cmts.User is not a production layer: tools/plot_user_layer.py plots it from the
PCB (pcbnew 5) into a folder, given as the third argument. Without it the
images go without Cmts.User.

The resolution is chosen so that the longest side is --size pixels (default
1200), whatever the board. All the images of a board have the same size: every Gerber is loaded in every
run, the ones not shown fully transparent, only to give the same framing.
(gerbv draws the first file on top, so the shown ones go first.)

Needs: gerbv, Pillow. Without gerbv it says so and does nothing (exit 0).

usage: render_layers.py PRODUCTION_DIR OUT_DIR [USER_LAYER_DIR] [--size PIXELS]
"""
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile

from PIL import Image, ImageChops, ImageDraw, ImageFilter

SIZE = 1200                                   # pixels of the longest side of every image
FRONT, BACK = "#c00008", "#008400"           # Pcbnew's F.Cu and B.Cu
INNER = ["#c2c200", "#ed932e", "#c200c2", "#00c2c2", "#c28400", "#8c8cff"]
USER, EDGE, INSIDE = "#3c3cf0", (194, 194, 194), (50, 50, 50)


def die(msg):
    sys.stderr.write("render_layers: %s\n" % msg)
    sys.exit(1)


def read_job(prod):
    jobs = glob.glob(os.path.join(prod, "*.gbrjob"))
    if len(jobs) != 1:
        die("expected one .gbrjob in %s, found %d" % (prod, len(jobs)))
    job = json.load(open(jobs[0]))
    prefix = job["GeneralSpecs"]["ProjectId"]["Name"] + "-"
    copper, edge, other = [], None, []
    for f in job["FilesAttributes"]:
        path = os.path.join(prod, os.path.basename(f["Path"]))
        func = f["FileFunction"]
        base = os.path.basename(path)
        stem = os.path.splitext(base)[0]
        name = (stem[len(prefix):] if stem.startswith(prefix) else stem).replace("_", ".")
        if func.startswith("Copper,L"):
            copper.append((int(func.split(",")[1][1:]), name, path))
        elif func.startswith("Profile"):
            edge = path
        else:
            other.append(path)
    return sorted(copper), edge, other


class Renderer:
    def __init__(self, files, tmp, dpi):
        self.files, self.tmp, self.dpi = files, tmp, dpi

    def draw(self, shown, name):
        """shown: [(file, '#rrggbbaa')] drawn on top, in this order; every other file transparent (framing only)"""
        args = []
        for f, c in shown:
            args += ["-f", c, f]
        names = {f for f, _ in shown}
        for f in self.files:
            if f not in names:
                args += ["-f", "#00000000", f]
        out = os.path.join(self.tmp, name + ".png")
        r = subprocess.run(["gerbv", "-x", "png", "-a", "-D", str(self.dpi), "-B", "2", "-b", "#000000"] + args + ["-o", out],
                           capture_output=True, text=True)
        if not os.path.exists(out):
            die("gerbv failed on %s: %s" % (name, r.stderr.strip()[-300:]))
        return Image.open(out).convert("RGB")


def main():
    argv = [a for a in sys.argv[1:]]
    size = SIZE
    if "--size" in argv:
        i = argv.index("--size")
        size = int(argv[i + 1])
        del argv[i:i + 2]
    if len(argv) < 2:
        sys.exit(__doc__)
    prod, outdir = argv[0], argv[1]
    userdir = argv[2] if len(argv) > 2 else None
    if not shutil.which("gerbv"):
        print("render_layers: gerbv not found (apt install gerbv): no layer images")
        return 0
    copper, edge, other = read_job(prod)
    if not copper or not edge:
        die("no copper layers or no outline in the Gerber job file")
    drills = sorted(glob.glob(os.path.join(prod, "*.drl")))
    user = sorted(glob.glob(os.path.join(userdir, "*Cmts_User*"))) if userdir else []
    files = [p for _, _, p in copper] + [edge] + other + drills + user
    os.makedirs(outdir, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="layers-")
    try:
        r = Renderer(files, tmp, 100)
        probe = r.draw([(edge, "#ffffffff")], "probe")                 # size at 100 dpi -> the dpi that gives --size pixels
        r.dpi = max(50, min(1200, int(round(100.0 * size / max(probe.size)))))
        line = r.draw([(edge, "#ffffffff")], "edge").convert("L").point(lambda v: 255 if v > 30 else 0)
        closed = line.filter(ImageFilter.MaxFilter(5))
        ImageDraw.floodfill(closed, (0, 0), 128)                       # what the outside reaches
        inside = closed.point(lambda v: 255 if v == 0 else 0)
        frac = sum(1 for v in inside.getdata() if v) / float(inside.width * inside.height)
        if not 0.05 < frac < 0.95:
            sys.stderr.write("render_layers: the outline is not a closed shape (%.0f%% inside): no grey board area\n" % (100 * frac))
            inside = Image.new("L", line.size, 0)
        holes = r.draw([(d, "#ffffffff") for d in drills], "holes").convert("L").point(lambda v: 255 if v > 60 else 0) if drills else None
        n_inner = 0
        for number, name, path in copper:
            if number == 1:
                colour = FRONT
            elif number == len(copper):
                colour = BACK
            else:
                colour = INNER[n_inner % len(INNER)]
                n_inner += 1
            shown = [(u, USER + "ff") for u in user] + [(path, colour + "ff")]
            layer = r.draw(shown, "layer")
            img = Image.new("RGB", layer.size, (0, 0, 0))
            img.paste(INSIDE, mask=inside)                             # the board where there is no copper
            img.paste(layer, mask=layer.convert("L").point(lambda v: 255 if v > 0 else 0))
            if holes is not None:
                img.paste((0, 0, 0), mask=holes)
            img.paste(EDGE, mask=line)
            target = os.path.join(outdir, "%s-L%d.png" % (name, number))
            img.save(target, optimize=True)
            print("  %s (%dx%d)" % (target, img.width, img.height))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
