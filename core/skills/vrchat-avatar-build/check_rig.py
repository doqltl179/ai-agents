"""Count the faults of a rigged character that show only when it moves, or only after the export. Runs on the CPU and saves nothing.

    blender -b --factory-startup -P check_rig.py -- MODEL.blend [--thighs LEFT RIGHT] [--head NECK HEAD] [--max-triangles 70000]
        [--key NAME ...] [--json REPORT.json]

It reads every mesh of the open scene, hidden ones included, as it is stored, without its modifiers. So run it on the file
that is exported, with all modifiers but the armature applied. --key names a shape key that the avatar needs, such as the
blink, or a pattern such as "Mouth*"; it can be given more than once. The 15 visemes are asked for by their usual names,
vrc.v_sil to vrc.v_ou, as soon as the file holds a shape key.

Each shape key is also looked at halfway, from the front (-Y) and from 25 to 35 degrees to the sides, above, and below: a
point of a lash or a tooth that shows at 0 % and at 100 % must not go under the skin on the way. Shape keys with the same
name move together on all meshes. Only small parts that are not connected with the skin are looked at, so lashes that were
extruded from the lid are not.

--thighs names the bones of the two thighs. The legs then go apart, walk, run, and sit down on a chair, with the
constraints of helper bones, and the area is measured that stretches to more than 3 times its length. Trousers whose
weights jump from one leg to the other become a flat band between the legs. The figure has to stand upright and look
towards -Y. The check does not see cloth that is pressed together, folds, or caves in, so look at these poses as well.

--head names the bones of the neck and the head. The head then nods, looks up, turns, and tilts, and the skin is measured
that cloth covers at rest and that comes through it in a pose, for each material alone, so that a file can hold several
outfits. A collar whose weights differ from those of the neck sinks into it. The check leaves out what hangs on the head,
such as hair, and does not see a collar that moves away from the neck, so look at these poses as well.

An ERROR has to be fixed. A WARNING can be intended, so look at the place it names. The exit code is 0 without an ERROR, 1
with one, and 2 when the check itself failed.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import sys
import traceback
from collections.abc import Iterable
from statistics import median

VISEMES = [f"vrc.v_{name}" for name in ("sil", "pp", "ff", "th", "dd", "kk", "ch", "ss", "nn", "rr", "aa", "e", "ih", "oh", "ou")]
SHAPES = {"CURVE", "CURVES", "FONT", "META", "SURFACE"}   # objects that are no mesh but have a surface
STILL = {"vrc.v_sil"}   # the closed mouth may be the shape at rest
MOVES = 1e-4   # meters; a shape key that moves every vertex less than this does nothing
SAME_PLACE = 1e-5   # meters between two vertices that count as one place
WEIGHT_GAP = .02   # share of the weight that may differ at one place
HALFWAY = (.125, .25, .375, .5, .625, .75, .875)   # the values of a shape key between its two ends
VIEWS = ((0, 0), (35, 0), (-35, 0), (0, 25), (0, -25))   # degrees to the side and up, from which the face is looked at
SKIN = .25   # share of the surface that the visemes, or else a usual shape key, move, from which on a connected piece counts as skin and not as a part on it
COVER = .02   # meters in front of a point in which skin hides it
SUNK = 5   # points of one shape key that may go under the skin halfway
LEGS = {"legs 20 apart": ((0, 20), (0, 20)), "legs 45 apart": ((0, 45), (0, 45)), "one leg 45 out": ((0, 45), (0, 5)), "walk": ((28, 0), (-32, 0)),
        "run": ((70, 0), (-20, 0)), "chair": ((86, 0), (86, 0)), "chair, legs apart": ((86, 32), (86, 32))}   # degrees that each thigh turns forward and outwards
STRETCHED = 3   # times the length at rest, from which on cloth counts as stretched
NODS = {"nod 25": (25, 0, 0), "nod 45": (45, 0, 0), "look up 30": (-30, 0, 0), "turn 70": (0, 70, 0), "tilt 30": (0, 0, 30), "nod 35, turn 45": (35, 45, 0)}   # degrees that the head turns forward, to the side, and towards a shoulder
NECK = .4   # share of these turns that the neck takes; the head takes the rest
WORN = .025   # meters from the skin in which cloth counts as covering it
THROUGH_AREA = 3   # square centimeters of skin that may come through one material: collars that looked right had less than 1, rejected ones 14
STRETCHED_AREA = 10   # square centimeters at rest of one material that may be stretched: trousers that looked right had 3 and less, rejected ones 61 and more


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="check_rig.py")
    parser.add_argument("model")
    parser.add_argument("--thighs", nargs=2, metavar=("LEFT", "RIGHT"))
    parser.add_argument("--head", nargs=2, metavar=("NECK", "HEAD"))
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
    sunk = sorted((k for k in report["halfway"]["keys"] if k["points"] > SUNK), key=lambda k: -k["points"])
    if moves and not report["halfway"]["tested"]:
        warnings.append("no small part that is separate from the skin moves with a shape key, so it was not checked whether lashes or teeth go under the skin halfway; look at 25, 50, and 75 %")
    if sunk:
        places = "; ".join(f"{k['name']} {k['points']} near {k['at']}" for k in sunk[:6]) + (f"; and {len(sunk) - 6} more" if len(sunk) > 6 else "")
        warnings.append(f"points that show at both ends of a shape key but go under the skin halfway, so a line breaks while the face moves; look at 25, 50, and 75 %: {places}")
    legs = report["legs"]
    if legs is None:
        warnings.append("the legs were not moved; name the bones of the two thighs with --thighs to see whether cloth stretches between them")
    elif legs["missing"]:
        errors.append(f"--thighs: no such bone in the one armature: {', '.join(legs['missing'])}")
    else:
        for s in worst_poses(legs["stretched"], STRETCHED_AREA):
            warnings.append(f"{s['name']}: {s['area']:.0f} square centimeters stretch to more than {STRETCHED} times their length in the pose \"{s['pose']}\", {s['times']:.0f} times near {s['at']}; see «Between The Legs» in rig.md")
    nods = report["nods"]
    if nods is None:
        warnings.append("the head was not moved; name the bones of neck and head with --head to see whether the neck comes through a collar")
    elif nods["missing"]:
        errors.append(f"--head: no such bone in the one armature: {', '.join(nods['missing'])}")
    else:
        for s in worst_poses(nods["through"], THROUGH_AREA):
            warnings.append(f"{s['name']}: {s['area']:.0f} square centimeters of skin come through it in the pose \"{s['pose']}\", near {s['at']}; see «Weights» in rig.md")
    left_on = [f"{o['name']} {k['name']} {k['value']}" for o in objects for k in o["keys"] if k["value"]]
    if left_on:
        warnings.append(f"shape keys that are left switched on: {', '.join(left_on)}")
    return errors, warnings


def worst_poses(found: list[dict], allowed: float) -> list[dict]:
    """For each name, the pose with the largest area, when it is larger than allowed; the largest first."""
    worst = {}
    for s in sorted(found, key=lambda s: s["area"]):
        worst[s["name"]] = s
    return sorted((s for s in worst.values() if s["area"] > allowed), key=lambda s: -s["area"])


def collect(path: str, thighs: list[str] | None = None, head: list[str] | None = None) -> dict:
    """Open the model in Blender and count."""
    import os

    import bpy
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(path))
    scene = sorted(bpy.context.scene.objects, key=lambda o: o.name_full)
    armatures, meshes = [o for o in scene if o.type == "ARMATURE"], [o for o in scene if o.type == "MESH"]
    borders = []
    return {"model": os.path.basename(path), "armatures": [a.name_full for a in armatures], "bones": sum(len(a.data.bones) for a in armatures),
            "posed": [a.name_full for a in armatures if posed(a)], "objects": [measure(o, borders) for o in meshes], "seams": seams(borders), "halfway": measure_halfway(meshes),
            "legs": measure_legs(meshes, armatures, thighs) if thighs else None, "nods": measure_nods(meshes, armatures, head) if head else None,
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


def carrier(obj) -> tuple[object | None, bool]:
    """The armature that moves an object, and whether it does so through weights."""
    import bpy
    tied_by = next((m for m in obj.modifiers if m.type == "ARMATURE" and m.object), None)
    armature = tied_by.object if tied_by else obj.parent if obj.parent and obj.parent.type == "ARMATURE" else None
    if armature and armature.name_full not in {o.name_full for o in bpy.context.scene.objects}:
        tied_by = armature = None   # the export writes only what is in the scene
    return armature, tied_by is not None or (armature is not None and obj.parent_type == "ARMATURE")


def measure(obj, borders: list) -> dict:
    """The counts of one mesh. Adds the vertices of its open borders, with their weights, to `borders`."""
    armature, skinned = carrier(obj)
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
    """How far each shape key moves the vertex that it moves most, in meters."""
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
    for block in keys.key_blocks:
        if block == first:
            continue
        base = block.relative_key
        if base.name not in rest:
            rest[base.name] = points(base)
        moved = points(block)
        most = max((abs(a - b) for a, b in zip(moved, rest[base.name])), default=0) * size
        found.append({"name": block.name, "moves": round(most, 6), "value": round(block.value, 3)})
    return found


def pieces(count: int, edges: Iterable[tuple[int, int]]) -> list[int]:
    """For each of `count` vertices, one vertex that stands for the connected piece it belongs to."""
    leader = list(range(count))

    def find(vertex: int) -> int:
        while leader[vertex] != vertex:
            leader[vertex] = leader[leader[vertex]]
            vertex = leader[vertex]
        return vertex
    for first, second in edges:
        leader[find(first)] = find(second)
    return [find(vertex) for vertex in range(count)]


def smallest_skin(area: dict[int, float], moved: dict[str, set[int]]) -> float:
    """The area from which on a piece counts as skin. `moved` holds, for each shape key, the pieces that it moves.

    The visemes always move the face. Without them, the median keeps out the few keys that move only lashes, or a whole body.
    """
    usual = {name: pieces for name, pieces in moved.items() if name in VISEMES} or moved
    sizes = [sum(area.get(piece, 0) for piece in pieces) for pieces in usual.values() if pieces]
    return SKIN * median(sizes) if sizes else 0


def measure_halfway(objects: list) -> dict:
    """The points of small parts that show from one of VIEWS at both ends of a shape key, but not all the way between them."""
    from math import cos, radians, sin

    import numpy as np
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    rest, faces, leader, area, changes, start = [], [], [], {}, {}, 0
    for obj in (o for o in objects if o.data.shape_keys):
        mesh, keys, world = obj.data, obj.data.shape_keys, np.array(obj.matrix_world)

        def points(block):
            flat = np.empty(3 * len(mesh.vertices), np.float32)
            block.points.foreach_get("co", flat)
            return flat.reshape(-1, 3) @ world[:3, :3].T
        rest.append(points(keys.reference_key) + world[:3, 3])
        for block in keys.key_blocks:
            if block != keys.reference_key:
                changes.setdefault(block.name, []).append((start, points(block) - points(block.relative_key)))
        leader += [start + v for v in pieces(len(mesh.vertices), (tuple(e.vertices) for e in mesh.edges))]
        for polygon in mesh.polygons:
            faces.append(tuple(start + v for v in polygon.vertices))
            area[leader[faces[-1][0]]] = area.get(leader[faces[-1][0]], 0) + polygon.area * obj.matrix_world.median_scale ** 2
        start += len(mesh.vertices)
    if not rest:
        return {"tested": 0, "keys": []}
    rest, piece = np.concatenate(rest), np.array(leader)
    ends = {}
    for name, blocks in changes.items():
        ends[name] = rest.copy()
        for first, change in blocks:
            ends[name][first:first + len(change)] += change
    moving = {name: np.abs(end - rest).max(axis=1) > SAME_PLACE for name, end in ends.items()}
    moved = {name: set(piece[mask].tolist()) for name, mask in moving.items()}
    limit, ever = smallest_skin(area, moved), set().union(*moved.values())
    part = np.array([0 < area.get(p, 0) < limit for p in leader])
    # What no shape key moves, such as hair, can lie over a lash on purpose, so it does not count as skin.
    skin = [face for face in faces if leader[face[0]] in ever and not part[face[0]]]
    if not skin:
        return {"tested": 0, "keys": []}
    corners, begins = np.concatenate([np.array(face) for face in skin]), np.cumsum([0] + [len(face) for face in skin[:-1]])
    views = [Vector((sin(radians(side)) * cos(radians(up)), -cos(radians(side)) * cos(radians(up)), sin(radians(up)))) for side, up in VIEWS]
    tested, found = np.zeros(len(rest), bool), []
    for name, end in ends.items():
        chosen = np.nonzero(part & moving[name])[0]
        tested[chosen] = True
        if not len(chosen):
            continue
        # Only the skin near the points can hide them. Points move in straight lines, so both ends enclose the way.
        low, high = np.minimum(rest, end), np.maximum(rest, end)
        near = np.nonzero((np.minimum.reduceat(low[corners], begins) <= high[chosen].max(axis=0) + COVER).all(axis=1)
                          & (np.maximum.reduceat(high[corners], begins) >= low[chosen].min(axis=0) - COVER).all(axis=1))[0]
        used = sorted({v for i in near for v in skin[i]})
        number = {v: i for i, v in enumerate(used)}
        around = [tuple(number[v] for v in skin[i]) for i in near]

        def hidden(value: float):
            at = rest + (end - rest) * value
            tree = BVHTree.FromPolygons(at[used].tolist(), around)
            return np.array([[tree.ray_cast(Vector(at[v]) + view * 2e-4, view, COVER)[0] is not None for view in views] for v in chosen])
        if around:
            under = np.any([hidden(value) for value in HALFWAY], axis=0) & ~hidden(0) & ~hidden(1)
            sunk = chosen[under.any(axis=1)]
            if len(sunk):
                found.append({"name": name, "points": len(sunk), "at": place(rest[sunk[0]].tolist())})
    return {"tested": int(tested.sum()), "keys": found}


def stretch(rest, moved, triangles):
    """For each triangle, how many times its length at rest it is long in the direction in which it stretches most. A triangle without an area gets 1."""
    import numpy as np
    first, second = rest[triangles[:, 1]] - rest[triangles[:, 0]], rest[triangles[:, 2]] - rest[triangles[:, 0]]
    length = np.linalg.norm(first, axis=1)
    normal = np.cross(first, second)
    wide = np.linalg.norm(normal, axis=1) > 1e-10
    along = first[wide] / length[wide, None]
    across = np.cross(normal[wide], along)
    across /= np.linalg.norm(across, axis=1, keepdims=True)
    second = second[wide]
    flat = np.stack([np.stack([length[wide], (second * along).sum(1)], -1), np.stack([0 * length[wide], (second * across).sum(1)], -1)], 1)
    sides = np.stack([moved[triangles[wide, 1]] - moved[triangles[wide, 0]], moved[triangles[wide, 2]] - moved[triangles[wide, 0]]], -1)
    found = np.ones(len(triangles))
    found[wide] = np.linalg.svd(sides @ np.linalg.inv(flat), compute_uv=False)[:, 0]
    return found


class Skinned:
    """The meshes that one armature moves, as arrays, so that a pose needs no modifier."""

    def __init__(self, objects: list, armature):
        import numpy as np
        armature.data.pose_position, armature.hide_viewport = "POSE", False
        self.armature, self.bones, self.parts = armature, [b for b in armature.pose.bones if b.bone.use_deform], []
        number = {b.name: i for i, b in enumerate(self.bones)}
        for obj in (o for o in objects if carrier(o) == (armature, True)):
            mesh, own = obj.data, np.array(obj.matrix_world)
            mesh.calc_loop_triangles()
            points, triangles, slots = np.empty(3 * len(mesh.vertices)), np.empty(3 * len(mesh.loop_triangles), int), np.empty(len(mesh.loop_triangles), int)
            mesh.vertices.foreach_get("co", points)
            mesh.loop_triangles.foreach_get("vertices", triangles)
            mesh.loop_triangles.foreach_get("material_index", slots)
            names = {g.index: number[g.name] for g in obj.vertex_groups if g.name in number}
            shares = np.array([(v.index, names[g.group], g.weight) for v in mesh.vertices for g in v.groups if g.group in names and g.weight > 0]).reshape(-1, 3)
            self.parts.append((obj, points.reshape(-1, 3) @ own[:3, :3].T + own[:3, 3], triangles.reshape(-1, 3), slots, shares))

    def rest(self) -> None:
        from mathutils import Matrix
        for bone in self.armature.pose.bones:
            bone.matrix_basis = Matrix()

    def turn(self, name: str, rotation) -> None:
        """Turn a bone where it is now, around its joint and in the directions of the scene."""
        import bpy
        from mathutils import Matrix
        bpy.context.view_layer.update()
        bone, world = self.armature.pose.bones[name], self.armature.matrix_world
        joint = (world @ bone.matrix).translation
        bone.matrix = world.inverted() @ Matrix.Translation(joint) @ rotation @ Matrix.Translation(-joint) @ world @ bone.matrix

    def moved(self) -> list:
        """The points of each part in the pose that the bones have now, with the constraints of helper bones."""
        import bpy
        import numpy as np
        bpy.context.view_layer.update()
        world, found = np.array(self.armature.matrix_world), []
        moves = np.array([world @ np.array(b.matrix @ b.bone.matrix_local.inverted()) @ np.linalg.inv(world) for b in self.bones])
        for _, points, _, _, shares in self.parts:
            vertex, bone, share = shares[:, 0].astype(int), shares[:, 1].astype(int), shares[:, 2:]
            moved, total = np.zeros_like(points), np.full((len(points), 1), 1e-9)
            np.add.at(moved, vertex, share * (np.einsum("nij,nj->ni", moves[bone][:, :3, :3], points[vertex]) + moves[bone][:, :3, 3]))
            np.add.at(total, vertex, share)
            found.append(np.where(total > 1e-6, moved / total, points))   # a vertex without a bone stays; judge() reports it
        return found


def part_name(obj, slot: int) -> str:
    material = obj.material_slots[slot].name if slot < len(obj.material_slots) else ""
    return f"{obj.name_full}, {material}" if material else obj.name_full


def sizes(points, triangles):
    """The area of each triangle in square centimeters."""
    import numpy as np
    return np.linalg.norm(np.cross(points[triangles[:, 1]] - points[triangles[:, 0]], points[triangles[:, 2]] - points[triangles[:, 0]]), axis=1) / 2 * 1e4


def measure_legs(objects: list, armatures: list, thighs: list[str]) -> dict:
    """For each pose of LEGS and each material, the area that stretches to more than STRETCHED times its length."""
    from math import radians

    import numpy as np
    from mathutils import Matrix
    armature = armatures[0] if len(armatures) == 1 else None
    missing = [name for name in thighs if not armature or name not in armature.pose.bones]
    if missing or not objects:
        return {"missing": missing, "stretched": []}
    skinned, found = Skinned(objects, armature), []
    for pose, turns in LEGS.items():
        skinned.rest()
        for name, (forward, out) in zip(thighs, turns):
            side = 1 if (armature.matrix_world @ armature.data.bones[name].head_local).x > 0 else -1
            # With the thigh lifted, going out is a turn around the upright axis.
            skinned.turn(name, (Matrix.Rotation(radians(out * side), 4, "Z") if forward > 45 else Matrix.Rotation(radians(-out * side), 4, "Y")) @ Matrix.Rotation(radians(-forward), 4, "X"))
        for (obj, points, triangles, slots, _), moved in zip(skinned.parts, skinned.moved()):
            area, longer = sizes(points, triangles), stretch(points, moved, triangles)
            for slot in np.unique(slots[longer > STRETCHED]):
                faces = np.nonzero((slots == slot) & (longer > STRETCHED))[0]
                worst = faces[(area[faces] * longer[faces]).argmax()]   # not the longest: a tiny face at a buckle can be drawn out 50 times unseen
                found.append({"name": part_name(obj, slot), "pose": pose, "area": round(float(area[faces].sum()), 1),
                              "times": round(float(longer[worst]), 1), "at": place(points[triangles[worst]].mean(axis=0).tolist())})
    return {"missing": [], "stretched": found}


def neck_skin(points, triangles, neck, head):
    """Which points belong to the skin of the neck. `neck` and `head` hold the share that each of the two bones has of a point.

    It is the connected piece that holds the most of both: hair hangs on the head alone, and a collar mostly on the neck.
    Parts that were cut from one mesh share the places of their borders, so they count as connected.
    """
    import numpy as np
    _, place_of = np.unique(np.round(points / SAME_PLACE).astype(np.int64), axis=0, return_inverse=True)
    corners = place_of.reshape(-1)[triangles]
    leader = np.array(pieces(int(corners.max()) + 1, corners[:, [0, 1, 1, 2]].reshape(-1, 2).tolist()))[corners[:, 0]]
    area = sizes(points, triangles)
    held = [np.bincount(leader, area * share[triangles].mean(axis=1)) for share in (neck, head)]
    skin = np.zeros(len(points), bool)
    skin[triangles[leader == np.minimum(*held).argmax()]] = True
    return skin


def measure_nods(objects: list, armatures: list, names: list[str]) -> dict:
    """For each pose of NODS and each material, the area of the skin that it covers at rest and that comes through it."""
    from math import radians

    import numpy as np
    from mathutils import Matrix, Vector
    from mathutils.bvhtree import BVHTree
    armature = armatures[0] if len(armatures) == 1 else None
    missing = [name for name in names if not armature or name not in armature.pose.bones]
    if missing or not objects:
        return {"missing": missing, "through": []}
    skinned = Skinned(objects, armature)
    starts = np.cumsum([0] + [len(part[1]) for part in skinned.parts])
    if not starts[-1]:
        return {"missing": [], "through": []}
    rest = np.concatenate([part[1] for part in skinned.parts])
    triangles = np.concatenate([part[2] + start for part, start in zip(skinned.parts, starts)])
    hanging = {bone.name for bone in armature.data.bones[names[1]].children_recursive} | {names[1]}
    share = {what: np.zeros(len(rest)) for what in ("neck", "head", "hanging")}
    for (_, _, _, _, shares), start in zip(skinned.parts, starts):
        for what, bones in (("neck", {names[0]}), ("head", {names[1]}), ("hanging", hanging)):
            mine = np.isin(shares[:, 1], [i for i, bone in enumerate(skinned.bones) if bone.name in bones])
            np.add.at(share[what], shares[mine, 0].astype(int) + start, shares[mine, 2])
    skin = neck_skin(rest, triangles, share["neck"], share["head"])
    faces, area = triangles[skin[triangles[:, 0]]], np.zeros(len(rest))
    np.add.at(area, faces.reshape(-1), np.repeat(sizes(rest, faces) / 3, 3))
    points = np.nonzero(skin & (share["neck"] + share["head"] > 0) & (area > 0))[0]

    def meets(at, chosen, cloth, sign: int):
        """Whether the cloth lies within WORN of each chosen point of the skin, outwards (1) or inwards (-1)."""
        across = np.cross(at[faces[:, 1]] - at[faces[:, 0]], at[faces[:, 2]] - at[faces[:, 0]])
        normal = np.zeros_like(at)
        for corner in range(3):
            np.add.at(normal, faces[:, corner], across)
        tree = BVHTree.FromPolygons(at.tolist(), cloth.tolist())
        found = [tree.ray_cast(Vector(at[p]) + Vector(normal[p]).normalized() * sign * 1e-5, Vector(normal[p]) * sign, WORN)[0] is not None for p in chosen]
        return np.array(found, bool)
    worn = []
    for (obj, _, own, slots, _), start in zip(skinned.parts, starts):
        for slot in np.unique(slots):
            cloth = own[slots == slot] + start
            cloth = cloth[~skin[cloth[:, 0]]]
            if len(cloth) and share["hanging"][np.unique(cloth)].mean() < .5:
                covered = points[meets(rest, points, cloth, 1)]
                if len(covered):
                    worn.append((part_name(obj, slot), cloth, covered))
    found = []
    for pose, (forward, side, down) in NODS.items():
        skinned.rest()
        for name, part in zip(names, (NECK, 1 - NECK)):
            skinned.turn(name, Matrix.Rotation(radians(side * part), 4, "Z") @ Matrix.Rotation(radians(forward * part), 4, "X") @ Matrix.Rotation(radians(down * part), 4, "Y"))
        at = np.concatenate(skinned.moved())
        for name, cloth, covered in worn:
            out = covered[~meets(at, covered, cloth, 1)]
            through = out[meets(at, out, cloth, -1)]
            if len(through):
                found.append({"name": name, "pose": pose, "area": round(float(area[through].sum()), 1), "at": place(rest[through[area[through].argmax()]].tolist())})
    return {"missing": [], "through": found}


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
    report = collect(args.model, args.thighs, args.head)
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
