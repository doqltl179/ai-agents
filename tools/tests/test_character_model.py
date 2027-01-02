"""Tests for the parts of the skill character-model-build that run without Blender."""
from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import json
import math
import re
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[2] / "core" / "skills" / "character-model-build"


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, FOLDER / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


check_model, compare_proportions, render_views = load("check_model"), load("compare_proportions"), load("render_views")
samples, stage, check_follow = load("samples"), load("stage"), load("check_follow")
NUMPY = importlib.util.find_spec("numpy") is not None


def measuring(name: str):
    """One of the scripts that measure a base. They need numpy and import each other by name."""
    if str(FOLDER) not in sys.path:
        sys.path.insert(0, str(FOLDER))
    return importlib.import_module(name)


def mesh(name: str, **changes) -> dict:
    return {"name": name, "vertices": 100, "faces": 90, "hidden": False, "loose_vertices": 0, "ngons": 0, "flat_faces": 0,
            "edges_with_3_faces": 0, "self_cuts": 0, "self_cut_at": None, "lacks_uv": None, "broken_uvs": 0, "scale": None, "shell": 0, **changes}


def report(*objects: dict, **changes) -> dict:
    return {"model": "a.blend", "objects": list(objects) or [mesh("Head")], "cuts": [], "backs": [], "uv": [], "images": [], "shading": {},
            "not_meshes": {}, "instancers": {}, "missing_libraries": [], **changes}


