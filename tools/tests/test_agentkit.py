"""Tests for tools/agentkit.py. Run: python -m unittest discover -s tools/tests -v"""
from __future__ import annotations

import atexit
import contextlib
import datetime as dt
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))

import agentkit  # noqa: E402


def run(script: Path, *args: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(script), *args], cwd=cwd, capture_output=True,
                          text=True, encoding="utf-8")


INSTALLED: dict[str, tuple[Path, subprocess.CompletedProcess[str]]] = {}   # Per tool list: a copy of an install, see InstallTests.install


class FrontmatterTests(unittest.TestCase):
    def test_scalars_lists_and_quotes(self) -> None:
        text = ('---\nname: demo\ndescription: "Does X: then Y. Use when Z."\n'
                'tags: [a, "b, c", \'d\']\nitems:\n  - one\n  - "two"\nempty: []\n---\n# Body\n')
        meta, body = agentkit.parse_frontmatter(text)
        self.assertEqual(meta["name"], "demo")
        self.assertEqual(meta["description"], "Does X: then Y. Use when Z.")
        self.assertEqual(meta["tags"], ["a", "b, c", "d"])
        self.assertEqual(meta["items"], ["one", "two"])
        self.assertEqual(meta["empty"], [])
        self.assertEqual(body, "# Body\n")

    def test_no_frontmatter(self) -> None:
        meta, body = agentkit.parse_frontmatter("# Title\n")
        self.assertIsNone(meta)
        self.assertEqual(body, "# Title\n")

    def problems(self, block: str) -> list[str]:
        problems: list[str] = []
        meta, _ = agentkit.parse_frontmatter(f"---\n{block}\nlast: x\n---\n", problems)
        self.assertEqual(meta["last"], "x", "reading goes on after a problem")
        return problems

    def test_forms_that_are_read(self) -> None:
        for block in ("a: b", "a: \"b: c\"", "a: 'it''s'", "a: [b, \"c, d\"]", "a:\n  - b\n  - \"c\"", "a:\n- b\n- c",
                      "a:   # why\n  - b", "# note\n\na: b", "a:", "작성일: 2026-01-01", "last updated: b", "1st: b", "a.b : c",
                      "a:b"):
            with self.subTest(block=block):
                self.assertEqual(self.problems(block), [])
        self.assertEqual(agentkit.parse_frontmatter("---\na:  # why\n- b\n- c\n---\n")[0], {"a": ["b", "c"]})
        self.assertEqual(agentkit.parse_frontmatter("---\nlast updated : b: c\n작성일: d\n---\n")[0],
                         {"last updated": "b: c", "작성일": "d"})

    def test_forms_that_are_not_read_are_reported_once_per_key(self) -> None:
        cases = (("a: >-\n  b\n  c: d\n  - e", "line 2: 'a' starts a block scalar"),
                 ("a: |\n  b\n\n  c", "line 2: 'a' starts a block scalar"),
                 ("a: |2+\n    b", "line 2: 'a' starts a block scalar"),
                 ("a:\n  - >\n    b\n  - c", "line 3: 'a' starts a block scalar"),
                 ("a: b\n  c\n  d", "line 3: 'a' continues on this line"),
                 ("a: b\n  - c", "line 3: 'a' continues on this line"),
                 ("a:\n  b: c\n  d: e", "line 3: 'a' continues on this line"),
                 ("a: \"b\n  c\"", "line 2: 'a' opens with `\"` but the line does not end with `\"`"),
                 ("a: [b,\n  c]", "line 2: 'a' opens with `[` but the line does not end with `]`"),
                 ("a: [\"b\"]  # c", "line 2: 'a' opens with `[` but the line does not end with `]`"),
                 ("a b", 'line 2: "a b" is not `key: value`'),
                 ("a: b\n- c", 'line 3: "- c" is not `key: value`'),
                 ("a: b\n- c: d", 'line 3: "- c: d" is not `key: value`'),
                 ('"a": b', 'line 2: "\\"a\\": b" is not `key: value`'),
                 ("see https://e.com", 'line 2: "see https://e.com" is not `key: value`'),
                 ("a: b\na: c", "line 3: 'a' appears a second time"))
        for block, expected in cases:
            with self.subTest(block=block):
                problems = self.problems(block)
                self.assertEqual(len(problems), 1, problems)
                self.assertTrue(problems[0].startswith(f"frontmatter {expected}"), problems[0])


class PathTests(unittest.TestCase):
    def test_a_path_on_another_drive_stays_absolute(self) -> None:
        self.assertEqual(agentkit.rel(TOOLS / "agentkit.py", agentkit.KIT_ROOT), "tools/agentkit.py")
        with mock.patch.object(agentkit.os.path, "relpath", side_effect=ValueError("path is on mount 'D:', start on mount 'C:'")):
            self.assertEqual(agentkit.rel(agentkit.KIT_ROOT, Path(tempfile.gettempdir())), agentkit.KIT_ROOT.as_posix())


class LinkTests(unittest.TestCase):
    def test_rewrite_to_project_root(self) -> None:
        project = Path("/p")
        src = project / ".ai" / "kit" / "core" / "wiki" / "x"
        out = agentkit.rewrite_links("See [a](../y/a.md#part) and [web](https://e.com).", src, project)
        self.assertEqual(out, "See [a](.ai/kit/core/wiki/y/a.md#part) and [web](https://e.com).")

    def test_keep_links_inside_skill_folder_relative(self) -> None:
        project = Path("/p")
        src = project / ".ai" / "kit" / "core" / "skills" / "s"
        dest = project / ".claude" / "skills" / "s"
        out = agentkit.rewrite_links("[c](checklist.md) [w](../../wiki/a.md)", src, project, dest, src)
        self.assertEqual(out, "[c](checklist.md) [w](.ai/kit/core/wiki/a.md)")

    def test_fenced_code_untouched(self) -> None:
        text = "```\n[a](b.md)\n```"
        self.assertEqual(agentkit.rewrite_links(text, Path("/p/x"), Path("/p")), text)


class GlobTests(unittest.TestCase):
    def test_double_star(self) -> None:
        regex = agentkit.glob_re("core/wiki/**/*.md")
        self.assertTrue(regex.match("core/wiki/a.md"))
        self.assertTrue(regex.match("core/wiki/s/a.md"))
        self.assertFalse(regex.match("core/agents/a.md"))
        self.assertFalse(agentkit.glob_re("core/*.md").match("core/wiki/a.md"))


class ConditionTests(unittest.TestCase):
    def test_segments_follow_conditions(self) -> None:
        text = "a{{x| on}}{{y|Y|N}}{{x|1|0}}"
        self.assertEqual(agentkit.apply_conditions(text, {"x": True, "y": False}), "a onN1")
        self.assertEqual(agentkit.apply_conditions(text, {"x": False, "y": True}), "aY0")
        self.assertEqual(agentkit.condition_problems(text, {"x": True, "y": True}), [])

    def test_unknown_and_malformed_segments(self) -> None:
        problems = agentkit.condition_problems("{{z|a}} {{x|open", {"x": True})
        self.assertEqual(len(problems), 2)
        self.assertIn("unknown condition 'z'", problems[0])
        self.assertIn("malformed segment", problems[1])

    def test_issue_first_needs_a_platform(self) -> None:
        conditions = agentkit.profile_conditions({"policy": {"issue_first": True, "worktrees": True},
                                                  "hosting": {"platform": "none"}})
        self.assertEqual(conditions, {"platform": False, "issue-first": False, "worktrees": True})


class SkillListTests(unittest.TestCase):
    def test_without_skills_drops_names_bullets_and_sections(self) -> None:
        body = "# A\n\n## Skills\n- `a`, `b`\n- `c`\n\n## Output\n- x\n"
        self.assertEqual(agentkit.without_skills(body, {"b", "c"}), "# A\n\n## Skills\n- `a`\n\n## Output\n- x\n")
        self.assertEqual(agentkit.without_skills(body, {"a", "b", "c"}), "# A\n\n## Output\n- x\n")
        self.assertEqual(agentkit.without_skills(body, set()), body)
        self.assertEqual(agentkit.without_skills("# A\n", {"a"}), "# A\n")


class SkillArrowTests(unittest.TestCase):
    def test_only_a_bullet_whose_one_arrow_leads_to_absent_skills_goes(self) -> None:
        kept = ["- A → `here`.", "- B, not `gone` → report it.", "- C → `gone` or `here`.", "- D → `gone`; E → the owner.",
                "- F `gone`."]
        body = "# T\n\n## Do Not Use When\n{}\n\n## Steps\n1. X → `gone`\n"
        text = body.format("\n".join([kept[0], "- G `here` → `gone`.", "- H → `gone`, then `away`.", *kept[1:]]))
        self.assertEqual(agentkit.without_arrows(text, {"gone", "away"}), body.format("\n".join(kept)))
        self.assertEqual(agentkit.without_arrows(text, set()), text)


class ReleaseTagTests(unittest.TestCase):
    def test_picks_highest_semver_tag(self) -> None:
        output = ("a1\trefs/tags/v0.9.0\nb2\trefs/tags/v0.10.0\nc3\trefs/tags/v0.2.1\n"
                  "d4\trefs/tags/nightly\ne5\trefs/tags/v1.0.0-rc.1\n")
        self.assertEqual(agentkit.latest_release_tag(output), "v0.10.0")

    def test_no_release_tag(self) -> None:
        self.assertIsNone(agentkit.latest_release_tag("a1\trefs/tags/nightly\n"))
        self.assertIsNone(agentkit.latest_release_tag(""))


class ChangelogBetweenTests(unittest.TestCase):
    def test_sections_after_old_up_to_new_oldest_first(self) -> None:
        text = ("# Changelog\n\nIntro.\n\n## [Unreleased]\n\n### Added\n- next\n\n"
                "## [1.10.0] - 2026-03-01\n\n### Migration\n1. step c1\n2. step c2\n\n"
                "## [1.9.1] - 2026-02-01\n\n### Fixed\n- b\n\n"
                "## [1.9.0] - 2026-01-01\n\n### Migration\n1. step a1\n\n"
                "## [1.8.0] - 2025-12-01\n\n### Added\n- old\n")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "CHANGELOG.md"
            path.write_text(text, encoding="utf-8")
            notes = agentkit.changelog_between(path, "1.8.0", "1.10.0")
            self.assertEqual(notes, "## [1.9.0] - 2026-01-01\n\n### Migration\n1. step a1\n\n"
                                    "## [1.9.1] - 2026-02-01\n\n### Fixed\n- b\n\n"
                                    "## [1.10.0] - 2026-03-01\n\n### Migration\n1. step c1\n2. step c2")
            self.assertEqual(agentkit.changelog_between(path, "1.8.0", "1.9.1"),
                             "## [1.9.0] - 2026-01-01\n\n### Migration\n1. step a1\n\n"
                             "## [1.9.1] - 2026-02-01\n\n### Fixed\n- b")
            self.assertEqual(agentkit.changelog_between(path, "1.10.0", "1.10.0"), "")
            self.assertEqual(agentkit.changelog_between(Path(tmp) / "missing.md", "1.0.0", "2.0.0"), "")


class ProfileUpdateNoticeTests(unittest.TestCase):
    OLD = {"policy": {"integration_branch": "develop", "issue_first": True, "worktree_root": ".worktrees"},
           "docs": {"locales": [], "glossary": ".ai/project/wiki/glossary.md"}}
    NEW = {"policy": {"integration_branch": "main", "issue_first": False, "worktree_root": ".worktrees"},
           "docs": {"glossary": ""}}

    def notices(self, user: dict) -> list[str]:
        return agentkit.profile_update_notices(user, self.OLD, self.NEW)

    def test_unset_key_whose_default_changes(self) -> None:
        notices = self.notices({})
        self.assertEqual(len(notices), 3, notices)
        self.assertIn('the default of policy.integration_branch changes from "develop" to "main"; '
                      'setting integration_branch = "develop" under [policy]', notices[0])
        self.assertIn("issue_first = true under [policy]", notices[1])
        self.assertIn('glossary = ".ai/project/wiki/glossary.md" under [docs]', notices[2])
        self.assertFalse(any("worktree_root" in n or "locales" in n for n in notices), notices)

    def test_set_key_the_kit_no_longer_reads(self) -> None:
        user = {"docs": {"locales": ["ko"]}, "commands": {"test_editmode": "unity"}, "bindings": {"x": {"paths": []}}}
        notices = self.notices(user)
        removed = [n for n in notices if "locales" in n]
        self.assertEqual(len(removed), 1, notices)
        self.assertIn("sets docs.locales, which the kit no longer reads; follow the Migration notes", removed[0])
        self.assertNotIn("None", removed[0])
        self.assertFalse(any("test_editmode" in n or "bindings" in n for n in notices), notices)

    def test_set_key_holding_old_or_own_value(self) -> None:
        user = {"policy": {"integration_branch": "develop", "issue_first": False},
                "docs": {"glossary": "docs/glossary.md"}}
        self.assertEqual(self.notices(user), [
            'profile: policy.integration_branch still holds the old default "develop"; the new default is "main". '
            'Set integration_branch = "main" under [policy] to adopt it, or keep it on purpose.'])

    def test_set_key_holding_old_default_outside_explicit_sections(self) -> None:
        notices = agentkit.profile_update_notices({"release": {"tag_pattern": "v{version}"}},
                                                  {"release": {"tag_pattern": "v{version}"}},
                                                  {"release": {"tag_pattern": "{version}"}})
        self.assertEqual(notices, [
            'profile: release.tag_pattern still holds the old default "v{version}"; the new default is "{version}". '
            "Remove the key to adopt it, or keep it on purpose."])

    def test_toml_values(self) -> None:
        self.assertEqual(agentkit.toml_value(["develop", "main"]), '["develop", "main"]')
        self.assertEqual(agentkit.toml_value({"README.md": "docs/{locale}/README.md"}),
                         '{ "README.md" = "docs/{locale}/README.md" }')
        self.assertEqual(agentkit.toml_value(0), "0")


class ProfileShapeTests(unittest.TestCase):
    TEMPLATE = agentkit.CORE / "templates" / "project" / "profile.toml"

    def shape(self, text: str) -> agentkit.Report:
        report = agentkit.Report()
        schema = agentkit.profile_schema(agentkit.tomllib.loads(self.TEMPLATE.read_text(encoding="utf-8")))
        agentkit.check_profile_shape(report, agentkit.tomllib.loads(text), schema)
        return report

    def test_template_and_project_named_entries_fit(self) -> None:
        own = ('[commands]\ntest_editmode = "unity"\n[stack_paths]\npython = ["src/**"]\n[models.claude]\ndeep = "opus"\n'
               '[bindings.x]\npaths = ["a/**"]\nstacks = []\ncommands = ["test"]\nnotes = "n"\ntools.claude = ["mcp__x__*"]\n'
               '[[release.packages]]\nname = "a"\nversion_file = "b"\nchangelog = "c"\ntag_pattern = "a/v{version}"\n')
        for text in (self.TEMPLATE.read_text(encoding="utf-8"), own, ""):
            report = self.shape(text)
            self.assertEqual((report.errors, report.warnings), ([], []))

    def test_template_shows_every_key_of_the_open_parts(self) -> None:
        text = self.TEMPLATE.read_text(encoding="utf-8")
        for key in (*agentkit.PROFILE_OPEN["bindings"]["*"], *agentkit.PROFILE_OPEN["release"]["packages"][0]):
            self.assertRegex(text, rf"(?m)^# {key}\b[.\w]* = ")
        for section in agentkit.PROFILE_OPEN:
            self.assertRegex(text, rf"(?m)^(# )?\[+{section}\b")

    def test_unknown_keys_and_sections_are_warnings(self) -> None:
        cases = (('[policy]\nintegration_brnch = "develop"',
                  "profile policy.integration_brnch: the kit does not read this key; did you mean 'integration_branch'?"),
                 ('[hostng]\nplatform = "github"', "profile [hostng]: the kit does not read this section; did you mean 'hosting'?"),
                 ('[docs]\nlocales = ["ko"]', "profile docs.locales: the kit does not read this key"),   # Close to nothing
                 ('[bindings.x]\npath = ["a/**"]',
                  "profile bindings.x.path: the kit does not read this key; did you mean 'paths'?"),
                 ('[[release.packages]]\nversion = "a"', "profile release.packages[0].version: the kit does not read this key"),
                 ("qqq = 1", "profile qqq: the kit does not read this key"))
        for text, expected in cases:
            with self.subTest(text=text):
                report = self.shape(text)
                self.assertEqual(report.errors, [])
                self.assertEqual(len(report.warnings), 1, report.warnings)
                self.assertEqual(report.warnings[0], expected)

    def test_values_of_another_type_are_errors(self) -> None:
        cases = (('[policy]\nissue_first = "false"', 'policy.issue_first: must be true or false, without quotes, not "false"'),
                 ('[policy]\nmax_parallel_units = "2"', 'policy.max_parallel_units: must be a whole number, without quotes, not "2"'),
                 ("[policy]\nmax_parallel_units = true", "policy.max_parallel_units: must be a whole number, without quotes, not true"),
                 ("[hosting]\nplatform = false", "hosting.platform: must be a string, not false"),
                 ('[agents]\nenabled = "*"', 'agents.enabled: must be a list of strings, not "*"'),
                 ("[hosting]\narea_labels = [1]", "hosting.area_labels: must be a list of strings, not [1]"),
                 ('[commands]\nown = ["a"]', 'commands.own: must be a string, not ["a"]'),
                 ('[stack_paths]\npython = "src/**"', 'stack_paths.python: must be a list of strings, not "src/**"'),
                 ('[bindings.x]\npaths = "a/**"', 'bindings.x.paths: must be a list of strings, not "a/**"'),
                 ('[bindings]\nx = ["a"]', 'bindings.x: must be a table, not ["a"]'),
                 ("[models.claude]\ndeep = 1", "models.claude.deep: must be a string, not 1"),
                 ('[release]\npackages = ["a"]', "release.packages: must be a list of tables, each under its own [[release.packages]]"),
                 ("policy = 1", "policy: must be a table, not 1"))
        for text, expected in cases:
            with self.subTest(text=text):
                report = self.shape(text)
                self.assertEqual((report.errors, report.warnings), ([f"profile {expected}"], []))


class OverlayTemplateTests(unittest.TestCase):
    def test_profile_and_glossary_left_out(self) -> None:
        root = agentkit.CORE / "templates" / "project"
        names = [agentkit.rel(p, root) for p in agentkit.overlay_templates()]
        self.assertTrue((root / agentkit.GLOSSARY_TEMPLATE).is_file(), "the glossary template stays in the kit")
        self.assertNotIn(agentkit.GLOSSARY_TEMPLATE, names)
        self.assertNotIn("profile.toml", names)
        self.assertIn("wiki/README.md", names)


class CapacityTests(unittest.TestCase):
    CLASSES = [("light", 0.5, 1.0), ("standard", 2.0, 0.5), ("heavy", 6.0, 0.25)]

    def test_small_machine_is_limited_by_memory(self) -> None:
        reserve, result = agentkit.recommend_concurrency(8, 4, 8, self.CLASSES, 0.25, 2, 0)
        self.assertEqual(reserve, 2)
        self.assertEqual(result["light"], (4, "memory", False))
        self.assertEqual(result["standard"], (1, "memory", False))
        self.assertEqual(result["heavy"], (1, "memory", True))

    def test_policy_cap_and_unknown_memory(self) -> None:
        _, capped = agentkit.recommend_concurrency(64, 40, 16, self.CLASSES, 0.25, 2, 2)
        self.assertEqual(capped["light"], (2, "policy.max_parallel_units", False))
        reserve, unknown = agentkit.recommend_concurrency(None, None, 4, self.CLASSES, 0.25, 2, 0)
        self.assertIsNone(reserve)
        self.assertEqual(unknown["heavy"], (1, "CPU", False))

    def test_capacity_command_runs(self) -> None:
        result = run(TOOLS / "agentkit.py", "capacity", cwd=agentkit.KIT_ROOT)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("recommended concurrent units", result.stdout)
        self.assertIn("free disk", result.stdout)


