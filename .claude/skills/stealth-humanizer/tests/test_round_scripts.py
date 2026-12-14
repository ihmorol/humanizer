"""Tests for the round-based scripts: freeze words, start pack, pasted copies,
lost-term flags, the base copy for pasted copies, and the detector text."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

from align_versions import flags, lost_terms, term_pattern  # noqa: E402
from freeze_terms import freeze_list, save_project, read_terms  # noqa: E402
from split_copies import split  # noqa: E402
from start_segment import headings, select  # noqa: E402
from to_plain import to_plain  # noqa: E402

CHUNK = ("The PINN is trained once. The metered block holds 100 queries. Each metered block is timed "
         "on the GPU board. The AMG preconditioner speeds up CG. The AMG preconditioner is fixed. "
         "We report the 95th percentile. The GPU board is read at 10 Hz, and Adam sets the step.")

PAPER = r"""\section{Method}\label{sec:m}

Intro text about the PINN and the metered block. It has two sentences.

\subsection{Cost Model}
\label{sec:m-cost}

The cost of $N$ queries is
\begin{equation}
C = S + N e.
\label{eq:c}
\end{equation}
The PINN pays its setup cost before any query~\cite{a}. The setup cost is paid once.

\subsection{Energy Measurement}\label{sec:m-energy}

