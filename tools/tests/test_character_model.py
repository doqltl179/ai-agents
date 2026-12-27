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
from unittest import mock
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[2] / "core" / "skills" / "character-model-build"


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, FOLDER / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


check_model, render_views = load("check_model"), load("render_views")


def mesh(name: str, **changes) -> dict:
    return {"name": name, "vertices": 100, "faces": 90, "hidden": False, "loose_vertices": 0, "ngons": 0, "flat_faces": 0,
            "edges_with_3_faces": 0, "self_cuts": 0, "self_cut_at": None, "lacks_uv": None, "scale": None, **changes}


def report(*objects: dict, **changes) -> dict:
    return {"model": "a.blend", "objects": list(objects) or [mesh("Head")], "cuts": [], "uv": [], "images": [], "shading": {},
            "not_meshes": [], "instancers": [], "missing_libraries": [], **changes}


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

    def test_what_was_not_counted_is_named(self) -> None:
        errors, warnings = self.judge(report(not_meshes=["Strand"], instancers=["Beads"], missing_libraries=["//props.blend"]))
        self.assertEqual(errors, ["linked file not found, so its objects are missing: //props.blend"])
        self.assertEqual(warnings, ["not counted, since they are no mesh: Strand", "draw instances, which are not counted: Beads"])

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
        for kinds, expected in (({"EMISSION", "TEX_IMAGE"}, "EMISSION"), ({"BSDF_PRINCIPLED"}, "BSDF"), ({"TEX_IMAGE"}, ""),
                                ({"BSDF_DIFFUSE", "SHADERTORGB", "EMISSION"}, "SHADERTORGB"), ({"EMISSION", "BSDF_TRANSPARENT"}, "EMISSION")):
            with self.subTest(kinds=kinds):
                self.assertEqual(check_model.shading(kinds), expected)
        self.assertEqual(self.judge(report(shading={"BSDF": ["Wool"], "EMISSION": []})), ([], []))
        _, warnings = self.judge(report(shading={"BSDF": ["Wool"], "SHADERTORGB": ["Skin"], "EMISSION": []}))
        self.assertEqual(warnings, ["more than one shading style in one model: lit by the scene: Wool; toon steps made from the scene's light: Skin"])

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
        self.assertEqual((args.model, args.max_vertices, args.apart), ("a.blend", 70000, [("A", "B"), ("C", "D_*")]))
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            check_model.parse_args(["a.blend", "--apart", "A"])


class RenderViewsTest(unittest.TestCase):
    def test_the_default_views_go_all_around(self) -> None:
        """«Working Rules» in SKILL.md names these angles."""
        args = render_views.parse_args(["a.blend", "out.png"])
        self.assertEqual(args.views, [(0, 0), (35, 0), (65, 0), (90, 0), (180, 0), (-65, 0), (0, 20), (0, -20)])

    def test_gray_and_stripes_exclude_each_other(self) -> None:
        self.assertEqual(render_views.parse_args(["a.blend", "out.png", "--clay", "--light", "-150:30"]).light, (-150, 30))
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            render_views.parse_args(["a.blend", "out.png", "--clay", "--stripes"])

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
