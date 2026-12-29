"""Count the faults of a rigged character that show only when it moves, or only after the export. Runs on the CPU and saves nothing.

    blender -b --factory-startup -P check_rig.py -- MODEL.blend [--max-triangles 70000] [--key NAME ...] [--json REPORT.json]

It reads every mesh of the open scene, hidden ones included, as it is stored, without its modifiers. So run it on the file
that is exported, with all modifiers but the armature applied. --key names a shape key that the
avatar needs, such as the blink, or a pattern such as "Mouth*"; it can be given more than once. The 15 visemes are asked
for by their usual names, vrc.v_sil to vrc.v_ou, as soon as the file holds a shape key. Each shape key is also looked at
halfway, from the front (-Y) and from 35 degrees to the sides, above, and below: a lash or a tooth that shows at 0 % and at
100 % must not go under the skin on the way. An ERROR has to be fixed. A WARNING can be intended, so look at the place it names. The exit code is 0 without an ERROR, 1 with one, and 2 when the
check itself failed.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import sys
import traceback

VISEMES = [f"vrc.v_{name}" for name in ("sil", "pp", "ff", "th", "dd", "kk", "ch", "ss", "nn", "rr", "aa", "e", "ih", "oh", "ou")]
SHAPES = {"CURVE", "CURVES", "FONT", "META", "SURFACE"}   # objects that are no mesh but have a surface
STILL = {"vrc.v_sil"}   # the closed mouth may be the shape at rest
MOVES = 1e-4   # meters; a shape key that moves every vertex less than this does nothing
SAME_PLACE = 1e-5   # meters between two vertices that count as one place
WEIGHT_GAP = .02   # share of the weight that may differ at one place
HALFWAY = (.125, .25, .375, .5, .625, .75, .875)   # the values of a shape key between its two ends
VIEWS = ((0, 0), (35, 0), (-35, 0), (0, 25), (0, -25))   # degrees to the side and up, from which the face is looked at
SKIN = .05   # share of the surface of a mesh from which on a connected piece counts as skin, not as a part that lies on it
COVER = .02   # meters in front of a point in which skin hides it
SUNK = 5   # points of one shape key that may go under the skin halfway


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="check_rig.py")
    parser.add_argument("model")
    parser.add_argument("--max-triangles", type=int, default=70000)
    parser.add_argument("--key", action="append", default=[], metavar="NAME", dest="keys")
    parser.add_argument("--json", dest="report")
    return parser.parse_args(argv)


def judge(report: dict, max_triangles: int, keys: list[str]) -> tuple[list[str], list[str]]:
    """Turn the counts into errors and warnings."""
    errors, warnings = [], []
    objects = report["objects"]
    total = sum(o["triangles"] for o in objects)
    if not objects:
        errors.append("the file holds no mesh")
    if total > max_triangles:
        largest = ", ".join(f"{o['name']} {o['triangles']}" for o in sorted(objects, key=lambda o: -o["triangles"])[:3])
        errors.append(f"{total} triangles, {total - max_triangles} over the limit of {max_triangles}; largest: {largest}")
    for name in report["missing_libraries"]:
        errors.append(f"linked file not found, so its objects are missing: {name}")
    if report["not_meshes"]:
        warnings.append(f"not counted, but the export may write them as meshes; convert or remove them: {', '.join(report['not_meshes'])}")
    if len(report["armatures"]) != 1:
        errors.append(f"the file holds {len(report['armatures'])} armatures, not one: {', '.join(report['armatures']) or 'none'}")
    for name in report["posed"]:
        errors.append(f"armature {name}: bones are not in their rest pose, so what you see is not what is exported")
    untied = [o["name"] for o in objects if not o["tied"]]
    if untied:
        errors.append(f"no armature of this scene moves these meshes: {', '.join(untied)}")
    for o in objects:
        if o["unweighted"]:
            errors.append(f"{o['name']}: {o['unweighted']} vertices have no weight on a bone and stay behind, near {o['unweighted_at']}")
        if o["over_4_bones"]:
            warnings.append(f"{o['name']}: {o['over_4_bones']} vertices follow more than 4 bones; the export or the game drops the weakest")
        if o["modifiers"]:
            warnings.append(f"{o['name']}: counted without its modifiers {', '.join(o['modifiers'])}; the FBX export loses either them or all shape keys, so apply them")
    for name, scale in report["scaled"].items():
        warnings.append(f"{name}: scale {scale} is not applied")
    if report["seams"]:
        places = "; ".join(f"{s['a']} and {s['b']} {s['places']} near {s['at']}" for s in report["seams"])
        warnings.append(f"open borders that touch but have different weights, so a gap opens when they move: {places}")
    found = {k["name"] for o in objects for k in o["keys"]}
    if found:
        face = max(objects, key=lambda o: sum(k["name"] in VISEMES for k in o["keys"]))
        missing = [name for name in VISEMES if name not in {k["name"] for k in face["keys"]}]
        if missing:
            errors.append(f"visemes missing: {', '.join(missing)}" + (f"; VRChat reads all of them from one mesh, here {face['name']}" if found & set(missing) else ""))
    elif not keys:
        warnings.append("the file holds no shape keys, so expressions were not checked")
    errors += [f"--key {pattern}: no shape key fits" for pattern in keys if not any(fnmatch.fnmatchcase(name, pattern) for name in found)]
    moves = {}
    for o in objects:
        for k in o["keys"]:
            moves[k["name"]] = max(moves.get(k["name"], 0), k["moves"])
    dead = [name for name, distance in moves.items() if distance < MOVES and name not in STILL]
    if dead:
        errors.append(f"shape keys that move nothing: {', '.join(dead)}")
    sunk = sorted((k for o in objects for k in o["keys"] if k["sunk"] > SUNK), key=lambda k: -k["sunk"])
    if sunk:
        places = "; ".join(f"{k['name']} {k['sunk']} near {k['sunk_at']}" for k in sunk[:6]) + (f"; and {len(sunk) - 6} more" if len(sunk) > 6 else "")
        warnings.append(f"points that show at both ends of a shape key but go under the skin halfway, so a line breaks while the face moves; look at 25, 50, and 75 %: {places}")
    left_on = [f"{o['name']} {k['name']} {k['value']}" for o in objects for k in o["keys"] if k["value"]]
    if left_on:
        warnings.append(f"shape keys that are left switched on: {', '.join(left_on)}")
    return errors, warnings


def collect(path: str) -> dict:
    """Open the model in Blender and count."""
    import os

    import bpy
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(path))
    scene = sorted(bpy.context.scene.objects, key=lambda o: o.name_full)
    armatures, meshes = [o for o in scene if o.type == "ARMATURE"], [o for o in scene if o.type == "MESH"]
    borders = []
    return {"model": os.path.basename(path), "armatures": [a.name_full for a in armatures], "bones": sum(len(a.data.bones) for a in armatures),
            "posed": [a.name_full for a in armatures if posed(a)], "objects": [measure(o, borders) for o in meshes], "seams": seams(borders),
            "scaled": {o.name_full: scale for o in armatures + meshes if (scale := unapplied_scale(o))},
            "not_meshes": [o.name_full for o in scene if o.type in SHAPES or o.instance_type != "NONE"],
            "missing_libraries": [library.filepath for library in bpy.data.libraries if library.is_missing]}


def posed(armature) -> bool:
    """Whether a bone is away from its rest pose, by its own values or by a constraint."""
    return armature.data.pose_position == "POSE" and any(
        abs(bone.matrix[i][j] - bone.bone.matrix_local[i][j]) > 1e-4 for bone in armature.pose.bones for i in range(4) for j in range(4))


def unapplied_scale(obj) -> tuple[float, ...] | None:
    scale = tuple(round(v, 3) for v in obj.matrix_world.to_scale())
    if obj.matrix_world.is_negative and min(scale) > 0:
        scale = tuple(-v for v in scale)
    return scale if any(abs(v - 1) > 1e-3 for v in scale) else None


def measure(obj, borders: list) -> dict:
    """The counts of one mesh. Adds the vertices of its open borders, with their weights, to `borders`."""
    import bpy
    tied_by = next((m for m in obj.modifiers if m.type == "ARMATURE" and m.object), None)
    armature = tied_by.object if tied_by else obj.parent if obj.parent and obj.parent.type == "ARMATURE" else None
    if armature and armature.name_full not in {o.name_full for o in bpy.context.scene.objects}:
        tied_by = armature = None   # the export writes only what is in the scene
    skinned = tied_by is not None or (armature is not None and obj.parent_type == "ARMATURE")
    info = {"name": obj.name_full, "tied": skinned or (armature is not None and obj.parent_type == "BONE"), "unweighted": 0, "unweighted_at": None,
            "over_4_bones": 0, "triangles": sum(len(p.vertices) - 2 for p in obj.data.polygons), "keys": measure_keys(obj),
            "materials": len({p.material_index for p in obj.data.polygons}), "modifiers": [m.name for m in obj.modifiers if m.type != "ARMATURE"]}
    if skinned:
        measure_weights(obj, armature, info, borders)
    return info


def measure_weights(obj, armature, info: dict, borders: list) -> None:
    deforming = {b.name for b in armature.data.bones if b.use_deform}
    names = {g.index: g.name for g in obj.vertex_groups if g.name in deforming}
    open_border = open_vertices(obj.data)
    for vertex in obj.data.vertices:
        weights = {names[g.group]: g.weight for g in vertex.groups if g.group in names and g.weight > 0}
        if not weights:
            info["unweighted"] += 1
            info["unweighted_at"] = info["unweighted_at"] or place(obj.matrix_world @ vertex.co)
            continue
        info["over_4_bones"] += len(weights) > 4
        if vertex.index in open_border:
            total = sum(weights.values())
            borders.append((obj.matrix_world @ vertex.co, info["name"], {name: weight / total for name, weight in weights.items()}))


def open_vertices(mesh) -> set[int]:
    """The vertices of edges that only one face uses."""
    used = {}
    for polygon in mesh.polygons:
        for key in polygon.edge_keys:
            used[key] = used.get(key, 0) + 1
    return {vertex for key, count in used.items() if count == 1 for vertex in key}


def measure_keys(obj) -> list[dict]:
    """How far each shape key moves the vertex that it moves most, in meters, and what sinks into the skin on the way."""
    from array import array
    keys = obj.data.shape_keys
    if not keys:
        return []

    def points(block):
        flat = array("f", bytes(12 * len(obj.data.vertices)))
        block.points.foreach_get("co", flat)
        return flat
    first, found, size = keys.reference_key, [], obj.matrix_world.median_scale
    rest = {first.name: points(first)}
    skin, parts = pieces(obj.data)
    for block in keys.key_blocks:
        if block == first:
            continue
        base = block.relative_key
        if base.name not in rest:
            rest[base.name] = points(base)
        moved = points(block)
        most = max((abs(a - b) for a, b in zip(moved, rest[base.name])), default=0) * size
        sunk = sinking(obj.matrix_world, rest[base.name], moved, skin, parts) if most >= MOVES else []
        found.append({"name": block.name, "moves": round(most, 6), "value": round(block.value, 3), "sunk": len(sunk), "sunk_at": sunk[0] if sunk else None})
    return found


def pieces(mesh) -> tuple[list[tuple[int, ...]], set[int]]:
    """The faces of the large connected pieces of a mesh, which are its skin, and the vertices of the small ones, such as lashes."""
    leader = list(range(len(mesh.vertices)))

    def find(vertex: int) -> int:
        while leader[vertex] != vertex:
            leader[vertex] = leader[leader[vertex]]
            vertex = leader[vertex]
        return vertex
    for edge in mesh.edges:
        first, second = (find(v) for v in edge.vertices)
        leader[first] = second
    area = {}
    for polygon in mesh.polygons:
        piece = find(polygon.vertices[0])
        area[piece] = area.get(piece, 0) + polygon.area
    large = {piece for piece, size in area.items() if size >= SKIN * sum(area.values())}
    return ([tuple(p.vertices) for p in mesh.polygons if find(p.vertices[0]) in large],
            {v for p in mesh.polygons if find(p.vertices[0]) not in large for v in p.vertices})


def sinking(world, rest, moved, skin: list, parts: set[int]) -> list[tuple[float, ...]]:
    """The places of the points that show from one of VIEWS at both ends of a shape key, but not all the way between them."""
    from math import cos, radians, sin

    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    points = [v for v in parts if any(abs(moved[3 * v + i] - rest[3 * v + i]) > SAME_PLACE for i in range(3))]
    if not points or not skin:
        return []
    views = [Vector((sin(radians(side)) * cos(radians(up)), -cos(radians(side)) * cos(radians(up)), sin(radians(up)))) for side, up in VIEWS]

    def hidden(value: float) -> list[list[bool]]:
        at = [world @ Vector(tuple(a + (b - a) * value for a, b in zip(rest[i:i + 3], moved[i:i + 3]))) for i in range(0, len(rest), 3)]
        tree = BVHTree.FromPolygons(at, skin)
        return [[tree.ray_cast(at[v] + view * 2e-4, view, COVER)[0] is not None for view in views] for v in points]
    ends, between = [hidden(0), hidden(1)], [hidden(value) for value in HALFWAY]
    return [place(world @ Vector(rest[3 * v:3 * v + 3])) for i, v in enumerate(points)
            if any(not ends[0][i][view] and not ends[1][i][view] and any(step[i][view] for step in between) for view in range(len(views)))]


def seams(borders: list) -> list[dict]:
    """Places where the open borders of two parts touch, but the parts would move apart."""
    from mathutils import kdtree
    tree = kdtree.KDTree(len(borders))
    for i, (co, _, _) in enumerate(borders):
        tree.insert(co, i)
    tree.balance()
    found = {}
    for i, (co, name, weights) in enumerate(borders):
        for _, j, _ in tree.find_range(co, SAME_PLACE):
            if j <= i:
                continue
            other = borders[j][2]
            gap = sum(abs(weights.get(bone, 0) - other.get(bone, 0)) for bone in weights.keys() | other.keys()) / 2
            if gap > WEIGHT_GAP:
                pair = tuple(sorted((name, borders[j][1])))
                found.setdefault(pair, {"a": pair[0], "b": pair[1], "places": 0, "at": place(co)})["places"] += 1
    return list(found.values())


def place(co) -> tuple[float, ...]:
    return tuple(round(v, 3) for v in co)


def main() -> int:
    args = parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    report = collect(args.model)
    errors, warnings = judge(report, args.max_triangles, args.keys)
    objects = report["objects"]
    print(f"CHECK {report['model']}: {len(objects)} meshes, {sum(o['triangles'] for o in objects)} triangles, limit {args.max_triangles}, "
          f"{sum(o['materials'] for o in objects)} material slots in use, {report['bones']} bones, {len({k['name'] for o in objects for k in o['keys']})} shape keys")
    for line in errors:
        print("ERROR " + line)
    for line in warnings:
        print("WARNING " + line)
    print(f"RESULT {len(errors)} errors, {len(warnings)} warnings")
    if args.report:
        with open(args.report, "w", encoding="utf-8") as file:
            json.dump({**report, "errors": errors, "warnings": warnings}, file, ensure_ascii=False, indent=1)
    return 1 if errors else 0


def run() -> int:
    """The exit code. Without this, Blender would print a failure itself and still end with 0."""
    try:
        return main()
    except Exception:
        traceback.print_exc()
        return 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(run())
