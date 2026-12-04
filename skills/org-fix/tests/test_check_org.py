"""Regression suite for org-fix's check-org.py.

Every section has a case that must be flagged and a case that must pass: a
checker that stops flagging is worse than a noisy one, and one that flags the
house pattern itself teaches agents to break it.

Hermetic: HOME points at a temporary directory whose .config/org/export.setup
carries the option lines of the real one, so results do not depend on this
machine's setup file.

Run:
    python3 dotfiles/.claude/skills/org-fix/tests/test_check_org.py
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / "scripts" / "check-org.py"
DES_SCAFFOLD = HERE.parent.parent / "des-documentation" / "scripts" / "scaffold.py"

spec = importlib.util.spec_from_file_location("check_org", SCRIPT)
check_org = importlib.util.module_from_spec(spec)
# @dataclass resolves string annotations through sys.modules; register first.
sys.modules["check_org"] = check_org
spec.loader.exec_module(check_org)

SETUP_FIXTURE = textwrap.dedent("""\
    #+OPTIONS: toc:nil p:nil todo:nil tags:nil prop:nil P:nil
    #+OPTIONS: num:2
    #+OPTIONS: H:2
    #+EXCLUDE_TAGS: noexport
    #+BEAMER_FRAME_LEVEL: 2
    #+LATEX_HEADER: \\usepackage{booktabs}
""")

HEADER = textwrap.dedent("""\
    #+title: Test
    #+author: Adolfo De Unánue
    #+date: 2026-09-17
    #+keywords: test
    #+language: en
    #+theme: minimal-navy
    #+setupfile: ~/.config/org/export.setup
    #+options: toc:1 ^:nil ':t H:4 email:t num:3
    #+options: eval:never-export
    #+property: header-args :eval never-export :exports results
""")

TABLE = textwrap.dedent("""\
    #+latex: \\rowcolors[]{1}{}{theme-table-row}
    #+attr_latex: :placement [H]
    #+attr_latex: :environment tabular :font \\small :center t :booktabs t :rmlines t :align L{0.30\\textwidth}|R{0.60\\textwidth}
    #+caption: A table.
    #+name: tbl:a
    | a | b |
    |---+---|
    | 1 | 2 |
""")

FIGURE = textwrap.dedent("""\
    #+name: dot-g
    #+begin_src dot :file figures/g.svg :cache yes
    digraph { a -> b }
    #+end_src

    #+attr_latex: :width 0.8\\textwidth :placement [H] :float nil
    #+attr_org: :width 800
    #+attr_html: :width 600px
    #+caption: A graph.
    #+name: fig:g
    #+results: dot-g
    [[file:figures/g.svg]]
