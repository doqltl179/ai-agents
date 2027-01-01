"""Measure a bare base, and compare it with the accepted ones of a woman, a man, a child, and a chibi.

    blender -b --factory-startup -P measure_base.py -- BASE.blend --kind woman|man|child|chibi --body "Body_*" --skin "Body_Head"

--body names the whole skin, --skin the part of it with the face, where the eyes are holes; repeat each for more patterns. The
model is bald and bare, stands upright, looks towards -Y, and holds its arms away from the body. prepare_base.py makes such a
file out of a finished model. Nothing is changed or saved.

Each BASE line is one measure with its accepted range. The unit in the face is the distance between the two pupils. OUTSIDE
means that the value leaves that range, and says what it looks like then. A value inside of it is no verdict: these lines keep
known faults out, and only the picture shows whether the face is good. FRAME lines give --frame for render_views.py, each
showing the same share of every figure. The exit code is 0, 1 when a name is wrong, and 2 when anything else failed.
"""
from __future__ import annotations

import argparse
import fnmatch
import os
import sys
import traceback

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from landmarks import Body, Face, ModelError, gather, irises_apart, tree_of  # noqa: E402

KINDS = ("woman", "man", "child", "chibi")
# For each measure: the range for a woman, a man, a child, and a chibi, and what it looks like outside. Each range is the
# approved base of that kind with room for another person around it, cut where a version of it was rejected.
RANGES = {
    "eyes to chin": ((0.93, 1.05), (1.13, 1.29), (0.80, 0.98), (0.66, 0.81), "too short reads as a child, too long puts the chin forward"),
    "half of the face width at the eyes": ((0.90, 1.01), (0.87, 1.00), (1.02, 1.18), (0.98, 1.14), "too wide leaves an empty cheek beside the eyes, too narrow lets the lashes stand over the edge"),
    "face width near the chin / at the eyes": ((0.44, 0.57), (0.45, 0.57), (0.59, 0.72), (0.62, 0.76), "lower is a pointed chin that stands out, higher a square face"),
    "crown above the eyes": ((1.84, 1.95), (1.64, 1.84), (1.60, 1.95), (1.62, 1.82), "a flat or a tall skull"),
    "skull from front to back / crown above the eyes": ((1.28, 1.39), (1.43, 1.55), (1.32, 1.48), (1.28, 1.40), "the back of the head is cut off, or stands out"),
    "height / head": ((6.4, 7.4), (7.7, 8.8), (4.1, 5.1), (2.2, 2.8), "the figure belongs to another age; see proportions.md"),
    "shoulder joints / height": ((0.122, 0.146), (0.195, 0.226), (0.106, 0.128), (0.126, 0.154), "wrong shoulders for this kind"),
    "pelvis / shoulder joints": ((1.15, 1.42), (0.76, 0.93), (1.03, 1.30), (1.10, 1.38), "the hips of the other sex, or a tube"),
    "waist / pelvis": ((0.63, 0.76), (0.72, 0.85), (0.64, 0.80), (0.84, 0.97), "a wasp waist, or no waist"),
    "chin to shoulder joints / height": ((0.040, 0.062), (0.075, 0.100), (0.055, 0.078), (0.065, 0.092), "a long neck, or a head between the shoulders"),
    "legs / height": ((0.47, 0.53), (0.465, 0.525), (0.40, 0.47), (0.19, 0.25), "legs of another age"),
    "neck / face width": ((0.37, 0.49), (0.52, 0.67), (0.16, 0.26), (0.11, 0.19), "a neck that does not fit the head"),
}
BEND = (13, 24)     # degrees; the approved faces of all four kinds have 17 to 20


class Head:
    """Where the parts of the face are, in the scene."""

    def __init__(self, skins, body: Body):
        points, faces, tree = tree_of(skins)
        front = points[:, 1].min() - 1

        def cast(x, z):
            place, normal, _, _ = tree.ray_cast((x, front, z), (0, 1, 0))
            return (place.y, np.array(normal)) if place else None
        self.tree = tree
        face = Face(points, faces, cast, irises_apart())
        self.unit, self.eye, self.top = face.unit, face.height, points[:, 2].max()
        self.brow = cast(0, self.eye + 0.3 * self.unit)[0]
        line = [(z, cast(0, z)) for z in np.arange(self.eye - 0.5 * self.unit, self.eye - 2.2 * self.unit, -0.005 * self.unit)]
        neck = next((i for i, (_, hit) in enumerate(line) if not hit or hit[0] > self.brow + 0.55 * self.unit), None)
        if neck is None:
            raise ModelError("no chin was found below the eyes")
        # From the neck up over the underside of the chin, to where the face begins
        self.chin = next((z for z, hit in line[neck - 1::-1] if hit and hit[1][2] > -0.7), line[0][0])
        self.length = self.eye - self.chin
        self.neck_y = body.trunk_axis(body.neck) * body.size

    def side(self, y, z):
        """Half of the width at this depth and height."""
        hit = self.tree.ray_cast((10 * self.unit, y, z), (-1, 0, 0))
        return hit[0].x if hit[0] else 0.0

    def width(self, z):
        """Half of the width of the face at this height. On every approved head the ears begin behind this depth."""
        return max(self.side(y, z) for y in np.arange(self.brow, self.brow + 0.98 * self.unit, 0.02 * self.unit))

    def depth(self, z):
        """From the forehead to the back of the head at this height."""
        ahead, behind = (self.tree.ray_cast((1e-3 * self.unit, self.brow + way * 20 * self.unit, z), (0, -way, 0))[0] for way in (-1, 1))
        return behind.y - ahead.y if ahead and behind else 0.0


