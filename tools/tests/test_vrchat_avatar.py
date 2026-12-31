"""Tests for the parts of the skill vrchat-avatar-build that run without Blender and Unity."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[2] / "core" / "skills" / "vrchat-avatar-build" / "check_rig.py"
spec = importlib.util.spec_from_file_location("check_rig", SCRIPT)
check_rig = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_rig)


def key(name: str, moves: float = .01, value: float = 0) -> dict:
    return {"name": name, "moves": moves, "value": value}


def halfway(tested: int = 100, **sunk: int) -> dict:
    return {"tested": tested, "keys": [{"name": name, "points": points, "at": (0, 0, 1)} for name, points in sunk.items()]}


def mesh(name: str, **changes) -> dict:
    return {"name": name, "triangles": 100, "materials": 1, "tied": True, "unweighted": 0, "unweighted_at": None,
            "over_4_bones": 0, "modifiers": [], "keys": [], **changes}


def report(*objects: dict, **changes) -> dict:
    face = mesh("Face", keys=[key(name) for name in check_rig.VISEMES])
    return {"model": "a.blend", "armatures": ["Rig"], "bones": 60, "posed": [], "objects": list(objects) or [face], "seams": [], "halfway": halfway(),
            "legs": {"missing": [], "stretched": []}, "nods": {"missing": [], "through": []}, "scaled": {}, "not_meshes": [], "missing_libraries": [], **changes}


class JudgeTest(unittest.TestCase):
    def judge(self, found: dict, limit: int = 1000, keys: tuple = ()) -> tuple[list[str], list[str]]:
        return check_rig.judge(found, limit, list(keys))

    def test_a_clean_rig_has_no_findings(self) -> None:
        self.assertEqual(self.judge(report()), ([], []))

    def test_an_empty_file_is_an_error(self) -> None:
        errors, _ = self.judge({**report(), "objects": []})
        self.assertEqual(errors, ["the file holds no mesh"])

    def test_the_limit_counts_all_objects_and_allows_the_exact_number(self) -> None:
        found = report(mesh("Face", triangles=400), mesh("Outfit", triangles=600))
        self.assertEqual(self.judge(found, 1000)[0], [])
        self.assertEqual(self.judge(found, 999)[0], ["1000 triangles, 1 over the limit of 999; largest: Outfit 600, Face 400"])

    def test_exactly_one_armature_is_expected(self) -> None:
        self.assertEqual(self.judge(report(armatures=[]))[0], ["the file holds 0 armatures, not one: none"])
        self.assertEqual(self.judge(report(armatures=["A", "B"]))[0], ["the file holds 2 armatures, not one: A, B"])

    def test_faults_of_the_rig_are_errors(self) -> None:
        cases = ((report(missing_libraries=["//body.blend"]), "linked file not found, so its objects are missing: //body.blend"),
                 (report(posed=["Rig"]), "armature Rig: bones are not in their rest pose"),
                 (report(mesh("A", tied=False), mesh("B", tied=False)), "no armature of this scene moves these meshes: A, B"),
                 (report(mesh("A", unweighted=3, unweighted_at=(1, 2, 3))), "A: 3 vertices have no weight on a bone and stay behind, near (1, 2, 3)"))
        for found, text in cases:
            with self.subTest(text=text):
                errors, _ = self.judge(found)
                self.assertEqual(len(errors), 1)
                self.assertTrue(errors[0].startswith(text), errors[0])

    def test_places_that_may_be_intended_are_warnings(self) -> None:
        clean = report()["objects"][0]
        seam = {"a": "Head", "b": "Torso", "places": 4, "at": (0, 0, 1)}
        cases = ((report({**clean, "over_4_bones": 2}), "Face: 2 vertices follow more than 4 bones"),
                 (report({**clean, "modifiers": ["Mirror"]}), "Face: counted without its modifiers Mirror"),
                 (report(clean, mesh("Outfit", modifiers=["Mirror"])), "Outfit: counted without its modifiers Mirror"),
                 (report(scaled={"Rig": (-1, -1, -1)}), "Rig: scale (-1, -1, -1) is not applied"),
                 (report(not_meshes=["Strand"]), "not counted, but the export may write them as meshes; convert or remove them: Strand"),
                 (report(seams=[seam]), "open borders that touch but have different weights"))
        for found, text in cases:
            with self.subTest(text=text):
                errors, warnings = self.judge(found)
                self.assertEqual((errors, len(warnings)), ([], 1))
                self.assertTrue(warnings[0].startswith(text), warnings[0])

    def test_missing_visemes_are_an_error_once_the_file_has_a_shape_key(self) -> None:
        errors, warnings = self.judge(report(mesh("Face")))
        self.assertEqual((errors, warnings), ([], ["the file holds no shape keys, so expressions were not checked"]))
        errors, _ = self.judge(report(mesh("Face", keys=[key(name) for name in check_rig.VISEMES[:-2]])))
        self.assertEqual(errors, ["visemes missing: vrc.v_oh, vrc.v_ou"])

    def test_the_visemes_have_to_be_on_one_mesh(self) -> None:
        names = check_rig.VISEMES
        errors, _ = self.judge(report(mesh("Face", keys=[key(name) for name in names[:-1]]), mesh("Mouth", keys=[key(names[-1])])))
        self.assertEqual(errors, ["visemes missing: vrc.v_ou; VRChat reads all of them from one mesh, here Face"])
        whole = [key(name) for name in names]
        self.assertEqual(self.judge(report(mesh("Teeth", keys=[key(names[-1])]), mesh("Face", keys=whole))), ([], []))

    def test_a_key_has_to_match_in_upper_and_lower_case(self) -> None:
        self.assertEqual(self.judge(report(), keys=("VRC.V_AA",))[0], ["--key VRC.V_AA: no shape key fits"])

    def test_asked_keys_can_be_patterns(self) -> None:
        self.assertEqual(self.judge(report(), keys=("vrc.v_a*",)), ([], []))
        self.assertEqual(self.judge(report(), keys=("Blink",))[0], ["--key Blink: no shape key fits"])
        errors, warnings = self.judge(report(mesh("Face")), keys=("Blink",))
        self.assertEqual((errors, warnings), (["--key Blink: no shape key fits"], []))

    def test_a_key_that_moves_nothing_is_an_error_except_the_closed_mouth(self) -> None:
        still = [key(name, moves=0 if name == "vrc.v_sil" else .01) for name in check_rig.VISEMES]
        self.assertEqual(self.judge(report(mesh("Face", keys=still))), ([], []))
        errors, _ = self.judge(report(mesh("Face", keys=still + [key("Blink", moves=0)])))
        self.assertEqual(errors, ["shape keys that move nothing: Blink"])

    def test_a_key_counts_as_moving_when_one_of_its_meshes_moves(self) -> None:
        face = mesh("Face", keys=[key(name) for name in check_rig.VISEMES] + [key("Blink")])
        self.assertEqual(self.judge(report(face, mesh("Lashes", keys=[key("Blink", moves=0)]))), ([], []))

    def test_a_key_that_is_left_on_is_a_warning(self) -> None:
        keys = [key(name, value=.5 if name == "vrc.v_aa" else 0) for name in check_rig.VISEMES]
        self.assertEqual(self.judge(report(mesh("Face", keys=keys))), ([], ["shape keys that are left switched on: Face vrc.v_aa 0.5"]))

    def test_points_that_sink_halfway_are_a_warning_with_the_worst_keys_first(self) -> None:
        few = check_rig.SUNK
        self.assertEqual(self.judge(report(halfway=halfway(Blink=few))), ([], []))
        errors, warnings = self.judge(report(halfway=halfway(**{f"Key{i}": few + 1 + i for i in range(8)})))
        self.assertEqual((errors, len(warnings)), ([], 1))
        self.assertIn(f"Key7 {few + 8}", warnings[0])
        self.assertLess(warnings[0].index("Key7"), warnings[0].index("Key2"))
        self.assertNotIn("Key1 ", warnings[0])
        self.assertIn("and 2 more", warnings[0])

    def test_a_file_in_which_nothing_could_be_looked_at_halfway_is_a_warning(self) -> None:
        errors, warnings = self.judge(report(halfway=halfway(tested=0)))
        self.assertEqual((errors, len(warnings)), ([], 1))
        self.assertIn("was not checked", warnings[0])
        self.assertEqual(self.judge(report(mesh("Body"), halfway=halfway(tested=0)))[1], ["the file holds no shape keys, so expressions were not checked"])


    def test_legs_that_were_not_moved_are_a_warning_and_wrong_names_an_error(self) -> None:
        errors, warnings = self.judge(report(legs=None))
        self.assertEqual((errors, len(warnings)), ([], 1))
        self.assertIn("--thighs", warnings[0])
        self.assertEqual(self.judge(report(legs={"missing": ["Thigh.L"], "stretched": []})), (["--thighs: no such bone in the one armature: Thigh.L"], []))

    def test_cloth_that_stretches_is_a_warning_with_its_worst_pose(self) -> None:
        def cloth(name: str, pose: str, area: float) -> dict:
            return {"name": name, "pose": pose, "area": area, "times": 12.0, "at": (0, 0, .7)}
        limit = check_rig.STRETCHED_AREA
        self.assertEqual(self.judge(report(legs={"missing": [], "stretched": [cloth("Outfit, Jeans", "walk", limit)]})), ([], []))
        found = [cloth("Outfit, Jeans", "walk", 30), cloth("Outfit, Jeans", "legs 45 apart", 90), cloth("Outfit, Jeans", "run", 60), cloth("Outfit, Coat", "run", limit - 1)]
        errors, warnings = self.judge(report(legs={"missing": [], "stretched": found}))
        self.assertEqual((errors, len(warnings)), ([], 1))
        self.assertTrue(warnings[0].startswith("Outfit, Jeans: 90 square centimeters"), warnings[0])
        self.assertIn('"legs 45 apart"', warnings[0])

    def test_a_head_that_was_not_moved_is_a_warning_and_wrong_names_an_error(self) -> None:
        errors, warnings = self.judge(report(nods=None))
        self.assertEqual((errors, len(warnings)), ([], 1))
        self.assertIn("--head", warnings[0])
        self.assertEqual(self.judge(report(nods={"missing": ["Neck"], "through": []})), (["--head: no such bone in the one armature: Neck"], []))

    def test_skin_that_comes_through_is_a_warning_with_its_worst_pose_for_each_cloth(self) -> None:
        def skin(name: str, pose: str, area: float) -> dict:
            return {"name": name, "pose": pose, "area": area, "at": (0, 0, 1.3)}
        limit = check_rig.THROUGH_AREA
        found = [skin("Top, Knit", "nod 25", limit + 1), skin("Top, Knit", "nod 45", 14), skin("Shirt, Cotton", "turn 70", 20), skin("Scarf, Wool", "nod 45", limit)]
        errors, warnings = self.judge(report(nods={"missing": [], "through": found}))
        self.assertEqual((errors, len(warnings)), ([], 2))
        self.assertTrue(warnings[0].startswith("Shirt, Cotton: 20 square centimeters"), warnings[0])
        self.assertIn('Top, Knit: 14 square centimeters of skin come through it in the pose "nod 45"', warnings[1])


@unittest.skipUnless(importlib.util.find_spec("numpy"), "needs numpy, which Blender brings along")
class StretchTest(unittest.TestCase):
    def test_the_longest_direction_counts_and_turning_does_not(self) -> None:
        import numpy as np
        rest = np.array([(0, 0, 0), (1, 0, 0), (0, 1, 0)], float)
        corners = np.array([(0, 1, 2)])
        for name, moved, times in (("pulled in its plane", rest * (1, 4, 1), 4), ("pressed together", rest * (1, .2, 1), 1), ("turned upright", rest[:, [2, 0, 1]], 1),
                                   ("pulled at a slant", rest @ np.array([(2.5, 1.5, 0), (1.5, 2.5, 0), (0, 0, 1)]), 4)):
            with self.subTest(name=name):
                self.assertAlmostEqual(check_rig.stretch(rest, moved, corners)[0], times)
        self.assertEqual(check_rig.stretch(rest * (1, 0, 0), rest, corners)[0], 1)


@unittest.skipUnless(importlib.util.find_spec("numpy"), "needs numpy, which Blender brings along")
class NeckSkinTest(unittest.TestCase):
    def test_the_skin_is_the_piece_that_holds_both_bones(self) -> None:
        import numpy as np

        def sheet(x: float, low: float, high: float) -> list:
            return [(x, 0, low), (x + 1, 0, low), (x, 0, high), (x + 1, 0, high)]
        # The neck and the face are cut from one mesh and only share the places of their border. The hair is the largest piece.
        points = np.array(sheet(0, 0, 1) + sheet(0, 1, 2) + sheet(5, 0, 1) + sheet(9, 0, 9), float)
        triangles = np.array([(i, i + 1, i + 2) for i in range(0, 16, 4)] + [(i + 1, i + 3, i + 2) for i in range(0, 16, 4)])
        neck = np.array([1] * 4 + [0] * 4 + [.9] * 4 + [0] * 4, float)
        head = np.array([0] * 4 + [1] * 4 + [.1] * 4 + [1] * 4, float)
        self.assertEqual(check_rig.neck_skin(points, triangles, neck, head).tolist(), [True] * 8 + [False] * 8)


class PiecesTest(unittest.TestCase):
    def test_connected_vertices_share_one_piece(self) -> None:
        found = check_rig.pieces(6, [(0, 1), (3, 4), (1, 2)])
        self.assertEqual(len({found[0], found[1], found[2]}), 1)
        self.assertEqual(found[3], found[4])
        self.assertEqual(len(set(found)), 3)

    def test_lashes_stay_parts_and_the_face_stays_skin_in_each_layout(self) -> None:
        face, lash, body = .05, .0001, 3
        speech = {name: {"face", "tooth"} for name in check_rig.VISEMES} | {"vrc.v_sil": set()}
        smiles = {f"Smile{i}": {"face", "lash"} for i in range(5)}
        shrink = {f"Shrink{i}": {"body"} for i in range(40)}
        for name, moved in (("a face with lashes", smiles), ("a key that moves only lashes", smiles | {"Lashes": {"lash"}}),
                            ("a key that moves the whole body", smiles | {"Slim": {"face", "body"}}), ("more keys for the body than for the face", speech | shrink)):
            with self.subTest(name=name):
                limit = check_rig.smallest_skin({"face": face, "lash": lash, "tooth": lash, "body": body}, moved)
                self.assertTrue(lash < limit <= face, limit)

    def test_without_a_moving_piece_nothing_is_a_part(self) -> None:
        self.assertEqual(check_rig.smallest_skin({0: 1.0}, {"Blink": set()}), 0)


class RunTest(unittest.TestCase):
    def test_the_exit_code_and_the_report_file_follow_the_errors(self) -> None:
        for limit, code in ((100, 0), (99, 1)):
            with self.subTest(limit=limit), tempfile.TemporaryDirectory() as folder:
                out = Path(folder) / "report.json"
                argv = ["blender", "--", "a.blend", "--max-triangles", str(limit), "--json", str(out)]
                with mock.patch.object(check_rig, "collect", return_value=report()), mock.patch.object(check_rig.sys, "argv", argv), \
                        contextlib.redirect_stdout(io.StringIO()) as printed:
                    self.assertEqual(check_rig.main(), code)
                self.assertIn(f"RESULT {code} errors, 0 warnings", printed.getvalue())
                self.assertEqual(len(json.loads(out.read_text(encoding="utf-8"))["errors"]), code)

    def test_a_failure_of_the_check_itself_has_a_code_of_its_own(self) -> None:
        with mock.patch.object(check_rig, "main", side_effect=RuntimeError("broken")), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(check_rig.run(), 2)

    def test_arguments(self) -> None:
        args = check_rig.parse_args(["a.blend", "--key", "Blink", "--key", "Mouth*"])
        self.assertEqual((args.model, args.max_triangles, args.keys, args.report, args.thighs), ("a.blend", 70000, ["Blink", "Mouth*"], None, None))
        args = check_rig.parse_args(["a.blend", "--thighs", "Leg.L", "Leg.R", "--head", "Neck", "Head"])
        self.assertEqual((args.thighs, args.head), (["Leg.L", "Leg.R"], ["Neck", "Head"]))

    def test_open_vertices_are_those_of_edges_with_one_face(self) -> None:
        square, corner = SimpleNamespace(edge_keys=[(0, 1), (1, 2), (0, 2)]), SimpleNamespace(edge_keys=[(1, 2), (2, 3), (1, 3)])
        self.assertEqual(check_rig.open_vertices(SimpleNamespace(polygons=[square, corner])), {0, 1, 2, 3})
        closed = [SimpleNamespace(edge_keys=[(0, 1), (1, 2), (0, 2)])] * 2
        self.assertEqual(check_rig.open_vertices(SimpleNamespace(polygons=closed)), set())


if __name__ == "__main__":
    unittest.main()