""")


def doc(body: str, header: str = HEADER) -> str:
    return header + "\n" + textwrap.dedent(body)


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        (self.home / ".config" / "org").mkdir(parents=True)
        (self.home / ".config" / "org" / "export.setup").write_text(
            SETUP_FIXTURE, encoding="utf-8"
        )
        self._home = os.environ.get("HOME")
        os.environ["HOME"] = str(self.home)

    def tearDown(self) -> None:
        if self._home is None:
            os.environ.pop("HOME", None)
        else:
            os.environ["HOME"] = self._home
        self.tmp.cleanup()

    def review(self, text: str):
        path = self.home / "doc.org"
        path.write_text(text, encoding="utf-8")
        return check_org.review(text, path)

    def rules(self, findings, severity=None):
        return [
            (f.rule, f.message)
            for f in findings
            if severity is None or f.severity == severity
        ]

    def assertClean(self, findings):
        loud = [f for f in findings if f.severity != "INFO"]
        self.assertEqual(
            loud,
            [],
            "\n".join(f"{f.severity} {f.line} {f.rule} {f.message}" for f in loud),
        )


class CleanDocument(Base):
    def test_house_document_has_no_findings(self):
        text = doc("* Topic\n\n** Section\nProse.\n\n" + TABLE + "\n" + FIGURE)
        self.assertEqual(self.review(text), [])


class Headers(Base):
    def test_missing_headers_are_errors(self):
        errors = self.rules(self.review(doc("* A\n** B\nx\n", header="")), "ERROR")
        joined = " ".join(m for _, m in errors)
        for name in (
            "#+title",
            "#+author",
            "#+date",
            "#+keywords",
            "#+language",
            "#+theme",
            "eval:never-export",
            "#+property",
        ):
            self.assertIn(name, joined)

    def test_theme_without_setupfile_is_error(self):
        header = HEADER.replace("#+setupfile: ~/.config/org/export.setup\n", "")
        errors = self.rules(self.review(doc("* A\n** B\n", header)), "ERROR")
        self.assertTrue(any("setupfile" in m for _, m in errors))

    def test_other_setupfile_is_info_not_error(self):
        header = HEADER.replace(
            "~/.config/org/export.setup", "~/.config/org/babel-defaults.setup"
        )
        findings = self.review(doc("* A\n** B\n", header))
        self.assertFalse(
            any("setupfile" in m for _, m in self.rules(findings, "ERROR"))
        )
        self.assertTrue(
            any("babel-defaults" in m for _, m in self.rules(findings, "INFO"))
        )

    def test_report_is_exempt_from_theme_and_rejects_teaching_setup(self):
        report = HEADER.replace(
            "#+theme: minimal-navy\n", "#+latex_class: corporate-report\n"
        )
        errors = self.rules(self.review(doc("* A\n** B\n", report)), "ERROR")
        self.assertFalse(any("#+theme" in m for _, m in errors))
        self.assertTrue(any("reports must not" in m for _, m in errors))

    def test_required_option_supplied_by_setupfile_is_satisfied(self):
        # tags:nil prop:nil todo:nil are absent from HEADER; the fixture setup sets them.
        self.assertFalse(
            any(
                "#+options: missing" in m
                for _, m in self.rules(self.review(doc("* A\n** B\n")))
            )
        )

    def test_missing_option_not_in_setupfile_is_error(self):
        header = HEADER.replace(" email:t", "")
        errors = self.rules(self.review(doc("* A\n** B\n", header)), "ERROR")
        self.assertIn(("headers", "#+options: missing email:t"), errors)

    def test_file_override_is_info(self):
        header = HEADER.replace("toc:1", "toc:2")
        findings = self.review(doc("* A\n** B\n", header))
        self.assertFalse(self.rules(findings, "ERROR"))
        self.assertTrue(
            any("toc:2 overrides" in m for _, m in self.rules(findings, "INFO"))
        )

    def test_unknown_theme_is_info(self):
        header = HEADER.replace("minimal-navy", "ocean-teal")
        findings = self.review(doc("* A\n** B\n", header))
        self.assertTrue(any("ocean-teal" in m for _, m in self.rules(findings, "INFO")))

    def test_missing_setupfile_path_is_info(self):
        (self.home / ".config" / "org" / "export.setup").unlink()
        findings = self.review(doc("* A\n** B\n"))
        self.assertTrue(
            any("does not exist" in m for _, m in self.rules(findings, "INFO"))
        )


class Images(Base):
    def test_bare_image_is_flagged(self):
        warns = self.rules(self.review(doc("* A\n** B\n[[file:x.png]]\n")), "WARN")
        self.assertEqual(len([r for r, _ in warns if r == "image"]), 5)

    def test_name_without_fig_prefix(self):
        body = FIGURE.replace("#+name: fig:g", "#+name: g")
        warns = self.rules(self.review(doc("* A\n** B\n" + body)), "WARN")
        self.assertTrue(any("should start with fig:" in m for _, m in warns))

    def test_linked_image_with_description_is_not_a_figure(self):
        self.assertClean(self.review(doc("* A\n** B\nSee [[file:x.png][the plot]].\n")))


class Tables(Base):
    def test_bare_table_is_flagged(self):
        warns = self.rules(
            self.review(doc("* A\n** B\n| a | b |\n|---+---|\n| 1 | 2 |\n")), "WARN"
        )
        joined = " ".join(m for _, m in warns)
        for piece in (
            "rowcolors",
            ":placement [H]",
            ":environment",
            "#+caption:",
            "#+name: tbl:",
        ):
            self.assertIn(piece, joined)

    def test_legacy_rowcolors(self):
        body = TABLE.replace("theme-table-row", "gray!10")
        warns = self.rules(self.review(doc("* A\n** B\n" + body)), "WARN")
        self.assertTrue(any("legacy" in m for _, m in warns))

    def test_align_column_mismatch_and_width_overflow(self):
        body = TABLE.replace(
            "L{0.30\\textwidth}|R{0.60\\textwidth}",
            "L{0.50\\textwidth}|L{0.40\\textwidth}|R{0.30\\textwidth}",
        )
        warns = " ".join(
            m for _, m in self.rules(self.review(doc("* A\n** B\n" + body)), "WARN")
        )
        self.assertIn(":align has 3 columns, the table has 2", warns)
        self.assertIn("sum to 1.20", warns)

    def test_long_tabular_wants_longtable(self):
        rows = "".join(f"| {i} | x |\n" for i in range(26))
        body = TABLE.split("| 1 | 2 |")[0] + rows
        warns = self.rules(self.review(doc("* A\n** B\n" + body)), "WARN")
        self.assertTrue(any("longtable" in m for _, m in warns))
        self.assertClean(
            self.review(doc("* A\n** B\n" + body.replace("tabular", "longtable")))
        )


class Babel(Base):
    def test_unnamed_block(self):
        warns = self.rules(
            self.review(doc("* A\n** B\n#+begin_src python\n1\n#+end_src\n")), "WARN"
        )
        self.assertIn(("babel", "src block without #+name: above it"), warns)

    def test_block_without_language_is_info(self):
        infos = self.rules(
            self.review(doc("* A\n** B\n#+name: x\n#+begin_src\n1\n#+end_src\n")),
            "INFO",
        )
        self.assertIn(("babel", "src block without a language"), infos)

    def test_name_above_header_line_counts(self):
        body = "* A\n** B\n#+name: x\n#+header: :var n=1\n#+begin_src python\n1\n#+end_src\n"
        self.assertClean(self.review(doc(body)))


class Case(Base):
    def test_uppercase_keywords_and_delimiters(self):
        body = "* A\n** B\n#+NAME: x\n#+BEGIN_SRC python\n1\n#+END_SRC\n"
        warns = [
            m for r, m in self.rules(self.review(doc(body)), "WARN") if r == "case"
        ]
        self.assertEqual(len(warns), 3)

    def test_verbatim_body_is_left_alone(self):
        body = "* A\n** B\n#+begin_example\n#+TITLE: shown as text\n#+end_example\n"
        self.assertFalse(
            [r for r, _ in self.rules(self.review(doc(body))) if r == "case"]
        )

    def test_mixed_case_block_tag_is_kept(self):
        body = "* A\n** B\n#+begin_leftCol\nx\n#+end_leftCol\n"
        self.assertFalse(
            [r for r, _ in self.rules(self.review(doc(body))) if r == "case"]
        )


class Sections(Base):
    def test_prose_under_level_one_is_error(self):
        errors = self.rules(self.review(doc("* A\nProse here.\n** B\n")), "ERROR")
        self.assertEqual([r for r, _ in errors], ["section"])

    def test_src_block_under_level_one_is_error(self):
        errors = self.rules(
            self.review(doc("* A\n#+name: x\n#+begin_src python\n1\n#+end_src\n")),
            "ERROR",
        )
        self.assertIn("section", [r for r, _ in errors])

    def test_allowed_lines_under_level_one(self):
        body = textwrap.dedent("""\
            * A
            :PROPERTIES:
            :CUSTOM_ID: a
            :END:
            # a comment
            #+latex: \\clearpage
            {{{impact-slide(Title)}}}
            #+begin_export latex
            \\vspace{1em}
            #+end_export

            ** B
            Prose.
        """)
        self.assertClean(self.review(doc(body)))

    def test_noexport_heading_is_skipped(self):
        self.assertClean(self.review(doc("* Notes :noexport:\nScratch prose.\n")))


class Macros(Base):
    def test_obsolete_and_empty_macros(self):
        body = "* A\n** B\n{{{section-slide(X)}}}\n{{{b()}}} and {{{mark}}}\n"
        warns = [
            m for r, m in self.rules(self.review(doc(body)), "WARN") if r == "macro"
        ]
        self.assertEqual(len(warns), 3)

    def test_code_macro_needs_fragile(self):
        body = "* A\n** B\n{{{blackcode(x)}}}\n"
        self.assertTrue(
            any("fragile" in m for _, m in self.rules(self.review(doc(body)), "WARN"))
        )
        fragile = (
            "* A\n** B\n:PROPERTIES:\n:BEAMER_OPT: fragile\n:END:\n{{{blackcode(x)}}}\n"
        )
        self.assertClean(self.review(doc(fragile)))


class SetupRedundancy(Base):
    def test_values_repeated_from_setupfile(self):
        header = (
            HEADER.replace("num:3", "num:3 tags:nil")
            + "#+exclude_tags: noexport\n#+beamer_frame_level: 2\n"
        )
        warns = [
            m
            for r, m in self.rules(self.review(doc("* A\n** B\n", header)), "WARN")
            if r == "setupfile"
        ]
        self.assertEqual(len(warns), 3)

    def test_guards_and_overrides_are_kept(self):
        # eval:never-export is never redundant; num:3 differs from the setup's num:2.
        warns = [
            m
            for r, m in self.rules(self.review(doc("* A\n** B\n")), "WARN")
            if r == "setupfile"
        ]
        self.assertEqual(warns, [])


class BeamerCodeflow(Base):
    BEAMER = HEADER + "#+latex_class: beamer\n"

    def test_code_frame_without_shrink(self):
        body = "* A\n** Code\n#+name: x\n#+begin_src python\n1\n#+end_src\n"
        warns = self.rules(self.review(doc(body, self.BEAMER)), "WARN")
        self.assertTrue(
            any(r == "beamer-codeflow" and "lacks shrink" in m for r, m in warns)
        )

    def test_allowframebreaks_is_replaced(self):
        body = "* A\n** Code\n:PROPERTIES:\n:BEAMER_OPT: allowframebreaks\n:END:\n#+name: x\n#+begin_src python\n1\n#+end_src\n"
        warns = self.rules(self.review(doc(body, self.BEAMER)), "WARN")
        self.assertTrue(any("allowframebreaks" in m for _, m in warns))

    def test_shrink_passes_and_articles_are_skipped(self):
        body = "* A\n** Code\n:PROPERTIES:\n:BEAMER_OPT: fragile,shrink\n:END:\n#+name: x\n#+begin_src python\n1\n#+end_src\n"
        self.assertClean(self.review(doc(body, self.BEAMER)))
        plain = "* A\n** Code\n#+name: x\n#+begin_src python\n1\n#+end_src\n"
        self.assertClean(self.review(doc(plain)))


class Style(Base):
    def test_info_findings(self):
        body = (
            "* A\n** B\n*** C\n**** D\n***** E\nTODO: finish\n"
            + "x " * 70
            + "\n\n\n\nend\n"
        )
        infos = " ".join(
            m for r, m in self.rules(self.review(doc(body)), "INFO") if r == "style"
        )
        for piece in ("deeper than H:4", "TODO/FIXME", "over 120", "consecutive blank"):
            self.assertIn(piece, infos)


class Cli(Base):
    def run_cli(self, *args: str) -> subprocess.CompletedProcess:
        env = {**os.environ, "HOME": str(self.home)}
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            capture_output=True,
            text=True,
            env=env,
        )

    def test_out_of_scope_exit_2(self):
        md = self.home / "notes.md"
        md.write_text("# x\n", encoding="utf-8")
        result = self.run_cli(str(md))
        self.assertEqual(result.returncode, 2)
        self.assertIn("out of scope", result.stderr)

    def test_exit_codes(self):
        clean = self.home / "clean.org"
        clean.write_text(doc("* A\n** B\nProse.\n"), encoding="utf-8")
        warn = self.home / "warn.org"
        warn.write_text(doc("* A\n** B\n| a |\n"), encoding="utf-8")
        error = self.home / "error.org"
        error.write_text("* A\n** B\n", encoding="utf-8")
        self.assertEqual(self.run_cli(str(clean)).returncode, 0)
        self.assertEqual(self.run_cli(str(warn)).returncode, 0)
        self.assertEqual(self.run_cli("--strict", str(warn)).returncode, 1)
        self.assertEqual(self.run_cli(str(error)).returncode, 1)

    def test_directory_skips_archive_and_backups(self):
        root = self.home / "tree"
        (root / "archive").mkdir(parents=True)
        (root / "ai-docs").mkdir()
        (root / "sub").mkdir()
        for p in (
            root / "a.org",
            root / "sub" / "b.org",
            root / "archive" / "old.org",
            root / "ai-docs" / "summary.org",
            root / "TODO.org",
            root / "c.org.bak",
            root / "d.org_archive",
        ):
            p.write_text(doc("* A\n** B\n"), encoding="utf-8")
        result = self.run_cli("--json", str(root))
        checked = sorted(Path(k).name for k in __import__("json").loads(result.stdout))
        self.assertEqual(checked, ["a.org", "b.org"])
        # Named explicitly, an excluded file is still checked.
        explicit = self.run_cli("--json", str(root / "TODO.org"))
        self.assertEqual(len(__import__("json").loads(explicit.stdout)), 1)


class DesDocumentationTemplates(Base):
    """The DES templates were written to satisfy org-fix; keep them that way."""

    def test_scaffolded_tree_is_clean(self):
        if not DES_SCAFFOLD.exists():
            self.skipTest("des-documentation skill not present")
        dest = self.home / "des"
        subprocess.run(
            [sys.executable, str(DES_SCAFFOLD), "--dest", str(dest), "--project", "T"],
            check=True,
            capture_output=True,
        )
        files = sorted(dest.glob("*.org"))
        self.assertEqual(len(files), 12)
        for path in files:
            with self.subTest(path.name):
                self.assertClean(
                    check_org.review(path.read_text(encoding="utf-8"), path)
                )


if __name__ == "__main__":
    unittest.main(verbosity=1)
