"""Tests for the parts of the skill character-model-build that run without Blender."""
from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import math
import unittest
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
            "edges_with_3_faces": 0, "self_cuts": 0, "self_cut_at": None, "has_uv": True, "scaled": 0, "textured": True, **changes}


def report(*objects: dict, **changes) -> dict:
    return {"objects": list(objects) or [mesh("Head")], "cuts": [], "uv": [], "images": [], "lit_materials": [],
            "unlit_materials": [], **changes}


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

    def test_a_texture_without_uvs_is_an_error(self) -> None:
        self.assertEqual(self.judge(report(mesh("Head", has_uv=False)))[0], ["Head: has an image texture but no UV map"])
        self.assertEqual(self.judge(report(mesh("Head", has_uv=False, textured=False))), ([], []))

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

    def test_images(self) -> None:
        def image(**changes) -> dict:
            return {"name": "Skin", "packed": False, "found": True, "absolute": False, "path": "//Skin.png", **changes}
        cases = ((image(packed=True), 0, 0), (image(), 0, 1), (image(found=False), 1, 0),
                 (image(packed=True, found=False), 0, 0), (image(absolute=True), 0, 2))
        for case, errors, warnings in cases:
            with self.subTest(case=case):
                self.assertEqual([len(x) for x in self.judge(report(images=[case]))], [errors, warnings])
        self.assertEqual(self.judge(report(images=[image(), image(name="Hair")]))[1],
                         ["not packed, so the model needs these image files beside it: Skin, Hair"])

    def test_overlap_and_mixed_shading_are_warnings(self) -> None:
        found = report(uv=[{"material": "Skin", "overlap": 0.25, "objects": "Hand"}, {"material": "Eyes", "overlap": 0.001, "objects": "Iris"}],
                       lit_materials=["Wool"], unlit_materials=["Skin"])
        errors, warnings = self.judge(found)
        self.assertEqual(errors, [])
        self.assertEqual(len(warnings), 2)
        self.assertRegex(warnings[0], "^material Skin: 25.0% .* in Hand$")
        self.assertIn("lit Wool; unlit Skin", warnings[1])

    def test_arguments(self) -> None:
        args = check_model.parse_args(["a.blend", "--apart", "A:B", "--apart", "C:D_*"])
        self.assertEqual((args.model, args.max_vertices, args.apart), ("a.blend", 70000, [("A", "B"), ("C", "D_*")]))
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            check_model.parse_args(["a.blend", "--apart", "A"])


class RenderViewsTest(unittest.TestCase):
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