class CheckModelTest(unittest.TestCase):
    def judge(self, found: dict, limit: int = 1000, apart: tuple = ()) -> tuple[list[str], list[str]]:
        return check_model.judge(found, limit, list(apart))

    def test_a_clean_model_has_no_findings(self) -> None:
        self.assertEqual(self.judge(report()), ([], []))

    def test_an_empty_file_is_an_error(self) -> None:
        errors, _ = self.judge({**report(), "objects": []})
        self.assertEqual(errors, ["the file holds no mesh"])

    def test_the_limit_counts_all_objects_and_allows_the_exact_number(self) -> None:
        found = report(mesh("Head", vertices=600), mesh("Hair", vertices=400))
        self.assertEqual(self.judge(found, 1000), ([], []))
        errors, _ = self.judge(found, 999)
        self.assertEqual(errors, ["1000 vertices, 1 over the limit of 999; largest: Head 600, Hair 400"])

    def test_hidden_objects_count_towards_the_limit(self) -> None:
        errors, _ = self.judge(report(mesh("Head", vertices=600), mesh("Body", vertices=600, hidden=True)), 1000)
        self.assertEqual(len(errors), 1)

    def test_a_texture_without_uvs_is_an_error(self) -> None:
        self.assertEqual(self.judge(report(mesh("Head", lacks_uv="")))[0], ["Head: has an image texture but no UV map"])
        self.assertEqual(self.judge(report(mesh("Head", lacks_uv="Tint")))[0], ["Head: has an image texture but no UV map named Tint"])

    def test_uvs_that_are_no_numbers_are_an_error(self) -> None:
        self.assertEqual(self.judge(report(mesh("Head", broken_uvs=3)))[0], ["Head: 3 faces have UV coordinates that are not numbers"])
        layer = SimpleNamespace(data=[SimpleNamespace(uv=uv) for uv in ((0, 0), (1, 0), (math.nan, 1), (0, 0), (1, 0), (1, 1))])
        faces = [SimpleNamespace(index=i, material_index=0, loop_indices=range(3 * i, 3 * i + 3), vertices=range(3 * i, 3 * i + 3)) for i in range(2)]
        found: dict = {}
        head = SimpleNamespace(vertices=range(6), polygons=faces, uv_layers={"Main": layer})
        self.assertEqual(check_model.gather_uv("Head", head, {0: "Skin"}, {"Skin": {"Main": True}}, found), 1)
        self.assertEqual([[name for name, _ in owners] for _, owners in found["Skin", "Main"].values()], [["Head"]])

    def test_what_was_not_counted_is_named(self) -> None:
        errors, warnings = self.judge(report(not_meshes={"Strand": 12}, instancers={"Beads": 40}, missing_libraries=["//props.blend"]))
        self.assertEqual(errors, ["linked file not found, so its objects are missing: //props.blend"])
        self.assertEqual(warnings, ["not counted, since they are no mesh: Strand (12 vertices)", "draw instances, which are not counted: Beads (40 vertices)"])

    def test_mesh_faults_are_grouped_by_kind(self) -> None:
        _, warnings = self.judge(report(mesh("Head", ngons=2), mesh("Hair", ngons=3, self_cuts=4, self_cut_at=(0, 1, 2))))
        self.assertEqual(warnings, ["pairs of faces of one connected surface that cut through each other: Hair 4 near (0, 1, 2)",
                                    "faces with more than four sides: Head 2, Hair 3"])

    def test_apart_reports_cuts_in_either_order_and_only_for_its_pair(self) -> None:
        cuts = [{"a": "Hair_Bangs", "b": "Lashes", "pairs": 3, "at": (0, 0, 1)}, {"a": "Hair_Bangs", "b": "Hair_Back", "pairs": 9, "at": (0, 0, 2)}]
        found = report(mesh("Hair_Bangs"), mesh("Hair_Back"), mesh("Lashes"), cuts=cuts)
        expected = ["Hair_Bangs and Lashes: 3 pairs of faces cut through each other, near (0, 0, 1)"]
        for apart in (("Lashes", "Hair_*"), ("Hair_*", "Lashes")):
            with self.subTest(apart=apart):
                self.assertEqual(self.judge(found, apart=(apart,)), (expected, []))
        self.assertEqual(self.judge(found), ([], []))

    def test_apart_that_fits_no_object_is_an_error(self) -> None:
        errors, _ = self.judge(report(), apart=(("Head", "Hiar"),))
        self.assertEqual(errors, ["--apart Head:Hiar: no object fits 'Hiar'"])

    def test_apart_that_compares_an_object_with_itself_is_an_error(self) -> None:
        errors, _ = self.judge(report(), apart=(("Head", "He*"),))
        self.assertEqual(errors, ["--apart Head:He*: both fit only one and the same object"])
        self.assertEqual(self.judge(report(mesh("Hair_A"), mesh("Hair_B")), apart=(("Hair_*", "Hair_*"),)), ([], []))

    def test_images(self) -> None:
        def image(**changes) -> dict:
            return {"name": "Skin", "packed": False, "found": True, "absolute": False, "path": "//Skin.png", "unsaved": False, **changes}
        cases = ((image(packed=True), 0, 0), (image(), 0, 1), (image(found=False), 1, 0),
                 (image(packed=True, found=False), 0, 0), (image(absolute=True), 0, 2), (image(unsaved=True), 1, 0))
        for case, errors, warnings in cases:
            with self.subTest(case=case):
                self.assertEqual([len(x) for x in self.judge(report(images=[case]))], [errors, warnings])
        self.assertEqual(self.judge(report(images=[image(), image(name="Hair")]))[1],
                         ["not packed, so the model needs these image files beside it: Skin, Hair"])

    def test_the_shell_of_an_outline_does_not_count(self) -> None:
        self.assertEqual(self.judge(report(mesh("Head", vertices=1500, shell=700)))[0], [])
        errors, _ = self.judge(report(mesh("Head", vertices=2500, shell=700)))
        self.assertIn("1800", errors[0])

    def test_uv_overlap_is_a_warning_above_the_limit(self) -> None:
        def uv(share: float) -> dict:
            return {"material": "Skin", "overlap": share, "objects": "Hand", "stacked": 0, "stacked_in": ""}
        self.assertEqual(self.judge(report(uv=[uv(0.005)])), ([], []))
        errors, warnings = self.judge(report(uv=[uv(0.0051), uv(0.25)]))
        self.assertEqual((errors, len(warnings)), ([], 2))
        self.assertRegex(warnings[1], "^material Skin: 25.0% .* in Hand$")

    def test_faces_that_lie_on_each_other_in_the_texture(self) -> None:
        face = [(0, 0), (1, 0), (1, 1)]
        faces = [(("Reset", face), [("Reset", 0)] * 3 + [("Hat", 5)] * 4), (("Half", face), [("Half", 0)] * 2)]   # two are a mirrored half
        self.assertEqual(check_model.stacked(faces), {"stacked": 7, "stacked_in": "Hat, Reset"})
        found = report(uv=[{"material": "Skin", "overlap": 0, "objects": "", "stacked": 7, "stacked_in": "Hat, Reset"}])
        self.assertRegex(self.judge(found)[1][0], "^material Skin: 7 faces have the same place on the texture .* in Hat, Reset$")
        self.assertEqual(check_model.stacked([(("Third", face), [("Third", 0)] * 3)])["stacked"], 3)

    def test_pieces_that_share_a_picture_or_a_single_color_are_no_fault(self) -> None:
        face = [(0, 0), (1, 0), (1, 1)]
        lashes = [(("Lashes", face), [("Lashes", i) for i in range(9)])]
        spot = [(("Cap", [(c * 0.005, d * 0.005) for c, d in face]), [("Cap", 0)] * 9)]
        self.assertEqual([check_model.stacked(faces)["stacked"] for faces in (lashes, spot)], [0, 0])

    def test_faces_that_share_a_point_are_one_piece(self) -> None:
        first, second, third, last = check_model.pieces(9, [(0, 1, 2), (4, 5, 6), (2, 3, 7), (8, 6, 4)])
        self.assertEqual((first, second), (third, last))
        self.assertNotEqual(first, second)

    def test_the_area_of_a_face(self) -> None:
        for corners in ([(0, 0), (0.5, 0), (0.5, 0.5), (0, 0.5)], [(0, 0.5), (0.5, 0.5), (0.5, 0), (0, 0)]):
            self.assertAlmostEqual(check_model.area(corners), 0.25)

    def test_faces_with_a_corner_at_the_same_place_are_no_cut(self) -> None:
        tree = SimpleNamespace(overlap=lambda other: [(0, 0), (0, 1)])
        first, second = (tree, [], [{(0, 0, 0), (1, 0, 0)}]), (tree, [], [{(1, 0, 0), (2, 0, 0)}, {(3, 0, 0)}])
        self.assertEqual(check_model.crossing(first, second), [(0, 1)])

    def test_faces_are_compared_inside_their_own_tile(self) -> None:
        tiles = check_model.by_tile([("A", [(0.1, 0.1), (0.4, 0.1), (0.4, 0.4)]), ("B", [(1.25, 0.25), (1.5, 0.25), (1.5, 0.5)]),
                                     ("C", [(1.5, -0.5), (1.75, -0.5), (1.75, -0.25)])])
        self.assertEqual([[name for name, _ in tile] for tile in tiles], [["A"], ["B"], ["C"]])
        self.assertEqual([tiles[1][0][1], tiles[2][0][1]], [[(0.25, 0.25), (0.5, 0.25), (0.5, 0.5)], [(0.5, 0.5), (0.75, 0.5), (0.75, 0.75)]])

    def test_each_tile_of_an_image_has_a_file(self) -> None:
        self.assertEqual(check_model.tile_paths("skin.png", [1001]), ["skin.png"])
        self.assertEqual(check_model.tile_paths("skin.<UDIM>.png", [1001, 1012]), ["skin.1001.png", "skin.1012.png"])
        self.assertEqual(check_model.tile_paths("skin.<UVTILE>.png", [1001, 1012]), ["skin.u1_v1.png", "skin.u2_v2.png"])

    def test_shading_styles(self) -> None:
        for kinds, expected in (({"EMISSION", "TEX_IMAGE"}, "EMISSION"), ({"BSDF_PRINCIPLED"}, "BSDF"), ({"SUBSURFACE_SCATTERING"}, "BSDF"), ({"TEX_IMAGE"}, ""),
                                ({"BSDF_DIFFUSE", "SHADERTORGB", "EMISSION"}, "SHADERTORGB"), ({"EMISSION", "BSDF_TRANSPARENT"}, "EMISSION")):
            with self.subTest(kinds=kinds):
                self.assertEqual(check_model.shading(kinds), expected)
        self.assertEqual(self.judge(report(shading={"BSDF": ["Wool"], "EMISSION": []})), ([], []))
        _, warnings = self.judge(report(shading={"BSDF": ["Wool"], "SHADERTORGB": ["Skin"], "EMISSION": []}))
        self.assertEqual(warnings, ["more than one shading style in one model: lit by the scene: Wool; toon steps made from the scene's light: Skin"])

    def test_backs_that_show_are_a_warning_with_the_largest_first(self) -> None:
        def back(name: str, share: float) -> dict:
            return {"name": name, "share": share, "side": 45, "up": 35, "at": (0, 0, 1)}
        limit = check_model.BACK_SHARE
        self.assertEqual(self.judge(report(backs=[back("Trousers, Wool", limit)])), ([], []))
        errors, warnings = self.judge(report(backs=[back("Trousers, Wool", limit), back("Cuff, Knit", 2 * limit), back("Top, Knit", .02)]))
        self.assertEqual((errors, len(warnings)), ([], 1))
        self.assertRegex(warnings[0], r"^materials that show their back.*: Top, Knit 2\.0% of the view from 45:35 near \(0, 0, 1\); Cuff, Knit [^;]*$")

    def test_what_is_looked_at_from_outside(self) -> None:
        names, rendered = ["Body", "Coat_Wool", "Coat_Trim", "Outfit2_Top"], {"Body", "Coat_Wool", "Coat_Trim"}
        for hide, show, expected in (([], [], rendered), (["Coat_*"], ["Outfit2_*"], {"Body", "Outfit2_Top"}), (["Coat_*"], ["Coat_Trim"], {"Body"})):
            with self.subTest(hide=hide, show=show):
                self.assertEqual(check_model.chosen(names, rendered, hide, show), expected)
        for wrong in ("Hat*", "coat_*"):   # a name in the wrong letter case would hide nothing and say nothing
            with self.subTest(wrong=wrong), self.assertRaisesRegex(SystemExit, "no object fits"):
                check_model.chosen(names, rendered, [wrong], [])

    def test_materials_whose_back_is_looked_through(self) -> None:
        def geometry(linked: bool) -> SimpleNamespace:
            return SimpleNamespace(type="NEW_GEOMETRY", outputs={"Backfacing": SimpleNamespace(is_linked=linked)})
        for culled, used, expected in ((True, [], True), (False, [geometry(True)], True), (False, [geometry(False), SimpleNamespace(type="EMISSION")], False)):
            with self.subTest(culled=culled, expected=expected):
                self.assertEqual(check_model.leaves_out_backs(SimpleNamespace(use_backface_culling=culled), used), expected)

    def test_a_failure_of_the_script_itself_ends_with_2(self) -> None:
        for script in (check_model, compare_proportions, render_views):
            for effect, code in (([1], 1), (ValueError("broken"), 2)):
                with self.subTest(script=script.__name__, code=code), mock.patch.object(script, "main", side_effect=effect), \
                        contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(script.run(), code)

    def test_the_exit_code_and_the_report_file_follow_the_errors(self) -> None:
        for limit, code in ((100, 0), (99, 1)):
            with self.subTest(limit=limit), tempfile.TemporaryDirectory() as folder:
                out = Path(folder) / "report.json"
                argv = ["blender", "--", "a.blend", "--max-vertices", str(limit), "--json", str(out)]
                with mock.patch.object(check_model, "collect", return_value=report()), mock.patch.object(check_model.sys, "argv", argv), \
                        contextlib.redirect_stdout(io.StringIO()) as printed:
                    self.assertEqual(check_model.main(), code)
                self.assertIn(f"RESULT {code} errors, 0 warnings", printed.getvalue())
                self.assertEqual(len(json.loads(out.read_text(encoding="utf-8"))["errors"]), code)

    def test_arguments(self) -> None:
        args = check_model.parse_args(["a.blend", "--apart", "A:B", "--apart", "C:D_*"])
        self.assertEqual((args.model, args.max_vertices, args.apart, args.hide, args.show), ("a.blend", 70000, [("A", "B"), ("C", "D_*")], [], []))
        args = check_model.parse_args(["a.blend", "--hide", "Coat", "--hide", "Hat", "--show", "Outfit2_*"])
        self.assertEqual((args.hide, args.show), (["Coat", "Hat"], ["Outfit2_*"]))
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            check_model.parse_args(["a.blend", "--apart", "A"])


