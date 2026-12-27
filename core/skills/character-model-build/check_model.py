"""Count the faults of a character model that a render hides. Runs on the CPU and saves nothing.

    blender -b --factory-startup -P check_model.py -- MODEL.blend [--max-vertices 70000]
        [--apart "Face:Hair_*" ...] [--json REPORT.json]

It reads every mesh, hidden ones included, with its modifiers as a render applies them. It counts neither objects that
are no mesh, such as a curve, nor instances, and warns when the file has them. --apart names two objects, or patterns,
whose surfaces must not cut through each other; it can be given more than once. An ERROR has to be fixed. A WARNING can
be intended, for example layered hair, so look at the place it names. A CUTS line counts, per object, the pairs of faces
that cut through another object; name the pairs that must stay clear with --apart. Faces that only share a corner, as at
the border of two parts, do not count as cuts, and faces that lie exactly on each other are not found. The exit code is
0 without an ERROR, 1 with one, and 2 when the check itself failed.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import math
import sys
import traceback

UV_SAMPLES = 512   # per side of the texture
UV_OVERLAP = 0.005   # share of the used texture area that may be used twice
WARNED = (("self_cuts", "pairs of faces of one object that cut through each other"),
          ("edges_with_3_faces", "edges that join three or more faces"), ("loose_vertices", "vertices without a face"),
          ("flat_faces", "faces without an area"), ("ngons", "faces with more than four sides"),
          ("scale", "scale is not applied"))
SHADING = {"BSDF": "lit by the scene", "SHADERTORGB": "toon steps made from the scene's light", "EMISSION": "painted light only"}


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="check_model.py")
    parser.add_argument("model")
    parser.add_argument("--max-vertices", type=int, default=70000)
    parser.add_argument("--apart", action="append", default=[], metavar="A:B", type=pair)
    parser.add_argument("--json", dest="report")
    return parser.parse_args(argv)


def pair(text: str) -> tuple[str, str]:
    left, _, right = text.partition(":")
    if not left or not right:
        raise argparse.ArgumentTypeError(f"{text!r} is not two object names joined by ':'")
    return left, right


def matching(cuts: list[dict], left: str, right: str) -> list[dict]:
    """The cuts between an object that fits one pattern and an object that fits the other."""
    def fits(name: str, pattern: str) -> bool:
        return fnmatch.fnmatchcase(name, pattern)
    return [c for c in cuts if (fits(c["a"], left) and fits(c["b"], right)) or (fits(c["b"], left) and fits(c["a"], right))]


def two_objects(names: list[str], left: str, right: str) -> bool:
    """Whether the two patterns fit two different objects, so that there is something to compare."""
    lefts, rights = fnmatch.filter(names, left), fnmatch.filter(names, right)
    return any(a != b for a in lefts for b in rights)


def judge(report: dict, max_vertices: int, apart: list[tuple[str, str]]) -> tuple[list[str], list[str]]:
    """Turn the counts into errors and warnings."""
    errors, warnings = [], []
    objects = report["objects"]
    total = sum(o["vertices"] for o in objects)
    if not objects:
        errors.append("the file holds no mesh")
    if total > max_vertices:
        largest = ", ".join(f"{o['name']} {o['vertices']}" for o in sorted(objects, key=lambda o: -o["vertices"])[:3])
        errors.append(f"{total} vertices, {total - max_vertices} over the limit of {max_vertices}; largest: {largest}")
    for o in objects:
        if o["lacks_uv"] is not None:
            errors.append(f"{o['name']}: has an image texture but no UV map" + (f" named {o['lacks_uv']}" if o["lacks_uv"] else ""))
    for key, what in WARNED:
        found = [f"{o['name']} {o[key]}" + (f" near {o['self_cut_at']}" if key == "self_cuts" else "") for o in objects if o[key]]
        if found:
            warnings.append(f"{what}: {', '.join(found)}")
    for left, right in apart:
        names = [o["name"] for o in objects]
        unknown = [pattern for pattern in (left, right) if not fnmatch.filter(names, pattern)]
        errors += [f"--apart {left}:{right}: no object fits {pattern!r}" for pattern in unknown]
        if not unknown and not two_objects(names, left, right):
            errors.append(f"--apart {left}:{right}: both fit only one and the same object")
        for cut in matching(report["cuts"], left, right):
            errors.append(f"{cut['a']} and {cut['b']}: {cut['pairs']} pairs of faces cut through each other, near {cut['at']}")
    for uv in report["uv"]:
        if uv["overlap"] > UV_OVERLAP:
            warnings.append(f"material {uv['material']}: {uv['overlap']:.1%} of the used texture area lies under two faces that are not mirror copies, in {uv['objects']}")
        if uv["stacked"]:
            warnings.append(f"material {uv['material']}: {uv['stacked']} faces have the same place on the texture as two others or more, as after unwrapping was forgotten, in {uv['stacked_in']}")
    for name in report["missing_libraries"]:
        errors.append(f"linked file not found, so its objects are missing: {name}")
    for what, found in (("not counted, since they are no mesh", report["not_meshes"]), ("draw instances, which are not counted", report["instancers"])):
        if found:
            warnings.append(f"{what}: {', '.join(found)}")
    images = report["images"]
    for image in images:
        if image["unsaved"]:
            errors.append(f"image {image['name']}: made in Blender but never saved or packed, so its paint is lost")
        elif not image["packed"] and not image["found"]:
            errors.append(f"image {image['name']}: neither packed nor found at {image['path']}")
    for what, found in (("not packed, so the model needs these image files beside it", [i for i in images if not i["packed"] and i["found"] and not i["unsaved"]]),
                        ("absolute image paths, which show a folder of this computer", [i for i in images if i["absolute"]])):
        if found:
            warnings.append(f"{what}: {', '.join(i['name'] for i in found)}")
    styles = {kind: names for kind, names in report["shading"].items() if names}
    if len(styles) > 1:
        warnings.append("more than one shading style in one model: " + "; ".join(f"{SHADING[kind]}: {', '.join(names)}" for kind, names in styles.items()))
    return errors, warnings


def collect(path: str) -> dict:
    """Open the model in Blender and count."""
    import os

    import bpy
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(path))
    meshes, rendered = sorted((o for o in bpy.data.objects if o.type == "MESH"), key=lambda o: o.name_full), rendered_objects()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    instancers = {i.parent.original.name_full for i in depsgraph.object_instances if i.is_instance and i.parent}
    everything = bpy.data.collections.new("check_model")   # Blender applies no modifier to what is off in the viewport
    bpy.context.scene.collection.children.link(everything)
    for obj in meshes:
        everything.objects.link(obj)
        obj.hide_viewport = False
        for modifier in obj.modifiers:   # the viewport can show fewer subdivisions than a render
            modifier.show_viewport = modifier.show_render
            if hasattr(modifier, "render_levels"):
                modifier.levels = modifier.render_levels
    depsgraph = bpy.context.evaluated_depsgraph_get()
    objects, trees, uv_faces = [], {}, {}
    for obj in meshes:
        mesh = obj.evaluated_get(depsgraph).to_mesh()
        info, trees[obj.name_full] = measure(obj, mesh)
        objects.append({**info, "hidden": obj.name_full not in rendered})
        gather_uv(obj, mesh, uv_faces)
    names = list(trees)
    cuts = []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            hits = crossing(trees[a], trees[b]) if trees[a] and trees[b] else []
            if hits:
                cuts.append({"a": a, "b": b, "pairs": len(hits), "at": trees[a][1][hits[0][0]]})
    materials = {s.material.name_full: s.material for o in meshes for s in o.material_slots if s.material}
    kinds = {name: shading({n.type for n in used_nodes(m)}) for name, m in sorted(materials.items())}
    painted = {n.image for m in materials.values() for n in used_nodes(m) if n.type == "TEX_IMAGE" and n.image}
    return {
        "model": os.path.basename(path), "blender": bpy.app.version_string, "objects": objects, "cuts": cuts,
        "uv": [{"material": name, **overlap([face for face, _ in faces.values()]), **stacked(faces.values())}
               for name, faces in sorted(uv_faces.items())],
        "images": [image_info(i) for i in bpy.data.images if i.users and (i.source in {"FILE", "TILED"} or i in painted)],
        "shading": {kind: [n for n, k in kinds.items() if k == kind] for kind in SHADING},
        "not_meshes": sorted(o.name_full for o in bpy.data.objects
                             if o.type in {"CURVE", "CURVES", "SURFACE", "FONT", "META"} and o.name_full in rendered),
        "instancers": sorted(instancers - {o.name_full for o in bpy.data.objects if o.type != "MESH" and not o.instance_collection}),
        "missing_libraries": [lib.filepath for lib in bpy.data.libraries if not os.path.exists(bpy.path.abspath(lib.filepath))],
    }


def rendered_objects(layer=None) -> set[str]:
    """The names of the objects that show in a render: neither they nor all collections that hold them are off.

    render_views.py holds a copy, since each script has to run on its own.
    """
    import bpy
    layer = layer or bpy.context.view_layer.layer_collection
    if layer.exclude or layer.collection.hide_render:
        return set()
    found = {o.name_full for o in layer.collection.objects if not o.hide_render}
    return found.union(*(rendered_objects(child) for child in layer.children))


def measure(obj, mesh) -> tuple[dict, tuple | None]:
    from mathutils.bvhtree import BVHTree
    points = [obj.matrix_world @ v.co for v in mesh.vertices]
    faces = [tuple(p.vertices) for p in mesh.polygons]
    uses: dict[tuple, int] = {}
    for polygon in mesh.polygons:
        for key in polygon.edge_keys:
            uses[key] = uses.get(key, 0) + 1
    in_face = {v for f in faces for v in f}
    tree = BVHTree.FromPolygons(points, faces) if faces else None
    centre = [tuple(round(c, 3) for c in sum((points[v] for v in f), points[f[0]] * 0) / len(f)) for f in faces]
    places = [{tuple(round(c, 6) for c in points[v]) for v in f} for f in faces]
    shape = (tree, centre, places) if tree else None
    own = [(a, b) for a, b in crossing(shape, shape) if a < b] if tree else []
    scale = tuple(round(v, 3) for v in obj.matrix_world.to_scale())
    return {
        "name": obj.name_full, "vertices": len(points), "faces": len(faces),
        "loose_vertices": len(points) - len(in_face), "ngons": sum(len(f) > 4 for f in faces),
        "flat_faces": sum(p.area < 1e-12 for p in mesh.polygons), "edges_with_3_faces": sum(n > 2 for n in uses.values()),
        "self_cuts": len(own), "self_cut_at": centre[own[0][0]] if own else None,
        "scale": scale if any(abs(v - 1) > 1e-3 for v in scale) else None,
        "lacks_uv": next((name for s in obj.material_slots if s.material for name in uv_maps(s.material) if not uv_layer(mesh, name)), None),
    }, shape


def crossing(first: tuple, second: tuple) -> list[tuple[int, int]]:
    """The pairs of faces that cut through each other, without those that only share a corner."""
    return [(a, b) for a, b in first[0].overlap(second[0]) if not first[2][a] & second[2][b]]


def used_nodes(material) -> list:
    """The nodes that reach the output of a material, with those inside groups. Others do not change how it looks."""
    tree = material.node_tree
    out = tree.get_output_node("ALL") if tree else None
    return upstream([out]) if out else []


def upstream(start: list) -> list:
    found, waiting = [], list(start)
    while waiting:
        node = waiting.pop()
        if node in found:
            continue
        found.append(node)
        waiting += [link.from_node for socket in node.inputs for link in socket.links if not link.is_muted]
        if node.type == "GROUP" and node.node_tree:
            waiting += [n for n in node.node_tree.nodes if n.type == "GROUP_OUTPUT" and n.is_active_output]
    return found


def uv_maps(material) -> list[str]:
    """The UV maps that the image textures of a material read: a name, or "" for the active one."""
    names = set()
    for node in used_nodes(material):
        if node.type != "TEX_IMAGE" or not node.image:
            continue
        links = node.inputs["Vector"].links
        if not links:
            names.add("")
        before = upstream([link.from_node for link in links])
        if any(n.type == "GROUP_INPUT" for n in before):   # the coordinates come from outside the group
            before = used_nodes(material)
        names |= {n.uv_map for n in before if n.type == "UVMAP"}
        if any(n.type == "TEX_COORD" and n.outputs["UV"].is_linked for n in before):
            names.add("")
    return sorted(names)


def uv_layer(mesh, name: str):
    return mesh.uv_layers.get(name) if name else next((u for u in mesh.uv_layers if u.active_render), None)


def shading(kinds: set[str]) -> str:
    """The key of SHADING for the types of the nodes that a material uses, or "" when none of them gives light."""
    if "SHADERTORGB" in kinds:
        return "SHADERTORGB"
    if any(k.startswith("BSDF_") and k != "BSDF_TRANSPARENT" for k in kinds):
        return "BSDF"
    return "EMISSION" if "EMISSION" in kinds else ""


def gather_uv(obj, mesh, uv_faces: dict) -> None:
    """Sort the UV outlines of the faces by material, since faces with one material share its textures.

    A mirrored half that shares its texture has the same outlines as the other half, so each outline is kept once,
    together with the objects of all faces that have it.
    """
    layers = [next((layer for name in uv_maps(s.material) if (layer := uv_layer(mesh, name))), None) if s.material else None
              for s in obj.material_slots]
    for polygon in mesh.polygons:
        layer = layers[polygon.material_index] if polygon.material_index < len(layers) else None
        if layer:
            corners = [tuple(layer.data[i].uv) for i in polygon.loop_indices]
            outline = frozenset((round(u, 5), round(v, 5)) for u, v in corners)
            faces = uv_faces.setdefault(obj.material_slots[polygon.material_index].material.name_full, {})
            faces.setdefault(outline, ((obj.name_full, corners), []))[1].append(obj.name_full)


def stacked(faces) -> dict:
    """The faces whose outline three or more faces share: more than a mirrored half explains."""
    shared = [name for _, names in faces if len(names) > 2 for name in names]
    return {"stacked": len(shared), "stacked_in": ", ".join(sorted(set(shared), key=shared.count, reverse=True)[:4])}


def by_tile(faces: list[tuple[str, list]]) -> list[list[tuple[str, list]]]:
    """Sort the faces by the whole-number UV square they lie in, and move each square to 0 to 1."""
    tiles: dict[tuple, list] = {}
    for name, corners in faces:
        u, v = (math.floor(sum(c[i] for c in corners) / len(corners)) for i in (0, 1))
        tiles.setdefault((u, v), []).append((name, [(a - u, b - v) for a, b in corners]))
    return list(tiles.values())


def overlap(faces: list[tuple[str, list]]) -> dict:
    """The share of the used texture area that lies under two faces or more, and the objects where that is most common."""
    import random

    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    tiles, down, rng = by_tile(faces), Vector((0, 0, -1)), random.Random(1)
    side = max(64, int(UV_SAMPLES / math.sqrt(len(tiles) or 1)))
    once, twice = 0, {}
    for tile in tiles:
        points, polygons = [], []
        for height, (_, face) in enumerate(tile):   # one height per face, so that a ray meets them one after the other
            polygons.append(tuple(range(len(points), len(points) + len(face))))
            points += [Vector((u, v, height)) for u, v in face]
        tree = BVHTree.FromPolygons(points, polygons)
        for y in range(side):
            for x in range(side):
                u, v = (x + rng.random()) / side, (y + rng.random()) / side
                top = tree.ray_cast(Vector((u, v, len(tile))), down)
                if top[0] is None:
                    continue
                once += 1
                below = tree.ray_cast(Vector((u, v, top[0].z - 0.5)), down)
                if below[0] is not None:
                    names = " with ".join(sorted({tile[top[2]][0], tile[below[2]][0]}))
                    twice[names] = twice.get(names, 0) + 1
    return {"overlap": round(sum(twice.values()) / once, 4) if once else 0.0,
            "objects": ", ".join(sorted(twice, key=twice.get, reverse=True)[:4])}


def tile_paths(path: str, numbers: list[int]) -> list[str]:
    """The files of an image: one for each tile when the path holds a mark for the tile, as in skin.<UDIM>.png."""
    if "<UDIM>" not in path and "<UVTILE>" not in path:
        return [path]
    return [path.replace("<UDIM>", str(n)).replace("<UVTILE>", f"u{(n - 1001) % 10 + 1}_v{(n - 1001) // 10 + 1}") for n in numbers]


def image_info(image) -> dict:
    import os

    import bpy
    path, packed = image.filepath, bool(image.packed_file or len(image.packed_files))
    files = tile_paths(bpy.path.abspath(path, library=image.library), [t.number for t in image.tiles])
    return {"name": image.name_full, "packed": packed, "path": path, "found": all(map(os.path.exists, files)),
            "absolute": bool(path) and not path.startswith("//"),
            "unsaved": image.source == "GENERATED" and image.generated_type == "BLANK" and not packed}


def main() -> int:
    args = parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    report = collect(args.model)
    errors, warnings = judge(report, args.max_vertices, args.apart)
    hidden = sum(o["vertices"] for o in report["objects"] if o["hidden"])
    print(f"CHECK {report['model']}: {len(report['objects'])} meshes, {sum(o['vertices'] for o in report['objects'])} vertices"
          f" ({hidden} of them hidden), limit {args.max_vertices}")
    for name in sorted({c["a"] for c in report["cuts"]}):
        print(f"CUTS {name}: " + ", ".join(f"{c['b']} {c['pairs']}" for c in report["cuts"] if c["a"] == name))
    for line in errors:
        print("ERROR " + line)
    for line in warnings:
        print("WARNING " + line)
    print(f"RESULT {len(errors)} errors, {len(warnings)} warnings")
    if args.report:
        with open(args.report, "w", encoding="utf-8") as file:
            json.dump({**report, "errors": errors, "warnings": warnings}, file, ensure_ascii=False, indent=1)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        code = main()
    except Exception:   # Blender itself would print it and still end with 0
        traceback.print_exc()
        code = 2
    sys.exit(code)