The CPU package and the GPU board are metered. Every metered block has 100 queries.
"""


def run(*args):
    return subprocess.run([sys.executable, "-B", "-X", "utf8", *map(str, args)],
                          capture_output=True, text=True, check=True, cwd=SCRIPTS).stdout


class FreezeTerms(unittest.TestCase):
    def test_finds_research_terms_and_skips_noise(self):
        rows = freeze_list(CHUNK, limit=20)
        terms = {t: k for t, k, _, _ in rows}
        self.assertEqual(terms.get("PINN"), "acronym")
        self.assertEqual(terms.get("metered block"), "term")
        self.assertIn("AMG preconditioner", terms)
        self.assertIn("GPU board", terms)
        self.assertIn("CG", terms)
        self.assertNotIn("AMG", terms, "AMG only occurs inside AMG preconditioner")
        self.assertFalse(any("95th" in t for t in terms))

    def test_project_terms_come_first_and_are_saved(self):
        rows = freeze_list(CHUNK, project_terms=["percentile"], limit=3)
        self.assertEqual(rows[0][:2], ("percentile", "project"))
        self.assertEqual(sum(r[3] for r in rows), 3)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "project-terms.txt"
            path.write_text("# key terms\npercentile\n", encoding="utf-8")
            save_project(path, rows)
            saved = read_terms(path)
            self.assertEqual(saved[0], "percentile")
            self.assertEqual(len(saved), 3, "the two new frozen terms are added once")


class StartSegment(unittest.TestCase):
    def test_heading_by_title_label_and_until(self):
        lines = PAPER.splitlines()
        heads = headings(lines)
        self.assertEqual([h[2] for h in heads], ["Method", "Cost Model", "Energy Measurement"])
        self.assertEqual(heads[1][3], "sec:m-cost", "a label on the next line belongs to the heading")
        a, b = select(lines, "cost model")
        self.assertTrue(lines[a].startswith(r"\subsection{Cost Model}"))
        self.assertTrue(lines[b].startswith(r"\subsection{Energy Measurement}"))
        a2, b2 = select(lines, "sec:m")
        self.assertEqual((a2, b2), (0, len(lines)), "a section runs to the next section")
        a3, b3 = select(lines, "Method", until="Energy")
        self.assertEqual(b3, b)

    def test_start_pack_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "paper.tex"
            src.write_text(PAPER, encoding="utf-8")
            work = Path(tmp) / "work" / "cost"
            out = run("start_segment.py", src, "--heading", "Cost Model", "--work", work, "--copies", "5")
            self.assertIn("1 chunk(s)", out)
            chunk = (work / "chunks" / "chunk_01.txt").read_text(encoding="utf-8")
            self.assertNotIn("begin{equation}", chunk)
            self.assertNotIn("Energy", chunk)
            self.assertIn(r"\subsection{Cost Model}", (work / "original.tex").read_text(encoding="utf-8"))
            pack = (work / "start.md").read_text(encoding="utf-8")
            self.assertIn("Freeze words for chunk 1", pack)
            self.assertIn("1 equations", pack)
            frozen = (work / "freeze_01.txt").read_text(encoding="utf-8").split("\n")
            self.assertIn("setup cost", frozen)
            template = (work / "chunk_01" / "copies.txt").read_text(encoding="utf-8")
            self.assertIn("V5", template)
            self.assertNotIn("V6", template)
            self.assertTrue((work / "log.md").exists())
            self.assertIn("setup cost", read_terms(work.parent / "project-terms.txt"))


class SplitCopies(unittest.TestCase):
    def test_headers_scores_and_comments(self):
        pasted = ("# Paste each copy under its V line.\nV1\nFirst copy.\n\n### V2 91%\nSecond copy.\n"
                  "Copy 5 of the data was lost.\n\nVersion 3:\n\n**V4** (88% human)\nFourth.\n"
                  "Humanized version 5:\nFifth.\n")
        copies, scores = split(pasted)
        self.assertEqual(sorted(copies), [1, 2, 4, 5], "the empty copy 3 is skipped")
        self.assertEqual(copies[2], "Second copy.\nCopy 5 of the data was lost.")
        self.assertEqual(scores, {2: 91.0, 4: 88.0})
        self.assertNotIn("Paste", copies[1])


class TermFlags(unittest.TestCase):
    def test_lost_terms(self):
        terms = [(t, term_pattern(t)) for t in ["metered block", "second-order", "PINN"]]
        orig = "Each metered block of the PINN uses a second-order stencil."
        self.assertEqual(lost_terms(orig, "Every metered block of PINNs uses a second order stencil.", terms), [])
        self.assertEqual(lost_terms(orig, "A meter block of the PAU uses a second-order stencil.", terms),
                         ["metered block", "PINN"])
        f = flags(orig, "A meter block of the PINN uses a second-order stencil.", False, set(), set(), terms)
        self.assertIn("TERM:metered block", f)

    def test_base_copy_for_pasted_copies(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "orig.txt").write_text(
                "Each metered block holds one hundred queries. The PINN is trained three times.\n", encoding="utf-8")
            (tmp / "v01.txt").write_text(
                "Each meter block has one hundred queries. The PAU gets trained three times.\n", encoding="utf-8")
            (tmp / "v02.txt").write_text(
                "Every metered block contains one hundred queries. The PINN is trained on three occasions.\n",
                encoding="utf-8")
            (tmp / "terms.txt").write_text("metered block\nPINN\n", encoding="utf-8")
            report = tmp / "align.md"
            run("align_versions.py", tmp / "orig.txt", tmp / "v01.txt", tmp / "v02.txt",
                "--terms", tmp / "terms.txt", "--out", report)
            text = report.read_text(encoding="utf-8")
            self.assertIn("| v02 (base) |", text, "without scores the most faithful copy is the base")
            self.assertIn("TERM:metered block", text)
            (tmp / "scores.json").write_text(json.dumps({"v01": 97}), encoding="utf-8")
            run("align_versions.py", tmp / "orig.txt", tmp / "v01.txt", tmp / "v02.txt",
                "--terms", tmp / "terms.txt", "--out", report)
            self.assertIn("| v01 (base) | 97 |", report.read_text(encoding="utf-8"),
                          "the user's best score picks the base")


class DetectorText(unittest.TestCase):
    def test_latex_becomes_reader_text(self):
        tex = PAPER.replace("any query~\\cite{a}", "any query~\\cite{a,b} (Eq.~\\eqref{eq:c}, 5\\%)")
        plain = to_plain(tex)
        paras = plain.split("\n\n")
        self.assertEqual(paras[0], "Method")
        self.assertIn("Cost Model", paras)
        self.assertNotIn("\\", plain)
        self.assertNotIn("label", plain)
        self.assertIn("The cost of N queries is. The PINN pays its setup cost before any query [1, 2] (Eq. 1, 5%).",
                      plain, "the equation's full stop carries over and citations are numbered")


if __name__ == "__main__":
    unittest.main()