class Node:
    """A shader node with named inputs, each fed by nodes or by (node, outlet, muted)."""

    def __init__(self, kind: str, inputs: dict | None = None, **changes) -> None:
        self.type, self.inputs = kind, Sockets()
        for name, sources in (inputs or {}).items():
            links = []
            for source in sources:
                node, outlet, muted = source if isinstance(source, tuple) else (source, "Out", False)
                links.append(SimpleNamespace(from_node=node, from_socket=SimpleNamespace(identifier=outlet), is_muted=muted))
            self.inputs[name] = SimpleNamespace(identifier=name, links=links)
        vars(self).update(changes)


class Sockets(dict):
    """Blender's collections give the values, not the names, when a loop goes through them."""

    def __iter__(self):
        return iter(self.values())


def texture(*vector) -> Node:
    return Node("TEX_IMAGE", {"Vector": vector}, image="Skin")


class ShaderNodesTest(unittest.TestCase):
    def reached(self, *sources) -> list[str]:
        return [node.type for node in check_model.upstream(Node("OUT", {"Surface": sources}).inputs["Surface"].links)]

    def test_a_muted_link_leads_nowhere(self) -> None:
        paint = Node("EMISSION", {"Color": [(texture(), "Out", True)]})
        self.assertEqual(self.reached(paint), ["EMISSION"])
        self.assertEqual(self.reached((paint, "Out", True)), [])

    def test_a_group_gives_only_what_feeds_the_used_outlet(self) -> None:
        end = Node("GROUP_OUTPUT", {"Paint": [Node("EMISSION")], "Lit": [Node("BSDF_PRINCIPLED")]}, is_active_output=True)
        old = Node("GROUP_OUTPUT", {"Paint": [Node("BSDF_GLOSSY")]}, is_active_output=False)
        group = Node("GROUP", {"Tint": [Node("RGB")]}, node_tree=SimpleNamespace(nodes=[old, end]))
        self.assertCountEqual(self.reached((group, "Paint", False)), ["GROUP", "RGB", "EMISSION"])
        self.assertCountEqual(self.reached((group, "Paint", False), (group, "Lit", False)), ["GROUP", "RGB", "EMISSION", "BSDF_PRINCIPLED"])

    def test_the_uv_maps_that_a_texture_reads(self) -> None:
        coordinates = Node("TEX_COORD", outputs={"UV": SimpleNamespace(is_linked=True)})
        objects = Node("TEX_COORD", outputs={"UV": SimpleNamespace(is_linked=False)})
        main, detail = Node("UVMAP", uv_map="Main"), Node("UVMAP", uv_map="Detail")
        for vector, expected in (([], {"": True}), ([coordinates], {"": True}), ([objects], {}), ([main], {"Main": True}),
                                 ([(main, "Out", True)], {"": True}), ([Node("MAPPING", {"Vector": [detail]})], {"Detail": True}),
                                 ([Node("ATTRIBUTE", attribute_name="Main")], {"Main": False})):
            with self.subTest(vector=[getattr(v, "type", v) for v in vector]):
                self.assertEqual(check_model.uv_maps([texture(*vector)]), expected)
        self.assertEqual(check_model.uv_maps([texture(main), texture(detail)]), {"Main": True, "Detail": True})
        self.assertEqual(check_model.uv_maps([texture(Node("GROUP_INPUT")), main]), {"Main": True})   # from outside the group
        self.assertEqual(check_model.uv_maps([Node("TEX_IMAGE", {"Vector": []}, image=None)]), {})

    def test_each_uv_map_of_a_material_is_collected(self) -> None:
        def layer(size: float) -> SimpleNamespace:
            return SimpleNamespace(data=[SimpleNamespace(uv=uv) for uv in ((0, 0), (size, 0), (size, size))])
        found: dict = {}
        body = SimpleNamespace(vertices=range(3), polygons=[SimpleNamespace(index=0, material_index=0, loop_indices=range(3), vertices=range(3))],
                               uv_layers={"Main": layer(1), "Detail": layer(2)})
        check_model.gather_uv("Body", body, {0: "Skin"}, {"Skin": {"Detail": True, "Main": True, "Color": False}}, found)
        self.assertEqual(sorted(found), [("Skin", "Detail"), ("Skin", "Main")])


BONES = {"Hips": (0, 0, .9), "UpperLeg.L": (.08, 0, .9), "UpperLeg.R": (-.08, 0, .9), "LowerLeg.L": (.075, 0, .5), "LowerLeg.R": (-.075, 0, .5),
         "Foot.L": (.07, 0, .1), "Foot.R": (-.07, 0, .1), "Neck": (0, 0, 1.36), "Head": (0, 0, 1.42), "UpperArm.L": (.1, 0, 1.3), "UpperArm.R": (-.1, 0, 1.3),
         "LowerArm.L": (.3, 0, 1.1), "LowerArm.R": (-.3, 0, 1.1), "Hand.L": (.5, 0, .9), "Hand.R": (-.5, 0, .9)}


