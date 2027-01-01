"""Count the faults of a character model that a render hides. Runs on the CPU and saves nothing.

    blender -b --factory-startup -P check_model.py -- MODEL.blend [--max-vertices 70000]
        [--apart "Face:Hair_*" ...] [--hide "Coat_*" ...] [--show "Outfit2_*" ...] [--json REPORT.json]

It reads every mesh, hidden ones included, with its modifiers as a render applies them. The limit is for the meshes without
the shell that draws their outline, since games draw that from the same points; its size is printed. It counts neither objects that
are no mesh, such as a curve, nor instances, and warns when the file has them. --apart names two objects, or patterns,
whose surfaces must not cut through each other; it can be given more than once. An ERROR has to be fixed. A WARNING can
be intended, for example layered hair, so look at the place it names. A CUTS line counts, per object, the pairs of faces
that cut through another object; name the pairs that must stay clear with --apart. Faces with a corner at the same place,
as at the border of two parts, are not compared, and faces that lie exactly on each other are not found. Within one object,
only cuts of a connected surface through itself are a warning: separate pieces, such as layered strands, lashes, or the laces
on a shoe, are built into each other on purpose, and --json counts them as "layered".

It also looks at the model from 16 directions, level and from above, and warns about a material that shows its back, as
the outer layer of a turned-down collar does when its faces still look inwards. A render does not tell: Blender turns the
shading of a back towards the camera, and many game shaders do not. It does not look from below, where every hem shows
its inside, so look at the soles of shoes yourself. It sees what a render shows; --hide and --show name objects, or
patterns, to leave out or to add for this alone, so that an outfit is also seen without its coat, in the shape that it
has then. A back that the
material leaves out or treats by itself is looked through, as with an outline. The exit code is 0 without an ERROR, 1
with one or when --hide or --show fits no object, and 2 when the check itself failed.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import math
import sys
import traceback
from collections.abc import Sequence

UV_SAMPLES = 512   # per side of the texture
UV_SPOT = 0.01   # side of the texture; what is smaller is one color
UV_OVERLAP = 0.005   # share of the used texture area that may be used twice
BACK_VIEWS = [(side, up) for up in (0, 35) for side in range(0, 360, 45)]   # degrees around the model and up
BACK_RAYS = 300   # along the diagonal of the model
BACK_SHARE = 0.003   # share of what a view shows that may be the back of one material: the insides of hems and cuffs stayed below, a turned-down collar that came out dark had 0.006
WARNED = (("self_cuts", "pairs of faces of one connected surface that cut through each other"),
          ("edges_with_3_faces", "edges that join three or more faces"), ("loose_vertices", "vertices without a face"),
          ("flat_faces", "faces without an area"), ("ngons", "faces with more than four sides"),
          ("scale", "scale is not applied"))
SHADING = {"BSDF": "lit by the scene", "SHADERTORGB": "toon steps made from the scene's light", "EMISSION": "painted light only"}


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="check_model.py")
    parser.add_argument("model")
    parser.add_argument("--max-vertices", type=int, default=70000)
    parser.add_argument("--apart", action="append", default=[], metavar="A:B", type=pair)
    parser.add_argument("--hide", action="append", default=[], metavar="PATTERN")
    parser.add_argument("--show", action="append", default=[], metavar="PATTERN")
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
    total = sum(o["vertices"] - o["shell"] for o in objects)
    if not objects:
        errors.append("the file holds no mesh")
    if total > max_vertices:
        largest = ", ".join(f"{o['name']} {o['vertices'] - o['shell']}" for o in sorted(objects, key=lambda o: o["shell"] - o["vertices"])[:3])
        errors.append(f"{total} vertices, {total - max_vertices} over the limit of {max_vertices}; largest: {largest}")
    for o in objects:
        if o["broken_uvs"]:
            errors.append(f"{o['name']}: {o['broken_uvs']} faces have UV coordinates that are not numbers")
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
    backs = sorted((b for b in report["backs"] if b["share"] > BACK_SHARE), key=lambda b: -b["share"])
    if backs:
        places = "; ".join(f"{b['name']} {b['share']:.1%} of the view from {b['side']}:{b['up']} near {b['at']}" for b in backs)
        warnings.append(f"materials that show their back, which a game may shade the wrong way round although a render looks right; turn the faces where it is the outside: {places}")
    for name in report["missing_libraries"]:
        errors.append(f"linked file not found, so its objects are missing: {name}")
    for what, found in (("not counted, since they are no mesh", report["not_meshes"]), ("draw instances, which are not counted", report["instancers"])):
        if found:
            warnings.append(f"{what}: " + ", ".join(f"{name} ({count} vertices)" for name, count in sorted(found.items())))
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


def chosen(names: list[str], rendered: set[str], hide: Sequence[str], show: Sequence[str]) -> set[str]:
    """What is looked at from outside: what a render shows, and what --show names, without what --hide names."""
    def fits(name: str, patterns: Sequence[str]) -> bool:
        return any(fnmatch.fnmatchcase(name, pattern) for pattern in patterns)
    wrong = [pattern for pattern in (*hide, *show) if not any(fits(name, [pattern]) for name in names)]
    if wrong:
        raise SystemExit(f"ERROR no object fits {', '.join(wrong)}")
    return {name for name in names if (name in rendered or fits(name, show)) and not fits(name, hide)}


def collect(path: str, hide: Sequence[str] = (), show: Sequence[str] = ()) -> dict:
    """Open the model in Blender and count."""
    import os

    import bpy
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(path))
    meshes, rendered = sorted((o for o in bpy.data.objects if o.type == "MESH"), key=lambda o: o.name_full), rendered_objects()
    show_like_a_render([o for o in bpy.data.objects if o.type == "MESH" or o.name_full in rendered])
    looked_at = chosen([o.name_full for o in meshes], rendered, hide, show)
    for obj in meshes:          # what lies under a garment has a shape key that follows this
        obj.hide_render = obj.name_full not in looked_at
        obj.id_data.update_tag()
    shells = count_shells(meshes)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    not_meshes, instancers = not_counted(depsgraph, rendered)
    materials = {s.material.name_full: s.material for o in meshes for s in o.material_slots if s.material}
    nodes = {name: used_nodes(m) for name, m in sorted(materials.items())}
    maps = {name: uv_maps(used) for name, used in nodes.items()}
    backless = {name for name, used in nodes.items() if leaves_out_backs(materials[name], used)}
    objects, trees, uv_faces, outside = [], {}, {}, ([], [], [])
    for obj in meshes:
        mesh = obj.evaluated_get(depsgraph).to_mesh()
        if obj.name_full in looked_at:
            add_surface(outside, obj, mesh, backless)
        info, trees[obj.name_full] = measure(obj, mesh)
        slots = {i: obj.material_slots[i].material.name_full for i in {p.material_index for p in mesh.polygons}
                 if i < len(obj.material_slots) and obj.material_slots[i].material}   # the materials that a face has
        lacking = [name for used in slots.values() for name, needed in maps[used].items() if needed and not uv_layer(mesh, name)]
        objects.append({**info, "shell": shells.get(obj.name_full, 0), "hidden": obj.name_full not in rendered, "lacks_uv": lacking[0] if lacking else None,
                        "broken_uvs": gather_uv(obj.name_full, mesh, slots, maps, uv_faces)})
    names = list(trees)
    cuts = []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            hits = crossing(trees[a], trees[b]) if trees[a] and trees[b] else []
            if hits:
                cuts.append({"a": a, "b": b, "pairs": len(hits), "at": trees[a][1][hits[0][0]]})
    kinds = {name: shading({n.type for n in used}) for name, used in nodes.items()}
    painted = {n.image for used in nodes.values() for n in used if n.type == "TEX_IMAGE" and n.image}
    return {
        "model": os.path.basename(path), "blender": bpy.app.version_string, "objects": objects, "cuts": cuts, "backs": measure_backs(*outside),
        "uv": [{"material": f"{name}, UV map {uv_map}" if uv_map else name, **overlap([face for face, _ in faces.values()]), **stacked(faces.values())}
               for (name, uv_map), faces in sorted(uv_faces.items())],
        "images": [image_info(i) for i in bpy.data.images if i.users and (i.source in {"FILE", "TILED"} or i in painted)],
        "shading": {kind: [n for n, k in kinds.items() if k == kind] for kind in SHADING},
        "not_meshes": not_meshes, "instancers": instancers,
        "missing_libraries": [lib.filepath for lib in bpy.data.libraries if lib.is_missing],
    }


def count_shells(meshes) -> dict[str, int]:
    """For each mesh, the vertices of the enlarged, turned copy that draws its outline."""
    import bpy
    outlines = [(o, m) for o in meshes for m in o.modifiers if m.type == "SOLIDIFY" and m.use_flip_normals and m.show_viewport]

    def count() -> dict[str, int]:
        depsgraph = bpy.context.evaluated_depsgraph_get()
        return {o.name_full: len(o.evaluated_get(depsgraph).data.vertices) for o, _ in outlines}
    full = count()
    for _, modifier in outlines:
        modifier.show_viewport = False
    bare = count()
    for _, modifier in outlines:
        modifier.show_viewport = True
    return {name: full[name] - bare[name] for name in full}


def show_like_a_render(objects) -> None:
    """Make the viewport, which is all that a script can measure, show the objects as a render does."""
    import bpy
    scene = bpy.context.scene
    everything = bpy.data.collections.new("check_model")   # Blender applies no modifier to what is off in the viewport
    scene.collection.children.link(everything)
    scene.render.simplify_subdivision = scene.render.simplify_subdivision_render
    for obj in objects:
        everything.objects.link(obj)
        obj.hide_viewport = False
        obj.hide_set(False)   # the H key hides an object from the viewport only
        for modifier in obj.modifiers:   # the viewport can show fewer steps than a render
            modifier.show_viewport = modifier.show_render
            for shown, final in (("levels", "render_levels"), ("steps", "render_steps")):
                if hasattr(modifier, final):
                    setattr(modifier, shown, getattr(modifier, final))


def not_counted(depsgraph, rendered: set[str]) -> tuple[dict, dict]:
    """The vertices that a render adds to those of the meshes: from other kinds of objects, and from instances."""
    not_meshes, instancers = {}, {}
    for instance in depsgraph.object_instances:
        obj, source = instance.object, (instance.parent or instance.object).original
        if source.name_full not in rendered or not (instance.is_instance or obj.type == "CURVES"):
            continue
        found = not_meshes if source.type in {"CURVE", "CURVES", "SURFACE", "FONT", "META"} else instancers
        count = len(obj.data.points if obj.type == "CURVES" else getattr(obj.data, "vertices", ()))
        if count:
            found[source.name_full] = found.get(source.name_full, 0) + count
    return not_meshes, instancers


def rendered_objects(layers=None) -> set[str]:
    """The names of the objects that show in a render: neither they nor all collections that hold them are off.

    render_views.py holds a copy, since each script has to run on its own.
    """
    import bpy
    if layers is None:
        layers = [view.layer_collection for view in bpy.context.scene.view_layers if view.use]
    found = set()
    for layer in layers:
        if not layer.exclude and not layer.collection.hide_render:
            found |= {o.name_full for o in layer.collection.objects if not o.hide_render} | rendered_objects(layer.children)
    return found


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
    piece = pieces(len(points), faces)
    every = [(a, b) for a, b in crossing(shape, shape) if a < b] if tree else []
    own = [(a, b) for a, b in every if piece[a] == piece[b]]
    scale = tuple(round(v, 3) for v in obj.matrix_world.to_scale())
    return {
        "name": obj.name_full, "vertices": len(points), "faces": len(faces),
        "loose_vertices": len(points) - len(in_face), "ngons": sum(len(f) > 4 for f in faces),
        "flat_faces": sum(p.area < 1e-12 for p in mesh.polygons), "edges_with_3_faces": sum(n > 2 for n in uses.values()),
        "self_cuts": len(own), "layered": len(every) - len(own), "self_cut_at": centre[own[0][0]] if own else None,
        "scale": scale if any(abs(v - 1) > 1e-3 for v in scale) else None,
    }, shape


def pieces(count: int, faces: Sequence[Sequence[int]]) -> list[int]:
    """For each face, a number that it shares with the faces it is connected to."""
    root = list(range(count))

    def find(i: int) -> int:
        while root[i] != i:
            root[i] = root[root[i]]
            i = root[i]
        return i
    for face in faces:
        for i in face[1:]:
            root[find(i)] = find(face[0])
    return [find(face[0]) for face in faces]


def crossing(first: tuple, second: tuple) -> list[tuple[int, int]]:
    """The pairs of faces that cut through each other, without those that have a corner at the same place."""
    return [(a, b) for a, b in first[0].overlap(second[0]) if not first[2][a] & second[2][b]]


def leaves_out_backs(material, used: list) -> bool:
    """Whether the material does not draw its back, or draws it in a way of its own, such as an outline made from an enlarged shell."""
    return material.use_backface_culling or any(n.type == "NEW_GEOMETRY" and n.outputs["Backfacing"].is_linked for n in used)


def add_surface(outside: tuple[list, list, list], obj, mesh, backless: set[str]) -> None:
    """Add the points of an object, its faces, and for each face its name and whether its back is looked through."""
    points, faces, marks = outside
    first, slots = len(points), [s.material.name_full if s.material else "" for s in obj.material_slots]
    points += [obj.matrix_world @ v.co for v in mesh.vertices]
    for polygon in mesh.polygons:
        corners = [first + v for v in polygon.vertices]
        faces.append(corners[::-1] if obj.matrix_world.is_negative else corners)   # a mirrored object keeps its outside
        material = slots[polygon.material_index] if polygon.material_index < len(slots) else ""
        marks.append((f"{obj.name_full}, {material}" if material else obj.name_full, material in backless))


def measure_backs(points: list, faces: list, marks: list) -> list[dict]:
    """For each material whose back shows, the view that shows most of it, as a share of all that this view shows."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    if not faces:
        return []
    # Two trees, since a shell can lie exactly on the skin, and a ray that starts again behind the shell would miss the skin.
    sorts = [[i for i, (_, through) in enumerate(marks) if through == wanted] for wanted in (False, True)]
    trees = [BVHTree.FromPolygons(points, [faces[i] for i in sort]) if sort else None for sort in sorts]
    box = [[pick(p[i] for p in points) for pick in (min, max)] for i in range(3)]
    middle, corners = Vector([sum(side) / 2 for side in box]), [Vector((x, y, z)) for x in box[0] for y in box[1] for z in box[2]]
    reach = max((corners[0] - middle).length, 1e-6)
    step, worst = 2 * reach / BACK_RAYS, {}
    for side, up in BACK_VIEWS:
        a, e = math.radians(side), math.radians(up)
        towards, right = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e))), Vector((math.cos(a), math.sin(a), 0))
        above, seen, found = right.cross(-towards), 0, {}
        columns, rows = (int(max((c - middle).dot(axis) for c in corners) / step) + 1 for axis in (right, above))
        for column in range(-columns, columns):
            for row in range(-rows, rows):
                start = middle + towards * reach * 1.01 + right * (column + .5) * step + above * (row + .5) * step
                solid, shell = (tree.ray_cast(start, -towards) if tree else (None,) * 4 for tree in trees)
                while shell[0] is not None and shell[1].dot(towards) < 0:
                    shell = trees[1].ray_cast(shell[0] - towards * reach * 1e-5, -towards)
                if solid[0] is None and shell[0] is None:
                    continue
                seen += 1
                if solid[0] is not None and solid[1].dot(towards) < 0 and (shell[0] is None or solid[3] < (shell[0] - start).length):
                    found.setdefault(marks[sorts[0][solid[2]]][0], []).append(solid[0])
        for name, places in found.items():
            if len(places) / seen > worst.get(name, {"share": 0})["share"]:
                worst[name] = {"name": name, "share": len(places) / seen, "side": side, "up": up, "at": tuple(round(c, 3) for c in places[len(places) // 2])}
    return list(worst.values())


def used_nodes(material) -> list:
    """The nodes that reach the output of a material, with those inside groups. Others do not change how it looks."""
    import bpy
    engines = ("CYCLES", "EEVEE") if bpy.context.scene.render.engine == "CYCLES" else ("EEVEE", "CYCLES")
    outputs = [material.node_tree.get_output_node(e) for e in engines] if material.node_tree else []
    out = next(filter(None, outputs), None)   # each engine also finds an output that is meant for all
    return upstream([link for socket in out.inputs for link in socket.links]) if out else []


def upstream(links: list) -> list:
    """The nodes that the links start from, directly or through other nodes, and in a group only what feeds the used outlet."""
    found, seen, waiting = [], set(), list(links)
    while waiting:
        link = waiting.pop()
        node, outlet = link.from_node, link.from_socket.identifier
        if link.is_muted or (node, outlet) in seen:
            continue
        seen.add((node, outlet))
        if node not in found:
            found.append(node)
        waiting += [before for socket in node.inputs for before in socket.links]
        if node.type == "GROUP" and node.node_tree:
            ends = [n for n in node.node_tree.nodes if n.type == "GROUP_OUTPUT" and n.is_active_output]
            waiting += [before for end in ends for socket in end.inputs if socket.identifier == outlet for before in socket.links]
    return found


def uv_maps(used: list) -> dict[str, bool]:
    """The UV maps that the image textures among the nodes read, "" for the active one, and whether a mesh has to have it.

    An Attribute node can name something else than a UV map, so what it names does not have to be one.
    """
    names = {}
    for node in used:
        if node.type != "TEX_IMAGE" or not node.image:
            continue
        links = [link for link in node.inputs["Vector"].links if not link.is_muted]
        if not links:
            names[""] = True
        before = upstream(links)
        if any(n.type == "GROUP_INPUT" for n in before):   # the coordinates come from outside the group
            before = used
        if any(n.type == "TEX_COORD" and n.outputs["UV"].is_linked for n in before):
            names[""] = True
        names.update({n.uv_map: True for n in before if n.type == "UVMAP"})
        for name in (n.attribute_name for n in before if n.type == "ATTRIBUTE"):
            names.setdefault(name, False)
    return names


def uv_layer(mesh, name: str):
    return mesh.uv_layers.get(name) if name else next((u for u in mesh.uv_layers if u.active_render), None)


def shading(kinds: set[str]) -> str:
    """The key of SHADING for the types of the nodes that a material uses, or "" when none of them gives light."""
    if "SHADERTORGB" in kinds:
        return "SHADERTORGB"
    if kinds & {"SUBSURFACE_SCATTERING", "EEVEE_SPECULAR"} or any(k.startswith("BSDF_") and k != "BSDF_TRANSPARENT" for k in kinds):
        return "BSDF"
    return "EMISSION" if "EMISSION" in kinds else ""


def gather_uv(owner: str, mesh, slots: dict[int, str], maps: dict[str, dict], uv_faces: dict) -> int:
    """Sort the UV outlines of the faces by material and UV map, since faces with one material share its textures.

    A mirrored half that shares its texture has the same outlines as the other half, so each outline is kept once,
    together with the objects of all faces that have it, and the connected piece of that object. Returns the number of
    faces whose UVs are not numbers.
    """
    broken, piece = set(), pieces(len(mesh.vertices), [p.vertices for p in mesh.polygons])
    for polygon in mesh.polygons:
        used = slots.get(polygon.material_index)
        for name in maps.get(used, ()):
            layer = uv_layer(mesh, name)
            if not layer:
                continue
            corners = [tuple(layer.data[i].uv) for i in polygon.loop_indices]
            if not all(math.isfinite(c) for corner in corners for c in corner):
                broken.add(polygon.index)
                continue
            outline = frozenset((round(u, 5), round(v, 5)) for u, v in corners)
            uv_faces.setdefault((used, name), {}).setdefault(outline, ((owner, corners), []))[1].append((owner, piece[polygon.index]))
    return len(broken)


def stacked(faces) -> dict:
    """The faces whose outline three or more faces of one connected piece share: more than a mirrored half explains.

    Separate pieces may share one picture, as lashes and buttons do, and a spot of a single color has no outline to speak of.
    """
    shared = []
    for (_, corners), owners in faces:
        if max(max(c[i] for c in corners) - min(c[i] for c in corners) for i in (0, 1)) > UV_SPOT:
            shared += [owner for owner in owners if owners.count(owner) > 2]
    shared = [name for name, _ in shared]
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
    side = max(8, int(UV_SAMPLES / math.sqrt(len(tiles) or 1)))   # a cloth that repeats its texture can fill thousands
    once, twice = 0, {}
    for tile in tiles:
        if len(tile) == 1:   # nothing to overlap with
            once += side * side * min(1, area(tile[0][1]))
            continue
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


def area(corners: list) -> float:
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(corners, corners[1:] + corners[:1]))) / 2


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
    report = collect(args.model, args.hide, args.show)
    errors, warnings = judge(report, args.max_vertices, args.apart)
    hidden = sum(o["vertices"] - o["shell"] for o in report["objects"] if o["hidden"])
    shell = sum(o["shell"] for o in report["objects"])
    print(f"CHECK {report['model']}: {len(report['objects'])} meshes, {sum(o['vertices'] for o in report['objects']) - shell} vertices"
          f" ({hidden} of them hidden), limit {args.max_vertices}" + (f"; the shells of outlines add {shell}" if shell else ""))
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