class ExcerptAndStampTests(unittest.TestCase):
    DOC = ("---\nvolatility: stable\nreviewed: 2020-01-01\n# a comment, not a heading\n---\n# Title\n\n"
           "## Rules\n\nKeep it.\n\n````markdown\n## Not A Heading\n```\n````\n### Detail\nMore.\n\n## Next\nLast.\n")

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Path(self.tmp.name)
        self.doc = self.project / "docs" / "rules.md"
        self.doc.parent.mkdir()
        self.doc.write_bytes(self.DOC.encode("utf-8"))

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def cli(self, *args: str) -> tuple[int, str]:
        import contextlib
        import io
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = agentkit.main(["--project", str(self.project), *args])
        return code, out.getvalue()

    def stamp(self) -> str:
        code, out = self.cli("stamp", "docs/rules.md")
        self.assertEqual(code, 0, out)
        return out.strip()

    def test_check_reports_ok_changed_and_missing(self) -> None:
        stamp = self.stamp()
        self.assertRegex(stamp, r"^docs/rules\.md@[0-9a-f]{12}$")
        self.assertEqual(self.cli("stamp", "--check", stamp), (0, f"ok      {stamp}\n"))
        self.doc.write_bytes(self.DOC.replace("\n", "\r\n").encode("utf-8"))
        self.assertEqual(self.cli("stamp", "--check", stamp)[0], 0, "line endings alone do not change the stamp")
        self.doc.write_bytes(self.DOC.replace("Keep it.", "Drop it.").encode("utf-8"))
        code, out = self.cli("stamp", "--check", stamp)
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith(f"changed {stamp} (now docs/rules.md@"), out)
        self.doc.rename(self.doc.with_name("moved.md"))
        self.assertEqual(self.cli("stamp", "--check", stamp), (1, f"missing {stamp}\n"))
        code, out = self.cli("stamp", "--check", "docs/rules.md")
        self.assertEqual(code, 1)
        self.assertIn("not a stamp", out)

    def test_excerpt_prints_the_section_with_its_stamp_and_review_state(self) -> None:
        code, out = self.cli("excerpt", "docs/rules.md#Rules")
        self.assertEqual(code, 0, out)
        head, _, rest = out.partition("`````\n")
        self.assertEqual(head, f"excerpt: docs/rules.md#Rules\nstamp: {self.stamp()}\n"
                               "freshness: stable, reviewed 2020-01-01, review due 2020-12-31 (overdue)\n")
        body = rest.split("\n`````\n")[0]
        self.assertTrue(body.startswith("## Rules\n"), body)
        self.assertIn("## Not A Heading", body, "a heading inside a code fence does not end the section")
        self.assertTrue(body.endswith("### Detail\nMore."), "a deeper heading stays in the section")
        self.assertNotIn("## Next", body)
        code, out = self.cli("excerpt", "docs/rules.md:7-8")
        self.assertEqual(code, 0, out)
        self.assertIn("excerpt: docs/rules.md:7-8\n", out)
        self.assertIn("```\n\n## Rules\n```", out)

    def test_excerpt_refuses_long_parts_and_reports_bad_references(self) -> None:
        (self.project / "long.md").write_text("line\n" * (agentkit.EXCERPT_MAX_LINES + 1), encoding="utf-8")
        code, out = self.cli("excerpt", "long.md")
        self.assertEqual(code, 0, out)
        self.assertIn("stamp: long.md@", out)
        self.assertIn(f"not excerpted: {agentkit.EXCERPT_MAX_LINES + 1} lines", out)
        self.assertNotIn("```", out)
        code, out = self.cli("excerpt", "docs/rules.md#Missing")
        self.assertEqual(code, 1)
        self.assertIn("its sections: «Title», «Rules», «Detail», «Next»", out, "frontmatter comments are not headings")
        self.assertEqual(self.cli("excerpt", "docs/rules.md:40-41")[0], 1)
        with tempfile.TemporaryDirectory() as other:
            outside = Path(other) / "outside.md"
            outside.write_text("# Outside\n", encoding="utf-8")
            for ref in (str(outside), str(Path("..") / Path(other).name / "outside.md")):
                code, out = self.cli("excerpt", ref)
                self.assertEqual(code, 1, ref)
                self.assertIn("no such file inside the project", out)
                self.assertEqual(self.cli("stamp", ref)[0], 1, ref)

    def test_excerpt_limit_is_inclusive(self) -> None:
        (self.project / "edge.md").write_text("line\n" * agentkit.EXCERPT_MAX_LINES, encoding="utf-8")
        code, out = self.cli("excerpt", "edge.md")
        self.assertEqual(code, 0, out)
        self.assertIn("```\nline\n", out)
        self.assertNotIn("not excerpted", out)

    def test_paths_with_hash_odd_files_and_inline_backticks(self) -> None:
        sharp = self.project / "docs" / "c#.md"
        sharp.write_text("# C# Notes\n\n## Use C# here\nText.\n", encoding="utf-8")
        code, out = self.cli("stamp", "docs/c#.md")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.cli("stamp", "--check", out.strip())[0], 0)
        code, out = self.cli("excerpt", "docs/c#.md#Use C# here")
        self.assertEqual(code, 0, out)
        self.assertIn("excerpt: docs/c#.md#Use C# here\n", out)
        (self.project / "phase.md").write_text("# Plan\n## Phase 1:2-3\nFirst.\n## Phase 2\n", encoding="utf-8")
        code, out = self.cli("excerpt", "phase.md#Phase 1:2-3")
        self.assertEqual(code, 0, out)
        self.assertIn("## Phase 1:2-3\nFirst.\n```", out, "a section name may end like a line range")
        (self.project / "inline.md").write_text("# T\n```x``` is inline code\n## After\nText.\n", encoding="utf-8")
        code, out = self.cli("excerpt", "inline.md#After")
        self.assertEqual(code, 0, out)
        (self.project / "tilde.md").write_text("## A\n~~~\n## In Fence\n~~~\n## B\n", encoding="utf-8")
        code, out = self.cli("excerpt", "tilde.md#A")
        self.assertIn("## In Fence", out)
        self.assertNotIn("## B", out)
        (self.project / "bin.dat").write_bytes(bytes([0xFF, 0xFE, 0]) + b"binary")
        (self.project / "empty.md").write_text("---\nvolatility:\nreviewed: 2020-01-01\n---\n# Empty\n", encoding="utf-8")
        (self.project / "impossible.md").write_text("---\nvolatility: stable\nreviewed: 2020-02-30\n---\n# Bad Date\n",
                                                    encoding="utf-8")
        code, out = self.cli("excerpt", "bin.dat", "empty.md", "impossible.md")
        self.assertEqual(code, 1, out)
        self.assertIn("error: bin.dat: not a UTF-8 text file\n\nexcerpt: empty.md\n", out, "one bad file does not stop the rest")
        self.assertIn("excerpt: impossible.md\n", out)
        self.assertNotIn("freshness:", out)
        self.assertEqual(self.cli("stamp", "bin.dat")[0], 0)

    def test_stamp_matches_the_kit_manifest_digest(self) -> None:
        digests = agentkit.copy_payload(agentkit.KIT_ROOT, self.project / ".ai" / "kit")
        code, out = self.cli("stamp", ".ai/kit/core/START.md")
        self.assertEqual(code, 0, out)
        self.assertTrue(digests["core/START.md"].startswith(out.strip().split("@")[1]))