def box(part: str, half: float, low: float, high: float, x: float = 0., depth: float = .05) -> list[tuple]:
    """The upright edges of a box around (x, 0): (part, start, end), along its side walls and in the middle of its front."""
    levels = [low + (high - low) * i / 20 for i in range(21)]
    walls = [(x + side * half, depth * (i / 5 - 1)) for side in (1, -1) for i in range(11)]
    return [(part, (*at, a), (*at, b)) for at in [*walls, (x, -depth)] for a, b in zip(levels, levels[1:])]


def figure(**changes) -> dict:
    """A figure of boxes, 1.6 high: legs, a waist, hips, a neck, and a head whose chin is at 1.4."""
    size = {"waist": .09, "hips": .16, "thigh": .07, "neck": .04, "head": .08, "ear": .02, **changes}
    lines = [*box("leg", size["thigh"], 0, .85, x=.08), *box("other leg", size["thigh"], 0, .85, x=-.08), *box("body", size["hips"], .8, .98),
             *box("body", size["waist"], .98, 1.18), *box("body", .12, 1.18, 1.32), *box("neck", size["neck"], 1.32, 1.4), *box("head", size["head"], 1.4, 1.6, depth=.1),
             *box("head", size["head"] + size["ear"], 1.48, 1.52, depth=.01)]
    points, edges, parts = [], [], []
    for part, start, end in lines:
        edges.append((len(points), len(points) + 1))
        points += [start, end]
        parts += [part, part]
    joints = {joint: BONES[names[0]] for joint, names in compare_proportions.find_joints(BONES, {}).items()}
    return {"points": points, "edges": edges, "parts": parts, "joints": joints}


class CompareProportionsTest(unittest.TestCase):
    def found(self, **changes) -> dict[str, float]:
        return {"height": 1.6, "shoulder joints": .2, "heads": 6.7, "chin to shoulder joints / height": .056, "skull, width / height": .77,
                "iris, degrees outwards": 13., "neck": .44, "upper sleeve": .5, "waist": .94, "widest below the waist": 1.8, "thigh": .77, **changes}

    def small(self, **changes) -> dict[str, float]:
        """An approved figure of two heads."""
        return self.found(**{"height": 1.02, "shoulder joints": .126, "heads": 2.2, "chin to shoulder joints / height": .053, "skull, width / height": .87,
                             "iris, degrees outwards": 17., "neck": .48, "waist": 1.04, **changes})

    def judge(self, dressed: bool = True, **changes) -> list[str]:
        return compare_proportions.judge(self.found(), self.small(**changes), dressed)

    def test_an_approved_variant_has_no_warning(self) -> None:
        self.assertEqual(self.judge(), [])
        self.assertEqual(compare_proportions.judge(self.found(), self.found()), [])

    def test_each_fault_has_a_warning_of_its_own(self) -> None:
        for name, value, text in (("shoulder joints", .19, "pressed flat"), ("chin to shoulder joints / height", .085, "the neck looks long"),
                                  ("chin to shoulder joints / height", .041, "the neck looks short, or the shoulders raised"), ("neck", .6, "thick neck"),
                                  ("iris, degrees outwards", 34., "the eyes bulge or look apart"), ("skull, width / height", .8, "the skull is long like an egg"),
                                  ("upper sleeve", .6, "another outline than the original: upper sleeve"), ("waist", .82, "another outline than the original: waist"),
                                  ("widest below the waist", 1.52, "another outline than the original: widest below the waist"),
                                  ("thigh", .65, "another outline than the original: thigh")):
            with self.subTest(name=name, value=value):
                warnings = self.judge(**{name: value})
                self.assertEqual(len(warnings), 1, warnings)
                self.assertTrue(warnings[0].startswith(text), warnings[0])

    def test_the_outline_of_an_undressed_variant_is_not_judged(self) -> None:
        self.assertEqual(self.judge(False, waist=.5, thigh=.5), [])
        self.assertEqual(len(self.judge(False, neck=.6)), 1)

    def test_an_adult_skull_may_be_narrow_and_a_missing_measure_is_not_judged(self) -> None:
        self.assertEqual(compare_proportions.judge(self.found(), self.found(height=1.7)), [])
        small = self.small()
        del small["skull, width / height"], small["iris, degrees outwards"]
        self.assertEqual(compare_proportions.judge(self.found(), small), [])

    def test_the_bones_are_found_by_common_names(self) -> None:
        for names in ({"UpperArm.L": "mixamorig:LeftArm", "UpperArm.R": "mixamorig:RightArm", "LowerArm.L": "mixamorig:LeftForeArm", "LowerArm.R": "mixamorig:RightForeArm",
                       "UpperLeg.L": "mixamorig:LeftUpLeg", "UpperLeg.R": "mixamorig:RightUpLeg", "LowerLeg.L": "mixamorig:LeftLeg", "LowerLeg.R": "mixamorig:RightLeg"},
                      {"UpperLeg.L": "thigh_l", "UpperLeg.R": "thigh_r", "LowerLeg.L": "shin_l", "LowerLeg.R": "shin_r"}, {}):
            with self.subTest(names=names):
                joints = compare_proportions.find_joints({names.get(n, n): at for n, at in BONES.items()}, {})
                self.assertEqual({j: joints[j] for j in ("hip", "knee", "shoulder")},
                                 {j: [names.get(f"{n}.{s}", f"{n}.{s}") for s in "LR"] for j, n in (("hip", "UpperLeg"), ("knee", "LowerLeg"), ("shoulder", "UpperArm"))})
                self.assertNotIn("eye", joints)

    def test_a_named_bone_gets_its_mirrored_partner(self) -> None:
        bones = {("Odd1" if n == "Foot.L" else "Odd2" if n == "Foot.R" else n): at for n, at in BONES.items()}
        with self.assertRaisesRegex(ValueError, "no bone found for the joint ankle"):
            compare_proportions.find_joints(bones, {})
        for name in ("Odd1", "Odd2"):
            self.assertEqual(compare_proportions.find_joints(bones, {"ankle": name})["ankle"], ["Odd1", "Odd2"])
        with self.assertRaisesRegex(ValueError, "no bone is named 'Nope'"):
            compare_proportions.find_joints(bones, {"ankle": "Nope"})

    def test_measures_of_a_figure_of_boxes(self) -> None:
        found = compare_proportions.measure(figure())
        for name, expected in (("height", 1.6), ("shoulder joints", .2), ("heads", 8), ("chin to shoulder joints / height", .1 / 1.6), ("neck", .4),
                               ("skull, width / height", .8), ("waist", .9), ("widest below the waist", 1.6), ("thigh", .7), ("ankle joints / hip joints", .07 / .08)):
            with self.subTest(name=name):
                self.assertAlmostEqual(found[name], expected, delta=.02 * expected)

    def test_a_measure_follows_the_part_that_changed(self) -> None:
        first = compare_proportions.measure(figure())
        for part, name in (("waist", "waist"), ("hips", "widest below the waist"), ("thigh", "thigh"), ("neck", "neck"), ("head", "skull, width / height")):
            with self.subTest(part=part):
                size = {"waist": .1, "hips": .18, "thigh": .078, "neck": .05, "head": .09}[part]
                other = compare_proportions.measure(figure(**{part: size}))
                self.assertGreater(other[name], first[name] * 1.05)
                along = {"knee", "calf", "ankle"} if part == "thigh" else set()   # the leg is one box
                self.assertEqual({n for n in first if n != name and abs(other[n] - first[n]) > .02 * abs(first[n])}, along)

    def test_ears_do_not_count_towards_the_width_of_the_head(self) -> None:
        name = "skull, width / height"
        self.assertAlmostEqual(compare_proportions.measure(figure(ear=.04))[name], compare_proportions.measure(figure(ear=0))[name], places=6)

    def test_the_direction_of_an_iris(self) -> None:
        def face(degrees: float, area: float = 1.) -> tuple:
            return (math.sin(math.radians(degrees)), -math.cos(math.radians(degrees)), 0.), area
        for faces, expected in (([face(20)], 20), ([face(-10)], -10), ([face(0), face(40)], 20), ([face(0, 3), face(90, 3)], 45)):
            with self.subTest(expected=expected):
                self.assertAlmostEqual(compare_proportions.eye_turn(faces)["eye_turn"], expected)
        for faces in ([], [face(angle) for angle in range(0, 360, 30)]):   # no eye, a closed ball
            self.assertEqual(compare_proportions.eye_turn(faces), {})
        self.assertEqual(compare_proportions.measure({**figure(), "eye_turn": 34.})["iris, degrees outwards"], 34)
        self.assertNotIn("iris, degrees outwards", compare_proportions.measure(figure()))

    def test_a_head_without_a_scalp_gives_no_skull_measures(self) -> None:
        model = figure()
        points, parts = model["points"], model["parts"]
        kept = [e for e in model["edges"] if parts[e[0]] != "head" or points[e[0]][0] == 0 or points[e[1]][2] < 1.5]   # above: only the middle line
        found = compare_proportions.measure({**model, "edges": kept})
        self.assertNotIn("skull, width / height", found)
        self.assertAlmostEqual(found["heads"], 8, delta=.1)

    def test_a_figure_whose_head_follows_no_bone_is_refused(self) -> None:
        model = figure()
        with self.assertRaisesRegex(ValueError, "head"):
            compare_proportions.measure({**model, "parts": ["body" if p == "head" else p for p in model["parts"]]})

    def test_the_table_has_one_column_per_file(self) -> None:
        lines = compare_proportions.table({"x/a.blend": {"heads": 6.65, "neck": math.nan}, "x\\b.blend": {"heads": 2.2, "waist": 1.}})
        self.assertEqual([line.split() for line in lines], [["a", "b"], ["heads", "6.650", "2.200"], ["neck", "-", "-"], ["waist", "-", "1.000"]])
        self.assertEqual(compare_proportions.table({"old/a.blend": {}, "new/a.blend": {}})[0].split(), ["old/a", "new/a"])

    def test_warnings_do_not_change_the_exit_code_and_are_in_the_report(self) -> None:
        values = {"a.blend": self.found(), "b.blend": self.small(neck=.6, waist=.5)}
        for extra, count in ((["--undressed"], 1), ([], 2)):
            with self.subTest(extra=extra), tempfile.TemporaryDirectory() as folder:
                out = Path(folder) / "report.json"
                argv = ["blender", "--", "a.blend", "b.blend", "--json", str(out), *extra]
                with mock.patch.object(compare_proportions, "collect", side_effect=lambda path, *_: path), mock.patch.object(compare_proportions, "measure", side_effect=values.get), \
                        mock.patch.object(compare_proportions.sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()) as printed:
                    self.assertEqual(compare_proportions.main(), 0)
                self.assertIn(f"RESULT {count} warnings", printed.getvalue())
                self.assertEqual(len(json.loads(out.read_text(encoding="utf-8"))["b.blend"]["warnings"]), count)

    def test_arguments(self) -> None:
        args = compare_proportions.parse_args(["a.blend", "b.blend", "c.blend", "--hide", "Tape*", "--hide", "Deco", "--bone", "hip=thigh.L"])
        self.assertEqual((args.original, args.variants, args.hide, args.bones), ("a.blend", ["b.blend", "c.blend"], ["Tape*", "Deco"], [("hip", "thigh.L")]))
        for argv in (["a.blend"], ["a.blend", "b.blend", "--bone", "tail=Tail"], ["a.blend", "b.blend", "--bone", "hip"]):
            with self.subTest(argv=argv), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                compare_proportions.parse_args(argv)


