"""Tests for the parts of the skill character-model-build that run without Blender."""
from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import json
import math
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


def mesh(name: str, **changes) -> dict:
    return {"name": name, "vertices": 100, "faces": 90, "hidden": False, "loose_vertices": 0, "ngons": 0, "flat_faces": 0,
            "edges_with_3_faces": 0, "self_cuts": 0, "self_cut_at": None, "lacks_uv": None, "broken_uvs": 0, "scale": None, **changes}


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
        faces = [SimpleNamespace(index=i, material_index=0, loop_indices=range(3 * i, 3 * i + 3)) for i in range(2)]
        found: dict = {}
        head = SimpleNamespace(polygons=faces, uv_layers={"Main": layer})
        self.assertEqual(check_model.gather_uv("Head", head, {0: "Skin"}, {"Skin": {"Main": True}}, found), 1)
        self.assertEqual([names for _, names in found["Skin", "Main"].values()], [["Head"]])

    def test_what_was_not_counted_is_named(self) -> None:
        errors, warnings = self.judge(report(not_meshes={"Strand": 12}, instancers={"Beads": 40}, missing_libraries=["//props.blend"]))
        self.assertEqual(errors, ["linked file not found, so its objects are missing: //props.blend"])
        self.assertEqual(warnings, ["not counted, since they are no mesh: Strand (12 vertices)", "draw instances, which are not counted: Beads (40 vertices)"])

    def test_mesh_faults_are_grouped_by_kind(self) -> None:
        _, warnings = self.judge(report(mesh("Head", ngons=2), mesh("Hair", ngons=3, self_cuts=4, self_cut_at=(0, 1, 2))))
        self.assertEqual(warnings, ["pairs of faces of one object that cut through each other: Hair 4 near (0, 1, 2)",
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

    def test_uv_overlap_is_a_warning_above_the_limit(self) -> None:
        def uv(share: float) -> dict:
            return {"material": "Skin", "overlap": share, "objects": "Hand", "stacked": 0, "stacked_in": ""}
        self.assertEqual(self.judge(report(uv=[uv(0.005)])), ([], []))
        errors, warnings = self.judge(report(uv=[uv(0.0051), uv(0.25)]))
        self.assertEqual((errors, len(warnings)), ([], 2))
        self.assertRegex(warnings[1], "^material Skin: 25.0% .* in Hand$")

    def test_faces_that_lie_on_each_other_in_the_texture(self) -> None:
        face = [(0, 0), (1, 0), (1, 1)]
        faces = [(("Reset", face), ["Reset"] * 3 + ["Hat"] * 4), (("Half", face), ["Half", "Half"])]   # two are a mirrored half
        self.assertEqual(check_model.stacked(faces), {"stacked": 7, "stacked_in": "Hat, Reset"})
        found = report(uv=[{"material": "Skin", "overlap": 0, "objects": "", "stacked": 7, "stacked_in": "Hat, Reset"}])
        self.assertRegex(self.judge(found)[1][0], "^material Skin: 7 faces have the same place on the texture .* in Hat, Reset$")
        self.assertEqual(check_model.stacked([(("Third", face), ["Third"] * 3)])["stacked"], 3)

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
        body = SimpleNamespace(polygons=[SimpleNamespace(index=0, material_index=0, loop_indices=range(3))],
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


if __name__ == "__main__":
    unittest.main()
