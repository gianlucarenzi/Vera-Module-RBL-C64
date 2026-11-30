#!/usr/bin/env python3
"""Screenshots of the 3D board, made with kicad-cli (KiCad 7+) by output_job.sh.

    tools/render_views.py PCB.kicad_pcb PREFIX [--size WxH] [--rotate X,Y,Z]

writes three images:

    PREFIX-TOP.png     top side, orthographic (no perspective)
    PREFIX-BOTTOM.png  bottom side, orthographic
    PREFIX.png         the board in perspective, raytraced (the slow one: it is the
                       only raytraced view, about 1 to 2 minutes on 2 CPU cores)

The perspective view is framed by the script: a few quick (non raytraced) test
renders give the zoom and the pan that centre the board in the picture with an
even margin, so a longer or shorter PCB needs no adjustment.

The 3D models are found through KISYS3DMOD (KiCad 5 models, as in output_job.sh,
which sets it) and KILIBPATH (RetroBitLab-Library, default ~/Progetti/RetroBitLab-Library).
kicad-cli is taken from $KICADCLI, otherwise from the PATH. Needs PIL (python3-pil).

kicad-cli may be a flatpak (ours is: ~/bin/kicad-cli), which cannot see /tmp: the
temporary renders of the framing go into a hidden folder next to PREFIX, removed
at the end. kicad-cli also returns a picture a little smaller than the --size asked.
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile

from PIL import Image, ImageChops

MARGIN = 0.07           # share of the picture left empty on each side of the board
ROTATE = "-40,0,135"    # camera from the connector side (VGA), looking along the board


def die(msg):
    sys.stderr.write(f"render_views: {msg}\n")
    sys.exit(1)


def board_bbox(path):
    """Bounding box (x0, y0, x1, y1) and size of everything that is not the blue-ish
    background gradient (the board is olive, the parts white, grey or black)."""
    im = Image.open(path).convert("RGB")
    r, g, b = im.split()
    over = ImageChops.subtract(b, ImageChops.lighter(r, g))   # blue above red/green: background
    box = over.point(lambda v: 255 if v <= 10 else 0).getbbox()
    if box is None:
        die(f"no board found in {path}")
    return (box[0], box[1], box[2] - 1, box[3] - 1), im.size


class Renderer:
    def __init__(self, pcb, size, rotate, tmp):
        self.pcb = os.path.abspath(pcb)
        self.cwd = os.path.dirname(self.pcb)
        self.w, self.h = size
        self.rotate = rotate
        self.tmp = tmp
        self.env = dict(os.environ)
        self.env.setdefault("KILIBPATH", os.path.expanduser("~/Progetti/RetroBitLab-Library"))
        models = os.path.expanduser("~/.cache/kicad5/packages3d")
        if "KISYS3DMOD" not in self.env and os.path.isdir(models):
            self.env["KISYS3DMOD"] = models
        self.cli = os.environ.get("KICADCLI") or shutil.which("kicad-cli")
        if not self.cli:
            die("kicad-cli not found (set KICADCLI or put it in the PATH)")

    def render(self, out, *opts, quality="basic"):
        # One kicad-cli at a time: two flatpak instances started together can fail
        # ("Extension org.freedesktop.Platform.GL.default has invalid merge-dirs").
        # A transient failure is tried once more.
        cmd = [self.cli, "pcb", "render", "--quality", quality, "-w", str(self.w), "-h", str(self.h),
               "--background", "opaque", *opts, "-o", out, self.pcb]
        for attempt in (1, 2):
            r = subprocess.run(cmd, cwd=self.cwd, env=self.env, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True)
            if r.returncode == 0 and os.path.isfile(out):
                return out
            if attempt == 1:
                sys.stderr.write(f"render_views: kicad-cli failed for {os.path.basename(out)}, "
                                 f"trying again:\n{r.stdout[-300:]}\n")
        die(f"kicad-cli failed for {os.path.basename(out)}:\n{r.stdout[-600:]}")

    def persp(self, name, zoom, pan, quality="basic"):
        return self.render(os.path.join(self.tmp, name), "--perspective", "--rotate", self.rotate,
                           "--zoom", f"{zoom:.4f}", "--pan", f"{pan[0]:.4f},{pan[1]:.4f},{pan[2]:.4f}",
                           quality=quality)


def frame(rd):
    """Zoom and pan that put the board in the middle of the perspective view."""
    zoom = 0.6      # small enough for the whole board to be in the picture: a board cut by
                    # the edge would give a wrong size and centre in the first measure
    files = [rd.persp(name, zoom, pan) for name, pan in       # base view and one pan unit on X and on Y
             (("base.png", (0, 0, 0)), ("px.png", (1, 0, 0)), ("py.png", (0, 1, 0)))]
    (b0, (w, h)), (bx, _), (by, _) = (board_bbox(f) for f in files)
    centre = lambda b: ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
    c0, cx, cy = centre(b0), centre(bx), centre(by)
    m = [[cx[0] - c0[0], cy[0] - c0[0]],            # pixels moved by one pan unit (columns: X, Y)
         [cx[1] - c0[1], cy[1] - c0[1]]]
    det = m[0][0] * m[1][1] - m[0][1] * m[1][0]
    if abs(det) < 1e-6:
        die("the pan has no effect on the view: cannot frame the board")
    # pan sensitivity in pixels per unit scales with the zoom
    pan, box = [0.0, 0.0, 0.0], b0
    for _ in range(4):
        bw, bh = box[2] - box[0], box[3] - box[1]
        fit = min(w * (1 - 2 * MARGIN) / max(bw, 1), h * (1 - 2 * MARGIN) / max(bh, 1))
        new = zoom * fit if box is b0 else zoom * (1 + (fit - 1) * 0.8)
        cx_, cy_ = centre(box)
        ex_, ey_ = w / 2 - cx_, h / 2 - cy_         # pixels still to move
        dx = (ex_ * m[1][1] - ey_ * m[0][1]) / det
        dy = (ey_ * m[0][0] - ex_ * m[1][0]) / det
        pan = [pan[0] + dx * zoom / new, pan[1] + dy * zoom / new, 0.0]
        s = new / zoom
        m = [[v * s for v in row] for row in m]
        det *= s * s
        zoom = new
        box, (w, h) = board_bbox(rd.persp("fit.png", zoom, pan))
        left, top, right, bottom = box[0], box[1], w - 1 - box[2], h - 1 - box[3]
        if min(left, top, right, bottom) >= 0.04 * min(w, h) and \
                max(abs(left - right), abs(top - bottom)) < 0.02 * min(w, h):
            break
    return zoom, pan, (left, top, right, bottom)


def main():
    ap = argparse.ArgumentParser(description="3D screenshots of a KiCad board: top, bottom, perspective")
    ap.add_argument("pcb", help="board file (.kicad_pcb)")
    ap.add_argument("prefix", help="output path without extension, e.g. images/VERA-MODULE-RBL")
    ap.add_argument("--size", default="1364x804", help="picture size to ask kicad-cli, WxH (default 1364x804)")
    ap.add_argument("--rotate", default=ROTATE, help=f"camera rotation of the perspective view (default {ROTATE})")
    a = ap.parse_args()
    try:
        size = tuple(int(v) for v in a.size.lower().split("x"))
        assert len(size) == 2
    except (ValueError, AssertionError):
        die(f"bad --size {a.size!r}, expected WxH")
    if not os.path.isfile(a.pcb):
        die(f"{a.pcb}: no such file")

    outdir = os.path.dirname(os.path.abspath(a.prefix))
    os.makedirs(outdir, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix=".render-", dir=outdir)
    try:
        rd = Renderer(a.pcb, size, a.rotate, tmp)
        print("3D images: top and bottom (orthographic)")
        top, bot = [rd.render(os.path.join(tmp, f"{n}.png"), "--side", n) for n in ("top", "bottom")]
        print("3D images: framing the perspective view")
        zoom, pan, margins = frame(rd)
        print(f"  zoom {zoom:.3f}, pan {pan[0]:.3f},{pan[1]:.3f}; margins l/t/r/b "
              f"{margins[0]}/{margins[1]}/{margins[2]}/{margins[3]} px")
        print("3D images: perspective view, raytraced (slow)")
        persp = rd.persp("persp.png", zoom, pan, quality="high")
        for src, dst in ((top, f"{a.prefix}-TOP.png"), (bot, f"{a.prefix}-BOTTOM.png"),
                         (persp, f"{a.prefix}.png")):
            os.replace(src, dst)
            print(f"  {dst}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