def figures(h: Head, b: Body) -> dict:
    """The measures of a base."""
    s, u = b.size, h.unit
    floor, tall = b.floor * s, h.top - b.floor * s
    joint = b.shoulder
    wide = [h.width(z) for z in (h.eye, h.eye - 0.8 * h.length)]

    def half(z):
        xs = np.arange(0.5, 40, 0.1)
        seen = np.array([not np.isnan(b.hit((x, -100.0, z), (0, 1, 0))) for x in xs])
        return xs[int(np.argmin(seen))] if not seen.all() else xs[-1]
    hips = max(half(z) for z in np.arange(b.crotch, b.crotch + 10, 1.0))
    return {"eyes to chin": h.length / u, "half of the face width at the eyes": wide[0] / u,
            "face width near the chin / at the eyes": wide[1] / wide[0], "crown above the eyes": (h.top - h.eye) / u,
            "skull from front to back / crown above the eyes": h.depth(h.eye + 0.42 * (h.top - h.eye)) / (h.top - h.eye),
            "height / head": tall / (h.top - h.chin), "shoulder joints / height": 2 * joint[0] * s / tall,
            "pelvis / shoulder joints": hips / joint[0], "waist / pelvis": half(b.waist) / hips,
            "chin to shoulder joints / height": (h.chin - joint[2] * s) / tall, "legs / height": (b.crotch * s - floor) / tall,
            "neck / face width": min(half(z) for z in np.linspace(b.neck_base + 1, h.chin / s, 12)) * s / wide[0]}


def corner(h: Head):
    """How sharply the front outline of the face turns at its sharpest place, in degrees, and where: 0 at the eyes, 1 at the chin."""
    part = np.linspace(0.38, 1, 32)               # the ears end above
    wide = np.array([h.width(h.eye - v * h.length) for v in part])
    for _ in range(2):
        wide[1:-1] = (wide[:-2] + 2 * wide[1:-1] + wide[2:]) / 4
    way = np.degrees(np.arctan2(-np.diff(wide), np.diff(part) * h.length))
    turn = (way[10:] - way[:-10])[:-4]              # the tip of the chin itself may turn
    k = int(np.argmax(turn))
    return float(turn[k]), float(part[k + 5])


def report(h: Head, b: Body, kind: str) -> list[str]:
    turn, place = corner(h)
    line = f"the outline of the face bends by {turn:.0f} degrees at its sharpest place, {place:.2f} of the way from the eyes to the chin (accepted: {BEND[0]} to {BEND[1]})"
    if turn > BEND[1]:
        line += "  OUTSIDE: a corner at the jaw; make cheeks, jaw, and chin differ less"
    elif turn < BEND[0]:
        line += "  OUTSIDE: no jaw, the face runs to the chin in a straight line; widen the jaw or narrow the chin"
    return judge(figures(h, b), kind) + [line]


def judge(values: dict, kind: str) -> list[str]:
    k, out = KINDS.index(kind), []
    for name, value in values.items():
        row = RANGES[name]
        low, high = row[k]
        mark = "" if low - 5e-4 <= value <= high + 5e-4 else f"  OUTSIDE: {row[4]}"
        out.append(f"{name}: {value:.3f} (accepted for a {kind}: {low:.3f} to {high:.3f}){mark}")
    return out


def frames(h: Head, b: Body) -> list[str]:
    """What to give render_views.py as --frame, so that every figure fills the same share of the picture."""
    u, s, floor = h.unit, b.size, b.floor * b.size
    trunk = b.trunk_axis(b.waist) * s
    views = {"one eye": (0.5 * u, h.brow, h.eye, 1.0 * u), "face": (0, h.brow + 0.8 * u, h.eye - 0.1 * u, 2.6 * u),
             "head with hair": (0, h.neck_y, h.eye + 0.3 * u, 5.0 * u),
             "upper body": (0, trunk, (b.crotch * s + h.top) / 2, 1.15 * (h.top - b.crotch * s)),
             "whole figure": (0, trunk, (floor + h.top) / 2, 1.12 * (h.top - floor))}
    return [f"FRAME {name}: --frame {','.join(f'{v:.3f}' for v in frame)}" for name, frame in views.items()]


# ---- Blender

def read(args):
    """The landmarks of what is in the file now."""
    import bpy
    body = Body(*gather(args.body))
    skins = [o for o in bpy.data.objects if o.type == "MESH" and any(fnmatch.fnmatchcase(o.name, p) for p in args.skin)]
    if not skins:
        raise ModelError("no mesh fits " + ", ".join(args.skin))
    return Head(skins, body), body


def main() -> int:
    import bpy
    parser = argparse.ArgumentParser(prog="measure_base.py", description=__doc__.split("\n")[0])
    parser.add_argument("base")
    parser.add_argument("--kind", choices=KINDS, required=True)
    parser.add_argument("--body", action="append", required=True, metavar="PATTERN")
    parser.add_argument("--skin", action="append", required=True, metavar="PATTERN")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(args.base))
    head, body = read(args)
    for line in report(head, body, args.kind):
        print("BASE", line)
    print("\n".join(frames(head, body)))
    return 0


def run() -> int:
    """The exit code. Without this, Blender would print a failure itself and still end with 0."""
    try:
        return main()
    except ModelError as error:
        print(f"ERROR {error}")
        return 1
    except SystemExit as stop:
        return stop.code if isinstance(stop.code, int) else 2
    except Exception:
        traceback.print_exc()
        return 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(run())
