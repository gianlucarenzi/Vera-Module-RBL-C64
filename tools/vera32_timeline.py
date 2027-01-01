# -*- coding: utf-8 -*-
"""The timeline of the VERA32 presentation video: one place for the times, used
by tools/vera32_video.py (inside Blender, the frames) and by
tools/make_vera32_video.sh (ffmpeg, the captions). Pure Python.

All the times are those of a video BASE seconds long; the video can be made
longer or shorter (SECONDS): every time scales with it.

  python3 vera32_timeline.py captions SECONDS MACHINE   the ffmpeg drawtext filters
  python3 vera32_timeline.py table SECONDS              the phases, in seconds
"""
import sys

BASE = 35.0

# the phases (s): what the viewer sees
PHASES = [
    ("case", 0.0, 3.4),        # the bottom case alone
    ("board", 3.4, 7.0),       # the VERA32 board comes down from above
    ("hw", 7.0, 11.4),         # the standoffs for the HDMI board, the screws of H5 and H6
    ("hdmi", 11.4, 14.6),      # the VERA-HDMI-Expansion board
    ("screws", 14.6, 17.6),    # the four M3x6 screws on the standoffs
    ("top", 17.6, 22.4),       # the top cover with the original keyboard closes
    ("hold", 22.4, 23.2),      # a beat
    ("turn", 23.2, 35.0),      # the camera turns 360 degrees, 45 degrees above
]
TURN_DEG = 360.0

# every part: (start, duration) in BASE seconds, start + i * stagger; dz: the height (mm) it
# starts from, out of the frame (the screws below: under the case)
PARTS = {
    "board":     dict(t0=3.6, dur=3.2, stagger=0.0, dz=600.0),
    "standoff":  dict(t0=7.2, dur=1.5, stagger=0.30, dz=550.0),
    "below":     dict(t0=8.9, dur=1.7, stagger=0.20, dz=-60.0),     # the six screws rise from below
    "hdmi":      dict(t0=11.6, dur=2.8, stagger=0.0, dz=600.0),
    "above":     dict(t0=14.8, dur=1.5, stagger=0.30, dz=500.0),     # the four M3x6 screws
    "top":       dict(t0=17.8, dur=4.4, stagger=0.0, dz=800.0),
}

CAPTIONS = {
    "case": "%(bottom)s",
    "board": "VERA32 board",
    "hw": "M3 standoffs for the HDMI board, screws on H5 and H6",
    "hdmi": "VERA-HDMI-Expansion board",
    "screws": "Four M3x6 screws",
    "top": "%(top)s",
}
NAMES = {
    "c64": dict(bottom="Commodore 64 bottom case, rebuilt for the VERA32",
                top="Top cover with the original keyboard"),
    "xe": dict(bottom="Atari 130XE bottom case, rebuilt for the VERA32",
               top="Top cover with the original keyboard"),
}


def scale(seconds):
    return float(seconds) / BASE


def part_times(name, i, seconds):
    """(start, end) in seconds of part `i` of kind `name`"""
    p = PARTS[name]
    k = scale(seconds)
    t0 = (p["t0"] + i * p["stagger"]) * k
    return t0, t0 + p["dur"] * k


def phase(name, seconds):
    for n, a, b in PHASES:
        if n == name:
            return a * scale(seconds), b * scale(seconds)
    raise KeyError(name)


def captions(seconds, machine):
    """ffmpeg drawtext filters, one per caption, the text in the lower third"""
    out = []
    for n, a, b in PHASES:
        if n not in CAPTIONS:
            continue
        text = CAPTIONS[n] % NAMES[machine]
        a, b = a * scale(seconds), b * scale(seconds)
        out.append(text + "\t%.3f\t%.3f" % (a + 0.25, b - 0.15))
    return out


if __name__ == "__main__":
    cmd = sys.argv[1]
    sec = float(sys.argv[2])
    if cmd == "captions":
        print("\n".join(captions(sec, sys.argv[3])))
    else:
        for n, a, b in PHASES:
            print("%-8s %6.2f - %6.2f s" % (n, a * scale(sec), b * scale(sec)))
