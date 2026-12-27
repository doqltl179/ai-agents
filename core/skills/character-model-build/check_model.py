"""Count the faults of a character model that a render hides. Runs on the CPU and saves nothing.

    blender -b --factory-startup -P check_model.py -- MODEL.blend [--max-vertices 70000]
        [--apart "Face:Hair_*" ...] [--json REPORT.json]

It reads every mesh with its modifiers applied, hidden ones included, but not the copies a collection instance makes. --apart names two objects, or patterns,
whose surfaces must not cut through each other; it can be given more than once. An ERROR has to be fixed. A WARNING
can be intended, for example layered hair, so look at the place it names. A CUTS line counts, per object, the pairs of
faces that cut through another object; name the pairs that must stay clear with --apart. The exit code is 0 without an ERROR, 1 with one, and 2 when the check itself failed.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import sys
import traceback

UV_SAMPLES = 512   # per side of the texture
UV_OVERLAP = 0.005   # share of the used texture area that may be used twice
WARNED = (("self_cuts", "pairs of faces of one object that cut through each other"),
          ("edges_with_3_faces", "edges that join three or more faces"), ("loose_vertices", "vertices without a face"),
          ("flat_faces", "faces without an area"), ("ngons", "faces with more than four sides"),
          ("scaled", "scale is not applied"))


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
        if o["textured"] and not o["has_uv"]:
            errors.append(f"{o['name']}: has an image texture but no UV map")
    for key, what in WARNED:
        found = [f"{o['name']} {o[key]}" + (f" near {o['self_cut_at']}" if key == "self_cuts" else "") for o in objects if o[key]]
        if found:
            warnings.append(f"{what}: {', '.join(found)}")
    for left, right in apart:
        names = [o["name"] for o in objects]
        for pattern in (left, right):
            if not fnmatch.filter(names, pattern):
                errors.append(f"--apart {left}:{right}: no object fits {pattern!r}")
        for cut in matching(report["cuts"], left, right):
            errors.append(f"{cut['a']} and {cut['b']}: {cut['pairs']} pairs of faces cut through each other, near {cut['at']}")
    for uv in report["uv"]:
        if uv["overlap"] > UV_OVERLAP:
            warnings.append(f"material {uv['material']}: {uv['overlap']:.1%} of the used texture area lies under two faces that are not mirror copies, in {uv['objects']}")
    images = report["images"]
    for image in images:
        if not image["packed"] and not image["found"]:
            errors.append(f"image {image['name']}: neither packed nor found at {image['path']}")
    for what, found in (("not packed, so the model needs these image files beside it", [i for i in images if not i["packed"] and i["found"]]),
                        ("absolute image paths, which show a folder of this computer", [i for i in images if i["absolute"]])):
        if found:
            warnings.append(f"{what}: {', '.join(i['name'] for i in found)}")
    lit, unlit = report["lit_materials"], report["unlit_materials"]
    if lit and unlit:
        warnings.append(f"two shading styles in one model: lit {', '.join(lit)}; unlit {', '.join(unlit)}")
    return errors, warnings


def collect(path: str) -> dict:
    """Open the model in Blender and count."""
    import os

    import bpy
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(path))
    meshes, rendered = sorted((o for o in bpy.data.objects if o.type == "MESH"), key=lambda o: o.name), rendered_objects()
    everything = bpy.data.collections.new("check_model")   # Blender applies no modifier to what is off in the viewport
    bpy.context.scene.collection.children.link(everything)
    for obj in meshes:
        everything.objects.link(obj)
        obj.hide_viewport = False
    depsgraph = bpy.context.evaluated_depsgraph_get()
    objects, trees, uv_faces = [], {}, {}
    for obj in meshes:
        mesh = obj.evaluated_get(depsgraph).to_mesh()
        info, trees[obj.name] = measure(obj, mesh)
        objects.append({**info, "hidden": obj.name not in rendered})
        gather_uv(obj, mesh, uv_faces)
    names = list(trees)
    cuts = []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            hits = trees[a][0].overlap(trees[b][0]) if trees[a] and trees[b] else []
            if hits:
                cuts.append({"a": a, "b": b, "pairs": len(hits), "at": trees[a][1][hits[0][0]]})
    kinds = {s.material.name: shading(s.material) for o in bpy.data.objects if o.type == "MESH" for s in o.material_slots if s.material}
    return {
        "model": os.path.basename(path), "blender": bpy.app.version_string, "objects": objects, "cuts": cuts,
        "uv": [{"material": name, **overlap(list(faces.values()))} for name, faces in sorted(uv_faces.items())],
        "images": [image_info(i) for i in bpy.data.images if i.source in {"FILE", "TILED"} and i.users],
        "lit_materials": sorted(n for n, k in kinds.items() if k == "lit"),
        "unlit_materials": sorted(n for n, k in kinds.items() if k == "unlit"),
    }


def rendered_objects(layer=None) -> set[str]:
    """The names of the objects that show in a render: neither they nor all collections that hold them are off."""
    import bpy
    layer = layer or bpy.context.view_layer.layer_collection
    if layer.exclude or layer.collection.hide_render:
        return set()
    found = {o.name for o in layer.collection.objects if not o.hide_render}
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
    own = [(a, b) for a, b in tree.overlap(tree) if a < b and not set(faces[a]) & set(faces[b])] if tree else []
    return {
        "name": obj.name, "vertices": len(points), "faces": len(faces),
        "loose_vertices": len(points) - len(in_face), "ngons": sum(len(f) > 4 for f in faces),
        "flat_faces": sum(p.area < 1e-12 for p in mesh.polygons), "edges_with_3_faces": sum(n > 2 for n in uses.values()),
        "self_cuts": len(own), "self_cut_at": centre[own[0][0]] if own else None,
        "has_uv": bool(mesh.uv_layers), "scaled": sum(abs(s - 1) > 1e-4 for s in obj.scale),
        "textured": any(s.material and textures(s.material) for s in obj.material_slots),
    }, (tree, centre) if tree else None


def textures(material) -> list:
    return [n for n in nodes(material.node_tree) if n.type == "TEX_IMAGE" and n.image] if material.node_tree else []


def nodes(tree) -> list:
    """The nodes of a tree and of the groups in it."""
    found = []
    for node in tree.nodes:
        found.append(node)
        if node.type == "GROUP" and node.node_tree:
            found += nodes(node.node_tree)
    return found


def shading(material) -> str:
    """'lit' when the scene's lights change the material, 'unlit' when only its own nodes do, else ''."""
    if not material.node_tree:
        return ""
    kinds = {n.type for n in nodes(material.node_tree)}
    if any(k.startswith("BSDF_") and k != "BSDF_TRANSPARENT" for k in kinds):
        return "lit"
    return "unlit" if "EMISSION" in kinds else ""


