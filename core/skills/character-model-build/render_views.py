"""Render small views of a character model, one after the other, onto one picture. Saves nothing in the model.

    blender -b --factory-startup -P render_views.py -- MODEL.blend OUT.png [--frame X,Y,Z,HEIGHT]
        [--views 0,35,65,90,180,-65,0:20,0:-20] [--clay] [--hide "Hair_*" ...] [--show "Body_*" ...]
        [--size 420] [--samples 8] [--columns 4] [--cpu]

A view is AZIMUTH or AZIMUTH:ELEVATION in degrees. 0 looks at the front, which faces -Y; 90 looks at the character's
left side (+X). --frame gives the point to look at and the height the picture shows, in scene units; without it the
picture holds everything that is visible. Use the same --frame for two versions that are to be compared.
--clay shows the shape alone in gray, without textures. --cpu renders on the CPU, for a computer whose GPU is in use;
materials that work only in EEVEE, such as those with "Shader to RGB", then look wrong.
"""
from __future__ import annotations

import argparse
import math
import sys
import traceback

BACKGROUND = (0.84, 0.84, 0.85)
VIEWS = "0,35,65,90,180,-65,0:20,0:-20"


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="render_views.py")
    parser.add_argument("model")
    parser.add_argument("out")
    parser.add_argument("--frame", type=frame)
    parser.add_argument("--views", type=views, default=views(VIEWS))
    parser.add_argument("--clay", action="store_true")
    parser.add_argument("--hide", action="append", default=[], metavar="PATTERN")
    parser.add_argument("--show", action="append", default=[], metavar="PATTERN")
    parser.add_argument("--size", type=int, default=420)
    parser.add_argument("--samples", type=int, default=8)
    parser.add_argument("--columns", type=int, default=4)
    parser.add_argument("--cpu", action="store_true")
    return parser.parse_args(join_negative(argv))


def join_negative(argv: list[str]) -> list[str]:
    """Join '--views -35,0' to '--views=-35,0', since argparse takes a value that starts with '-' for an option."""
    out: list[str] = []
    for arg in argv:
        if out and out[-1] in {"--views", "--frame"}:
            out[-1] += "=" + arg
        else:
            out.append(arg)
    return out


def frame(text: str) -> tuple[float, ...]:
    values = tuple(float(v) for v in text.split(","))
    if len(values) != 4 or values[3] <= 0:
        raise argparse.ArgumentTypeError(f"{text!r} is not X,Y,Z,HEIGHT with a height above 0")
    return values


def views(text: str) -> list[tuple[float, float]]:
    found = []
    for part in text.split(","):
        azimuth, _, elevation = part.partition(":")
        found.append((float(azimuth), float(elevation or 0)))
        if abs(found[-1][1]) > 89:
            raise argparse.ArgumentTypeError(f"the elevation in {part!r} is steeper than 89 degrees")
    return found


def towards_camera(azimuth: float, elevation: float) -> tuple[float, float, float]:
    """The direction from the character to the camera."""
    a, e = math.radians(azimuth), math.radians(elevation)
    return math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)


def cell(index: int, count: int, columns: int) -> tuple[int, int]:
    """Column and row, counted from the bottom as Blender stores pictures, of a view on the sheet."""
    rows = -(-count // columns)
    return index % columns, rows - 1 - index // columns


def clay_material():
    """Gray that depends only on where a face points, so that the lights of the scene cannot hide a dent."""
    import bpy
    material = bpy.data.materials.new("views_clay")
    if material.node_tree is None:
        material.use_nodes = True
    tree = material.node_tree
    tree.nodes.clear()
    normal, dot = tree.nodes.new("ShaderNodeNewGeometry"), tree.nodes.new("ShaderNodeVectorMath")
    ramp, glow = tree.nodes.new("ShaderNodeMapRange"), tree.nodes.new("ShaderNodeEmission")
    dot.operation, dot.inputs[1].default_value = "DOT_PRODUCT", (-0.50, -0.62, 0.60)
    ramp.inputs["From Min"].default_value, ramp.inputs["To Min"].default_value, ramp.inputs["To Max"].default_value = -1, 0.03, 0.72
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(normal.outputs["Normal"], dot.inputs[0])
    tree.links.new(dot.outputs["Value"], ramp.inputs["Value"])
    tree.links.new(ramp.outputs["Result"], glow.inputs["Color"])
    tree.links.new(glow.outputs["Emission"], out.inputs["Surface"])
    return material


def prepare(args: argparse.Namespace) -> None:
    import fnmatch
    import os

    import bpy
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(args.model))
    scene = bpy.context.scene
    fits = lambda name, patterns: any(fnmatch.fnmatchcase(name, p) for p in patterns)
    shown = bpy.data.collections.new("render_views")   # so that an object shows although its collection is off
    scene.collection.children.link(shown)
    for obj in bpy.data.objects:
        if fits(obj.name, args.show):
            shown.objects.link(obj)
            obj.hide_render = False
    for obj in bpy.data.objects:
        if fits(obj.name, args.hide):
            obj.hide_render = True
    if args.clay:
        clay = clay_material()
        for obj in bpy.data.objects:
            if obj.type == "MESH":
                if not obj.data.materials:
                    obj.data.materials.append(clay)
                for slot in obj.material_slots:
                    slot.link, slot.material = "OBJECT", clay
        scene.view_settings.view_transform = "Standard"
    if args.cpu:
        scene.render.engine = "CYCLES"
        scene.cycles.device, scene.cycles.samples, scene.cycles.use_denoising = "CPU", args.samples, False
    elif scene.render.engine != "CYCLES":
        scene.eevee.taa_render_samples = args.samples
    else:
        scene.cycles.samples = args.samples
    render = scene.render
    render.resolution_x = render.resolution_y = args.size
    render.resolution_percentage, render.film_transparent, render.use_compositing = 100, True, False
    render.image_settings.file_format, render.image_settings.color_mode = "PNG", "RGBA"


