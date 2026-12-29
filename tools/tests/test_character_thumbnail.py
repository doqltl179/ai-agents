"""Tests for the script of the skill character-thumbnail-make. Those that write pictures need Pillow."""
from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[2] / "core" / "skills" / "character-thumbnail-make" / "contact_sheet.py"
spec = importlib.util.spec_from_file_location("contact_sheet", SCRIPT)
contact_sheet = importlib.util.module_from_spec(spec)
spec.loader.exec_module(contact_sheet)
PILLOW = importlib.util.find_spec("PIL") is not None


class PartsTest(unittest.TestCase):
    def test_a_part_is_given_as_shares_of_the_picture(self) -> None:
        self.assertEqual(contact_sheet.part("0,0.1,1,0.88"), (0, .1, 1, .88))
        for text in ("0,0,1", "0,0.9,1,0.1", "0,0,1.2,1", "0.5,0,0.5,1"):
            with self.subTest(text=text), self.assertRaises(argparse.ArgumentTypeError):
                contact_sheet.part(text)

    def test_a_size_needs_both_sides(self) -> None:
        self.assertEqual(contact_sheet.size("300x225"), (300, 225))
        for text in ("300", "0x20", "ax2", "3x"):
            with self.subTest(text=text), self.assertRaises(argparse.ArgumentTypeError):
                contact_sheet.size(text)

    def test_the_default_cover_gives_way_to_the_given_ones(self) -> None:
        self.assertEqual(contact_sheet.parse_args(["a.png", "--out", "o"]).cover, [(.69, .10, 1, .32)])
        self.assertEqual(contact_sheet.parse_args(["a.png", "--out", "o", "--cover", "0,0,0.5,0.5"]).cover, [(0, 0, .5, .5)])

    def test_pictures_fill_the_rows_from_the_left(self) -> None:
        gap, label = contact_sheet.GAP, contact_sheet.LABEL
        extent, corners = contact_sheet.places(4, 3, 100, 50)
        self.assertEqual(extent, (gap + 3 * (100 + gap), 2 * (50 + label + gap)))
        self.assertEqual(corners, [(gap, label), (112 + gap, label), (224 + gap, label), (gap, label + 50 + label + gap)])
        self.assertEqual(contact_sheet.places(1, 3, 100, 50)[0], (gap + 100 + gap, 50 + label + gap))

    def test_pictures_of_another_shape_are_named(self) -> None:
        self.assertEqual(contact_sheet.misshapen([(1200, 900), (800, 600), (800, 800)], (300, 225)), [2])


class SheetTest(unittest.TestCase):
    def run_main(self, *argv: str) -> tuple[int, str, str]:
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            code = contact_sheet.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_without_pillow_the_script_says_so(self) -> None:
        with mock.patch.dict("sys.modules", {"PIL": None}):
            code, _, err = self.run_main("a.png", "--out", "o")
        self.assertEqual(code, 2)
        self.assertIn("Pillow", err)

    @unittest.skipUnless(PILLOW, "needs Pillow")
    def test_two_sheets_are_written_and_the_numbers_go_on(self) -> None:
        from PIL import Image
        with tempfile.TemporaryDirectory() as folder:
            paths = [str(Path(folder) / f"{name}.png") for name in "ab"]
            for path in paths:
                Image.new("RGB", (400, 300), (0, 200, 0)).save(path)
            out = Path(folder) / "sheets"
            code, printed, _ = self.run_main(*paths, "--out", str(out), "--first", "7")
            self.assertEqual((code, printed.splitlines()), (0, [f"7 {paths[0]}", f"8 {paths[1]}"]))
            gap, label = contact_sheet.GAP, contact_sheet.LABEL
            with Image.open(out / "sheet_card.png") as card:
                self.assertEqual(card.size[0], gap + 2 * (300 + gap))
                self.assertEqual(card.getpixel((gap + 10, label + 10)), (0, 200, 0))
                self.assertEqual(card.getpixel((gap + 290, label + 10)), contact_sheet.COVERED)
            with Image.open(out / "sheet_large.png") as large:
                self.assertEqual(large.getpixel((gap + 10, label + 5)), (0, 66, 0))   # above the visible part
                self.assertEqual(large.getpixel((gap + 10, label + 100)), (0, 200, 0))

    @unittest.skipUnless(PILLOW, "needs Pillow")
    def test_transparent_pictures_an_old_pillow_and_a_folder_that_cannot_be_made(self) -> None:
        from PIL import Image, ImageFont
        font = ImageFont.load_default()
        with tempfile.TemporaryDirectory() as folder:
            path, out = Path(folder) / "clear.png", Path(folder) / "sheets"
            Image.new("RGBA", (400, 300), (255, 0, 255, 0)).save(path)
            with mock.patch.object(ImageFont, "load_default", lambda: font):   # the signature before Pillow 10.1
                self.assertEqual(self.run_main(str(path), "--out", str(out))[0], 0)
            with Image.open(out / "sheet_card.png") as card:
                self.assertEqual(card.getpixel((contact_sheet.GAP + 10, contact_sheet.LABEL + 10)), contact_sheet.PAPER)
            code, _, err = self.run_main(str(path), "--out", str(path))
            self.assertEqual(code, 2)
            self.assertIn("cannot write", err)

    @unittest.skipUnless(PILLOW, "needs Pillow")
    def test_a_picture_that_would_be_squeezed_or_cannot_be_read_stops_the_run(self) -> None:
        from PIL import Image
        with tempfile.TemporaryDirectory() as folder:
            square, text = Path(folder) / "square.png", Path(folder) / "text.png"
            Image.new("RGB", (300, 300)).save(square)
            text.write_text("no picture", encoding="utf-8")
            for path in (square, text, Path(folder) / "missing.png"):
                with self.subTest(path=path.name):
                    code, _, err = self.run_main(str(path), "--out", str(Path(folder) / "sheets"))
                    self.assertEqual(code, 2)
                    self.assertIn(path.name, err)


if __name__ == "__main__":
    unittest.main()
