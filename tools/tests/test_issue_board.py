"""Tests for the page builder of the skill github-issue-board."""
from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "core" / "skills" / "github-issue-board" / "build_board.py"
spec = importlib.util.spec_from_file_location("build_board", SCRIPT)
build_board = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build_board)

HOSTILE = "</script><img src=x onerror=alert(1)> @@LANG@@ & \u2028 \ufffd '\""


def issue(number: int, title: str = "Title") -> dict:
    return {"number": number, "title": title, "author": {"login": f"user{number}"},
            "url": f"https://github.com/o/r/issues/{number}", "updatedAt": "2026-12-20T01:02:03Z", "labels": []}


def sample() -> dict:
    return {
        "repo": "o/r", "language": "en",
        "decide": [{"issue": 1, "question": "Which one?", "why": "It is smaller.", "recommend": 2, "opener_can_write": True,
                    "options": [{"label": "A", "effect": "Slow"}, {"label": "B", "effect": "Fast"}]}],
        "confirm": [{"issue": 2, "check": "It rings", "who": "the user", "where": "on a phone"}],
        "act": [{"issue": 3, "step": "Fix it", "who": "an engineer", "reason": "It blocks #4"}],
        "wait": [{"issue": 4, "for": "#3", "again": "when #3 closes"}],
        "left_out": [{"issue": 5, "reason": "duplicate of #3"}],
    }


class BuildBoardTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)
        self.issues = [issue(n) for n in range(1, 6)]

    def build(self, board: object, encoding: str = "utf-8") -> subprocess.CompletedProcess:
        (self.dir / "board.json").write_text(json.dumps(board, ensure_ascii=False), encoding=encoding)
        (self.dir / "issues.json").write_text(json.dumps(self.issues, ensure_ascii=False), encoding=encoding)
        return subprocess.run([sys.executable, str(SCRIPT), *(str(self.dir / n) for n in ("board.json", "issues.json", "board.html"))],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")

    def block(self) -> str:
        page = (self.dir / "board.html").read_text(encoding="utf-8")
        return re.search(r'<script type="application/json" id="data">(.*?)</script>', page, re.S).group(1)

    def data(self) -> dict:
        return json.loads(self.block())

    def test_page_holds_every_group_with_what_was_fetched(self) -> None:
        result = self.build(sample())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("1 decide, 1 confirm, 1 act, 1 wait, 1 left_out", result.stdout)
        data = self.data()
        for group, number in (("decide", 1), ("confirm", 2), ("act", 3), ("wait", 4), ("left_out", 5)):
            entry = data[group][0]
            self.assertEqual((entry["issue"], entry["title"], entry["updatedAt"], entry["opener"]),
                             (number, "Title", "2026-12-20T01:02:03Z", f"user{number}"))
        self.assertIn(f"#1 asked {data['decide'][0]['asked']}", result.stdout)

    def test_issue_text_cannot_leave_the_data_block(self) -> None:
        self.issues[0]["title"] = HOSTILE
        board = sample()
        board["decide"][0]["question"] = HOSTILE
        board["labels"] = {"title": HOSTILE}
        self.assertEqual(self.build(board).returncode, 0)
        page = (self.dir / "board.html").read_text(encoding="utf-8")
        plain = build_board.TEMPLATE.read_text(encoding="utf-8")
        for markup in ("<script", "</script", "<img"):
            self.assertEqual(page.count(markup), plain.count(markup), markup)
        data = self.data()
        self.assertEqual((data["decide"][0]["title"], data["decide"][0]["question"]), (HOSTILE, HOSTILE))
        self.assertTrue(self.block().isascii(), "claude.ai refuses a page that holds a U+FFFD")

    def test_withheld_title_is_nowhere_on_the_page(self) -> None:
        board = sample()
        for group in build_board.FIELDS:
            board[group][0]["withhold"] = True
        self.issues = [issue(n, "Login can be bypassed") for n in range(1, 6)]
        self.assertEqual(self.build(board).returncode, 0)
        self.assertNotIn("bypassed", (self.dir / "board.html").read_text(encoding="utf-8"))
        board["wait"][0]["withhold"] = "yes"
        self.assertIn("error: wait #4: 'withhold' must be true or false", self.build(board).stderr)

    def test_issues_of_another_repository_are_refused(self) -> None:
        self.issues[2]["url"] = "https://github.com/victim/private/issues/3"
        self.assertIn("error: #3: https://github.com/victim/private/issues/3 is not an issue of o/r", self.build(sample()).stderr)

    def test_page_code_sets_text_only_as_text(self) -> None:
        code = build_board.TEMPLATE.read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|eval\(|setAttribute\(\"on", code))
        self.assertIsNone(re.search(r"(src|href)=\"?https?:|@import|url\(", code), "the page loads nothing from outside")

    def test_every_open_issue_is_in_exactly_one_place(self) -> None:
        board = sample()
        board["left_out"] = []
        board["wait"].append({"issue": 3, "for": "x", "again": "y"})
        board["act"].append({"issue": 9, "step": "x", "who": "y", "reason": "z"})
        result = self.build(board)
        self.assertEqual(result.returncode, 1)
        for problem in ("#5: must be in exactly one place, is in none", "#3: must be in exactly one place, is in act, wait",
                        "act #9: not in issues.json"):
            self.assertIn(f"error: {problem}", result.stderr)
        self.assertFalse((self.dir / "board.html").exists())

    def test_missing_and_unknown_fields_are_named(self) -> None:
        def broken(change) -> list[str]:
            board = sample()
            change(board)
            return build_board.find_problems(board, self.issues)
        for change, problem in (
                (lambda b: b.pop("wait"), "board.json: 'wait' must be a list, empty when it has no issue"),
                (lambda b: b.update(extra=1), "board.json: unknown field 'extra'"),
                (lambda b: b.update(repo=" "), "board.json: 'repo' must be a non-empty text"),
                (lambda b: b.update(language="ko_KR"), "board.json: 'language' must be a language tag"),
                (lambda b: b.update(language="Korean"), "board.json: 'language' must be a language tag"),
                (lambda b: b.update(labels={"titel": "x"}), "board.json: 'labels' may hold non-empty texts for "),
                (lambda b: b["confirm"][0].pop("where"), "confirm #2: 'where' must be a non-empty text"),
                (lambda b: b["act"][0].update(owner="x"), "act #3: unknown field 'owner'"),
                (lambda b: b["act"].append({"issue": True}), "act[1]: needs 'issue', the issue's number"),
                (lambda b: b["decide"][0].update(recommend=3), "decide #1: 'recommend' must be the number of an option, 1 to 2"),
                (lambda b: b["decide"][0].update(recommend=True), "decide #1: 'recommend' must be the number of an option, 1 to 2"),
                (lambda b: b["decide"][0].pop("opener_can_write"), "decide #1: 'opener_can_write' must be true or false"),
                (lambda b: b["decide"][0]["options"][0].update(label="A\n#7 (x, y): B"), "decide #1: an option's label must be one line"),
                (lambda b: b["decide"][0]["options"].pop(), "decide #1: 'options' must list at least two"),
                (lambda b: b["decide"][0]["options"][0].update(label="B"), "decide #1: two options have the same label")):
            with self.subTest(problem=problem):
                self.assertTrue(any(p.startswith(problem) for p in broken(change)), broken(change))
        self.assertEqual(broken(lambda b: None), [])

    def test_a_failed_build_names_the_file_and_leaves_the_old_page(self) -> None:
        self.assertEqual(self.build(sample()).returncode, 0)
        before = self.block()
        board = {**sample(), "labels": {"title": "\ud83d"}}
        (self.dir / "board.json").write_text(json.dumps(board), encoding="utf-8")
        command = [sys.executable, str(SCRIPT), *(str(self.dir / n) for n in ("board.json", "issues.json", "board.html"))]
        for problem, change in (("board.html: ", None), ("issues.json: ", "[")):
            with self.subTest(problem=problem):
                if change:
                    (self.dir / "issues.json").write_text(change, encoding="utf-8")
                result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
                self.assertEqual(result.returncode, 1)
                self.assertTrue(result.stderr.startswith("error: ") and problem in result.stderr, result.stderr)
                self.assertEqual(self.block(), before)

    def test_language_sets_the_writing_direction(self) -> None:
        for language, start in (("ko", '<html lang="ko" dir="ltr">'), ("ar-EG", '<html lang="ar-EG" dir="rtl">')):
            with self.subTest(language=language):
                self.assertEqual(self.build({**sample(), "language": language}).returncode, 0)
                self.assertIn(start, (self.dir / "board.html").read_text(encoding="utf-8"))

    def test_asked_changes_with_the_question_and_its_options_only(self) -> None:
        entry = sample()["decide"][0]
        before = build_board.asked(entry)
        self.assertEqual(build_board.asked({**entry, "why": "x", "recommend": 1}), before)
        self.assertNotEqual(build_board.asked({**entry, "question": "Which two?"}), before)
        self.assertNotEqual(build_board.asked({**entry, "options": entry["options"][::-1]}), before)

    def test_files_saved_by_windows_powershell_are_read(self) -> None:
        self.issues[0]["title"] = "한글 제목"
        for encoding in ("utf-16", "utf-8-sig"):
            with self.subTest(encoding=encoding):
                self.assertEqual(self.build(sample(), encoding).returncode, 0)
                self.assertEqual(self.data()["decide"][0]["title"], "한글 제목")

    def test_page_uses_exactly_the_labels_the_script_offers(self) -> None:
        code = build_board.TEMPLATE.read_text(encoding="utf-8")
        used = set(re.findall(r'data-label="(\w+)"', code)) | set(re.findall(r"labels\.(\w+)", code))
        used |= {"saving", "saved", "unsaved", "connecting"}   # Chosen by the state of the store.
        used |= {name for group, names in build_board.FIELDS.items() if group in ("confirm", "act", "wait") for name in names}
        self.assertEqual(used, set(build_board.LABELS))


if __name__ == "__main__":
    unittest.main()