def rendered_objects(layer=None) -> set[str]:
    """The names of the objects that show in a render: neither they nor all collections that hold them are off."""
    import bpy
    layer = layer or bpy.context.view_layer.layer_collection
    if layer.exclude or layer.collection.hide_render:
        return set()
    found = {o.name for o in layer.collection.objects if not o.hide_render}
    return found.union(*(rendered_objects(child) for child in layer.children))


def visible_box() -> tuple[float, ...]:
    """The middle of everything that renders, and the height that shows all of it from any side."""
    import bpy
    from mathutils import Vector
    bpy.context.view_layer.update()
    meshes = [o for o in map(bpy.data.objects.get, sorted(rendered_objects())) if o.type == "MESH"]
    corners = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
    if not corners:
        raise SystemExit("ERROR nothing in the model renders")
    low, high = ([pick(c[i] for c in corners) for i in range(3)] for pick in (min, max))
    size = [h - l for l, h in zip(low, high)]
    return *((l + h) / 2 for l, h in zip(low, high)), 1.08 * max(size[2], math.hypot(size[0], size[1]))


def render_all(args: argparse.Namespace) -> None:
    import os
    import tempfile

    import bpy
    import numpy as np
    from mathutils import Vector
    prepare(args)
    x, y, z, height = args.frame or visible_box()
    scene, data = bpy.context.scene, bpy.data.cameras.new("views")
    camera = bpy.data.objects.new("views", data)
    scene.collection.objects.link(camera)
    scene.camera, data.lens = camera, 85
    distance = height / (2 * math.tan(data.angle / 2))
    data.clip_start, data.clip_end = distance / 100, distance * 10
    count, rows = len(args.views), -(-len(args.views) // args.columns)
    columns = min(args.columns, count)
    sheet = np.ones((rows * args.size, columns * args.size, 4), "f4")
    sheet[..., :3] = BACKGROUND
    with tempfile.TemporaryDirectory() as folder:
        for index, (azimuth, elevation) in enumerate(args.views):
            towards = Vector(towards_camera(azimuth, elevation))
            camera.location = Vector((x, y, z)) + towards * distance
            camera.rotation_euler = towards.to_track_quat("Z", "Y").to_euler()
            scene.render.filepath = os.path.join(folder, f"{index}.png")
            bpy.ops.render.render(write_still=True)
            picture = bpy.data.images.load(scene.render.filepath)
            pixels = np.empty(args.size * args.size * 4, "f4")
            picture.pixels.foreach_get(pixels)
            bpy.data.images.remove(picture)
            pixels = pixels.reshape(args.size, args.size, 4)
            column, row = cell(index, count, columns)
            part = sheet[row * args.size:(row + 1) * args.size, column * args.size:(column + 1) * args.size]
            part[..., :3] += (pixels[..., :3] - part[..., :3]) * pixels[..., 3:]
    result = bpy.data.images.new("sheet", columns * args.size, rows * args.size, alpha=False)
    result.pixels.foreach_set(sheet.ravel())
    result.filepath_raw, result.file_format = os.path.abspath(args.out), "PNG"
    result.save()
    print(f"VIEWS {count} views, frame {x:.3f},{y:.3f},{z:.3f},{height:.3f} -> {args.out}")


def main() -> int:
    render_all(parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        code = main()
    except Exception:   # Blender itself would print it and still end with 0
        traceback.print_exc()
        code = 2
    sys.exit(code)