class RenderViewsTest(unittest.TestCase):
    def test_the_default_views_go_all_around(self) -> None:
        """«Working Rules» in SKILL.md names these angles."""
        args = render_views.parse_args(["a.blend", "out.png"])
        self.assertEqual(args.light, (-39, 37))   # from the front, above the character's right shoulder
        self.assertEqual(args.views, [(0, 0), (35, 0), (65, 0), (90, 0), (180, 0), (-65, 0), (0, 20), (0, -20)])

    def test_gray_stripes_and_silhouette_exclude_each_other(self) -> None:
        self.assertEqual(render_views.parse_args(["a.blend", "out.png", "--clay", "--light", "-150:30"]).light, (-150, 30))
        for pair in (["--clay", "--stripes"], ["--clay", "--silhouette"], ["--stripes", "--silhouette"]):
            with self.subTest(pair=pair), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                render_views.parse_args(["a.blend", "out.png", *pair])

    def test_a_pattern_that_fits_no_object_is_found(self) -> None:
        self.assertEqual(render_views.unknown(["Hair_*", "Hiar_*"], ["Hair_Bangs", "Head"]), ["Hiar_*"])

    def test_a_value_that_starts_with_a_minus_sign_is_read(self) -> None:
        args = render_views.parse_args(["a.blend", "out.png", "--views", "-65,0:-20", "--frame", "-0.1,0,1.4,0.3", "--clay"])
        self.assertEqual((args.views, args.frame, args.clay), ([(-65, 0), (0, -20)], (-0.1, 0, 1.4, 0.3), True))

    def test_another_sheet_may_stand_above(self) -> None:
        self.assertIsNone(render_views.parse_args(["a.blend", "out.png"]).below)
        self.assertEqual(render_views.parse_args(["a.blend", "out.png", "--below", "old.png"]).below, "old.png")

    def test_wrong_values_are_refused(self) -> None:
        for call, text in ((render_views.views, "0:90"), (render_views.frame, "0,0,1"), (render_views.frame, "0,0,1,0")):
            with self.subTest(text=text), self.assertRaises(argparse.ArgumentTypeError):
                call(text)

    def test_the_camera_stands_where_the_help_says(self) -> None:
        for angles, expected in (((0, 0), (0, -1, 0)), ((90, 0), (1, 0, 0)), ((180, 0), (0, 1, 0)), ((0, 30), (0, -math.sqrt(3) / 2, 0.5))):
            with self.subTest(angles=angles):
                for got, wanted in zip(render_views.towards_camera(*angles), expected):
                    self.assertAlmostEqual(got, wanted)

    def test_views_fill_the_sheet_from_the_top_left(self) -> None:
        self.assertEqual([render_views.cell(i, 5, 4) for i in range(5)], [(0, 1), (1, 1), (2, 1), (3, 1), (0, 0)])
        self.assertEqual([render_views.cell(i, 2, 4) for i in range(2)], [(0, 0), (1, 0)])


class SamplesTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        self.list = self.folder / "home" / ".agentkit" / "character-samples.json"
        self.model = self.folder / "모델.blend"
        self.model.write_bytes(b"")

    def run_main(self, *argv: str) -> tuple[int, str, str]:
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            code = samples.main(["--file", str(self.list), *argv])
        return code, out.getvalue(), err.getvalue()

    def add(self, name: str, *argv: str) -> tuple[int, str, str]:
        return self.run_main("add", "--name", name, "--model", str(self.model), "--use", "build", "--sex", "woman", *argv)

    def test_the_list_lies_in_the_home_folder(self) -> None:
        self.assertEqual(samples.parse_args(["list"]).file, Path.home() / ".agentkit" / "character-samples.json")

    def test_without_a_list_there_is_no_sample_and_none_is_written(self) -> None:
        self.assertEqual(self.run_main("list"), (0, "no sample\n", ""))
        self.assertFalse(self.list.exists())

    def test_a_sample_is_found_by_its_kind_and_sex(self) -> None:
        self.assertEqual(self.add("단발", "--for", "hair", "--sex", "woman", "--objects", "Hair_*", "--note", "끝이 \"가볍다\"")[0], 0)
        self.assertEqual(self.add("knit", "--for", "clothes", "--for", "proportions", "--sex", "both")[0], 0)
        code, out, _ = self.run_main("list", "--for", "hair", "--sex", "woman")
        self.assertEqual(code, 0)
        for text in ("단발: hair, woman", "build from it", self.model.as_posix(), "Hair_*", "끝이 \"가볍다\""):
            self.assertIn(text, out)
        self.assertNotIn("knit", out)
        self.assertEqual(self.run_main("list", "--for", "hair", "--sex", "man")[1], "no sample\n")
        self.assertIn("knit", self.run_main("list", "--for", "proportions", "--sex", "man")[1])

    def test_a_taken_name_is_refused(self) -> None:
        self.add("a", "--for", "hair", "--note", "first")
        code, _, err = self.add("a", "--for", "body")
        self.assertEqual(code, 1)
        self.assertIn("first", err)
        self.assertEqual([s["for"] for s in samples.read(self.list)], [["hair"]])

    def test_an_entry_that_could_not_be_read_back_is_refused(self) -> None:
        self.assertEqual(self.add("", "--for", "hair")[0], 1)
        for kind in ("head", "body", "paint"):
            self.assertEqual(self.add("a", "--for", "hair", "--for", kind, "--sex", "both")[0], 1)
        for model in ("", str(self.folder)):
            self.assertEqual(self.add("a", "--for", "hair", "--model", model)[0], 1)
        self.assertFalse(self.list.exists())

    def test_a_sample_needs_a_sex(self) -> None:
        with self.assertRaises(SystemExit):
            self.run_main("add", "--name", "a", "--for", "hair", "--model", str(self.model), "--use", "build")

    def test_a_change_alters_only_what_is_given(self) -> None:
        self.add("a", "--for", "hair", "--sex", "woman", "--objects", "Hair_*", "--note", "first")
        self.add("b", "--for", "hair")
        before = samples.read(self.list)
        code, out, _ = self.run_main("change", "--name", "a", "--sex", "both", "--new-name", "c", "--objects")
        self.assertEqual(code, 0)
        self.assertIn("before a: hair, woman", out)
        self.assertIn("after c: hair, woman and man", out)
        self.assertEqual(samples.read(self.list), [{**before[0], "name": "c", "sex": "both", "objects": []}, before[1]])
        self.assertEqual(self.run_main("change", "--name", "a", "--sex", "man")[0], 1)
        self.assertEqual(self.run_main("change", "--name", "c", "--new-name", "b")[0], 1)
        self.assertEqual(self.run_main("change", "--name", "c", "--new-name", "c")[0], 0)

    def test_patterns_may_be_given_together_or_one_by_one(self) -> None:
        out = self.add("a", "--for", "hair", "--objects", "A", "B C", "--objects", "D")[1]
        self.assertEqual(samples.read(self.list)[0]["objects"], ["A", "B C", "D"])
        self.assertIn('"A" "B C" "D"', out)

    def test_a_change_may_leave_a_path_that_was_gone_before(self) -> None:
        self.add("a", "--for", "hair")
        self.model.unlink()
        self.assertEqual(self.run_main("change", "--name", "a", "--note", "moved")[0], 0)
        self.assertEqual(self.run_main("change", "--name", "a", "--model", str(self.folder / "x.blend"))[0], 1)
        self.assertEqual(samples.read(self.list)[0]["model"], self.model.as_posix())

    def test_a_path_that_is_gone_is_marked(self) -> None:
        self.add("a", "--for", "hair")
        self.model.unlink()
        code, out, _ = self.run_main("list")
        self.assertEqual(code, 1)
        self.assertIn(f"{self.model.as_posix()}   MISSING", out)
        self.assertEqual(self.add("b", "--for", "hair")[0], 1)
        self.assertEqual(len(samples.read(self.list)), 1)

    def test_remove(self) -> None:
        self.add("a", "--for", "hair")
        self.assertEqual(self.run_main("remove", "--name", "b")[0], 1)
        self.assertEqual(self.run_main("remove", "--name", "a")[0], 0)
        self.assertEqual(samples.read(self.list), [])

    def test_a_damaged_list_is_named_and_not_written_over(self) -> None:
        self.list.parent.mkdir(parents=True)
        good = {"name": "a", "for": ["hair"], "sex": "man", "model": "a.blend", "use": "build"}
        for text in ("{", "[]", json.dumps({"samples": [1]}), json.dumps({"samples": [{**good, "for": ["wig"]}]}),
                     json.dumps({"samples": [{**good, "use": "copy"}]}), json.dumps({"samples": [{**good, "sex": "x"}]}),
                     json.dumps({"samples": [{**good, "model": ""}]}), json.dumps({"samples": [{**good, "made_by": "x"}]}),
                     json.dumps({"samples": [{**good, "note": 1}]}), json.dumps({"samples": [{**good, "use": ["build"]}]}),
                     json.dumps({"samples": [good, good]})):
            with self.subTest(text=text):
                self.list.write_text(text, encoding="utf-8")
                code, _, err = self.add("b", "--for", "hair")
                self.assertEqual(code, 2)
                self.assertIn(self.list.name, err)
                self.assertEqual(self.list.read_text(encoding="utf-8"), text)

    def test_a_list_saved_by_an_editor_with_a_byte_order_mark_is_read(self) -> None:
        self.add("a", "--for", "hair")
        self.list.write_text(self.list.read_text(encoding="utf-8"), encoding="utf-8-sig")
        self.assertEqual(len(samples.read(self.list)), 1)


class StageTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name) / "person"
        (self.folder / "stages").mkdir(parents=True)
        (self.folder / "a.png").write_bytes(b"x")

    def call(self, *words: str) -> tuple[int, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = stage.run([str(self.folder), *words])
        return code, out.getvalue() + err.getvalue()

    def approve(self, *names: str) -> None:
        for name in names:
            self.assertEqual(self.call("show", name, "a.png", "the left side is flat")[0], 0)
            self.assertEqual(self.call("verdict", name, "approved", "good")[0], 0)

    def refused(self, name: str, *folders: str) -> str | None:
        with contextlib.redirect_stdout(io.StringIO()):
            return stage.refuse(self.folder.joinpath(*folders, "a.blend"), name)

    def test_every_stage_finds_its_pages_and_scripts(self) -> None:
        for name, (below, _, tools, _) in stage.STAGES.items():
            self.assertLessEqual(set(below), set(stage.STAGES))
            for kind in stage.KINDS:
                for page, title in stage.pages(name, kind):
                    with self.subTest(stage=name, kind=kind, page=page, title=title):
                        self.assertGreater(len(stage.section(page, title)), 80)
            for tool in filter(None, tools.split(", ")):
                with self.subTest(stage=name, tool=tool):
                    self.assertIn(tool, stage.calls(tool))

    def test_every_script_is_on_the_page(self) -> None:
        text = stage.section("tools.md", "What Each One Does")
        self.assertEqual(set(re.findall(r"^\| \[(\w+\.py)\]", text, re.MULTILINE)), {path.name for path in FOLDER.glob("*.py")} - {"landmarks.py"})

    def test_a_stage_waits_for_those_below(self) -> None:
        self.call("new", "man")
        self.assertEqual(self.call("begin", "design")[0], 0)
        code, text = self.call("begin", "head")
        self.assertEqual(code, 2)
        self.assertIn("design", text)
        self.approve("design")
        code, text = self.call("begin", "head")
        self.assertEqual(code, 0)
        self.assertIn("male.md", text)
        self.assertNotIn("######## female.md «Measures»", text)
        self.assertIn("/measure_base.py", text)

    def test_every_rule_for_one_sex_is_printed_at_a_stage(self) -> None:
        for kind, page in (("woman", "female.md"), ("man", "male.md")):
            titles = re.findall(r"^## (.+)$", (FOLDER / page).read_text(encoding="utf-8"), re.MULTILINE)
            printed = {title for name in stage.STAGES for where, title in stage.pages(name, kind) if where == page}
            self.assertEqual(printed, set(titles), page)
        self.call("new", "man")
        self.call("given", "design", "head", "eyes", "body", "hair", "clothes", "parts", "the finished man")
        for name in ("paint", "hair:shape", "clothes:shirt"):
            code, text = self.call("begin", name)
            self.assertEqual(code, 0, text)
            self.assertIn("######## male.md", text)

    def test_the_pages_for_both_sexes_name_the_same_numbers(self) -> None:
        def row(page: str, title: str, measure: str) -> list[str]:
            return next(line for line in stage.section(page, title).splitlines() if line.startswith(f"| {measure}")).split(" | ")
        self.assertEqual(row("female.md", "Measures", "Eyes to chin")[2], row("male.md", "Face", "Eyes to chin")[1])
        self.assertEqual(row("female.md", "Measures", "Width of the iris")[2], row("male.md", "Face", "Width of the iris")[1])

    def test_the_scripts_ask_before_they_write(self) -> None:
        self.assertIsNone(self.refused("eyes", "stages"))          # nobody keeps a record
        self.call("new", "woman")
        self.approve("design")
        self.assertIn("head", self.refused("eyes", "stages"))
        self.assertIsNone(self.refused("eyes", "stages", "trial"))
        self.assertIn("head", self.refused("eyes", "stages", "trials"))
        self.approve("head")
        self.assertIsNone(self.refused("eyes", "stages"))
        self.assertIn("eyes", self.refused("body", "stages"))

    def test_the_pieces_of_a_stage_wait_for_each_other(self) -> None:
        self.call("new", "woman")
        self.assertEqual(self.call("given", "design", "head", "eyes", "body", "the finished woman")[0], 0)
        self.call("show", "clothes:shirt", "a.png", "the collar is flat")
        self.assertIn("clothes:shirt", self.refused("clothes:coat", "stages"))
        self.approve("clothes:shirt")
        self.assertIsNone(self.refused("clothes:coat", "stages"))
        self.assertIn("hair", self.refused("parts", "stages"))

    def test_a_verdict_needs_a_picture(self) -> None:
        self.call("new", "woman")
        self.assertEqual(self.call("verdict", "design", "approved", "good")[0], 2)
        self.assertEqual(self.call("show", "design", "gone.png", "the left side is flat")[0], 1)
        self.assertEqual(self.call("show", "design", "a.png", "nothing")[0], 1)
        self.approve("design")

    def test_what_the_user_rejected_comes_back_with_the_rules(self) -> None:
        self.call("new", "woman")
        for words in ("the eyes are too far apart", "still too far apart"):
            self.call("show", "design", "a.png", "the left side is flat")
            self.call("verdict", "design", "rejected", words)
        text = self.call("begin", "design")[1]
        self.assertIn("the eyes are too far apart", text)
        self.assertIn("rejected 2 times", text)

    def test_the_answer_of_the_user_lets_shown_stages_pass(self) -> None:
        self.call("new", "woman")
        self.call("show", "design", "a.png", "the left side is flat")
        self.assertEqual(self.call("begin", "head")[0], 2)
        self.call("whole", "yes, all of it in one go")
        self.assertEqual(self.call("begin", "head")[0], 0)
        self.assertEqual(self.call("begin", "body")[0], 2)

    def test_what_was_made_from_a_changed_stage_has_to_be_made_again(self) -> None:
        self.call("new", "woman")
        self.call("given", "clothes:shirt", "hair", "body", "design", "head", "eyes", "the finished woman")
        self.assertIsNone(self.refused("parts", "stages"))         # written in the order of the stages, so nothing is older than its base
        self.approve("body")                                       # the body was corrected
        why = self.refused("parts", "stages")
        self.assertIn("clothes:shirt, which was made before body changed", why)
        self.assertIn("hair, which", why)
        self.assertIsNone(self.refused("clothes:shirt", "stages"))  # the repair itself may go on
        self.assertIn("was made before body changed", self.call("begin", "clothes:shirt")[1])
        self.approve("clothes:shirt")
        self.assertNotIn("clothes", self.refused("parts", "stages"))
        code, text = self.call("follows", "hair", "the skull is the same")
        self.assertEqual(code, 0)
        self.assertNotIn("made before", text)
        self.assertIsNone(self.refused("parts", "stages"))
        self.approve("eyes")                                       # the clothes do not touch the eyes
        self.assertEqual(set(stage.outdated(stage.read(self.folder / stage.RECORD))), {"hair"})

    def test_follows_needs_an_approval_that_goes_on(self) -> None:
        self.call("new", "woman")
        self.call("given", "design", "head", "eyes", "body", "the finished woman")
        self.assertEqual(self.call("follows", "clothes", "built again")[0], 2)
        self.call("show", "clothes", "a.png", "the collar is flat")
        self.assertEqual(self.call("follows", "clothes", "built again")[0], 2)
        self.call("whole", "yes, all of it in one go")
        self.assertEqual(self.call("follows", "clothes", "built again")[0], 0)

    def test_hair_that_lies_on_the_clothes_waits_for_them(self) -> None:
        self.call("new", "woman")
        self.call("given", "design", "head", "eyes", "body", "hair", "the finished woman")
        self.assertIsNone(self.refused("hair:shape", "stages"))
        self.assertIn("clothes", self.refused("hair:length", "stages"))
        self.approve("clothes:shirt")
        self.assertIsNone(self.refused("hair:length", "stages"))
        self.approve("hair:length", "clothes:shirt")
        self.assertIn("hair:length, which was made before clothes changed", self.refused("parts", "stages"))

    def test_a_stage_says_what_it_is_made_from(self) -> None:
        for name in ("head", "eyes", "body", "hair", "clothes"):
            titles = [title for page, title in stage.pages(name, "woman") if page == "made-from.md"]
            with self.subTest(stage=name):
                self.assertEqual(titles[:2], ["Before Each Part", name.capitalize()])
        self.assertLessEqual({low for below in stage.TAKES.values() for low in below} | set(stage.TAKES), set(stage.STAGES))

    def test_a_trial_begins_any_stage(self) -> None:
        self.folder = self.folder / "trial"
        self.call("new", "man")
        code, text = self.call("begin", "clothes:coat")
        self.assertEqual(code, 0)
        self.assertIn("clothes.md", text)

    def test_wrong_calls_are_refused(self) -> None:
        self.assertEqual(self.call("begin", "design")[0], 1)
        self.assertEqual(self.call("new", "dog")[0], 1)
        self.call("new", "chibi")
        for words in (("new", "woman"), ("begin", "wig"), ("begin",), ("given", "design"), ("follows", "design"), ("verdict", "design", "fine", "good")):
            with self.subTest(words=words):
                self.assertEqual(self.call(*words)[0], 1)


def tube(half: float, deep: float, top: float = 1.2, around: tuple[float, ...] = (0.0,)) -> tuple[list, list]:
    """Points and edges of an upright tube, or of one on each side."""
    points, edges, rings, corners = [], [], 61, 16
    for middle in around:
        start = len(points)
        points += [(middle + half * math.cos(2 * math.pi * i / corners), deep * math.sin(2 * math.pi * i / corners), top * k / (rings - 1))
                   for k in range(rings) for i in range(corners)]
        edges += [(start + k * corners + i, start + (k + 1) * corners + i) for k in range(rings - 1) for i in range(corners)]
    return points, edges


class CheckFollowTest(unittest.TestCase):
    LOW, HIGH = 0.3, 0.9

    def test_the_outline_moves_by_the_change_and_only_in_the_range(self) -> None:
        points, edges = tube(.15, .10)
        for by in (.015, -.015):
            new = check_follow.moved(points, self.LOW, self.HIGH, by)
            with self.subTest(by=by):
                for height in check_follow.heights(self.LOW, self.HIGH):
                    for old, now in zip(check_follow.outline(points, edges, height), check_follow.outline(new, edges, height)):
                        self.assertAlmostEqual(now - old, by, delta=2e-4)
                self.assertEqual([p for p in points if not self.LOW < p[2] < self.HIGH], [p for p in new if not self.LOW < p[2] < self.HIGH])

    def test_both_feet_grow_around_their_own_middle(self) -> None:
        points, edges = tube(.04, .10, around=(-.09, .09))
        new = check_follow.moved(points, self.LOW, self.HIGH, .01, around=.09)
        side = [p[0] for p in new if abs(p[2] - .6) < .001 and p[0] > 0]
        self.assertAlmostEqual(min(side), .04, places=4)
        self.assertAlmostEqual(max(side), .14, places=4)

    def test_what_lies_out_of_reach_keeps_its_shape(self) -> None:
        body, arms = tube(.15, .10)[0], tube(.04, .04, around=(-.3, .3))[0]
        new = check_follow.moved(body + arms, self.LOW, self.HIGH, .01, reach=.2)[len(body):]
        row = [(old, now) for old, now in zip(arms, new) if abs(old[2] - .6) < .001 and old[0] > 0]
        for old, now in row:
            self.assertAlmostEqual(now[0] - old[0], .01, places=4)

    def test_a_part_that_moves_along_follows_and_one_that_does_not_stays(self) -> None:
        points, edges = tube(.15, .10)
        for factor, share in ((1, 1), (.5, .5), (0, 0)):
            new = check_follow.moved(points, self.LOW, self.HIGH, .015 * factor)
            lines, found = check_follow.judge((points, edges), (new, edges), self.LOW, self.HIGH, .015)
            with self.subTest(factor=factor):
                self.assertAlmostEqual(found, share, places=2)
                self.assertEqual(len(lines), check_follow.ROWS + 1)
        self.assertIsNone(check_follow.judge((points, edges), (points, edges), 2, 3, .015)[1])

    def test_arguments(self) -> None:
        self.assertEqual(check_follow.parse_args(["compare", "a", "b", "--part", "Skirt*", "--at", "0.6:1.2", "--by", "-0.015"]).by, -.015)
        for wrong in (["change", "a", "b"], ["change", "a", "b", "--at", "1:0"], ["change", "a", "b", "--at", "0:1", "--by", "0"], ["compare", "a", "b", "--at", "0:1"]):
            with self.subTest(wrong=wrong), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                check_follow.parse_args(wrong)


@unittest.skipUnless(NUMPY, "needs numpy")
class BaseTest(unittest.TestCase):
    def test_a_value_that_users_rejected_is_outside(self) -> None:
        base = measuring("measure_base")
        for name, kind, value, outside in (("half of the face width at the eyes", "woman", 1.013, True), ("half of the face width at the eyes", "woman", 0.968, False),
                                           ("eyes to chin", "man", 1.0, True), ("eyes to chin", "man", 1.21, False), ("height / head", "chibi", 2.5, False),
                                           ("skull from front to back / crown above the eyes", "woman", 1.258, True), ("skull from front to back / crown above the eyes", "woman", 1.328, False),
                                           ("skull from front to back / crown above the eyes", "woman", 1.453, True), ("crown above the eyes", "woman", 1.965, True)):
            with self.subTest(name=name, kind=kind, value=value):
                self.assertEqual("OUTSIDE" in base.judge({name: value}, kind)[0], outside)

    def test_a_taut_cloth_crosses_a_hole_without_a_dent(self) -> None:
        import numpy as np
        x, z = (a.ravel() for a in np.meshgrid(np.arange(-5.0, 6), np.arange(-5.0, 6)))
        rim = np.hypot(x, z) > 2.5
        surface = measuring("landmarks").span(np.c_[x, z][rim], (0.3 * x - 0.1 * z + 2)[rim])
        self.assertAlmostEqual(float(surface(0.0, 0.0)), 2.0, delta=0.01)

    def test_the_sharpest_place_of_the_jaw_is_found(self) -> None:
        import numpy as np
        base = measuring("measure_base")

        def turn(rows):
            return base.corner(SimpleNamespace(eye=0.0, length=1.0, width=lambda z: float(np.interp(-z, *zip(*rows)))))
        bend, place = turn(((0, 0.9), (0.65, 0.8), (1.0, 0.2)))            # a square jaw: 9 degrees, then 60
        self.assertGreater(bend, base.BEND[1])
        self.assertAlmostEqual(place, 0.65, delta=0.06)
        self.assertLess(turn(((0, 0.9), (1.0, 0.2)))[0], base.BEND[0])      # a straight line has no jaw


if __name__ == "__main__":
    unittest.main()
