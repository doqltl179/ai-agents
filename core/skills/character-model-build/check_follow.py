"""Find out whether a part was made from what lies below it: change the lower part a little, build again, and compare.

    blender -b --factory-startup -P check_follow.py -- change BASE.blend OUT.blend --at LOW:HIGH [--by 0.015]
        [--objects "Body_Torso" "Body_Leg*"] [--around X] [--reach X]
    blender -b --factory-startup -P check_follow.py -- compare BEFORE.blend AFTER.blend --part "Skirt*" --at LOW:HIGH [--by 0.015]

`change` writes a copy of the base that is wider by --by on each side, and deeper by as much in front and behind, between the
heights --at; towards both ends the change fades out. A negative value makes it narrower. Then run your own build script,
with the same values, once on the base and once on the copy, and give both results to `compare`. It prints how far the part
moved at each height, as a share of the change. Do it once wider and once narrower: a part that the lower one only pushes
outwards passes the first and not the second. All lengths are in meters, and the character looks along -Y.

--around is the middle of the changed part when that is not the middle of the character, such as 0.09 for both feet.
--reach leaves the shape of what lies further from that middle alone, such as the arms of a body that is one mesh, and moves it along.
`compare` ends with FOLLOWS or STAYS, by the middle one of the shares to the side; it follows from a half on. A part that hangs
free may follow less where it touches nothing, so read the table and say what holds it there. This does not tell whether the part is
beautiful. The exit code is 0 when it follows or a copy was written, 1 when it stays, and 2 when the check itself failed.
"""
from __future__ import annotations

import argparse
import fnmatch
import math
import sys
import traceback

ROWS = 9          # heights in the table
SLICE = 0.01      # meters; the outline of the changed part is taken from slices of this height
FADE = 0.25       # share of the range over which the change grows and fades
ENOUGH = 0.5      # approved trousers moved by 0.8 to 1.0 of the change, a skirt that was typed in by 0.0


def span(text: str) -> tuple[float, float]:
    low, _, high = text.partition(":")
    if float(low) >= float(high):
        raise argparse.ArgumentTypeError(f"{text!r} is not LOW:HIGH")
    return float(low), float(high)


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="check_follow.py")
    calls = parser.add_subparsers(dest="what", required=True)
    change = calls.add_parser("change")
    change.add_argument("first")
    change.add_argument("second")
    change.add_argument("--objects", nargs="+", default=["*"], metavar="PATTERN")
    change.add_argument("--around", type=float, default=0.0)
    change.add_argument("--reach", type=float, default=math.inf)
    compare = calls.add_parser("compare")
    compare.add_argument("first")
    compare.add_argument("second")
    compare.add_argument("--part", nargs="+", required=True, metavar="PATTERN")
    for call in (change, compare):
        call.add_argument("--at", type=span, required=True, metavar="LOW:HIGH")
        call.add_argument("--by", type=float, default=0.015)
    args = parser.parse_args(argv)
    if not args.by:
        parser.error("--by is 0, so nothing would change")
    return args


def strength(height: float, low: float, high: float) -> float:
    """0 at both ends of the range and outside, 1 in its middle half."""
    t = min(1.0, max(0.0, min(height - low, high - height) / ((high - low) * FADE)))
    return t * t * (3 - 2 * t)


def moved(points: list, low: float, high: float, by: float, around: float = 0.0, reach: float = math.inf) -> list:
    """The points, pushed out from the middle so that the outline goes out by `by` on each side, in front, and behind."""
    slices: dict[int, list] = {}
    for x, y, z in points:
        if low <= z <= high and abs(abs(x) - around) <= reach:
            slices.setdefault(int(z / SLICE), []).append((abs(abs(x) - around), y))
    box = {k: (max(u for u, _ in row), min(y for _, y in row), max(y for _, y in row)) for k, row in slices.items()}
    out = []
    for x, y, z in points:
        k, size = int(z / SLICE), strength(z, low, high) * by
        if size and k in box:
            half, front, back = box[k]
            side, u = math.copysign(1.0, x), abs(x) - around
            middle, deep = (front + back) / 2, (back - front) / 2
            x += side * size * max(-1.0, min(1.0, u / half if half else 0.0))
            y += size * max(-1.0, min(1.0, (y - middle) / deep if deep else 0.0))
        out.append((x, y, z))
    return out


