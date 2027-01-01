"""Turn a finished, approved model into a clean base, and print where its face and body are.

    blender -b --factory-startup -P prepare_base.py -- MODEL.blend OUT.blend --body "Body_*" --skin "Body_Head" [--drop "Hair_*"]...
    blender -b --factory-startup -P prepare_base.py -- MODEL.blend --body "Body_*" --skin "Body_Head"        print only

It takes away what --drop names (one pattern each: hair, clothes, accessories), puts the model into the rest pose of its
armature and removes the armature, and sets the lowest point of the body on the floor. Shape, UVs, paint, shape keys, and
weights stay. --skin is the mesh with the face, --body every mesh of the body, face included.

KEPT names what is left, so that nothing worn is forgotten. HOLE is a place below the head where the body ends in an open
edge: it was cut away there under clothes, and a base has to be whole. FRAME lines give --frame for render_views.py, each
showing the same share of every figure, so that two characters can be compared. The exit code is 0, 1 when a name is wrong
or the body has holes, and 2 when anything else failed.
"""
from __future__ import annotations

import argparse
import fnmatch
import os
import sys
import traceback

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check_model import pieces  # noqa: E402
from landmarks import ModelError, gather  # noqa: E402
from measure_base import frames, read  # noqa: E402
from stage import may_write  # noqa: E402


def holes(points, faces, size: float) -> list[tuple[np.ndarray, float]]:
    """The middle and the length of each open edge of the body that nothing closes. size: a centimeter of an adult.

    Parts of a split body end in open edges too, but another part begins there.
    """
    from mathutils.bvhtree import BVHTree
    from mathutils.kdtree import KDTree
    points = np.asarray(points, float)
    tree = KDTree(len(points))
    for i, p in enumerate(points):
        tree.insert(p, i)
    tree.balance()
    same = [min(i for _, i, _ in tree.find_range(p, 0.02 * size)) for p in points]
    uses: dict[tuple, list] = {}
    for i, face in enumerate(faces):
        for a, b in zip(face, (*face[1:], face[0])):
            p, q = same[a], same[b]
            if p != q:
                uses.setdefault((min(p, q), max(p, q)), []).append(i)
    piece = pieces(len(points), faces)
    parts: dict[int, list] = {}
    for k, face in zip(piece, faces):
        parts.setdefault(k, []).append(face)
    surfaces = {k: BVHTree.FromPolygons(points.tolist(), [tuple(f) for f in part]) for k, part in parts.items()}
    lonely = []
    for (a, b), near in uses.items():
        middle = tuple((points[a] + points[b]) / 2)
        if len(near) == 1 and not any(k != piece[near[0]] and other.find_nearest(middle, 0.6 * size)[0] is not None for k, other in surfaces.items()):
            lonely.append((a, b))
    loops: dict[int, list] = {}
    for k, pair in zip(pieces(len(points), lonely), lonely):
        loops.setdefault(k, []).append(pair)
    out = []
    for pairs in loops.values():
        ends = points[np.array(pairs)]
        out.append((ends.reshape(-1, 3).mean(0), float(np.linalg.norm(ends[:, 0] - ends[:, 1], axis=1).sum())))
    return sorted(out, key=lambda loop: -loop[1])


def drop(patterns) -> None:
    import bpy
    names = [o.name for o in bpy.data.objects]
    lost = [p for p in patterns if not fnmatch.filter(names, p)]
    if lost:
        raise ModelError(f"no object fits {', '.join(lost)}; there are {', '.join(sorted(names))}")
    for name in {n for p in patterns for n in fnmatch.filter(names, p)}:
        bpy.data.objects.remove(bpy.data.objects[name])


def take_out_of_armature() -> None:
    """Everything in the rest pose, without an armature."""
    import bpy
    bones = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    for rig in bones:
        rig.data.pose_position = "REST"
    bpy.context.view_layer.update()
    for obj in bpy.data.objects:
        for modifier in [m for m in obj.modifiers if m.type == "ARMATURE"]:
            obj.modifiers.remove(modifier)
        if obj.parent in bones:
            place = obj.matrix_world.copy()
            obj.parent = None
            obj.matrix_world = place
    for rig in bones:
        bpy.data.objects.remove(rig)
    bpy.context.view_layer.update()


def raise_all(by: float) -> None:
    """Moves the whole scene up."""
    import bpy
    for obj in bpy.data.objects:
        if obj.parent is None:
            obj.location.z += by
    bpy.context.view_layer.update()


def main() -> int:
    import bpy
    parser = argparse.ArgumentParser(prog="prepare_base.py", description=__doc__.split("\n")[0])
    parser.add_argument("model")
    parser.add_argument("out", nargs="?")
    parser.add_argument("--body", action="append", required=True, metavar="PATTERN")
    parser.add_argument("--skin", action="append", required=True, metavar="PATTERN")
    parser.add_argument("--drop", action="append", default=[], metavar="PATTERN")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    if args.out and not may_write(args.out, "head"):
        return 2
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(args.model))
    drop(args.drop)
    take_out_of_armature()
    head, body = read(args)
    points, faces = gather(args.body)
    found = [(at, far) for at, far in holes(points, faces, body.size) if at[2] < head.chin and far > 1.5 * body.size]
    if not found:                     # with the feet cut away, the lowest point says nothing
        raise_all(-points[:, 2].min())
        head, body = read(args)
    print("KEPT " + ", ".join(f"{o.name} {len(o.data.vertices)}" for o in sorted(bpy.data.objects, key=lambda o: o.name) if o.type == "MESH"))
    for at, far in found:
        print(f"HOLE of {far / body.size:.0f} cm of an adult around ({at[0]:.3f}, {at[1]:.3f}, {at[2]:.3f})")
    for line in body.describe():
        print("BODY", line)
    for line in frames(head, body):
        print(line)
    if args.out:
        bpy.data.orphans_purge(do_recursive=True)
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(args.out), compress=True)
    return 1 if found else 0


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