def gather_uv(obj, mesh, uv_faces: dict) -> None:
    """Sort the UV outlines of the faces by material, since faces with one material share its textures.

    A mirrored half that shares its texture has the same outlines as the other half, and each outline is kept once.
    """
    layer = next((u for u in mesh.uv_layers if u.active_render), None)
    if layer is None:
        return
    for polygon in mesh.polygons:
        slot = obj.material_slots[polygon.material_index].material if polygon.material_index < len(obj.material_slots) else None
        if slot and textures(slot):
            corners = [tuple(layer.data[i].uv) for i in polygon.loop_indices]
            uv_faces.setdefault(slot.name, {}).setdefault(frozenset((round(u, 5), round(v, 5)) for u, v in corners), (obj.name, corners))


def overlap(faces: list[tuple[str, list]]) -> dict:
    """The share of the used texture area that lies under two faces or more, and the objects where that is most common."""
    import random

    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    points, polygons = [], []
    for height, (_, face) in enumerate(faces):   # one height per face, so that a ray meets them one after the other
        polygons.append(tuple(range(len(points), len(points) + len(face))))
        points += [Vector((u, v, height)) for u, v in face]
    tree, down, rng = BVHTree.FromPolygons(points, polygons), Vector((0, 0, -1)), random.Random(1)
    once, twice = 0, {}
    for y in range(UV_SAMPLES):
        for x in range(UV_SAMPLES):
            u, v = (x + rng.random()) / UV_SAMPLES, (y + rng.random()) / UV_SAMPLES
            top = tree.ray_cast(Vector((u, v, len(faces))), down)
            if top[0] is None:
                continue
            once += 1
            below = tree.ray_cast(Vector((u, v, top[0].z - 0.5)), down)
            if below[0] is not None:
                names = " with ".join(sorted({faces[top[2]][0], faces[below[2]][0]}))
                twice[names] = twice.get(names, 0) + 1
    return {"overlap": round(sum(twice.values()) / once, 4) if once else 0.0,
            "objects": ", ".join(sorted(twice, key=twice.get, reverse=True)[:4])}


def image_info(image) -> dict:
    import os

    import bpy
    path = image.filepath
    return {"name": image.name, "packed": bool(image.packed_file or len(image.packed_files)), "path": path,
            "found": os.path.exists(bpy.path.abspath(path)), "absolute": bool(path) and not path.startswith("//")}


def main() -> int:
    args = parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    report = collect(args.model)
    errors, warnings = judge(report, args.max_vertices, args.apart)
    if args.report:
        with open(args.report, "w", encoding="utf-8") as file:
            json.dump({**report, "errors": errors, "warnings": warnings}, file, ensure_ascii=False, indent=1)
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
    return 1 if errors else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        code = main()
    except Exception:   # Blender itself would print it and still end with 0
        traceback.print_exc()
        code = 2
    sys.exit(code)