def outline(points: list, edges: list, height: float) -> tuple[float, float, float] | None:
    """How far a part reaches to the side, to the front, and to the back at this height, or None where it is not."""
    cut = []
    for a, b in edges:
        p, q = points[a], points[b]
        if p[2] != q[2] and (p[2] - height) * (q[2] - height) <= 0:
            t = (height - p[2]) / (q[2] - p[2])
            cut.append((p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t))
    return (max(abs(x) for x, _ in cut), -min(y for _, y in cut), max(y for _, y in cut)) if cut else None


def heights(low: float, high: float) -> list[float]:
    """Where the change is at its full size."""
    return [high - (high - low) * (FADE + (1 - 2 * FADE) * i / (ROWS - 1)) for i in range(ROWS)]


def judge(before, after, low: float, high: float, by: float) -> tuple[list[str], float | None]:
    """The lines of the table, and the middle one of the shares to the side."""
    lines, shares = [f"{'height':>8} {'side':>7} {'front':>7} {'back':>7}   share of the change"], []
    for height in heights(low, high):
        old, new = outline(*before, height), outline(*after, height)
        if old and new:
            row = [(b - a) / by for a, b in zip(old, new)]
            shares.append(row[0])
            lines.append(f"{height:8.3f}" + "".join(f" {share:7.0%}" for share in row))
    return lines, sorted(shares)[len(shares) // 2] if shares else None


def load(path: str, patterns: list[str]):
    """The matching meshes of a file."""
    import os

    import bpy
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(path))
    found = [o for o in bpy.data.objects if o.type == "MESH" and any(fnmatch.fnmatchcase(o.name, p) for p in patterns)]
    if not found:
        raise SystemExit(f"ERROR no mesh in {path} fits {', '.join(patterns)}")
    return found


def surface(path: str, patterns: list[str]) -> tuple[list, list]:
    """Points and edges of the matching meshes, with their modifiers, as one."""
    import bpy
    found, points, edges = load(path, patterns), [], []
    everything = bpy.data.collections.new("check_follow")   # Blender evaluates nothing that is off in the viewport
    bpy.context.scene.collection.children.link(everything)
    for obj in found:
        everything.objects.link(obj)
        obj.hide_viewport = False
        obj.hide_set(False)
    graph = bpy.context.evaluated_depsgraph_get()
    for obj in found:
        shape = obj.evaluated_get(graph)
        mesh, start = shape.to_mesh(), len(points)
        points += [tuple(shape.matrix_world @ v.co) for v in mesh.vertices]
        edges += [(a + start, b + start) for a, b in (e.vertices for e in mesh.edges)]
        shape.to_mesh_clear()
    return points, edges


def change(args: argparse.Namespace) -> int:
    import os

    import bpy
    found = load(args.first, args.objects)
    places = [obj.matrix_world @ v.co for obj in found for v in obj.data.vertices]
    wanted = iter(zip(places, moved([tuple(p) for p in places], *args.at, args.by, args.around, args.reach)))
    done, count = set(), 0
    for obj in found:
        back, steps = obj.matrix_world.to_3x3().inverted(), []
        for _ in obj.data.vertices:
            old, new = next(wanted)
            steps.append(back @ (type(old)(new) - old))
        if obj.data in done:
            continue
        done.add(obj.data)
        count += sum(step.length > 0 for step in steps)
        for shape in (obj.data.vertices, *(key.data for key in (obj.data.shape_keys.key_blocks if obj.data.shape_keys else ()))):
            for point, step in zip(shape, steps):
                point.co = point.co + step
    if not count:
        raise SystemExit(f"ERROR no point lies between {args.at[0]} and {args.at[1]} m")
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(args.second), copy=True)
    print(f"{count} points moved by up to {args.by * 100:+.1f} cm on each side; this file is for the check only: {args.second}")
    return 0


def compare(args: argparse.Namespace) -> int:
    lines, share = judge(surface(args.first, args.part), surface(args.second, args.part), *args.at, args.by)
    if share is None:
        raise SystemExit("ERROR the part is not at these heights")
    print("\n".join(lines))
    follows = share >= ENOUGH
    print(f"{'FOLLOWS' if follows else 'STAYS'} {share:.0%} to the side" + ("" if follows else ": it was not made from what changed"))
    return 0 if follows else 1


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    return change(args) if args.what == "change" else compare(args)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        code = main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    except SystemExit as stop:
        if isinstance(stop.code, str):
            print(stop.code)
        code = 2 if stop.code else 0
    except Exception:
        traceback.print_exc()
        code = 2
    sys.stdout.flush()
    sys.exit(code)