class KitRepositoryTests(unittest.TestCase):
    def test_kit_repository_is_consistent(self) -> None:
        result = run(TOOLS / "agentkit.py", "check", cwd=agentkit.KIT_ROOT)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_cli_line_lists_every_subcommand_but_install(self) -> None:
        usage = agentkit.build_parser().format_usage()
        subcommands = re.search(r"\{([a-z,]+)\}", usage).group(1).split(",")
        self.assertIn("install", subcommands)
        agents_md = agentkit.Renderer(agentkit.Kit(agentkit.KIT_ROOT)).render().files["AGENTS.md"]
        line = "|".join(c for c in subcommands if c != "install")
        self.assertIn(f"CLI: `python tools/agentkit.py <{line}>`", agents_md)

    def test_freshness_fields_are_required_only_in_the_kit(self) -> None:
        kit = agentkit.Kit(agentkit.KIT_ROOT)
        for doc in kit.pages:
            if doc.path.name == "README.md":
                doc.meta.pop("reviewed", None)
        report = agentkit.Report()
        agentkit.validate(kit, report)
        missing = [e for e in report.errors if "missing frontmatter 'reviewed'" in e]
        self.assertIn("core/wiki/README.md: missing frontmatter 'reviewed'", missing)
        self.assertFalse([e for e in missing if e.startswith(".ai/project/")], missing)

    def test_radar_items_past_their_interval_are_overdue(self) -> None:
        parse_table = agentkit.parse_table

        def watchlist(*items: list[str]):
            return mock.patch.object(agentkit, "parse_table",
                                     lambda path, name: list(items) if name == "watchlist" else parse_table(path, name))

        def freshness(day: str, show_all: bool = False) -> tuple[int, list[str]]:
            """The exit code and the radar lines of `freshness --strict` on a day."""
            out = io.StringIO()
            with mock.patch.object(agentkit, "today", lambda: dt.date.fromisoformat(day)), contextlib.redirect_stdout(out):
                code = agentkit.cmd_freshness(agentkit.Kit(agentkit.KIT_ROOT), show_all, True, False)
            return code, [line for line in out.getvalue().split("\n") if "tech radar" in line]

        with watchlist(["Some CLI", "tool", "2020-01-01", "30"], ["Some standard", "standard", "2020-01-01", "90"]):
            self.assertEqual(freshness("2020-01-31"), (0, ["0 overdue of 2 tech radar item(s)"]), "due, not yet overdue")
            self.assertEqual(freshness("2020-02-01"), (1, ["OVERDUE  due 2020-01-31  30 days   tech radar: Some CLI",
                                                           "1 overdue of 2 tech radar item(s) (run kit-trend-scan)"]))
            self.assertIn("ok       due 2020-03-31  90 days   tech radar: Some standard", freshness("2020-02-01", True)[1])
        for row in (["Some CLI", "tool", "2020-02-30", "30"], ["Some CLI", "tool", "2020-01-01", "monthly"], ["Some CLI"]):
            with self.subTest(row=row), watchlist(row):
                report = agentkit.Report()
                agentkit.validate(agentkit.Kit(agentkit.KIT_ROOT), report)
                self.assertEqual([e.split(" must ")[0] for e in report.errors],
                                 ["core/wiki/evolution/tech-radar.md: watchlist item 'Some CLI'"])
                with self.assertRaisesRegex(SystemExit, "watchlist item 'Some CLI'"):
                    freshness("2020-01-31")

    def test_a_break_in_a_marked_table_stops_the_command(self) -> None:
        marker, head, line, first, second = "<!-- agentkit:table t -->", "| Item | Days |", "|---|---|", "| `a` | 1 |", "| b | 2 |"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "page.md"

            def rows(*lines: str) -> list[list[str]]:
                path.write_text("\n".join(["# Page", *lines]), encoding="utf-8")
                return agentkit.parse_table(path, "t")

            whole = [["a", "1"], ["b", "2"]]
            self.assertEqual(rows(marker, "", head, line, first, second, "", "Text.", "", "| x | y |"), whole)
            self.assertEqual(rows(marker, head, line, first, second), whole)
            for name, number, lines in [
                ("text before the table", 3, [marker, "Text.", "", head, line, first, second]),
                ("first row without its bar", 5, [marker, head, line, first[2:], second]),
                ("later row without its bar", 6, [marker, head, line, first, second[2:]]),
                ("blank line inside", 7, [marker, head, line, first, "", second]),
            ]:
                with self.subTest(name), self.assertRaisesRegex(SystemExit, f"table 't' in .* breaks at line {number}:"):
                    rows(*lines)
            with self.assertRaisesRegex(SystemExit, "table 't' in .* has no rows"):
                rows(marker, head, line, "", "Text.")

    def test_impossible_review_dates_are_errors(self) -> None:
        kit = agentkit.Kit(agentkit.KIT_ROOT)
        page = next(doc for doc in kit.pages if doc.origin == "core")
        page.meta["reviewed"] = "2026-02-30"
        report = agentkit.Report()
        agentkit.validate(kit, report)
        self.assertIn(f"{agentkit.rel(page.path, kit.project)}: reviewed must be a real date in YYYY-MM-DD", report.errors)

    def test_budget_overruns_are_errors_only_in_kit_files(self) -> None:
        kit = agentkit.Kit(agentkit.KIT_ROOT)
        kit.budgets = [(agentkit.glob_re(p), p, 1) for p in ("core/START.md", ".ai/project/lessons.md", "AGENTS.md")]
        report = agentkit.Report()
        agentkit.check_budgets(kit, report, {"AGENTS.md": "a\nb\n"})
        self.assertEqual([e.split(":")[0] for e in report.errors], ["core/START.md"])
        self.assertEqual(sorted(w.split(":")[0] for w in report.warnings), [".ai/project/lessons.md", "AGENTS.md"])

    def test_keys_with_fixed_values(self) -> None:
        cases = (("hosting", "platform", ("github", "none"), ("gitlab", "", "None")),
                 ("policy", "commit_convention", ("conventional", "none"), ("convetional", "")),
                 ("policy", "review_gate", ("all", "non-trivial", "none"), ("sometimes", "nontrivial", "")))
        for section, key, allowed, refused in cases:
            for value in (*allowed, *refused):
                with self.subTest(key=key, value=value):
                    kit = agentkit.Kit(agentkit.KIT_ROOT)
                    kit.profile[section][key] = value
                    report = agentkit.Report()
                    agentkit.validate_profile(kit, report)
                    choices = ", ".join(f'"{choice}"' for choice in allowed)
                    self.assertEqual([e for e in report.errors if e.startswith(f"profile {section}.{key}:")],
                                     [] if value in allowed else [f'profile {section}.{key}: "{value}" is not one of {choices}'])

    def test_new_core_scaffolds_keep_freshness_fields(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for part in ("core", "tools", ".ai/project"):
                shutil.copytree(agentkit.KIT_ROOT / part, root / part, ignore=shutil.ignore_patterns("__pycache__"))
            shutil.copy(agentkit.KIT_ROOT / "VERSION", root / "VERSION")
            script = root / "tools" / "agentkit.py"
            cases = ((["page", "probe-page"], root / "core" / "wiki" / "probe-page.md"),
                     (["skill", "probe-skill", "--category", "docs"], root / "core" / "skills" / "probe-skill" / "SKILL.md"),
                     (["agent", "probe-agent", "--department", "quality"], root / "core" / "agents" / "quality" / "probe-agent.md"))
            for args, path in cases:
                with self.subTest(kind=args[0]):
                    result = run(script, "new", *args, "--core", cwd=root)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    meta, _ = agentkit.parse_frontmatter(path.read_text(encoding="utf-8"))
                    self.assertTrue({"volatility", "reviewed"} <= set(meta), path)

    def test_duplicate_core_names_are_errors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for part in ("core", "tools"):
                shutil.copytree(agentkit.KIT_ROOT / part, root / part, ignore=shutil.ignore_patterns("__pycache__"))
            for kind, first, second in (("agents", "quality", "governance"), ("stacks", "languages", "frameworks")):
                name = "code-reviewer.md" if kind == "agents" else "python.md"
                shutil.copy(root / "core" / kind / first / name, root / "core" / kind / second / name)
            result = run(root / "tools" / "agentkit.py", "check", cwd=root)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("error: core/agents/quality/code-reviewer.md: duplicate agent name 'code-reviewer' "
                          "(also core/agents/governance/code-reviewer.md)", result.stdout)
            self.assertIn("error: core/stacks/languages/python.md: duplicate stack pack id 'python' "
                          "(also core/stacks/frameworks/python.md)", result.stdout)

    def test_carries_mark_matches_what_the_renderer_writes(self) -> None:
        kit = agentkit.Kit(agentkit.KIT_ROOT)
        kit.profile["tools"]["targets"] = ["claude", "codex", "copilot", "grok", "gemini", "antigravity"]
        for relpath, content in agentkit.Renderer(kit).render().files.items():
            text = content if isinstance(content, str) else content.decode("utf-8")
            self.assertEqual(agentkit.carries_mark(relpath), agentkit.GEN_MARK in text, relpath)

    def test_kit_repository_renders_its_own_skills(self) -> None:
        files = agentkit.Renderer(agentkit.Kit(agentkit.KIT_ROOT)).render().files
        self.assertIn(".claude/skills/kit-stack-add/SKILL.md", files)


class InstallTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Path(self.tmp.name) / "demo"
        self.project.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=self.project, check=True)
        self.script = self.project / ".ai" / "kit" / "tools" / "agentkit.py"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def install(self, tools: str = "claude,codex,copilot,grok,gemini,antigravity",
                fresh: bool = False) -> subprocess.CompletedProcess[str]:
        """Install the kit into the project. An install into an empty project gives the same files every time and is slow, so
        the first one per tool list is kept and copied into later projects. A project that holds files already gets an install
        of its own, and so does a test that is about `install` itself (`fresh`)."""
        empty = [path.name for path in self.project.iterdir()] == [".git"]
        if not fresh and empty and tools in INSTALLED:
            kept, result = INSTALLED[tools]
            shutil.copytree(kept, self.project, dirs_exist_ok=True)
            return result
        result = run(TOOLS / "agentkit.py", "install", str(self.project), "--tools", tools, cwd=self.project)
        if not fresh and empty and result.returncode == 0:
            folder = Path(tempfile.mkdtemp())
            atexit.register(shutil.rmtree, folder, ignore_errors=True)
            shutil.copytree(self.project, folder / "kept", ignore=shutil.ignore_patterns(".git"))
            INSTALLED[tools] = folder / "kept", result
        return result

    def bind(self) -> None:
        profile = self.project / ".ai" / "project" / "profile.toml"
        text = profile.read_text(encoding="utf-8")
        text += ('\n[agents]\nenabled = ["@governance", "@quality", "@documentation", "@release", "web-frontend-engineer"]\n'
                 '\n[bindings.web-frontend-engineer]\npaths = ["web/**"]\nstacks = ["typescript", "react"]\n')
        profile.write_text(text, encoding="utf-8")

    def test_install_sync_and_check(self) -> None:
        result = self.install(fresh=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.bind()
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        check = run(self.script, "check", cwd=self.project)
        self.assertEqual(check.returncode, 0, check.stdout)
        for relpath in ["AGENTS.md", "CLAUDE.md", "GEMINI.md", ".github/copilot-instructions.md",
                        ".claude/agents/web-frontend-engineer.md", ".github/agents/web-frontend-engineer.agent.md",
                        ".codex/agents/web-frontend-engineer.toml", ".claude/skills/git-branch-start/SKILL.md",
                        ".agents/skills/git-branch-start/SKILL.md", ".claude/rules/stack-typescript.md",
                        ".github/instructions/stack-react.instructions.md", ".cursor/rules/stack-react.mdc",
                        ".cursor/agents/web-frontend-engineer.md",
                        ".agents/agents/web-frontend-engineer.md", ".agents/rules/stack-react.md",
                        ".ai/generated/catalog.md", ".ai/project/profile.toml", ".claude/skills/translate/SKILL.md"]:
            self.assertTrue((self.project / relpath).exists(), relpath)
        self.assertFalse((self.project / ".ai" / "project" / "wiki" / "glossary.md").exists(), "install never copies the glossary")
        self.assertFalse((self.project / ".github" / "skills").exists(), "copilot skills duplicate claude/codex skills")
        agent = (self.project / ".claude" / "agents" / "web-frontend-engineer.md").read_text(encoding="utf-8")
        self.assertIn("`web/**`", agent)
        self.assertIn(".ai/kit/core/stacks/frameworks/react.md", agent)
        reviewer = (self.project / ".claude" / "agents" / "code-reviewer.md").read_text(encoding="utf-8")
        # A read-only role gets only read, search, shell, and web tools, so no edit tool and no subagent dispatch;
        # `orchestrator` keeps the dispatch tool and its other tools, since a session started from its file, or with it
        # picked as the main chat agent, takes the file's tool limits for the main conversation.
        self.assertIn("\ntools: Read, Grep, Glob, Bash, PowerShell, WebFetch, WebSearch\n", reviewer)
        self.assertNotIn("disallowedTools:", reviewer)
        self.assertIn("\ndisallowedTools: Edit, Write, NotebookEdit\n",
                      (self.project / ".claude" / "agents" / "orchestrator.md").read_text(encoding="utf-8"))
        self.assertNotIn("disallowedTools:", agent)
        copilot_agents = self.project / ".github" / "agents"
        self.assertIn('\ntools: ["read", "search", "execute", "web"]\n',
                      (copilot_agents / "code-reviewer.agent.md").read_text(encoding="utf-8"))
        self.assertIn('\ntools: ["read", "search", "execute", "web", "agent"]\n',
                      (copilot_agents / "orchestrator.agent.md").read_text(encoding="utf-8"))
        self.assertNotIn("\ntools:", (copilot_agents / "web-frontend-engineer.agent.md").read_text(encoding="utf-8"))
        antigravity_agents = self.project / ".agents" / "agents"
        self.assertIn('\ntools: ["read_file", "run_command", "manage_task", "search_web", "send_message"]\n',
                      (antigravity_agents / "code-reviewer.md").read_text(encoding="utf-8"))
        self.assertIn('\ntools: ["read_file", "run_command", "manage_task", "search_web", "send_message", "invoke_subagent"]\n',
                      (antigravity_agents / "orchestrator.md").read_text(encoding="utf-8"))
        self.assertNotIn("\ntools:", (antigravity_agents / "web-frontend-engineer.md").read_text(encoding="utf-8"))
        # Grok Build documents no tool list for a subagent, only a key that keeps it from writing.
        grok_agents = self.project / ".cursor" / "agents"
        for name, read_only in (("code-reviewer", True), ("orchestrator", True), ("web-frontend-engineer", False)):
            frontmatter = (grok_agents / f"{name}.md").read_text(encoding="utf-8").split("---\n")[1]
            self.assertEqual("\nreadonly: true\n" in frontmatter, read_only, name)
            self.assertNotIn("tools:", frontmatter, name)
        gitignore = (self.project / ".gitignore").read_text(encoding="utf-8")
        self.assertIn(".ai/tasks/", gitignore)
        self.assertIn(".worktrees/", gitignore)
        self.assertIn("| `policy.integration_branch` | main |",
                      (self.project / "AGENTS.md").read_text(encoding="utf-8"))
        import tomllib
        codex_reviewer = tomllib.loads((self.project / ".codex" / "agents" / "code-reviewer.toml").read_text(encoding="utf-8"))
        # Codex ignores `sandbox_mode` in an agent file, so a read-only card says it in its instructions instead.
        self.assertNotIn("sandbox_mode", codex_reviewer)
        self.assertIn("This role is read-only", codex_reviewer["developer_instructions"])
        codex_writer = tomllib.loads((self.project / ".codex" / "agents" / "web-frontend-engineer.toml")
                                     .read_text(encoding="utf-8"))
        self.assertNotIn("This role is read-only", codex_writer["developer_instructions"])
        self.assertNotIn("This role is read-only", reviewer)
        self.assertNotIn("This role is read-only",
                         (self.project / ".github" / "agents" / "code-reviewer.agent.md").read_text(encoding="utf-8"))

    def test_claude_rules_exclude_copilot_only_when_it_has_its_own_copy(self) -> None:
        self.install("claude,copilot")
        self.bind()
        page = self.project / ".ai" / "project" / "wiki" / "rules" / "packages.md"
        page.parent.mkdir(parents=True)
        page.write_text('---\nowns: "Rules for package code"\napplies_to: ["Packages/**", "Tools/**"]\n---\n\n# Packages\n\n'
                        "Keep runtime code free of editor APIs.\n", encoding="utf-8")
        profile = self.project / ".ai" / "project" / "profile.toml"
        rules, instructions = self.project / ".claude" / "rules", self.project / ".github" / "instructions"

        def frontmatter(path: Path) -> list[str]:
            return path.read_text(encoding="utf-8").split("---\n")[1].splitlines()

        # Stack packs and project pages with `applies_to` render through the same rule files.
        names = {"stack-typescript", "stack-react", "project-packages"}
        for targets, excluded in (('["claude", "copilot"]', True), ('["claude"]', False), ('["claude", "grok"]', False)):
            with self.subTest(targets=targets):
                profile.write_text(re.sub(r"(?m)^targets = .*$", f"targets = {targets}", profile.read_text(encoding="utf-8")),
                                   encoding="utf-8")
                result = run(self.script, "sync", cwd=self.project)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual({path.stem for path in rules.glob("*.md")}, names)
                for name in names:
                    self.assertEqual('excludeAgent: "cloud-agent"' in frontmatter(rules / f"{name}.md"), excluded, name)
                self.assertEqual(frontmatter(rules / "project-packages.md")[:3],
                                 ["paths:", '  - "Packages/**"', '  - "Tools/**"'])
                # Copilot's own copy stays, and no agent is kept out of it.
                copies = {path.name.removesuffix(".instructions.md"): frontmatter(path)
                          for path in instructions.glob("*.instructions.md")}
                self.assertEqual(set(copies), names if excluded else set())
                self.assertFalse([name for name, lines in copies.items() if any("excludeAgent" in line for line in lines)])

    def set_switches(self, issue_first: bool, worktrees: bool, platform: str, extra: str = "") -> None:
        """Rewrite the profile from its installed form with these switches set explicitly, so tests do not depend
        on the template defaults."""
        profile = self.project / ".ai" / "project" / "profile.toml"
        if not hasattr(self, "installed_profile"):
            self.installed_profile = profile.read_text(encoding="utf-8")
        profile.write_text(self.installed_profile + f"\n[policy]\nissue_first = {str(issue_first).lower()}\n"
                           f'worktrees = {str(worktrees).lower()}\n\n[hosting]\nplatform = "{platform}"\n' + extra,
                           encoding="utf-8")

    def test_stop_first_follows_profile_switches(self) -> None:
        self.install()
        lifecycle = "[request-lifecycle.md](.ai/kit/core/wiki/operating-model/request-lifecycle.md)"
        git_workflow = "[git-workflow.md](.ai/kit/core/wiki/workflows/git-workflow.md)"
        exceptions = "an urgent fix uses the release branch instead, and a stacked unit starts from the branch it builds on"
        cases = [
            ((True, True, "github"),
             f"- Each unit: issue first, its own worktree from the integration branch, pull request back into it; "
             f"{exceptions} — {lifecycle}",
             f"- Never commit directly to a protected branch or edit files in the main checkout — {git_workflow}"),
            ((True, False, "github"),
             "- Each unit: issue first, its own task branch (in its own worktree when units run at the same time) from the "
             f"integration branch, pull request back into it; {exceptions} — {lifecycle}",
             f"- Never commit directly to a protected branch — {git_workflow}"),
            ((True, True, "none"),
             "- Each unit: its own worktree from the integration branch, merged back with a recorded merge commit after "
             f"the user approves («Scaling The Order»); {exceptions} — {lifecycle}",
             f"- Never commit directly to a protected branch or edit files in the main checkout — {git_workflow}"),
            ((False, False, "none"),
             "- Each unit: its own task branch (in its own worktree when units run at the same time) from the integration "
             f"branch, merged back with a recorded merge commit after the user approves («Scaling The Order»); {exceptions} — {lifecycle}",
             f"- Never commit directly to a protected branch — {git_workflow}"),
        ]
        for switches, unit_line, commit_line in cases:
            with self.subTest(switches=switches):
                self.set_switches(*switches)
                self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
                lines = (self.project / "AGENTS.md").read_text(encoding="utf-8").split("\n")
                self.assertIn(unit_line, lines)
                self.assertIn(commit_line, lines)
                self.assertFalse(any("{{" in line for line in lines))
                self.assertEqual(run(self.script, "check", cwd=self.project).returncode, 0)

    def test_platform_none_drops_github_skills(self) -> None:
        self.install()
        skills = [".claude/skills/github-pr-create/SKILL.md", ".agents/skills/github-issue-create/SKILL.md"]
        self.set_switches(True, True, "github")
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        for relpath in skills:
            self.assertTrue((self.project / relpath).exists(), relpath)
        self.set_switches(True, True, "none")
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        for relpath in skills:
            self.assertFalse((self.project / relpath).exists(), relpath)
            self.assertFalse((self.project / relpath).parent.exists(), relpath)
        self.assertNotIn("[`github-pr-create`]", (self.project / ".ai" / "generated" / "catalog.md").read_text(encoding="utf-8"))
        check = run(self.script, "check", cwd=self.project)
        self.assertEqual(check.returncode, 0, check.stdout)
        self.assertNotIn("lists inactive skill", check.stdout)  # release-manager lists github-pr-create
        self.set_switches(True, True, "github")
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        for relpath in skills:
            self.assertTrue((self.project / relpath).exists(), relpath)

    def skills_section(self, agent: str) -> str:
        text = (self.project / ".claude" / "agents" / f"{agent}.md").read_text(encoding="utf-8")
        start = text.find("\n## Skills\n")
        return "" if start < 0 else text[start:text.index("\n## ", start + 1)]

    def test_agent_files_carry_the_protocol_sections_and_follow_them(self) -> None:
        import tomllib
        self.install()
        rule = "Replaces «Packet» in handoff-contract.md: every packet also names the ticket."
        profile = self.project / ".ai" / "project" / "profile.toml"
        profile.write_text(profile.read_text(encoding="utf-8").replace("[project]\n", f"[project]\nguardrails = [\"{rule}\"]\n", 1),
                           encoding="utf-8")
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        wiki = self.project / ".ai" / "kit" / "core" / "wiki" / "operating-model"
        expected = {heading: agentkit.rewrite_links(agentkit.section_text(wiki / page, heading), wiki, self.project)
                    for page, heading in (("delegation.md", "Role Protocol"), ("handoff-contract.md", "Packet"))}
        loaded = "which this tool loads into your context through `CLAUDE.md`"
        globs = {"claude": ".claude/agents/*.md", "copilot": ".github/agents/*.agent.md", "codex": ".codex/agents/*.toml"}
        for tool, pattern in globs.items():
            files = sorted(self.project.glob(pattern))
            self.assertTrue(files, tool)
            for path in files:
                text = path.read_text(encoding="utf-8")
                if tool == "codex":
                    text = tomllib.loads(text)["developer_instructions"]
                for heading, body in expected.items():
                    self.assertIn(f"### {heading}\n\n{body}", text, path.name)
                self.assertIn(f"replaces rules of this section:\n\n- {rule}", text, path.name)
                self.assertEqual(loaded in text, tool == "claude", path.name)
        files = {"claude": ".claude/agents/code-reviewer.md"}
        (self.project / ".ai" / "kit" / "MANIFEST.json").unlink()  # so check reaches drift, as in the kit repository
        delegation = wiki / "delegation.md"
        delegation.write_text(delegation.read_text(encoding="utf-8").replace(
            "Stay inside `Owns`", "Stay strictly inside `Owns`"), encoding="utf-8")
        check = run(self.script, "check", cwd=self.project)
        self.assertIn("generated file out of date: .claude/agents/code-reviewer.md", check.stdout)
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        card = (self.project / files["claude"]).read_text(encoding="utf-8")
        self.assertIn("Stay strictly inside `Owns`", card)

    def test_agent_cards_list_only_rendered_skills(self) -> None:
        self.install()
        self.set_switches(True, True, "none", '\n[agents]\nenabled = ["@documentation", "@release", "@evolution"]\n')
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        release = self.skills_section("release-manager")
        self.assertIn("`release-cut`, `git-conflict-resolve`, `ci-failure-triage`", release)
        self.assertNotIn("github-pr-create", release)
        librarian = self.skills_section("kit-librarian")
        self.assertIn("`kit-page-add`", librarian)
        self.assertNotIn("kit-stack-add", librarian)
        self.assertEqual(self.skills_section("trend-scout"), "")  # both of its skills are ruled out
        codex = (self.project / ".codex" / "agents" / "release-manager.toml").read_text(encoding="utf-8")
        self.assertNotIn("github-pr-create", codex)
        self.set_switches(True, True, "github", '\n[agents]\nenabled = ["@release"]\n')
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        self.assertIn("`github-pr-create`", self.skills_section("release-manager"))

    def test_named_skills_that_do_not_apply_warn(self) -> None:
        self.install()
        self.set_switches(True, True, "none", '\n[skills]\nenabled = ["@git", "github-pr-create", "kit-stack-add"]\n')
        local = self.project / ".ai" / "project" / "skills" / "github-demo"
        local.mkdir(parents=True)
        (local / "SKILL.md").write_text(
            '---\nname: github-demo\ndescription: "Runs the demo. Use when a demo is due."\ncategory: github\n---\n\n# Demo\n',
            encoding="utf-8")
        sync = run(self.script, "sync", cwd=self.project)
        self.assertEqual(sync.returncode, 0, sync.stdout)
        self.assertIn("profile [skills].enabled: 'github-pr-create' is not rendered, since its category is github", sync.stdout)
        check = run(self.script, "check", cwd=self.project).stdout
        self.assertIn("profile [skills].enabled: 'kit-stack-add' is not rendered, since its scope is kit-repo", check)
        self.assertIn(".ai/project/skills/github-demo/SKILL.md: not rendered, since its category is github", check)
        self.set_switches(True, True, "none", '\n[skills]\nenabled = ["*"]\n')
        (local / "SKILL.md").unlink()
        self.assertNotIn("is not rendered", run(self.script, "check", cwd=self.project).stdout)

    def test_kit_repository_skills_and_disabled_skills(self) -> None:
        self.install()
        self.set_switches(True, True, "github", '\n[agents]\nenabled = ["@documentation", "@evolution"]\n')
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        catalog = (self.project / ".ai" / "generated" / "catalog.md").read_text(encoding="utf-8")
        for name in ("kit-stack-add", "kit-trend-scan"):
            self.assertFalse((self.project / ".claude" / "skills" / name).exists(), name)
            self.assertNotIn(f"[`{name}`]", catalog)
        # kit-install configures the project right after `install`, so it stays.
        self.assertTrue((self.project / ".claude" / "skills" / "kit-install" / "SKILL.md").exists())
        check = run(self.script, "check", cwd=self.project)
        self.assertEqual(check.returncode, 0, check.stdout)
        self.assertNotIn("lists inactive skill", check.stdout)  # kit-librarian and trend-scout list kit-repo skills
        self.set_switches(True, True, "github", '\n[agents]\nenabled = ["@documentation"]\n\n[skills]\ndisabled = ["kit-update"]\n')
        self.assertNotIn("lists inactive skill", run(self.script, "check", cwd=self.project).stdout)
        self.set_switches(True, True, "github", '\n[agents]\nenabled = ["@documentation"]\n\n[skills]\nenabled = ["@git"]\n')
        out = run(self.script, "check", cwd=self.project).stdout
        line = next(x for x in out.split("\n") if "active agent 'kit-librarian' lists inactive skill(s)" in x)
        self.assertIn("kit-page-add", line)
        self.assertNotIn("kit-stack-add", line)

    def test_skill_scope_values_are_validated(self) -> None:
        self.install()
        self.assertEqual(run(self.script, "new", "skill", "demo", "--category", "docs", cwd=self.project).returncode, 0)
        skill = self.project / ".ai" / "project" / "skills" / "demo" / "SKILL.md"
        skill.write_text(skill.read_text(encoding="utf-8").replace("category: docs\n", "category: docs\nscope: anywhere\n"),
                         encoding="utf-8")
        self.assertIn("unknown scope 'anywhere'", run(self.script, "check", cwd=self.project).stdout)

    def skill_folders(self, name: str) -> list[str]:
        return [r for r in (".claude/skills", ".agents/skills", ".github/skills") if (self.project / r / name / "SKILL.md").exists()]

    def test_opt_in_skill_is_rendered_only_when_named_and_only_for_its_targets(self) -> None:
        self.install()
        arrow = "→ `github-issue-board`"
        triage = {}
        for enabled, folders in (('["*"]', []), ('["@github"]', []), ('["*", "github-issue-board"]', [".claude/skills"])):
            with self.subTest(enabled=enabled):
                self.set_switches(True, True, "github", f"\n[skills]\nenabled = {enabled}\n")
                sync = run(self.script, "sync", cwd=self.project)
                self.assertEqual(sync.returncode, 0, sync.stdout)
                self.assertNotIn("github-issue-board", sync.stdout)
                self.assertEqual(self.skill_folders("github-issue-board"), folders)
                for root in (".claude/skills", ".agents/skills"):
                    triage[enabled, root] = (self.project / root / "github-issue-triage" / "SKILL.md").read_text(encoding="utf-8")
                    self.assertEqual(arrow in triage[enabled, root], root in folders)
                catalog = (self.project / ".ai" / "generated" / "catalog.md").read_text(encoding="utf-8")
                self.assertEqual("github-issue-board/SKILL.md) (only for claude) |" in catalog, bool(folders))
        for name in ("build_board.py", "board.html"):
            self.assertEqual((self.project / ".claude" / "skills" / "github-issue-board" / name).read_bytes(),
                             (agentkit.CORE / "skills" / "github-issue-board" / name).read_bytes())
        # Nothing else about the triage skill depends on the board.
        source = (agentkit.CORE / "skills" / "github-issue-triage" / "SKILL.md").read_text(encoding="utf-8")
        bullet = next(line for line in source.split("\n") if arrow in line)
        off, on = triage['["*"]', ".claude/skills"], triage['["*", "github-issue-board"]', ".claude/skills"]
        self.assertEqual(off, on.replace(bullet + "\n", ""))
        self.assertEqual(triage['["*"]', ".agents/skills"], triage['["*", "github-issue-board"]', ".agents/skills"])

    def test_skill_for_other_targets_is_left_out_with_a_warning(self) -> None:
        self.install("codex,copilot")
        self.set_switches(True, True, "github", '\n[skills]\nenabled = ["*", "github-issue-board"]\n')
        sync = run(self.script, "sync", cwd=self.project)
        self.assertEqual(sync.returncode, 0, sync.stdout)
        self.assertIn("profile [skills].enabled: 'github-issue-board' is not rendered, since it is only for claude", sync.stdout)
        self.assertEqual(self.skill_folders("github-issue-board"), [])
        self.assertEqual(self.skill_folders("github-issue-triage"), [".agents/skills"])

    def test_skill_targets_choose_the_folder(self) -> None:
        self.install("claude,copilot")
        self.assertEqual(run(self.script, "new", "skill", "demo", "--category", "docs", cwd=self.project).returncode, 0)
        skill = self.project / ".ai" / "project" / "skills" / "demo" / "SKILL.md"
        text = skill.read_text(encoding="utf-8")
        for field, folders, problem in (
                ("targets: [copilot]", [".github/skills"], ""), ("targets: [claude, copilot]", [".claude/skills"], ""),
                ("targets: [codex]", [], "not rendered, since it is only for codex"),
                ("targets: [grok]", None, "targets must list one or more of claude, codex, copilot, antigravity"),
                ("targets: []", None, "targets must list one or more of"),
                ("targets: claude", None, "frontmatter 'targets' must be a list"),
                ("scope: opt-in", None, "scope 'opt-in' is for core skills")):
            with self.subTest(field=field):
                skill.write_text(text.replace("category: docs\n", f"category: docs\n{field}\n"), encoding="utf-8")
                sync = run(self.script, "sync", cwd=self.project)
                self.assertEqual(sync.returncode, 1 if folders is None else 0, sync.stdout)
                self.assertIn(problem, sync.stdout)
                if folders is not None:
                    self.assertEqual(self.skill_folders("demo"), folders)
        skill.write_text(text.replace("category: docs\n", "category: docs\ntargets: [claude]\n"), encoding="utf-8")
        card = self.project / ".ai" / "project" / "agents" / "demo-reviewer.md"
        card.parent.mkdir()
        card.write_text('---\nname: demo-reviewer\nextends: code-reviewer\ndescription: "Reviews the demo. Use when it changed."\n---\n\n'
                        "# Demo Reviewer\n\n## Skills\n\n- `demo`\n", encoding="utf-8")
        self.assertIn("demo-reviewer.md: 'Skills' names 'demo', which has 'targets'",
                      run(self.script, "check", cwd=self.project).stdout)

    def test_overlay_freshness_fields_are_optional(self) -> None:
        self.install()
        self.assertNotIn(".ai/project/", run(self.script, "freshness", "--all", cwd=self.project).stdout)
        kit_files = run(self.script, "freshness", "--all", "--kit", cwd=self.project).stdout
        self.assertIn("core/wiki/evolution/tech-radar.md", kit_files)
        self.assertNotIn("tech radar", kit_files, "an installed radar is read-only, so its scans are not due here")
        overlay = self.project / ".ai" / "project"
        (overlay / "wiki" / "plain.md").write_text('---\nowns: "Plain facts"\n---\n\n# Plain\n\nA fact.\n', encoding="utf-8")
        (overlay / "wiki" / "old.md").write_text('---\nowns: "Old facts"\nvolatility: evolving\nreviewed: 2020-01-01\n---\n\n'
                                                 '# Old\n\nAn old fact.\n', encoding="utf-8")
        (overlay / "wiki" / "half.md").write_text('---\nowns: "Half facts"\nreviewed: 2020-01-01\n---\n\n# Half\n\nA fact.\n',
                                                  encoding="utf-8")
        (overlay / "skills" / "demo").mkdir(parents=True)
        (overlay / "skills" / "demo" / "SKILL.md").write_text(
            '---\nname: demo\ndescription: "Runs the demo. Use when a demo is due."\ncategory: docs\n---\n\n# Demo\n',
            encoding="utf-8")
        (overlay / "skills" / "half-skill").mkdir(parents=True)
        (overlay / "skills" / "half-skill" / "SKILL.md").write_text(
            '---\nname: half-skill\ndescription: "Runs half. Use when half is due."\ncategory: docs\nvolatility: evolving\n---\n\n'
            '# Half\n', encoding="utf-8")
        (overlay / "agents").mkdir()
        for name, extra in (("demo-writer", ""), ("half-writer", "reviewed: 2020-01-01\n")):
            (overlay / "agents" / f"{name}.md").write_text(
                f'---\nname: {name}\ndescription: "Writes demos. Use when a demo changes; not for code."\n'
                f'department: documentation\nextends: technical-writer\n{extra}---\n\n# Demo Writer\n\n## Owns\n- Demos.\n',
                encoding="utf-8")
        sync = run(self.script, "sync", cwd=self.project)
        self.assertEqual(sync.returncode, 0, sync.stdout)
        check = run(self.script, "check", cwd=self.project)
        self.assertEqual(check.returncode, 0, check.stdout)
        self.assertNotIn("missing frontmatter", check.stdout)
        for half in ("wiki/half.md", "skills/half-skill/SKILL.md", "agents/half-writer.md"):
            self.assertIn(f".ai/project/{half}: freshness tracks an overlay file only with both", check.stdout)
        self.assertIn("1 file(s) overdue for review", check.stdout)
        fresh = run(self.script, "freshness", "--all", cwd=self.project).stdout
        self.assertIn(".ai/project/wiki/old.md", fresh)
        for name in ("plain.md", "half.md", "skills/demo", "skills/half-skill", "agents/demo-writer", "agents/half-writer"):
            self.assertNotIn(name, fresh)
        (overlay / "wiki" / "plain.md").write_text("---\nvolatility: evolving\n---\n\n# Plain\n", encoding="utf-8")
        self.assertIn(".ai/project/wiki/plain.md: missing frontmatter 'owns'", run(self.script, "check", cwd=self.project).stdout)

    def test_project_budget_overruns_are_warnings(self) -> None:
        self.install()
        profile = self.project / ".ai" / "project" / "profile.toml"
        rules = ", ".join(f'"Project rule {i}."' for i in range(60))
        profile.write_text(profile.read_text(encoding="utf-8").replace('language = "en"', f'language = "en"\nguardrails = [{rules}]'),
                           encoding="utf-8")
        page = self.project / ".ai" / "project" / "wiki" / "long.md"
        page.write_text('---\nowns: "A long page"\n---\n\n# Long\n\n' + "".join(f"Fact {i}.\n\n" for i in range(80)),
                        encoding="utf-8")
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        check = run(self.script, "check", cwd=self.project)
        self.assertEqual(check.returncode, 0, check.stdout)
        self.assertRegex(check.stdout, r"warning: AGENTS\.md: \d+ lines exceeds budget 120")
        self.assertRegex(check.stdout, r"warning: \.ai/project/wiki/long\.md: \d+ lines exceeds budget 150")

    def test_drift_and_local_kit_edits_fail_check(self) -> None:
        self.install()
        agents_md = self.project / "AGENTS.md"
        agents_md.write_text(agents_md.read_text(encoding="utf-8") + "\nlocal edit\n", encoding="utf-8")
        self.assertEqual(run(self.script, "check", cwd=self.project).returncode, 1)
        run(self.script, "sync", cwd=self.project)
        self.assertEqual(run(self.script, "check", cwd=self.project).returncode, 0)
        start = self.project / ".ai" / "kit" / "core" / "START.md"
        start.write_text(start.read_text(encoding="utf-8") + "\nlocal edit\n", encoding="utf-8")
        result = run(self.script, "check", cwd=self.project)
        self.assertEqual(result.returncode, 1)
        self.assertIn("kit file edited locally", result.stdout)

    def test_added_kit_files_fail_check_and_stop_the_update(self) -> None:
        self.install()
        core = self.project / ".ai" / "kit" / "core"
        # Python, an operating system, or an editor leaves these; they are not kit files.
        for leftover in ("tools/__pycache__/agentkit.cpython-312.pyc", "core/.DS_Store", "core/._START.md", "core/Desktop.ini",
                         "core/.directory", "core/.START.md.swp", "core/START.md~"):
            (core.parent / leftover).parent.mkdir(exist_ok=True)
            (core.parent / leftover).write_bytes(b"\x00")
        clean = run(self.script, "check", cwd=self.project)
        self.assertEqual(clean.returncode, 0, clean.stdout)
        card = core / "agents" / "quality" / "my-gate.md"
        card.write_text((core / "agents" / "quality" / "code-reviewer.md").read_text(encoding="utf-8")
                        .replace("name: code-reviewer", "name: my-gate"), encoding="utf-8")
        page = core / "wiki" / "principles" / "my-rule.md"
        page.write_text('---\nowns: "A rule"\nvolatility: stable\nreviewed: 2026-01-01\n---\n\n# My Rule\n', encoding="utf-8")
        draft = core / "wiki" / "drafts~" / "my-draft.md"   # Only a file name that ends in `~` marks an editor's copy.
        draft.parent.mkdir()
        shutil.copyfile(page, draft)
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        for command in (("check",), ("update", "--from", str(agentkit.KIT_ROOT))):
            with self.subTest(command=command[0]):
                result = run(self.script, *command, cwd=self.project)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertEqual(re.findall(r"kit file added locally: (\S+)", result.stdout),
                                 [path.relative_to(self.project).as_posix() for path in (card, draft, page)])
        self.assertIn("update aborted", result.stdout)
        self.assertNotIn("kit updated", result.stdout)
        for path in (card, draft, page):
            path.unlink()
        result = run(self.script, "update", "--from", str(agentkit.KIT_ROOT), cwd=self.project)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_check_reports_malformed_start_conditions(self) -> None:
        self.install()
        start = self.project / ".ai" / "kit" / "core" / "START.md"
        start.write_text(start.read_text(encoding="utf-8") + "\n- {{worktrees|open\n- {{nope|x}}\n", encoding="utf-8")
        result = run(self.script, "check", cwd=self.project)
        self.assertEqual(result.returncode, 1)
        self.assertIn(".ai/kit/core/START.md: malformed segment", result.stdout)
        self.assertIn(".ai/kit/core/START.md: unknown condition 'nope'", result.stdout)
        self.assertIn("sync aborted", run(self.script, "sync", cwd=self.project).stdout)

    def test_refuses_to_overwrite_hand_written_entry(self) -> None:
        (self.project / "AGENTS.md").write_text("# Hand-written rules\n", encoding="utf-8")
        result = self.install()
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn("installed, adoption needed", result.stdout)
        self.assertEqual((self.project / "AGENTS.md").read_text(encoding="utf-8"), "# Hand-written rules\n")

    def test_sync_refuses_to_overwrite_a_hand_written_file_that_replaced_a_generated_one(self) -> None:
        self.install()
        claude_md = self.project / "CLAUDE.md"
        agent = self.project / ".codex" / "agents" / "code-reviewer.toml"
        # Not UTF-8 on purpose: a file from another editor must be protected, not crash the command.
        written = {claude_md: b"# My own rules\n", agent: "# \uaddc\uce59\n".encode("cp949")}
        for path, content in written.items():
            path.write_bytes(content)
        for command, code in (("check", 1), ("sync", 2)):
            with self.subTest(command=command):
                result = run(self.script, command, cwd=self.project)
                self.assertEqual(result.returncode, code, result.stdout + result.stderr)
                wanted = ("hand-written file at a generated path: {}" if command == "check"
                          else "refusing to overwrite hand-written file {}")
                for path, content in written.items():
                    self.assertIn(wanted.format(path.relative_to(self.project).as_posix()), result.stdout)
                    self.assertEqual(path.read_bytes(), content)
        claude_md.unlink()
        agent.write_bytes(b"")  # an interrupted write leaves nothing to protect
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        self.assertEqual(run(self.script, "check", cwd=self.project).returncode, 0)
        self.assertIn("@AGENTS.md", claude_md.read_text(encoding="utf-8"))

    def test_sync_keeps_a_hand_written_file_it_no_longer_generates(self) -> None:
        self.install("claude,codex,gemini")
        gemini_md = self.project / "GEMINI.md"
        gemini_md.write_text("# My own rules\n", encoding="utf-8")
        profile = self.project / ".ai" / "project" / "profile.toml"
        text = profile.read_text(encoding="utf-8")
        self.assertIn('targets = ["claude", "codex", "gemini"]', text)
        profile.write_text(text.replace('targets = ["claude", "codex", "gemini"]', 'targets = ["claude"]'), encoding="utf-8")
        self.assertIn("hand-written file still listed as generated: GEMINI.md", run(self.script, "check", cwd=self.project).stdout)
        sync = run(self.script, "sync", cwd=self.project)
        self.assertEqual(sync.returncode, 0, sync.stdout)
        self.assertIn("kept hand-written file GEMINI.md", sync.stdout)
        self.assertIn("unmanaged instruction file GEMINI.md", sync.stdout)
        self.assertEqual(gemini_md.read_text(encoding="utf-8"), "# My own rules\n")
        self.assertFalse((self.project / ".codex").exists(), "sync still removes the files it generated")
        self.assertFalse((self.project / ".agents").exists(), "sync still removes the files it generated")
        check = run(self.script, "check", cwd=self.project)
        self.assertEqual(check.returncode, 0, check.stdout)

    def test_antigravity_gets_rules_agents_and_skills_in_its_own_format(self) -> None:
        self.install("copilot,antigravity")
        self.bind()
        profile = self.project / ".ai" / "project" / "profile.toml"
        profile.write_text(profile.read_text(encoding="utf-8") + '\n[models.antigravity]\nstandard = "flash"\n', encoding="utf-8")
        page = self.project / ".ai" / "project" / "wiki" / "rules" / "packages.md"
        page.parent.mkdir(parents=True)
        page.write_text('---\nowns: "Rules for package code"\napplies_to: ["Packages/**", "Tools/**/*.{cs,{uxml,uss}}"]\n---\n\n# Packages\n\n'
                        "Keep runtime code free of editor APIs.\n", encoding="utf-8")
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        check = run(self.script, "check", cwd=self.project)
        self.assertEqual(check.returncode, 0, check.stdout)
        self.assertNotIn("unmanaged instruction file", check.stdout)
        # It drops a rule file that does not start with frontmatter holding a valid `trigger`, without saying so.
        rules = self.project / ".agents" / "rules"
        self.assertEqual({path.name for path in rules.iterdir()}, {"stack-typescript.md", "stack-react.md", "project-packages.md"})
        # It splits `globs` at commas, so a brace group is written out as one pattern per alternative.
        self.assertTrue((rules / "project-packages.md").read_text(encoding="utf-8").startswith(
            '---\ntrigger: glob\nglobs: "Packages/**, Tools/**/*.cs, Tools/**/*.uxml, Tools/**/*.uss"\ndescription: "Rules for package code"\n---\n<!-- agentkit:generated'))
        engineer = (self.project / ".agents" / "agents" / "web-frontend-engineer.md").read_text(encoding="utf-8")
        self.assertTrue(engineer.startswith("---\nname: web-frontend-engineer\ndescription: \""), engineer[:80])
        self.assertIn('\nmodel: "flash"\n', engineer.split("---\n")[1])
        self.assertNotIn("which this tool loads into your context", engineer)
        # Copilot reads `.agents/skills/` too, so it gets no copy of its own.
        self.assertTrue((self.project / ".agents" / "skills" / "git-branch-start" / "SKILL.md").exists())
        self.assertFalse((self.project / ".github" / "skills").exists())

    def test_every_stack_pack_fits_into_an_antigravity_rule_file(self) -> None:
        self.install("antigravity")
        kit = agentkit.Kit(self.project)
        kit.profile["stacks"] = {"active": sorted(kit.stacks)}
        # The project's own globs replace the pack's, so a pack without any is rendered too.
        kit.profile["stack_paths"] = {stack: ["**/*"] for stack in kit.stacks if not kit.stack_paths(stack)}
        files = agentkit.Renderer(kit).render().files
        sizes = {name: len(text.encode("utf-8")) for name, text in files.items() if name.startswith(".agents/rules/stack-")}
        self.assertEqual(len(sizes), len(kit.stacks))
        # Antigravity cuts a rule file off at 24,000 bytes («Tool Notes» in tool-adapters.md).
        self.assertEqual({name: size for name, size in sizes.items() if size > 24_000}, {})

    def test_grok_agents_carry_their_tier_model_and_read_only_key(self) -> None:
        self.install("grok")
        self.bind()
        card = self.project / ".ai" / "project" / "agents" / "package-reviewer.md"
        card.parent.mkdir(parents=True, exist_ok=True)
        card.write_text('---\nname: package-reviewer\ndescription: "Reviews package changes. Use when package code is ready."\n'
                        "department: quality\nextends: code-reviewer\n---\n\n# Package Reviewer\n\n## Owns\n\n- Package reviews.\n",
                        encoding="utf-8")
        profile = self.project / ".ai" / "project" / "profile.toml"
        profile.write_text(profile.read_text(encoding="utf-8")
                           + '\n[bindings.code-reviewer]\ntools.grok = ["x"]\n\n[models.grok]\nstandard = "grok-4.7[effort=high]"\n',
                           encoding="utf-8")
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        check = run(self.script, "check", cwd=self.project)
        self.assertEqual(check.returncode, 0, check.stdout)
        self.assertNotIn("unmanaged instruction file", check.stdout)
        self.assertIn("profile [bindings.code-reviewer].tools.grok: has no effect", check.stdout)
        agents = self.project / ".cursor" / "agents"
        engineer = (agents / "web-frontend-engineer.md").read_text(encoding="utf-8")
        self.assertTrue(engineer.startswith("---\nname: web-frontend-engineer\ndescription: \""), engineer[:80])
        self.assertIn('\nmodel: "grok-4.7[effort=high]"\n', engineer.split("---\n")[1])
        self.assertNotIn("which this tool loads into your context", engineer)
        # A project card takes `access` from the core card it extends.
        self.assertIn("\nreadonly: true\n", (agents / "package-reviewer.md").read_text(encoding="utf-8").split("---\n")[1])
        self.assertFalse((self.project / ".grok").exists(), "the docs give no format for an agent file of the terminal")
        self.assertFalse((self.project / ".cursor" / "skills").exists())

    def test_renamed_target_names_the_new_name_and_keeps_its_files(self) -> None:
        self.install("claude,grok")
        self.bind()
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        rule = self.project / ".cursor" / "rules" / "stack-react.mdc"
        before = rule.read_bytes()
        profile = self.project / ".ai" / "project" / "profile.toml"
        current = profile.read_text(encoding="utf-8")
        self.assertIn('targets = ["claude", "grok"]', current)
        # The profile of a project that installed the target under its former name.
        profile.write_text(current.replace('targets = ["claude", "grok"]', 'targets = ["claude", "cursor"]')
                           + '\n[bindings.code-reviewer]\ntools.cursor = ["x"]\n\n[models.cursor]\nstandard = "m"\n', encoding="utf-8")
        for command in ("sync", "check"):
            with self.subTest(command=command):
                result = run(self.script, command, cwd=self.project)
                self.assertEqual(result.returncode, 1, result.stdout)
                for key in ("[tools].targets", "[bindings.code-reviewer].tools.cursor", "[models.cursor]"):
                    self.assertIn(f"error: profile {key}: the target 'cursor' was renamed; write 'grok' instead", result.stdout)
                self.assertEqual(rule.read_bytes(), before)
        profile.write_text(current, encoding="utf-8")
        self.assertIn("0 written, 0 removed", run(self.script, "sync", cwd=self.project).stdout)

    def test_skill_supporting_files_carry_no_mark_and_stay_managed(self) -> None:
        self.install("claude")
        skill = self.project / ".ai" / "project" / "skills" / "demo"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text(
            '---\nname: demo\ndescription: "Runs the demo. Use when a demo is due."\ncategory: docs\n---\n\n# Demo\n',
            encoding="utf-8")
        (skill / "notes.md").write_text("one\n", encoding="utf-8")
        (skill / "data.json").write_text("{}\n", encoding="utf-8")
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        rendered = self.project / ".claude" / "skills" / "demo"
        for path in agentkit.json.loads((self.project / ".ai/generated/manifest.json").read_text(encoding="utf-8"))["files"]:
            self.assertEqual(agentkit.carries_mark(path), agentkit.GEN_MARK.encode() in (self.project / path).read_bytes(), path)
        (skill / "notes.md").write_text("two\n", encoding="utf-8")
        (skill / "data.json").unlink()
        sync = run(self.script, "sync", cwd=self.project)
        self.assertEqual(sync.returncode, 0, sync.stdout)
        self.assertEqual((rendered / "notes.md").read_text(encoding="utf-8"), "two\n")
        self.assertFalse((rendered / "data.json").exists())
        # Supporting files carry no mark, so a hand-written SKILL.md protects the ones beside it.
        shutil.copytree(skill, skill.with_name("other"))
        other = skill.with_name("other") / "SKILL.md"
        other.write_text(other.read_text(encoding="utf-8").replace("name: demo", "name: other"), encoding="utf-8")
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        (rendered / "SKILL.md").write_text("# Mine\n", encoding="utf-8")
        (rendered / "notes.md").write_text("mine\n", encoding="utf-8")
        shutil.rmtree(skill)
        shutil.rmtree(skill.with_name("other"))
        sync = run(self.script, "sync", cwd=self.project)
        self.assertEqual(sync.returncode, 0, sync.stdout)
        self.assertEqual((rendered / "notes.md").read_text(encoding="utf-8"), "mine\n")
        self.assertIn("kept hand-written file .claude/skills/demo/notes.md", sync.stdout)
        self.assertFalse(rendered.with_name("other").exists())

    def test_sync_refuses_to_overwrite_a_hand_written_skill_file_of_any_type(self) -> None:
        self.install("claude")
        skill = self.project / ".ai" / "project" / "skills" / "demo"
        rendered = self.project / ".claude" / "skills" / "demo"
        skill.mkdir(parents=True)
        rendered.mkdir(parents=True)
        (skill / "SKILL.md").write_text(
            '---\nname: demo\ndescription: "Runs the demo. Use when a demo is due."\ncategory: docs\n---\n\n# Demo\n',
            encoding="utf-8")
        for name in ("run.sh", "notes.md", "same.py", "same.md", "empty.txt"):
            (skill / name).write_bytes(b"from the overlay\n")
        written = {"run.sh": b"mine\n", "notes.md": b"agentkit:generated is what the kit writes\n"}
        for name, content in written.items():
            (rendered / name).write_bytes(content)
        for name in ("same.py", "same.md"):  # what sync would write, as a converting checkout leaves it
            (rendered / name).write_bytes(b"from the overlay\r\n")
        (rendered / "empty.txt").write_bytes(b"")
        for command, code, wanted in (("check", 1, r"hand-written file at a generated path: (\S+)"),
                                      ("sync", 2, r"refusing to overwrite hand-written file ([^\s;]+)")):
            with self.subTest(command=command):
                result = run(self.script, command, cwd=self.project)
                self.assertEqual(result.returncode, code, result.stdout + result.stderr)
                self.assertEqual(sorted(re.findall(wanted, result.stdout)),
                                 [f".claude/skills/demo/{name}" for name in sorted(written)])
        for name, content in written.items():
            self.assertEqual((rendered / name).read_bytes(), content)
            (rendered / name).unlink()
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        self.assertEqual((rendered / "run.sh").read_bytes(), b"from the overlay\n")
        self.assertEqual((rendered / "empty.txt").read_bytes(), b"from the overlay\n")
        self.assertEqual(run(self.script, "check", cwd=self.project).returncode, 0)
        # Without the manifest, sync cannot know that it wrote run.sh itself, so the message names that cause.
        (self.project / ".ai" / "generated" / "manifest.json").unlink()
        (skill / "run.sh").write_bytes(b"changed in the overlay\n")
        for command, code in (("check", 1), ("sync", 2)):
            with self.subTest(command=command, manifest="missing"):
                result = run(self.script, command, cwd=self.project)
                self.assertEqual(result.returncode, code, result.stdout + result.stderr)
                self.assertRegex(result.stdout, r"demo/run\.sh.*; \.ai/generated/manifest\.json is missing")

    def test_sync_follows_a_skill_file_whose_name_changed_only_in_letter_case(self) -> None:
        self.install("claude")
        for name, content in (("same-content", b"one\n"), ("new-content", b"two\n")):
            with self.subTest(name):
                skill = self.project / ".ai" / "project" / "skills" / name
                rendered = self.project / ".claude" / "skills" / name
                (skill / "refs").mkdir(parents=True)
                (skill / "SKILL.md").write_text(
                    f'---\nname: {name}\ndescription: "Runs the demo. Use when a demo is due."\ncategory: docs\n---\n\n# Demo\n',
                    encoding="utf-8")
                for path in ("notes.md", "run.sh", "refs/more.md"):
                    (skill / path).write_bytes(b"one\n")
                self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
                for old, new in (("notes.md", "Notes.md"), ("run.sh", "Run.sh"), ("refs", "Refs")):
                    (skill / old).rename(skill / new)
                for path in ("Notes.md", "Run.sh", "Refs/more.md"):
                    (skill / path).write_bytes(content)
                self.assertNotIn("hand-written", run(self.script, "check", cwd=self.project).stdout)
                sync = run(self.script, "sync", cwd=self.project)
                self.assertEqual(sync.returncode, 0, sync.stdout + sync.stderr)
                self.assertEqual({path.relative_to(rendered).as_posix(): path.read_bytes() for path in rendered.rglob("*")
                                  if path.is_file() and path.name != "SKILL.md"},
                                 {"Notes.md": content, "Run.sh": content, "Refs/more.md": content})
                check = run(self.script, "check", cwd=self.project)
                self.assertEqual(check.returncode, 0, check.stdout)

    def test_sync_refuses_to_overwrite_a_hand_written_file_beside_one_that_differs_in_letter_case(self) -> None:
        self.install("claude")
        skill = self.project / ".ai" / "project" / "skills" / "demo"
        rendered = self.project / ".claude" / "skills" / "demo"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text(
            '---\nname: demo\ndescription: "Runs the demo. Use when a demo is due."\ncategory: docs\n---\n\n# Demo\n',
            encoding="utf-8")
        (skill / "notes.md").write_bytes(b"one\n")
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        if (rendered / "Notes.md").exists():
            self.skipTest("this file system ignores letter case, so the two names are one file")
        (rendered / "Notes.md").write_bytes(b"mine\n")
        (skill / "notes.md").rename(skill / "Notes.md")
        sync = run(self.script, "sync", cwd=self.project)
        self.assertEqual(sync.returncode, 2, sync.stdout + sync.stderr)
        self.assertIn("refusing to overwrite hand-written file .claude/skills/demo/Notes.md", sync.stdout)
        self.assertEqual({path.name: path.read_bytes() for path in rendered.iterdir() if path.name != "SKILL.md"},
                         {"notes.md": b"one\n", "Notes.md": b"mine\n"})

    def test_sync_does_not_remove_a_folder_that_it_writes_to_again(self) -> None:
        self.install("claude")
        skill = self.project / ".ai" / "project" / "skills" / "demo"
        rendered = self.project / ".claude" / "skills" / "demo"
        (skill / "scripts").mkdir(parents=True)
        (skill / "SKILL.md").write_text(
            '---\nname: demo\ndescription: "Runs the demo. Use when a demo is due."\ncategory: docs\n---\n\n# Demo\n',
            encoding="utf-8")
        (skill / "scripts" / "run.py").write_bytes(b"x = 1\n")
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        (skill / "scripts" / "run.py").rename(skill / "scripts" / "start.py")
        # Windows does not let anyone remove the current folder of a running process, such as an open terminal.
        with subprocess.Popen([sys.executable, "-c", "import sys; sys.stdin.read()"], stdin=subprocess.PIPE,
                              cwd=rendered / "scripts"):
            sync = run(self.script, "sync", cwd=self.project)
        self.assertEqual(sync.returncode, 0, sync.stdout + sync.stderr)
        self.assertEqual([path.name for path in (rendered / "scripts").iterdir()], ["start.py"])

    def test_sync_names_a_folder_in_use_and_removes_it_once_it_is_free(self) -> None:
        self.install("claude")
        skills = self.project / ".ai" / "project" / "skills"
        changes = {"removed": shutil.rmtree, "renamed": lambda skill: (skill / "refs").rename(skill / "Refs")}
        for name in changes:
            (skills / name / "refs").mkdir(parents=True)
            (skills / name / "SKILL.md").write_text(
                f'---\nname: {name}\ndescription: "Runs the demo. Use when a demo is due."\ncategory: docs\n---\n\n# Demo\n',
                encoding="utf-8")
            (skills / name / "refs" / "more.md").write_bytes(b"one\n")
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        for name, change in changes.items():
            with self.subTest(name):
                rendered = self.project / ".claude" / "skills" / name
                change(skills / name)
                with subprocess.Popen([sys.executable, "-c", "import sys; sys.stdin.read()"], stdin=subprocess.PIPE,
                                      cwd=rendered / "refs"):
                    sync = run(self.script, "sync", cwd=self.project)
                self.assertNotIn("Traceback", sync.stderr)
                if os.name == "nt":   # Other systems remove the current folder of a running process.
                    self.assertEqual(sync.returncode, 1, sync.stdout)
                    self.assertIn(f"error: cannot remove .claude/skills/{name}/refs,", sync.stdout)
                    self.assertIn("run sync again", sync.stdout)
                    sync = run(self.script, "sync", cwd=self.project)
                self.assertEqual(sync.returncode, 0, sync.stdout + sync.stderr)
                self.assertEqual(sorted(os.listdir(rendered)) if rendered.exists() else [],
                                 ["Refs", "SKILL.md"] if name == "renamed" else [])

    def test_sync_leaves_what_took_the_place_of_a_removed_skills_files(self) -> None:
        self.install("claude")
        skills = self.project / ".ai" / "project" / "skills"
        rendered = self.project / ".claude" / "skills"
        for name in ("folder", "link"):
            (skills / name / "refs").mkdir(parents=True)
            (skills / name / "SKILL.md").write_text(
                f'---\nname: {name}\ndescription: "Runs the demo. Use when a demo is due."\ncategory: docs\n---\n\n# Demo\n',
                encoding="utf-8")
            (skills / name / "refs" / "more.md").write_bytes(b"one\n")
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        shutil.rmtree(skills)
        # A folder cannot be deleted as a file on any system, and no program is there to close.
        blocker = rendered / "folder" / "refs" / "more.md"
        blocker.unlink()
        blocker.mkdir()
        (blocker / "mine.md").write_bytes(b"mine\n")
        # The user's own link to an empty folder. Windows makes a junction without special rights, but no symbolic link.
        link, target = rendered / "link" / "refs", self.project / "mine"
        shutil.rmtree(link)
        target.mkdir()
        if os.name == "nt":
            subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], check=True, capture_output=True)
        else:
            link.symlink_to(target, target_is_directory=True)
        sync = run(self.script, "sync", cwd=self.project)
        self.assertNotIn("Traceback", sync.stderr)
        self.assertEqual(sync.returncode, 1, sync.stdout)
        self.assertIn("error: cannot remove .claude/skills/folder/refs/more.md,", sync.stdout)
        self.assertIn("otherwise delete the path yourself", sync.stdout)
        self.assertTrue((blocker / "mine.md").exists())
        shutil.rmtree(blocker)
        sync = run(self.script, "sync", cwd=self.project)
        self.assertEqual(sync.returncode, 0, sync.stdout + sync.stderr)
        self.assertFalse((rendered / "folder").exists())
        self.assertEqual(os.listdir(rendered / "link"), ["refs"])

    def test_leftovers_in_a_skill_folder_are_no_skill_files(self) -> None:
        self.install("claude")
        skill = self.project / ".ai" / "project" / "skills" / "demo"
        rendered = self.project / ".claude" / "skills" / "demo"
        (skill / "scripts").mkdir(parents=True)
        (skill / "SKILL.md").write_text(
            '---\nname: demo\ndescription: "Runs the demo. Use when a demo is due."\ncategory: docs\n---\n\n# Demo\n',
            encoding="utf-8")
        (skill / "scripts" / "main.py").write_text("x = 1\n", encoding="utf-8")
        sample = skill / "template" / "Samples~" / "Demo.cs"   # A Unity package's own folder, not an editor's copy
        sample.parent.mkdir(parents=True)
        sample.write_text("class Demo {}\n", encoding="utf-8")
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        leftovers = (".DS_Store", "scripts/__pycache__/main.cpython-312.pyc")
        for folder, content in ((skill, b"source"), (rendered, b"rendered")):  # Both copies ran, or were opened.
            for relpath in leftovers:
                (folder / relpath).parent.mkdir(exist_ok=True)
                (folder / relpath).write_bytes(content)
        for command in ("check", "sync"):
            with self.subTest(command=command):
                result = run(self.script, command, cwd=self.project)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertNotIn("warning:", result.stdout)
        files = agentkit.json.loads((self.project / ".ai/generated/manifest.json").read_text(encoding="utf-8"))["files"]
        self.assertEqual([path for path in files if "/demo/" in path],
                         [".claude/skills/demo/SKILL.md", ".claude/skills/demo/scripts/main.py",
                          ".claude/skills/demo/template/Samples~/Demo.cs"])
        instructions = self.project / "Packages" / "com.x" / "Documentation~" / "CLAUDE.md"
        instructions.parent.mkdir(parents=True)
        instructions.write_text("old rules\n", encoding="utf-8")
        self.assertIn("unmanaged instruction file Packages/com.x/Documentation~/CLAUDE.md:",
                      run(self.script, "check", cwd=self.project).stdout)

    def test_unreadable_manifest_is_named_as_the_cause(self) -> None:
        self.install("claude")
        skill = self.project / ".ai" / "project" / "skills" / "demo"
        rendered = self.project / ".claude" / "skills" / "demo"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text(
            '---\nname: demo\ndescription: "Runs the demo. Use when a demo is due."\ncategory: docs\n---\n\n# Demo\n',
            encoding="utf-8")
        (skill / "notes.md").write_text("one\n", encoding="utf-8")
        (skill / "old.md").write_text("old\n", encoding="utf-8")
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        (skill / "notes.md").write_text("two\n", encoding="utf-8")
        (skill / "old.md").unlink()
        manifest = self.project / ".ai" / "generated" / "manifest.json"
        good = manifest.read_text(encoding="utf-8")
        entry = '    ".claude/skills/demo/notes.md",\n'
        self.assertIn(entry, good)
        manifest.write_text(good.replace(entry, f"<<<<<<< HEAD\n{entry}=======\n>>>>>>> other\n"), encoding="utf-8")
        for command in ("check", "sync"):
            with self.subTest(command=command):
                result = run(self.script, command, cwd=self.project)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn("error: .ai/generated/manifest.json cannot be read", result.stdout)
                self.assertIn("After a merge conflict, delete the marker lines", result.stdout)
                self.assertNotIn("hand-written file", result.stdout)
        self.assertEqual((rendered / "notes.md").read_text(encoding="utf-8"), "one\n")
        kit = agentkit.Kit(self.project)
        for broken in (b"", b"[]", b"{}", b'{"files": "AGENTS.md"}', b'{"files": [1]}', b'{"files": ["\xb9\xae"]}'):
            with self.subTest(broken=broken):
                manifest.write_bytes(broken)
                report = agentkit.Report()
                self.assertEqual(agentkit.load_manifest(kit, report), [])
                self.assertEqual(len(report.errors), 1)
        manifest.write_text(good, encoding="utf-8")
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        self.assertEqual((rendered / "notes.md").read_text(encoding="utf-8"), "two\n")
        self.assertFalse((rendered / "old.md").exists())

    def test_minimal_profile_takes_defaults(self) -> None:
        self.install()
        profile = (self.project / ".ai" / "project" / "profile.toml").read_text(encoding="utf-8")
        self.assertNotIn("\n[policy]", profile)
        self.assertIn('name = "demo"', profile)
        self.assertIn("| `policy.integration_branch` | main |", (self.project / "AGENTS.md").read_text(encoding="utf-8"))
        path = self.project / ".ai" / "project" / "profile.toml"
        # Policy, hosting, and docs values stay explicit even when they equal a default; other sections stay minimal.
        path.write_text(profile + '\n[policy]\nintegration_branch = "main"\n\n[hosting]\nplatform = "none"\n'
                        '\n[docs]\nchangelog = ""\n\n[skills]\nenabled = ["*"]\n', encoding="utf-8")
        self.assertIn("profile repeats 1 kit default(s): skills.enabled;", run(self.script, "check", cwd=self.project).stdout)

    def test_install_writes_tools_only_when_they_differ_from_the_default(self) -> None:
        cases = (("claude,codex,copilot", None), ("copilot, claude,codex", None), ("claude", '["claude"]'),
                 ("codex,claude", '["codex", "claude"]'))
        for index, (tools, written) in enumerate(cases):
            with self.subTest(tools=tools):
                project = Path(self.tmp.name) / f"tools-{index}"
                project.mkdir()
                subprocess.run(["git", "init", "-q"], cwd=project, check=True)
                result = run(TOOLS / "agentkit.py", "install", str(project), "--tools", tools, cwd=project)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                profile = (project / ".ai" / "project" / "profile.toml").read_text(encoding="utf-8")
                if written is None:
                    self.assertNotIn("[tools]", profile)
                else:
                    self.assertIn(f"\n[tools]\ntargets = {written}\n", profile)
                check = run(project / ".ai" / "kit" / "tools" / "agentkit.py", "check", cwd=project)
                self.assertEqual(check.returncode, 0, check.stdout)
                self.assertNotIn("kit default", check.stdout)

    def test_unmanaged_instruction_files_are_reported(self) -> None:
        self.install()
        for relpath in (".github/prompts/old.prompt.md", ".claude/commands/legacy.md", "docs/AGENTS.md"):
            (self.project / relpath).parent.mkdir(parents=True, exist_ok=True)
            (self.project / relpath).write_text("old rules\n", encoding="utf-8")
        out = run(self.script, "check", cwd=self.project).stdout
        for relpath in (".github/prompts/old.prompt.md", ".claude/commands/legacy.md", "docs/AGENTS.md"):
            self.assertIn(f"unmanaged instruction file {relpath}", out)
        self.assertNotIn("unmanaged instruction file .claude/agents/", out)
        path = self.project / ".ai" / "project" / "profile.toml"
        path.write_text(path.read_text(encoding="utf-8") + '\n[tools]\nkeep_unmanaged = [".claude/commands/**"]\n', encoding="utf-8")
        self.assertNotIn(".claude/commands/legacy.md", run(self.script, "check", cwd=self.project).stdout)

    def git_names(self, folder: str) -> list[str]:
        """The names git has in its index below this folder of the project."""
        return [name.removeprefix(folder + "/") for name in self.git("ls-files", "--", folder).splitlines()]

    def add_demo_skill(self, name: str) -> Path:
        """A project skill with the supporting files `notes.md` and `refs/more.md`."""
        skill = self.project / ".ai" / "project" / "skills" / name
        (skill / "refs").mkdir(parents=True)
        (skill / "SKILL.md").write_text(
            f'---\nname: {name}\ndescription: "Runs the demo. Use when a demo is due."\ncategory: docs\n---\n\n# Demo\n',
            encoding="utf-8")
        for path in ("notes.md", "refs/more.md"):
            (skill / path).write_bytes(b"one\n")
        return skill

    def git(self, *args: str) -> str:
        return subprocess.run(["git", *args], cwd=self.project, capture_output=True, text=True, check=True).stdout

    def run_suggested_git_commands(self, output: str) -> list[str]:
        """Run the git commands a warning prints, and return the names they correct."""
        commands = [shlex.split(line) for line in output.splitlines() if line.startswith("  git ")]
        for command in commands:
            self.git(*command[1:])
        return [command[3] for command in commands]

    def test_names_that_git_keeps_in_their_old_letter_case_are_reported_with_the_command_for_them(self) -> None:
        self.install("claude")
        ignores_case = (self.project / "agents.md").exists()
        for name in ("git-default", "ignorecase-off"):
            with self.subTest(name):
                skill = self.add_demo_skill(name)
                folders = (f".ai/project/skills/{name}", f".claude/skills/{name}")
                self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
                self.git("add", "-A")
                (skill / "notes.md").rename(skill / "Notes.md")
                (skill / "refs").rename(skill / "Refs")
                for path in ("Notes.md", "Refs/more.md"):
                    (skill / path).write_bytes(b"two\n")
                if name == "ignorecase-off":   # `git add` then adds new names, and may keep the old ones beside them.
                    self.git("config", "core.ignorecase", "false")
                    self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
                    self.git("add", "-A")
                for command in ("sync", "check"):
                    result = run(self.script, command, cwd=self.project)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertNotIn("unmanaged instruction file", result.stdout)
                    self.assertEqual("  git " in result.stdout, ignores_case, result.stdout)
                old = [f"{folder}/{path}" for folder in folders for path in self.git_names(folder)
                       if path not in ("SKILL.md", "Notes.md", "Refs/more.md")]
                self.assertNotIn("git show", result.stdout)   # Both names, if git has both, have the same content.
                self.assertEqual(self.run_suggested_git_commands(result.stdout), old if ignores_case else [])
                self.git("add", "-A")
                for folder in folders:
                    self.assertEqual(self.git_names(folder), ["Notes.md", "Refs/more.md", "SKILL.md"])
                    self.assertEqual([self.git("show", f":{folder}/{path}") for path in ("Notes.md", "Refs/more.md")],
                                     ["two\n", "two\n"])
                self.assertNotIn("  git ", run(self.script, "check", cwd=self.project).stdout)

    def test_sources_that_git_keeps_in_their_old_letter_case_are_reported_also_when_no_skill_holds_them(self) -> None:
        self.install("claude")
        ignores_case = (self.project / "agents.md").exists()
        wiki = self.project / ".ai" / "project" / "wiki"
        for folder in ("img", "rules"):
            (wiki / folder).mkdir(exist_ok=True)
        (wiki / "img" / "flow.png").write_bytes(b"png")
        (wiki / "rules" / "api.md").write_text(
            '---\nowns: "How to change the API?"\napplies_to: ["src/**"]\nvolatility: stable\nreviewed: 2026-10-01\n---\n\n'
            "# Api\n\n- See ![the flow](../img/flow.png).\n", encoding="utf-8")
        renamed = [(self.project / path, self.project / old) for path, old in (
            (".ai/kit/core/skills/translate/SKILL.md", ".ai/kit/core/skills/translate/Skill.md"),
            (".ai/project/wiki/img/flow.png", ".ai/project/wiki/img/Flow.png"),
            (".ai/project/wiki/rules/api.md", ".ai/project/wiki/rules/Api.md"))]
        for path, old in renamed:
            path.rename(old)
        self.git("add", "-A")
        for path, old in renamed:
            old.rename(path)
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        self.git("add", "-A")
        for command in ("sync", "check"):
            result = run(self.script, command, cwd=self.project)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual("  git " in result.stdout, ignores_case, result.stdout)
        old_names = [old.relative_to(self.project).as_posix() for _, old in renamed]
        self.assertEqual(self.run_suggested_git_commands(result.stdout), old_names if ignores_case else [])
        self.git("add", "-A")
        self.assertEqual(set(self.git_names(".ai")) & {name.removeprefix(".ai/") for name in old_names}, set())
        for path, _ in renamed:
            self.assertIn(path.relative_to(self.project / ".ai").as_posix(), self.git_names(".ai"))
        self.assertNotIn("  git ", run(self.script, "check", cwd=self.project).stdout)

    def test_a_name_that_agentkit_looks_for_is_corrected_on_disk_before_git_gets_its_command(self) -> None:
        self.install("claude")
        if not (self.project / "agents.md").exists():
            self.skipTest("this file system tells letter case apart, so agentkit does not find a file under another name")
        overlay = self.project / ".ai" / "project"
        self.add_demo_skill("demo")
        for path, field in (("agents/draft.txt", ""), ("wiki/guide/README.md", ""), ("wiki/rules/api.md", 'applies_to: ["src/**"]\n')):
            (overlay / path).parent.mkdir(exist_ok=True)
            (overlay / path).write_text(f'---\nowns: "How to change the API?"\n{field}volatility: stable\nreviewed: 2026-10-01\n'
                                        "---\n\n# Api\n\n- See [the rule](../rules/api.md).\n", encoding="utf-8")
        with (overlay / "lessons.md").open("a", encoding="utf-8") as lessons:
            lessons.write("\n- See [the rule](wiki/rules/api.md).\n")
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        self.git("add", "-A")
        right = self.git_names(".ai/project")
        names = {"wiki/guide/README.md": "Readme.md", "wiki/README.md": "Readme.md", "wiki/rules": "Rules", "wiki": "Wiki",
                 "skills/demo/SKILL.md": "skill.md", "skills": "Skills", "agents": "Agents", "lessons.md": "Lessons.md",
                 "profile.toml": "Profile.toml"}
        for path, name in names.items():
            (overlay / path).rename((overlay / path).with_name(name))
        notes = overlay / "Skills" / "demo" / "notes.md"
        notes.rename(notes.with_name("Notes.md"))   # Its rendered file is not called unmanaged while the git command waits.
        for git_has in ("the right names", "the names on disk"):
            for command in ("sync", "check"):
                with self.subTest(git_has, command=command):
                    result = run(self.script, command, cwd=self.project)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertEqual(result.stdout.count("warning: "), len(names), result.stdout)
                    self.assertIn("warning: rename .ai/project/Wiki/Rules to rules ", result.stdout)
            if git_has == "the right names":
                self.git("rm", "-r", "-q", "-f", "--cached", ".ai/project")
                self.git("add", "-A")
        wrong = [f".ai/project/{name}" for name in self.git_names(".ai/project")]
        for path in (*names, "skills/demo/notes.md"):   # Any spelling of a path leads to the file.
            (overlay / path).rename(overlay / "renamed").rename(overlay / path)
        self.assertEqual(self.run_suggested_git_commands(run(self.script, "sync", cwd=self.project).stdout), wrong)
        self.assertEqual(self.git_names(".ai/project"), right)
        self.assertIn("(rules/api.md)", (overlay / "wiki" / "README.md").read_text(encoding="utf-8"))
        self.assertNotIn("warning: ", run(self.script, "check", cwd=self.project).stdout)

    def test_a_skill_source_in_another_letter_case_than_skill_md_is_reported_and_never_renders_under_that_name(self) -> None:
        self.install("claude")
        ignores_case = (self.project / "agents.md").exists()
        overlay = self.project / ".ai" / "project"
        skill = self.add_demo_skill("demo")
        with (overlay / "profile.toml").open("a", encoding="utf-8") as profile:
            profile.write('\n[skills]\nenabled = ["*", "demo"]\n')
        (skill / "SKILL.md").rename(skill / "skill.md")
        (overlay / "lessons.md").rename(overlay / "Lessons.md")
        rendered = self.project / ".claude" / "skills" / "demo"
        for command in ("sync", "check"):
            with self.subTest(command):
                result = run(self.script, command, cwd=self.project)
                # Where letter case counts, agentkit does not find the skill, and the profile names one that is unknown.
                self.assertEqual(result.returncode, 0 if ignores_case else 1, result.stdout + result.stderr)
                self.assertEqual("unknown name 'demo'" in result.stdout, not ignores_case, result.stdout)
                self.assertEqual(result.stdout.count("warning: "), 2, result.stdout)
                self.assertIn("warning: rename .ai/project/skills/demo/skill.md to SKILL.md ", result.stdout)
                self.assertIn("warning: rename .ai/project/Lessons.md to lessons.md ", result.stdout)
        before = {path.name: path.read_bytes() for path in rendered.glob("*.md")}
        self.assertEqual(sorted(before), ["SKILL.md", "notes.md"] if ignores_case else [])
        (skill / "skill.md").rename(skill / "SKILL.md")
        (overlay / "Lessons.md").rename(overlay / "lessons.md")
        for command in ("sync", "check"):
            result = run(self.script, command, cwd=self.project)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertNotIn("warning: ", result.stdout)
        after = {path.name: path.read_bytes() for path in rendered.glob("*.md")}
        self.assertEqual(sorted(after), ["SKILL.md", "notes.md"])
        self.assertIn(agentkit.GEN_MARK.encode(), after["SKILL.md"])
        if ignores_case:
            self.assertEqual(after, before)   # The name on disk changes nothing in what a clone gets.
        else:   # Beside SKILL.md, a file with the other name is a supporting file.
            (skill / "skill.md").write_bytes(b"one\n")
            self.assertNotIn("warning: ", run(self.script, "sync", cwd=self.project).stdout)
            self.assertEqual((rendered / "skill.md").read_bytes(), b"one\n")
        # A skill of the kit is reported too, and git, which has the right name, gets no command that replaces it.
        self.git("add", "-A")
        kit_skill = self.project / ".ai" / "kit" / "core" / "skills" / "translate" / "SKILL.md"
        kit_skill.rename(kit_skill.with_name("skill.md"))
        result = run(self.script, "sync", cwd=self.project)
        self.assertIn("warning: rename .ai/kit/core/skills/translate/skill.md to SKILL.md ", result.stdout)
        self.assertNotIn("  git ", result.stdout)

    def test_sync_replaces_the_copy_of_a_skill_md_that_an_older_version_rendered_under_another_letter_case(self) -> None:
        """Up to 3.0.0, `sync` took a source `skill.md` for a supporting file and copied it without the mark."""
        self.install("claude")
        skill = self.add_demo_skill("demo")
        rendered = self.project / ".claude" / "skills" / "demo"
        manifest = self.project / ".ai" / "generated" / "manifest.json"
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        now = {path.name: path.read_bytes() for path in rendered.glob("*.md")}

        def render_as_before() -> None:
            (rendered / "SKILL.md").unlink()
            (rendered / "skill.md").write_bytes(b"# Old copy\n")
            text = manifest.read_text(encoding="utf-8")
            manifest.write_text(text.replace("demo/SKILL.md", "demo/skill.md"), encoding="utf-8")

        render_as_before()
        self.assertNotIn("hand-written", run(self.script, "check", cwd=self.project).stdout)
        for command in ("sync", "check"):
            result = run(self.script, command, cwd=self.project)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertNotIn("hand-written", result.stdout)
        self.assertEqual({path.name: path.read_bytes() for path in rendered.glob("*.md")}, now)
        # Without the source, nothing tells such a copy from a SKILL.md that the user wrote in its place.
        render_as_before()
        shutil.rmtree(skill)
        if (rendered / "SKILL.md").exists():
            self.assertIn("kept hand-written file .claude/skills/demo/skill.md", run(self.script, "sync", cwd=self.project).stdout)
            self.assertEqual((rendered / "skill.md").read_bytes(), b"# Old copy\n")

    def test_a_skill_md_in_a_subfolder_renders_with_its_own_content(self) -> None:
        self.install("claude")
        skill = self.add_demo_skill("demo")
        rendered = self.project / ".claude" / "skills" / "demo"
        template = '---\nname: my-skill\ndescription: "What it does."\n---\n\n# My Skill\n\n- See [the notes](../notes.md).\n'
        (skill / "templates").mkdir()
        (skill / "templates" / "SKILL.md").write_text(template, encoding="utf-8")
        for before in ("no file", "the file of an older version"):
            with self.subTest(before):
                if before != "no file":   # Up to 3.0.0, `sync` wrote the skill's own SKILL.md there, with the mark.
                    shutil.copy(rendered / "SKILL.md", rendered / "templates" / "SKILL.md")
                for command in ("sync", "check", "sync"):
                    result = run(self.script, command, cwd=self.project)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertNotIn("warning: ", result.stdout)
                self.assertEqual((rendered / "templates" / "SKILL.md").read_text(encoding="utf-8"), template)
                self.assertIn(agentkit.GEN_MARK, (rendered / "SKILL.md").read_text(encoding="utf-8"))
        shutil.copy(rendered / "SKILL.md", rendered / "templates" / "SKILL.md")
        shutil.rmtree(skill / "templates")
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        self.assertFalse((rendered / "templates").exists())

    def test_a_skill_md_in_a_subfolder_whose_letter_case_changes_is_not_taken_for_hand_written(self) -> None:
        self.install("claude")
        templates = self.add_demo_skill("demo") / "templates"
        templates.mkdir()
        (templates / "SKILL.md").write_bytes(b"# Template\n")
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        for old, new in (("SKILL.md", "skill.md"), ("skill.md", "SKILL.md")):
            (templates / old).rename(templates / new)
            for command in ("sync", "check"):
                with self.subTest(new, command=command):
                    result = run(self.script, command, cwd=self.project)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            rendered = self.project / ".claude" / "skills" / "demo" / "templates"
            self.assertEqual([path.name for path in rendered.iterdir()], [new])

    def test_a_name_to_correct_is_reported_also_when_sync_stops_at_a_file(self) -> None:
        self.install("claude")
        skill = self.add_demo_skill("demo")
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        lessons = self.project / ".ai" / "project" / "lessons.md"
        lessons.rename(lessons.with_name("Lessons.md"))
        shutil.rmtree(skill)
        blocker = self.project / ".claude" / "skills" / "demo" / "notes.md"   # A folder cannot be deleted as a file.
        blocker.unlink()
        blocker.mkdir()
        (self.project / "CLAUDE.md").write_text("# Mine\n", encoding="utf-8")
        for code, reason in ((2, "refusing to overwrite hand-written file CLAUDE.md"),
                             (1, "cannot remove .claude/skills/demo/notes.md")):
            with self.subTest(reason):
                result = run(self.script, "sync", cwd=self.project)
                self.assertEqual(result.returncode, code, result.stdout + result.stderr)
                self.assertIn(reason, result.stdout)
                self.assertIn("warning: rename .ai/project/Lessons.md to lessons.md ", result.stdout)
            (self.project / "CLAUDE.md").unlink(missing_ok=True)

    def add_guide(self, *links: str) -> Path:
        """A folder in the project wiki with a page that holds these links, another page, and an image."""
        guide = self.project / ".ai" / "project" / "wiki" / "guide"
        (guide / "Img").mkdir(parents=True, exist_ok=True)
        (guide / "Img" / "flow.png").write_bytes(b"png")
        for name, lines in (("one", [f"- See [this]({link})." for link in links]), ("two", [])):
            (guide / f"{name}.md").write_text(
                f'---\nowns: "What is step {name}?"\nvolatility: stable\nreviewed: 2026-10-01\n---\n\n'
                + "\n".join([f"# Step {name}", "", *lines]) + "\n", encoding="utf-8")
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        return guide

    def test_a_link_in_another_letter_case_than_the_name_is_broken_on_every_file_system(self) -> None:
        self.install("claude")
        ignores_case = (self.project / "agents.md").exists()
        links = {"Two.md#step": "two.md#step", "../Guide/./two.md": "../guide/./two.md", "../GUIDE/": "../guide/",
                 "img/Flow.png": "Img/flow.png", "../../WIKI/guide/two.md": "../../wiki/guide/two.md"}
        if ignores_case:   # Elsewhere `img` is not there, like `nothere` in the next test.
            links["img/../two.md"] = "Img/../two.md"
        self.add_guide(*links)
        for in_git in (False, True):
            with self.subTest(in_git=in_git):
                result = run(self.script, "check", cwd=self.project)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertEqual(result.stdout.count("error: "), len(links), result.stdout)
                for link, right in links.items():
                    self.assertIn(f"broken link '{link}'" + (f": write {right}, " if ignores_case else "\n"), result.stdout)
            self.git("add", "-A")
        self.add_guide(*links.values())
        self.assertEqual(run(self.script, "check", cwd=self.project).stdout, "0 error(s), 0 warning(s)\n")

    def test_a_link_that_only_windows_can_follow_is_broken_on_every_system(self) -> None:
        self.install("claude")
        links = {"two.md.#step": "two.md#step", "../guide./Img/flow.png": "../guide/Img/flow.png",
                 "..\\guide\\two.md": "../guide/two.md", "nothere/../two.md": "two.md",
                 "nothere/deeper/.././../Img/flow.png": "Img/flow.png", "two.md/../../guide/one.md": "../guide/one.md"}
        self.add_guide(*links)
        for in_git in (False, True):
            with self.subTest(in_git=in_git):
                result = run(self.script, "check", cwd=self.project)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertEqual(result.stdout.count("error: "), len(links), result.stdout)
                for link, right in links.items():
                    self.assertIn(f"broken link '{link}'" + (f": write {right}, " if os.name == "nt" else "\n"), result.stdout)
            self.git("add", "-A")
        self.add_guide(*links.values(), "./two.md", "..//guide/two.md", "Img/", "Img/../two.md")
        self.assertEqual(run(self.script, "check", cwd=self.project).stdout, "0 error(s), 0 warning(s)\n")
        placeholders = ("...", "../guide/...", ".../two.md")   # Windows drops such a name, and there is no right one.
        self.add_guide(*placeholders)
        result = run(self.script, "check", cwd=self.project)
        self.assertEqual(result.stdout.count("error: "), len(placeholders), result.stdout)
        for link in placeholders:
            self.assertIn(f"broken link '{link}'\n", result.stdout)

    def test_a_link_through_a_folder_that_cannot_be_listed_is_not_broken(self) -> None:
        kit, report = agentkit.Kit(agentkit.KIT_ROOT), agentkit.Report()
        with mock.patch.object(agentkit.os, "listdir", side_effect=PermissionError) as listdir:
            agentkit.check_links(kit, report)
        listdir.assert_called()
        self.assertEqual(report.errors, [])

    def test_a_link_with_the_name_that_git_has_is_not_broken_while_only_the_name_on_disk_differs(self) -> None:
        self.install("claude")
        if not (self.project / "agents.md").exists():
            self.skipTest("this file system tells letter case apart, so the link leads nowhere here")
        guide = self.add_guide("two.md", "Img/flow.png")
        self.git("add", "-A")
        for path, name in ((guide / "two.md", "Two.md"), (guide / "Img", "img"), (guide, "Guide")):
            path.rename(path.with_name(name))
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        result = run(self.script, "check", cwd=self.project)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(len(self.run_suggested_git_commands(result.stdout)), 3)   # Takes the names on disk as right.
        result = run(self.script, "check", cwd=self.project)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("broken link 'two.md': write Two.md, ", result.stdout)
        self.assertIn("broken link 'Img/flow.png': write img/flow.png, ", result.stdout)

    def test_a_link_out_of_the_project_folder_is_right_when_git_has_that_path_as_a_whole(self) -> None:
        self.install("claude")
        if not (self.project / "agents.md").exists():
            self.skipTest("this file system tells letter case apart, so the link leads nowhere here")
        root = self.project.parent
        (self.project / ".git").rename(root / ".git")   # The project is now a folder of a larger repository.
        (root / "docs").mkdir()
        (root / "docs" / "setup.md").write_bytes(b"one\n")
        self.add_guide("../../../../../docs/setup.md")
        self.git("add", "-A")
        (root / "docs").rename(root / "Docs")
        result = run(self.script, "check", cwd=self.project)
        self.assertEqual(result.stdout, "0 error(s), 0 warning(s)\n")
        (root / "Docs").rename(root / "docs")
        blob = self.git("hash-object", "../docs/setup.md").strip()
        self.git("-C", "..", "update-index", "--add", "--cacheinfo", f"100644,{blob},Docs/other.md")
        self.add_guide("../../../../../Docs/setup.md")   # Git has both names in it, but not together.
        result = run(self.script, "check", cwd=self.project)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("broken link '../../../../../Docs/setup.md': write ../../../../../docs/setup.md, ", result.stdout)

    def test_a_link_that_leaves_the_project_folder_and_comes_back_is_compared_with_the_names_in_git(self) -> None:
        self.install("claude")
        if not (self.project / "agents.md").exists():
            self.skipTest("this file system tells letter case apart, so the link leads nowhere here")
        root = self.project.parent
        (self.project / ".git").rename(root / ".git")
        (root / "packages").mkdir()
        self.project = self.project.rename(root / "packages" / "demo")
        self.script = self.project / ".ai" / "kit" / "tools" / "agentkit.py"
        for folder in (self.project / "notes", root / "packages" / "shared"):
            folder.mkdir()
            (folder / "x.md").write_bytes(b"x\n")
        up = "../../../../../.."
        self.add_guide(f"{up}/Packages/shared/x.md", f"{up}/packages/Demo/notes/x.md", f"{up}/packages/demo/notes/x.md")
        self.git("add", "-A")
        result = run(self.script, "check", cwd=self.project)
        self.assertEqual(result.stdout.count("error: "), 2, result.stdout)
        self.assertIn(f"broken link '{up}/Packages/shared/x.md': write {up}/packages/shared/x.md, ", result.stdout)
        self.assertIn(f"broken link '{up}/packages/Demo/notes/x.md': write {up}/packages/demo/notes/x.md, ", result.stdout)
        self.add_guide(f"{up}/packages/demo/notes/x.md", "../../../../../demo/notes/x.md")
        (self.project / "notes").rename(self.project / "Notes")
        self.assertEqual(run(self.script, "check", cwd=self.project).stdout, "0 error(s), 0 warning(s)\n")

    def test_a_linked_file_or_folder_that_git_keeps_in_its_old_letter_case_is_reported_with_the_commands(self) -> None:
        self.install("claude")
        if not (self.project / "agents.md").exists():
            self.skipTest("this file system tells letter case apart, so git gets the new name by itself")
        (self.project / ".git").rename(self.project.parent / ".git")
        docs, shared = self.project / "docs", self.project.parent / "shared"
        for path in (shared / "setup.md", docs / "guide" / "a.md", docs / "guide" / "b.md", docs / "api" / "a.md",
                     docs / "api" / "b.md", docs / "other.md"):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"{path}\n", encoding="utf-8")
        up = "../../../.."
        self.add_guide(f"{up}/../shared/setup.md", f"{up}/docs/guide/", f"{up}/docs/api/a.md", f"{up}/docs/other.md")
        self.git("add", "-A")
        for path in (shared / "setup.md", docs / "guide", docs / "api", docs / "other.md"):
            path.rename(path.with_name(path.name.capitalize()))
        # These links have the names in git, so they work in a clone.
        self.assertEqual(run(self.script, "check", cwd=self.project).stdout, "0 error(s), 0 warning(s)\n")
        self.add_guide(f"{up}/../shared/Setup.md", f"{up}/docs/Guide/", f"{up}/docs/Api/a.md", f"{up}/docs/other.md")
        result = run(self.script, "check", cwd=self.project)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.run_suggested_git_commands(result.stdout),
                         ["../shared/setup.md", "docs/api/a.md", "docs/api/b.md", "docs/guide/a.md", "docs/guide/b.md"])
        self.assertEqual(sorted(self.git("ls-files", "../shared", "docs").splitlines()),
                         ["../shared/Setup.md", "docs/Api/a.md", "docs/Api/b.md", "docs/Guide/a.md", "docs/Guide/b.md",
                          "docs/other.md"])
        (docs / "unlinked.md").write_bytes(b"one\n")   # Every link works in a clone, so this name is not the kit's concern.
        blob = self.git("hash-object", "docs/unlinked.md").strip()
        self.git("update-index", "--add", "--cacheinfo", f"100644,{blob},demo/Docs/unlinked.md")
        self.assertEqual(run(self.script, "check", cwd=self.project).stdout, "0 error(s), 0 warning(s)\n")

    def test_a_linked_file_does_not_change_the_names_of_the_others_when_git_has_two_names_of_their_folder(self) -> None:
        self.install("claude")
        if not (self.project / "agents.md").exists():
            self.skipTest("this file system tells letter case apart, so git's two names are two folders")
        docs, up = self.project / "Docs", "../../../.."
        docs.mkdir()
        for name in ("a", "b", "c", "new"):
            (docs / f"{name}.md").write_text(f"{name}\n", encoding="utf-8")
        blob = self.git("hash-object", "-w", "Docs/a.md").strip()
        for name in ("Docs/a.md", "docs/b.md", "docs/c.md"):
            self.git("update-index", "--add", "--cacheinfo", f"100644,{blob},{name}")
        self.add_guide(f"{up}/Docs/a.md", f"{up}/docs/b.md", f"{up}/docs/c.md", f"{up}/Docs/new.md")
        self.assertEqual(run(self.script, "check", cwd=self.project).stdout, "0 error(s), 0 warning(s)\n")
        self.add_guide(f"{up}/Docs/a.md", f"{up}/Docs/b.md", f"{up}/docs/c.md")
        result = run(self.script, "check", cwd=self.project)
        self.assertEqual(self.run_suggested_git_commands(result.stdout), ["docs/b.md"])
        self.assertEqual(run(self.script, "check", cwd=self.project).stdout, "0 error(s), 0 warning(s)\n")

    def test_no_git_command_is_suggested_for_a_linked_submodule(self) -> None:
        self.install("claude")
        module = self.project / "Libs" / "sub"
        module.mkdir(parents=True)
        (module / "setup.md").write_bytes(b"one\n")
        self.git("update-index", "--add", "--cacheinfo", f"160000,{'1' * 40},libs/sub")
        self.add_guide("../../../../Libs/sub/setup.md")
        self.assertEqual(run(self.script, "check", cwd=self.project).stdout, "0 error(s), 0 warning(s)\n")

    def test_sync_finishes_when_the_overlay_holds_a_page_that_cannot_be_read(self) -> None:
        self.install("claude")
        notes = self.project / ".ai" / "project" / "notes"
        (notes / "folder.md").mkdir(parents=True)
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        (notes / "old.md").write_bytes(b"caf\xe9\n")
        result = run(self.script, "sync", cwd=self.project)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotEqual(run(self.script, "check", cwd=self.project).returncode, 0)

    def test_sync_does_not_take_the_name_in_a_broken_link_for_the_one_on_disk(self) -> None:
        self.install("claude")
        (self.project / "docs").mkdir()
        (self.project / "docs" / "setup.md").write_bytes(b"one\n")
        self.add_guide("../../../../Docs/setup.md", "../../../../docs/Setup.md", "../../../../DOCS/gone.md", "nothere/../Two.md")
        self.git("add", "-A")
        result = run(self.script, "sync", cwd=self.project)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("warning: ", result.stdout)

    def test_the_command_for_an_old_name_beside_the_new_one_in_git_keeps_the_content_of_the_new_one(self) -> None:
        self.install("claude")
        if not (self.project / "agents.md").exists():
            self.skipTest("this file system tells letter case apart, so git's two names are two files")
        self.add_demo_skill("demo")
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        self.git("add", "-A")
        (self.project / "old.md").write_bytes(b"old\n")
        blob = self.git("hash-object", "-w", "old.md").strip()
        old = [f"{folder}/demo/{name}" for folder in (".ai/project/skills", ".claude/skills") for name in ("NOTES.md", "Notes.md")]
        for name in old:
            self.git("update-index", "--add", "--cacheinfo", f"100644,{blob},{name}")
        self.git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "both names")
        # A new clone may hold either content. `sync` writes the rendered file again, but nothing restores the source.
        out = run(self.script, "check", cwd=self.project).stdout
        for name in old:
            other = f"{name.rpartition('/')[0]}/notes.md"
            self.assertEqual(f'compare `git show ":./{name}"` with `git show ":./{other}"`' in out.partition("\n  git ")[0],
                             name.startswith(".ai/"), out)
            self.assertEqual([self.git("show", f":./{path}") for path in (name, other)], ["old\n", "one\n"])
        self.assertEqual(self.run_suggested_git_commands(out), old)
        for folder in (".ai/project/skills/demo", ".claude/skills/demo"):
            self.assertEqual(self.git_names(folder), ["SKILL.md", "notes.md", "refs/more.md"])
            self.assertEqual(self.git("show", f":{folder}/notes.md"), "one\n")

    def test_a_separate_file_whose_name_differs_only_in_letter_case_is_reported_as_unmanaged(self) -> None:
        self.install("claude")
        if (self.project / "agents.md").exists():
            self.skipTest("this file system ignores letter case, so the two names are one file")
        self.add_demo_skill("demo")
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        rendered = self.project / ".claude" / "skills" / "demo"
        (rendered / "Notes.md").write_bytes(b"one\n")
        os.link(rendered / "notes.md", rendered / "NOTES.md")   # Two names of one file, but the file system lists both.
        self.git("add", "-A")
        for command in ("sync", "check"):
            with self.subTest(command=command):
                out = run(self.script, command, cwd=self.project).stdout
                self.assertIn("unmanaged instruction file .claude/skills/demo/Notes.md:", out)
                self.assertIn("unmanaged instruction file .claude/skills/demo/NOTES.md:", out)
                self.assertNotIn("  git ", out)

    def test_folders_that_only_other_tools_read_are_scanned(self) -> None:
        self.install()
        relpaths = [".codex/skills/x/SKILL.md", ".copilot/skills/x/SKILL.md", ".cursor/agents/x.md", ".cursor/skills/x/SKILL.md",
                    ".gemini/agents/x.md", ".gemini/skills/x/SKILL.md", ".grok/agents/x.md", ".grok/rules/x.md",
                    ".grok/skills/x/SKILL.md", ".agents/agents/x.md", ".agents/rules/x.md", ".agents/workflows/x.md",
                    ".agent/agents/x.md", ".agent/rules/x.md", ".agent/skills/x/SKILL.md", ".agent/workflows/x.md",
                    "_agents/rules/x.md", "_agent/skills/x/SKILL.md"]
        for relpath in [*relpaths, "AGENTS.override.md", "docs/AGENTS.override.md", ".gemini/settings.json", ".grok/config.toml",
                        ".agents/hooks.json"]:
            (self.project / relpath).parent.mkdir(parents=True, exist_ok=True)
            (self.project / relpath).write_text("old rules\n", encoding="utf-8")
        for command in ("sync", "check"):
            with self.subTest(command=command):
                result = run(self.script, command, cwd=self.project)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                for relpath in relpaths:
                    self.assertIn(f"unmanaged instruction file {relpath}: tools load it alongside", result.stdout)
                self.assertIn("file AGENTS.override.md: Codex reads it instead of the kit's AGENTS.md;", result.stdout)
                self.assertIn("file docs/AGENTS.override.md: Codex loads it alongside", result.stdout)
                self.assertNotIn(".gemini/settings.json", result.stdout)
                self.assertNotIn(".grok/config.toml", result.stdout)
                self.assertNotIn(".agents/hooks.json", result.stdout)
        # Without git, the same folders and root files are scanned, but no `AGENTS.override.md` in another folder.
        kit = agentkit.Kit(self.project)
        managed = set(agentkit.load_manifest(kit))
        with mock.patch.dict(os.environ, {"GIT_DIR": str(self.project / "no-repository")}):
            self.assertEqual(agentkit.unmanaged_instruction_files(kit, managed), sorted([*relpaths, "AGENTS.override.md"]))

    def test_instruction_files_are_reported_whatever_characters_their_path_has(self) -> None:
        self.install()
        subprocess.run(["git", "config", "core.quotePath", "true"], cwd=self.project, check=True)  # git's default
        relpaths = ("\ubb38\uc11c/CLAUDE.md", "two words/CLAUDE.md", "docs/\u898f\u5247/AGENTS.md")
        for relpath in relpaths:
            (self.project / relpath).parent.mkdir(parents=True, exist_ok=True)
            (self.project / relpath).write_text("old rules\n", encoding="utf-8")
        blob = subprocess.run(["git", "hash-object", "-w", "--stdin"], input=b"x\n", cwd=self.project,
                              capture_output=True, check=True).stdout.strip()
        # A tracked name that is not UTF-8, as an older archive leaves it, must not stop the command.
        subprocess.run(["git", "update-index", "--index-info"], input=b"100644 " + blob + b"\t\xb9\xae\xbc\xad/CLAUDE.md\n",
                       cwd=self.project, capture_output=True, check=True)
        for command in ("sync", "check"):
            with self.subTest(command=command):
                result = run(self.script, command, cwd=self.project)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                for relpath in relpaths:
                    self.assertIn(f"unmanaged instruction file {relpath}:", result.stdout)
        # macOS may store a name in decomposed form, which git lists and people type in the composed one.
        kit = agentkit.Kit(self.project)
        for name in (relpaths[0], agentkit.unicodedata.normalize("NFD", relpaths[0])):
            with self.subTest(name=ascii(name)), mock.patch.object(agentkit, "project_files", return_value=[relpaths[0]]):
                self.assertEqual(agentkit.unmanaged_instruction_files(kit, {name}), [])
                self.assertEqual(agentkit.unmanaged_instruction_files(kit, set()), [relpaths[0]])

    def test_byte_order_marks_are_tolerated(self) -> None:
        (self.project / ".editorconfig").write_text("root = true\n\n[*.md]\ncharset = utf-8-bom\n", encoding="utf-8")
        self.install()
        self.assertIn("# agentkit:", (self.project / ".editorconfig").read_text(encoding="utf-8"))
        page = self.project / ".ai" / "project" / "wiki" / "README.md"
        page.write_bytes(b"\xef\xbb\xbf" + page.read_bytes())
        result = run(self.script, "check", cwd=self.project)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertNotIn("missing frontmatter", result.stdout)
        self.assertNotIn(".editorconfig forces utf-8-bom", result.stdout)

    def test_sync_and_update_refuse_a_kit_that_is_not_installed_in_the_project(self) -> None:
        def files() -> dict[Path, bytes]:
            return {path: path.read_bytes() for root in (self.project, other) for path in root.rglob("*") if path.is_file()}

        self.install()
        # A copy, because an update that is not refused replaces the kit that runs it. Like a checkout, it has no manifest.
        other = Path(self.tmp.name) / "checkout"
        agentkit.copy_payload(agentkit.KIT_ROOT, other)
        (other / "MANIFEST.json").unlink()
        (self.project / "AGENTS.md").unlink()   # Something to write, so an unchanged tree proves the refusal.
        subfolder = self.project / "docs"
        subfolder.mkdir()
        before = files()
        other_kit = other / "tools" / "agentkit.py"
        for command, options in ((["sync"], ""), (["update", "--from", str(agentkit.KIT_ROOT)],
                                                  f', with --from "{other.resolve().as_posix()}" to install this kit')):
            for script, project, wanted in (
                    (other_kit, self.project, f"python .ai/kit/tools/agentkit.py {command[0]}{options}"),
                    (other_kit, subfolder, f'install "{subfolder.resolve().as_posix()}"'),
                    (self.script, subfolder, "check the path given to --project")):
                with self.subTest(command=command[0], script=script, project=project):
                    result = run(script, "--project", str(project), *command, cwd=self.project)
                    self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                    self.assertIn("is not the one installed in", result.stdout)
                    self.assertIn(f"and {command[0]} ", result.stdout)
                    self.assertIn(wanted, result.stdout)
                    self.assertEqual(files(), before)
        result = run(self.script, "--project", str(self.project), "sync", cwd=subfolder)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("](.ai/kit/core/", (self.project / "AGENTS.md").read_text(encoding="utf-8"))

    def test_stale_generated_files_are_removed(self) -> None:
        self.install()
        self.bind()
        run(self.script, "sync", cwd=self.project)
        self.assertTrue((self.project / ".claude" / "agents" / "web-frontend-engineer.md").exists())
        profile = self.project / ".ai" / "project" / "profile.toml"
        profile.write_text(profile.read_text(encoding="utf-8").replace(', "web-frontend-engineer"]', "]")
                           .split("[bindings.web-frontend-engineer]")[0], encoding="utf-8")
        run(self.script, "sync", cwd=self.project)
        self.assertFalse((self.project / ".claude" / "agents" / "web-frontend-engineer.md").exists())
        self.assertEqual(run(self.script, "check", cwd=self.project).returncode, 0)

    def test_update_from_local_checkout(self) -> None:
        self.install()
        refused = run(self.script, "update", "--from", str(agentkit.KIT_ROOT), "--ref", "main", cwd=self.project)
        self.assertEqual(refused.returncode, 1)
        self.assertIn("--ref applies to a git URL", refused.stdout)
        # A project without the «Line Endings» section: update names the missing lines and leaves the file alone.
        (self.project / ".gitattributes").unlink()
        result = run(self.script, "update", "--from", str(agentkit.KIT_ROOT), cwd=self.project)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("kit updated", result.stdout)
        self.assertIn(f".gitattributes lacks {len(agentkit.GITATTRIBUTES_LINES)} agentkit line(s)", result.stdout)
        self.assertIn("\n.ai/** text=auto eol=lf\n", result.stdout)
        self.assertNotIn("added an agentkit section to .gitattributes", result.stdout)
        self.assertFalse((self.project / ".gitattributes").exists())
        self.assertNotIn("profile:", result.stdout)
        self.assertEqual(run(self.script, "check", cwd=self.project).returncode, 0)

    def kit_files(self) -> dict[str, bytes]:
        kit = self.project / ".ai" / "kit"
        return {path.relative_to(kit).as_posix(): path.read_bytes() for path in kit.rglob("*") if path.is_file()}

    def change_kit(self, renames: dict[str, str], added: tuple[str, ...] = ()) -> None:
        """Make the installed kit one of a version in which files or folders have other names, or that has more files."""
        kit = self.project / ".ai" / "kit"
        manifest = json.loads((kit / "MANIFEST.json").read_text(encoding="utf-8"))
        for name in added:
            (kit / name).parent.mkdir(parents=True, exist_ok=True)
            (kit / name).write_bytes(b"old\n")
            manifest["files"][name] = agentkit.file_hash(kit / name)
        for old, new in renames.items():
            (kit / old).rename(kit / new)
            manifest["files"] = {re.sub(rf"^{re.escape(old)}(?=/|$)", new, name): digest
                                 for name, digest in manifest["files"].items()}
        (kit / "MANIFEST.json").write_text(json.dumps(manifest), encoding="utf-8")

    def update(self, *in_use: str) -> subprocess.CompletedProcess[str]:
        """Update from this checkout while a program runs in each of the folders of the installed kit."""
        with contextlib.ExitStack() as programs:
            for folder in in_use:
                programs.enter_context(subprocess.Popen([sys.executable, "-c", "import sys; sys.stdin.read()"],
                                                        stdin=subprocess.PIPE, cwd=self.project / ".ai" / "kit" / folder))
            result = run(self.script, "update", "--from", str(agentkit.KIT_ROOT), cwd=self.project)
        self.assertNotIn("Traceback", result.stderr)
        return result

    def test_update_replaces_a_kit_with_a_folder_in_use(self) -> None:
        self.install("claude")
        wanted = self.kit_files()
        self.change_kit({}, added=("core/old/page.md",))
        # The user's own link. Windows makes a junction without special rights, but no symbolic link.
        link, target = self.project / ".ai" / "kit" / "core" / "mine", self.project / "mine"
        (target / "empty").mkdir(parents=True)
        if os.name == "nt":
            subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], check=True, capture_output=True)
        else:
            link.symlink_to(target, target_is_directory=True)
        result = self.update("core/wiki", "core/old")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.kit_files(), wanted)
        # Other systems remove the current folder of a running process.
        self.assertEqual(re.findall(r"cannot remove the folder (\S+),", result.stdout),
                         [".ai/kit/core/old"] if os.name == "nt" else [])
        self.assertEqual(run(self.script, "check", cwd=self.project).returncode, 0)
        result = self.update()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse((self.project / ".ai" / "kit" / "core" / "old").exists())
        self.assertTrue((link / "empty").exists())

    def test_update_gives_folders_their_new_letter_case_or_puts_the_kit_back(self) -> None:
        self.install("claude")
        wanted = self.kit_files()
        self.change_kit({"core/templates/skill": "core/templates/Skill", "core/wiki/principles": "core/wiki/Principles"},
                        added=("core/templates/skill/old/page.md", "core/wiki/principles/old/page.md"))
        # A file that no version of the kit has keeps the folder from being removed.
        leftovers = {f"core/{folder}/.DS_Store": b"" for folder in ("templates/Skill", "wiki/Principles")}
        for name, content in leftovers.items():
            (self.project / ".ai" / "kit" / name).write_bytes(content)
        before = self.kit_files()
        # The folder in use is the last one to be renamed, so the first one has its new name by then.
        result = self.update("core/wiki/Principles/old")
        ignores_case = (self.project / ".ai" / "KIT").exists()
        # Other systems rename a folder in use, and where letter case counts, the old folder does no harm.
        if os.name == "nt" and ignores_case:
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn("error: cannot replace the kit because of .ai/kit/core/wiki/Principles: ", result.stdout)
            self.assertIn("put .ai/kit/ back as it was", result.stdout)
            self.assertEqual(self.kit_files(), before)
            result = self.update()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        if ignores_case:
            leftovers = {re.sub("S|P", lambda m: m[0].lower(), name, count=1): content for name, content in leftovers.items()}
        self.assertEqual(self.kit_files(), {**wanted, **leftovers})
        self.assertEqual(run(self.script, "check", cwd=self.project).returncode, 0)

    def test_update_puts_the_kit_back_when_a_file_cannot_be_written(self) -> None:
        self.install("claude")
        wanted = self.kit_files()
        self.change_kit({"core/templates/plan.md": "core/templates/Plan.md", "core/templates/skill": "core/templates/Skill",
                         "core/templates/project/wiki": "core/templates/project/pages", "LICENSE": "core/old/license"},
                        added=("core/old/page.md",))
        # No system writes a file over a folder, and no program is there to close. LICENSE is the last file to be copied.
        blocker = self.project / ".ai" / "kit" / "LICENSE"
        blocker.mkdir()
        (blocker / ".DS_Store").write_bytes(b"")
        before = self.kit_files()
        result = self.update("core/wiki")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertEqual(re.findall(r"because of (\S+): ", result.stdout), [".ai/kit/LICENSE"])   # Not the folder in use.
        self.assertIn("put .ai/kit/ back as it was", result.stdout)
        self.assertIn("otherwise fix what the reason names", result.stdout)
        self.assertNotIn("kit updated", result.stdout)
        self.assertEqual(self.kit_files(), before)
        self.assertFalse((blocker.parent / "core" / "templates" / "project" / "wiki").exists())   # A folder of the new kit.
        shutil.rmtree(blocker)
        result = self.update()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.kit_files(), wanted)

    def test_a_stopped_update_puts_back_what_it_can(self) -> None:
        self.install("claude")
        root = self.project / ".ai" / "kit"
        before = self.kit_files()
        old_files = json.loads(before["MANIFEST.json"])["files"]
        copied = [root / "core" / name for name in ("wiki/README.md", "START.md")]
        locked = ""
        full = OSError(28, "No space left on device")
        read_bytes, write_bytes = Path.read_bytes, Path.write_bytes

        def fill_the_disk(*_: object) -> None:
            for path in copied:
                path.parent.mkdir(parents=True, exist_ok=True)
                write_bytes(path, b"new\n")
            raise full

        def is_full() -> bool:
            return copied[0].is_file() and read_bytes(copied[0]) == b"new\n"

        def read(path: Path) -> bytes:
            if path.name == locked and is_full():
                raise PermissionError(13, "Permission denied", str(path))
            return read_bytes(path)

        def write(path: Path, content: bytes) -> int:
            if is_full():
                raise full
            if path.name == locked:
                raise PermissionError(13, "Permission denied", str(path))
            return write_bytes(path, content)

        def replace(stop: object) -> str:
            out = io.StringIO()
            with mock.patch.object(agentkit, "KIT_ROOT", root), mock.patch.object(agentkit, "copy_payload", side_effect=stop), \
                    mock.patch.object(Path, "read_bytes", read), mock.patch.object(Path, "write_bytes", write), \
                    contextlib.redirect_stdout(out):
                self.assertFalse(agentkit.replace_kit(SimpleNamespace(project=self.project, version="1.2.3"), TOOLS.parent, old_files))
            return out.getvalue()

        with self.assertRaises(KeyboardInterrupt):
            replace(KeyboardInterrupt)
        self.assertEqual(self.kit_files(), before)
        # The old files fit on the disk again only when the new ones are gone.
        self.assertIn("put .ai/kit/ back as it was, at version 1.2.3", replace(fill_the_disk))
        self.assertEqual(self.kit_files(), before)
        locked = "START.md"
        out = replace(fill_the_disk)
        self.assertIn("error: cannot replace the kit because of .ai/kit: No space left on device", out)
        self.assertIn("could not undo the change to core/START.md in .ai/kit/: delete that folder", out)
        del before["core/START.md"]
        self.assertEqual(self.kit_files(), before)

    def test_a_copy_that_fails_names_the_file(self) -> None:
        with mock.patch.object(shutil, "copyfile", side_effect=OSError(28, "No space left on device")), \
                self.assertRaises(OSError) as raised:
            agentkit.copy_payload(TOOLS.parent, self.project / "kit")
        self.assertTrue(Path(raised.exception.filename).is_relative_to(self.project / "kit" / "core"))

    def test_converting_checkout_does_not_list_agent_files_as_modified(self) -> None:
        def git(*args: str) -> str:
            return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com",
                                   "-c", "commit.gpgsign=false", *args],
                                  cwd=self.project, capture_output=True, text=True, check=True).stdout

        git("config", "core.autocrlf", "true")
        self.install(fresh=True)
        git("add", "-A")
        git("commit", "-qm", "install")
        # A fresh clone: tracked files come back through the checkout's line-ending conversion.
        for relpath in git("ls-files", "-z").split("\0"):
            if relpath:
                (self.project / relpath).unlink()
        git("checkout", "--", ".")
        for _ in range(2):
            result = run(self.script, "update", "--from", str(agentkit.KIT_ROOT), cwd=self.project)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(git("status", "--porcelain"), "")
        attributes = (self.project / ".gitattributes").read_text(encoding="utf-8")
        self.assertEqual(attributes.count("# agentkit:"), 1)
        self.assertIn(".ai/** text=auto eol=lf\n", attributes)

    def test_project_rules_commands_and_extends(self) -> None:
        self.install()
        profile = self.project / ".ai" / "project" / "profile.toml"
        profile.write_text(profile.read_text(encoding="utf-8").replace(
            'language = "en"', 'language = "en"\nguardrails = ["Features live in the packages."]') +
            '\n[agents]\nenabled = ["@governance", "@quality", "game-tools-engineer"]\n'
            '\n[commands]\ntest_editmode = "unity -runTests -testPlatform EditMode"\n'
            '\n[bindings.editor-tools]\npaths = ["Packages/x/Editor/**"]\ncommands = ["test_editmode"]\n', encoding="utf-8")
        rules = self.project / ".ai" / "project" / "wiki" / "rules"
        rules.mkdir(parents=True)
        (rules / "packages.md").write_text('---\nowns: "Rules for package code"\nvolatility: evolving\nreviewed: 2026-10-09\n'
                                           'applies_to: ["Packages/**"]\n---\n\n# Packages\n\nKeep runtime code free of editor APIs.\n',
                                           encoding="utf-8")
        self.assertEqual(run(self.script, "new", "agent", "editor-tools", "--extends", "game-tools-engineer",
                             cwd=self.project).returncode, 0)
        card = self.project / ".ai" / "project" / "agents" / "editor-tools.md"
        card.write_text(card.read_text(encoding="utf-8").replace(
            'description: "<What it does, in one sentence>. Use when <dominant concern>; not for <neighbor concerns>."',
            'description: "Builds the package editor windows. Use when editor windows change; not for runtime code."'), encoding="utf-8")
        # Without its own `access`, a card inherits read-only from its base; one that narrows `orchestrator` keeps
        # the dispatch tool, one that narrows another read-only role loses it.
        for card_name, base, description in (
                ("package-planner", "orchestrator",
                 "Splits package work into units. Use when a package change spans owners; not for building."),
                ("package-reviewer", "code-reviewer",
                 "Reviews package changes. Use when package code is review-ready; not for fixing findings.")):
            self.assertEqual(run(self.script, "new", "agent", card_name, "--extends", base, cwd=self.project).returncode, 0)
            path = self.project / ".ai" / "project" / "agents" / f"{card_name}.md"
            path.write_text(path.read_text(encoding="utf-8").replace(
                'description: "<What it does, in one sentence>. Use when <dominant concern>; not for <neighbor concerns>."',
                f'description: "{description}"').replace("access: read-write\n", ""), encoding="utf-8")
        # `tools.<tool>` in a binding appends to a generated allowlist; where a file has none, check says it does nothing.
        profile.write_text(profile.read_text(encoding="utf-8").replace(
            'commands = ["test_editmode"]\n', 'commands = ["test_editmode"]\ntools.claude = ["mcp__unity__*"]\n') +
            '\n[bindings.package-reviewer]\ntools.claude = ["mcp__unity__*", "Read"]\ntools.copilot = ["unity/*"]\n'
            'tools.antigravity = ["call_mcp_tool"]\n'
            '\n[bindings.package-planner]\ntools.claude = ["mcp__unity__*"]\ntools.copilot = ["unity/*"]\n',
            encoding="utf-8")
        result = run(self.script, "sync", cwd=self.project)
        self.assertEqual(result.returncode, 0, result.stdout)
        claude_agents = self.project / ".claude" / "agents"
        self.assertIn("\ndisallowedTools: Edit, Write, NotebookEdit\n",
                      (claude_agents / "package-planner.md").read_text(encoding="utf-8"))
        self.assertNotIn("\ntools:", (claude_agents / "package-planner.md").read_text(encoding="utf-8"))
        self.assertIn("\ntools: Read, Grep, Glob, Bash, PowerShell, WebFetch, WebSearch, mcp__unity__*\n",
                      (claude_agents / "package-reviewer.md").read_text(encoding="utf-8"))
        self.assertNotIn("\ntools:", (claude_agents / "editor-tools.md").read_text(encoding="utf-8"))
        copilot_agents = self.project / ".github" / "agents"
        self.assertIn('\ntools: ["read", "search", "execute", "web", "agent", "unity/*"]\n',
                      (copilot_agents / "package-planner.agent.md").read_text(encoding="utf-8"))
        self.assertIn('\ntools: ["read", "search", "execute", "web", "unity/*"]\n',
                      (copilot_agents / "package-reviewer.agent.md").read_text(encoding="utf-8"))
        self.assertIn('\ntools: ["read_file", "run_command", "manage_task", "search_web", "send_message", "call_mcp_tool"]\n',
                      (self.project / ".agents" / "agents" / "package-reviewer.md").read_text(encoding="utf-8"))
        check = run(self.script, "check", cwd=self.project)
        self.assertEqual(check.returncode, 0, check.stdout)
        self.assertIn("profile [bindings.editor-tools].tools.claude: has no effect", check.stdout)
        self.assertIn("profile [bindings.package-planner].tools.claude: has no effect", check.stdout)
        self.assertNotIn("[bindings.package-reviewer].tools", check.stdout)
        self.assertNotIn("[bindings.package-planner].tools.copilot", check.stdout)
        profile.write_text(profile.read_text(encoding="utf-8") +
                           '\n[bindings.code-reviewer]\ntools.vscode = ["x"]\ntools.claude = ["Bash(git *)"]\ntools.codex = ["x"]\n',
                           encoding="utf-8")
        check = run(self.script, "check", cwd=self.project)
        self.assertNotEqual(check.returncode, 0)
        self.assertIn("profile [bindings.code-reviewer].tools.vscode: unknown tool", check.stdout)
        self.assertIn("profile [bindings.code-reviewer].tools.codex: has no effect", check.stdout)
        self.assertIn("profile [bindings.code-reviewer].tools.claude: must be a list of tool names", check.stdout)
        profile.write_text(profile.read_text(encoding="utf-8").split("\n[bindings.code-reviewer]")[0] +
                           '\n[bindings.code-reviewer]\ntools = ["Read"]\n', encoding="utf-8")
        check = run(self.script, "check", cwd=self.project)
        self.assertNotEqual(check.returncode, 0)
        self.assertIn('profile bindings.code-reviewer.tools: must be a table, not ["Read"]', check.stdout)
        # A read-only role's binding adds no edit tool and, unless the role dispatches, no dispatch tool, under any name.
        base_profile = profile.read_text(encoding="utf-8").split("\n[bindings.code-reviewer]")[0]
        profile.write_text(base_profile.replace(
            '\n[bindings.package-planner]\ntools.claude = ["mcp__unity__*"]\ntools.copilot = ["unity/*"]\n',
            '\n[bindings.package-planner]\ntools.claude = ["mcp__unity__*"]\ntools.copilot = ["unity/*", "Agent", "edit"]\n') +
            '\n[bindings.code-reviewer]\ntools.claude = ["mcp__editor__*", "Edit", "task", "Workflow", "*"]\n'
            'tools.copilot = ["editor/*", "custom-agent", "MultiEdit", "edit/*", "agent/runSubagent"]\n'
            'tools.antigravity = ["call_mcp_tool", "write_file", "invoke_subagent"]\n',
            encoding="utf-8")
        check = run(self.script, "check", cwd=self.project)
        self.assertNotEqual(check.returncode, 0)
        self.assertIn("profile [bindings.code-reviewer].tools.claude: Edit, task, Workflow, *: a read-only role gets no "
                      "edit tool", check.stdout)
        self.assertIn("profile [bindings.code-reviewer].tools.copilot: custom-agent, MultiEdit, edit/*, "
                      "agent/runSubagent: a read-only role", check.stdout)
        self.assertIn("profile [bindings.code-reviewer].tools.antigravity: write_file, invoke_subagent: a read-only role",
                      check.stdout)
        self.assertIn("profile [bindings.package-planner].tools.copilot: edit: a read-only role", check.stdout)
        self.assertNotIn("[bindings.package-reviewer].tools", check.stdout)
        profile.write_text(base_profile, encoding="utf-8")
        agents_md = (self.project / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("### Project Rules\n\nAn entry that starts with `Replaces «<Section>» in <page>.md:` replaces, in this "
                      "project, the rules of that core section it contradicts, including their summary lines in «Stop First», "
                      "per «Layers and Precedence» in [ssot.md](.ai/kit/core/wiki/principles/ssot.md).\n\n"
                      "- Features live in the packages.", agents_md)
        self.assertIn("| `policy.review_gate` | non-trivial |", agents_md)
        self.assertIn("| `evolution.propose_upstream` | false |", agents_md)
        rule = (self.project / ".claude" / "rules" / "project-packages.md").read_text(encoding="utf-8")
        self.assertIn('  - "Packages/**"', rule)
        self.assertIn("Keep runtime code free of editor APIs.", rule)
        agent = (self.project / ".claude" / "agents" / "editor-tools.md").read_text(encoding="utf-8")
        self.assertLess(agent.index("## Scope"), agent.index("## Base Role:"))
        self.assertIn("### Owns", agent[agent.index("## Base Role:"):])
        self.assertIn("`commands.test_editmode` (`unity -runTests -testPlatform EditMode`)", agent)
        self.assertEqual(run(self.script, "check", cwd=self.project).returncode, 0)
        profile.write_text(profile.read_text(encoding="utf-8").replace('commands = ["test_editmode"]', 'commands = ["nope"]'),
                           encoding="utf-8")
        self.assertIn("unknown command 'nope'", run(self.script, "check", cwd=self.project).stdout)

    def test_project_keys_and_release_packages(self) -> None:
        self.install()
        profile = self.project / ".ai" / "project" / "profile.toml"
        base = profile.read_text(encoding="utf-8")
        profile.write_text(base + '\n[hosting]\nci = false\n'
                           '\n[docs.translations]\n"README.md" = "docs/{lang}/README.md"\n'
                           '\n[[release.packages]]\nname = "core"\nversion_file = "core/package.json"\n'
                           'changelog = "core/CHANGELOG.md"\ntag_pattern = "core/v{version}"\n', encoding="utf-8")
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        agents_md = (self.project / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("| `hosting.ci` | false |", agents_md)
        self.assertIn("| `docs.translations` | README.md → docs/{lang}/README.md |", agents_md)
        self.assertNotIn("docs.locale_pattern", agents_md)
        self.assertIn("| `release.packages` | core |", agents_md)
        check = run(self.script, "check", cwd=self.project)
        self.assertEqual(check.returncode, 0, check.stdout)
        self.assertIn("warning: profile docs.translations: the kit does not read this key\n0 error(s), 1 warning(s)", check.stdout)
        profile.write_text(base + '\n[[release.packages]]\nname = "core"\nversion_file = "core/package.json"\ntag_pattern = "core"\n',
                           encoding="utf-8")
        out = run(self.script, "check", cwd=self.project).stdout
        self.assertIn("tag_pattern must contain {version}", out)

    def test_frontmatter_that_is_not_read_stops_sync_and_check(self) -> None:
        self.install("claude")
        overlay = self.project / ".ai" / "project"
        card, skill, page = (overlay / "agents" / "my-role.md", overlay / "skills" / "my-skill" / "SKILL.md",
                             overlay / "wiki" / "facts.md")
        for path in (card, skill, page):
            path.parent.mkdir(parents=True, exist_ok=True)
        card.write_text("---\nname: my-role\ndescription: >-\n  Reviews x. Use when y;\n  not for z.\ndepartment: quality\n"
                        "tier: standard\naccess: read-only\n---\n\n# My Role\n", encoding="utf-8")
        skill.write_text("---\nname: my-skill\ndescription: |\n  Does x.\n  Use when y.\ncategory: docs\n---\n\n# My Skill\n",
                         encoding="utf-8")
        page.write_text("---\nowns: Facts about x\n  and y\n---\n\n# Facts\n", encoding="utf-8")
        for command in ("sync", "check"):
            with self.subTest(command=command):
                result = run(self.script, command, cwd=self.project)
                self.assertEqual(result.returncode, 1, result.stdout)
                errors = [line for line in result.stdout.split("\n") if line.startswith("error:")]
                self.assertEqual(len(errors), 3, errors)
                self.assertIn("error: .ai/project/agents/my-role.md: frontmatter line 3: 'description' starts a block scalar",
                              result.stdout)
                self.assertIn("error: .ai/project/skills/my-skill/SKILL.md: frontmatter line 3: 'description' starts a block",
                              result.stdout)
                self.assertIn("error: .ai/project/wiki/facts.md: frontmatter line 3: 'owns' continues on this line",
                              result.stdout)
        self.assertFalse((self.project / ".claude" / "agents" / "my-role.md").exists())

    def test_frontmatter_fields_of_the_wrong_shape_are_errors(self) -> None:
        self.install("claude")
        overlay = self.project / ".ai" / "project"
        card, rule = overlay / "agents" / "my-role.md", overlay / "wiki" / "rules" / "code.md"
        for path in (card, rule):
            path.parent.mkdir(parents=True, exist_ok=True)
        card.write_text("---\nname:\n- my-role\ndescription:\n- Reviews x. Use when y; not for z.\ndepartment:\n- quality\n"
                        "tier: [standard]\naccess: read-only\n---\n\n# My Role\n", encoding="utf-8")
        rule.write_text("---\nowns: Code rules\napplies_to: src/**\n---\n\n# Code\n", encoding="utf-8")
        result = run(self.script, "check", cwd=self.project)
        self.assertEqual((result.returncode, result.stderr), (1, ""), result.stdout)
        for key in ("name", "description", "department", "tier"):
            self.assertIn(f"error: .ai/project/agents/my-role.md: frontmatter '{key}' must be one value, not a list\n",
                          result.stdout)
        self.assertIn("error: .ai/project/wiki/rules/code.md: frontmatter 'applies_to' must be a list, such as `[a, b]`\n",
                      result.stdout)
        self.assertIn("5 error(s)", result.stdout, "each mistake is reported once")
        # A field that another kind of doc has is the project's own on a page.
        card.unlink()
        rule.write_text("---\nowns: Code rules\napplies_to: [src/**]\ncategory: [infra, db]\nscope:\n  - api\n  - web\n"
                        "related: 0002-use-x.md\ntitle: [Draft]\nname: [a, b]\n---\n\n# Code\n", encoding="utf-8")
        self.assertEqual(run(self.script, "sync", cwd=self.project).returncode, 0)
        result = run(self.script, "check", cwd=self.project)
        self.assertIn("0 error(s), 0 warning(s)", result.stdout)

    def test_frontmatter_shapes_cover_every_field_of_the_kit(self) -> None:
        kit = agentkit.Kit(agentkit.KIT_ROOT)
        for kind, docs in (("agent", kit.agents.values()), ("skill", kit.skills.values()), ("stack", kit.stacks.values()),
                           ("page", kit.pages)):
            with self.subTest(kind=kind):
                texts, lists = agentkit.FRONTMATTER_TEXTS[kind], agentkit.FRONTMATTER_LISTS[kind]
                self.assertFalse(texts & lists)
                spec = (agentkit.CORE / "wiki" / "authoring" / f"{kind}-spec.md").read_text(encoding="utf-8")
                table = spec.split("\n## Frontmatter\n")[1].split("\n## ")[0]
                self.assertEqual(set(re.findall(r"(?m)^\| `(\w+)` \|", table)), texts | lists)
                self.assertLessEqual({key for doc in docs if doc.origin == "core" for key in doc.meta}, texts | lists)

    def test_project_names_that_core_uses_stop_sync_and_check(self) -> None:
        self.install("claude")
        rendered = [self.project / ".claude" / "agents" / "code-reviewer.md",
                    self.project / ".claude" / "skills" / "git-branch-start" / "SKILL.md"]
        before = [path.read_text(encoding="utf-8") for path in rendered]
        overlay = self.project / ".ai" / "project"
        card, skill = overlay / "agents" / "code-reviewer.md", overlay / "skills" / "git-branch-start" / "SKILL.md"
        nameless = [overlay / "skills" / name / "SKILL.md" for name in ("one", "two")]
        for path in (card, skill, *nameless):
            path.parent.mkdir(parents=True, exist_ok=True)
        card.write_text('---\nname: code-reviewer\ndescription: "Reviews x. Use when y; not for z."\ndepartment: quality\n'
                        "tier: standard\naccess: read-only\n---\n\n# Reviewer\n", encoding="utf-8")
        skill.write_text('---\nname: git-branch-start\ndescription: "Does x. Use when y."\ncategory: >-\n---\n\n# Start\n',
                         encoding="utf-8")
        for path in nameless:
            path.write_text('---\ndescription: "Does x. Use when y."\ncategory: docs\n---\n\n# X\n', encoding="utf-8")
        for command in ("sync", "check"):
            with self.subTest(command=command):
                result = run(self.script, command, cwd=self.project)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn("error: .ai/project/agents/code-reviewer.md: duplicate agent name 'code-reviewer' "
                              "(also .ai/kit/core/agents/quality/code-reviewer.md)", result.stdout)
                self.assertIn("error: .ai/project/skills/git-branch-start/SKILL.md: duplicate skill name 'git-branch-start' "
                              "(also .ai/kit/core/skills/git-branch-start/SKILL.md)", result.stdout)
                self.assertIn("error: .ai/project/skills/git-branch-start/SKILL.md: frontmatter line 4: 'category' starts a block",
                              result.stdout, "the other mistakes of a duplicate show in the same run")
                self.assertEqual(result.stdout.count("duplicate"), 2, "files without a name are not duplicates of each other")
                self.assertEqual(result.stdout.count("missing frontmatter 'name'"), 2, result.stdout)
        self.assertEqual([path.read_text(encoding="utf-8") for path in rendered], before)

    def test_profile_mistakes_are_reported_by_sync_and_check(self) -> None:
        self.install("claude")
        profile = self.project / ".ai" / "project" / "profile.toml"
        base = profile.read_text(encoding="utf-8")
        before = (self.project / "AGENTS.md").read_text(encoding="utf-8")
        cases = ((1, '[hosting]\nplatform = "github"\n[policy]\nissue_first = "false"\nworktrees = "false"\n',
                  ("error: profile policy.issue_first: must be true or false", "error: profile policy.worktrees: must be true or")),
                 (1, '[policy]\nreview_gate = "sometimes"\ncommit_convention = "convetional"\n',
                  ('error: profile policy.review_gate: "sometimes" is not one of "all", "non-trivial", "none"',
                   'error: profile policy.commit_convention: "convetional" is not one of "conventional", "none"')),
                 (0, '[policy]\nintegration_brnch = "develop"\n[hostng]\nplatform = "github"\n',
                  ("warning: profile policy.integration_brnch: the kit does not read this key; did you mean",
                   "warning: profile [hostng]: the kit does not read this section; did you mean 'hosting'?")))
        for code, text, expected in cases:
            profile.write_text(f"{base}\n{text}", encoding="utf-8")
            for command in ("sync", "check"):
                with self.subTest(command=command, text=text):
                    result = run(self.script, command, cwd=self.project)
                    self.assertEqual(result.returncode, code, result.stdout + result.stderr)
                    for message in expected:
                        self.assertIn(message, result.stdout)
            if code:
                self.assertEqual((self.project / "AGENTS.md").read_text(encoding="utf-8"), before)
        # A wrong type stops only the checks that read the profile: the errors of other files still show, so one run lists both.
        (self.project / ".ai" / "project" / "wiki" / "facts.md").write_text("---\nowns: >-\n  Facts\n---\n\n# Facts\n",
                                                                             encoding="utf-8")
        for text in ("policy = 1", "skills = 1", "bindings = 1"):
            with self.subTest(text=text):
                profile.write_text(f"{text}\n{base}", encoding="utf-8")
                result = run(self.script, "check", cwd=self.project)
                self.assertEqual((result.returncode, result.stderr), (1, ""), result.stdout)
                self.assertIn(f"error: profile {text.split()[0]}: must be a table, not 1\n", result.stdout)
                self.assertIn("error: .ai/project/wiki/facts.md: frontmatter line 2: 'owns' starts a block scalar", result.stdout)

    def test_unfilled_scaffolds_are_reported(self) -> None:
        self.install()
        for args in (["agent", "one", "--extends", "game-tools-engineer"], ["agent", "two", "--department", "release"],
                     ["page", "rules/packages"]):
            self.assertEqual(run(self.script, "new", *args, cwd=self.project).returncode, 0)
        page = self.project / ".ai" / "project" / "wiki" / "rules" / "packages.md"
        self.assertIn("applies_to: []\n---\n", page.read_text(encoding="utf-8"))
        out = run(self.script, "check", cwd=self.project).stdout
        self.assertIn(".ai/project/agents/one.md: unfilled scaffold placeholder(s)", out)
        self.assertIn(".ai/project/agents/two.md: unfilled scaffold placeholder(s)", out)
        self.assertIn("rules page without 'applies_to' globs never loads", out)
        self.assertNotIn("possible SSOT duplicate", out)

    def test_new_scaffolds_into_overlay(self) -> None:
        self.install()
        result = run(self.script, "new", "agent", "editor-tools", "--extends", "game-tools-engineer", cwd=self.project)
        self.assertEqual(result.returncode, 0, result.stdout)
        card = (self.project / ".ai" / "project" / "agents" / "editor-tools.md").read_text(encoding="utf-8")
        self.assertIn("extends: game-tools-engineer", card)
        self.assertIn("department: client", card)
        self.assertEqual(run(self.script, "new", "skill", "demo", "--category", "docs", cwd=self.project).returncode, 0)
        self.assertEqual(run(self.script, "new", "page", "facts", cwd=self.project).returncode, 0)
        overlay = self.project / ".ai" / "project"
        for path in (overlay / "agents" / "editor-tools.md", overlay / "skills" / "demo" / "SKILL.md", overlay / "wiki" / "facts.md"):
            meta, _ = agentkit.parse_frontmatter(path.read_text(encoding="utf-8"))
            self.assertFalse({"volatility", "reviewed"} & set(meta), path)
        self.assertNotIn("freshness tracks", run(self.script, "check", cwd=self.project).stdout)
        self.assertEqual(run(self.script, "new", "plan", "demo-task", cwd=self.project).returncode, 0)
        self.assertEqual(len(list((self.project / ".ai" / "tasks").glob("*-demo-task.md"))), 1)
        refused = run(self.script, "new", "page", "x", "--core", cwd=self.project)
        self.assertEqual(refused.returncode, 1)


if __name__ == "__main__":
    unittest.main()
