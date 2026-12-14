import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from align_versions import flags, json_candidates, score  # noqa: E402
from prepare_chunks import make_chunks  # noqa: E402
from textparts import prose_paragraphs, sentences  # noqa: E402

LATEX = r"""\subsection{Test Problems}\label{sec:test}

The cost is given in Fig.~\ref{fig:a}. It is at least 5\,s long. We fit
\begin{equation}
y = a x^{-b}, \qquad x > 0.
\label{eq:fit}
\end{equation}
where $a=0.5$ is fixed~\cite{smith2020}.

\begin{figure}
\includegraphics{a.pdf}
\caption{The protocol. Both parts are tested.}\label{fig:a}
\end{figure}
"""


class TextParts(unittest.TestCase):
    def test_structure_and_math_are_removed(self):
        paras = prose_paragraphs(LATEX)
        joined = " ".join(paras)
        self.assertNotIn("subsection", joined)
        self.assertNotIn("x^{-b}", joined)
        self.assertNotIn("includegraphics", joined)
        self.assertIn("The protocol. Both parts are tested.", paras)

    def test_abbreviations_and_math_do_not_split(self):
        sents = [s for s, _ in sentences(r"See Fig.~\ref{f} and Eq. 3 for $x = 0.5. y$ values. Next one.")]
        self.assertEqual(len(sents), 2)

    def test_glued_duplicate_is_detected(self):
        result = sentences("Queries are metered in blocks.Queries are counted per block. Done here.")
        self.assertEqual([g for _, g in result], [False, True, False])


class Chunks(unittest.TestCase):
    def test_chunks_respect_limit(self):
        paras = [("word " * 300).strip() for _ in range(7)]
        chunks = make_chunks(paras, target=900, limit=1000)
        for c in chunks:
            self.assertLessEqual(len(" ".join(c).split()), 1000)
        self.assertEqual(sum(len(c) for c in chunks), 7)


class Align(unittest.TestCase):
    def test_faithful_scores_higher_than_unrelated(self):
        o = "The classical solver is measured on the CPU only."
        good = "The classical solver is measured only on the CPU."
        bad = "Ten fixed heat sources are in the middle layer."
        self.assertGreater(score(o, good, 0), score(o, bad, 0))

    def test_flags(self):
        o = r"It lasts about two minutes~\cite{khan2018}."
        c = r"It lasts five minutes; Coriolis says so – \citep{khan}."
        f = flags(o, c, False, {"it", "lasts", "about", "two", "minutes"}, {"says"})
        for name in ("DASH", "SEMI", "NUM", "CITE"):
            self.assertIn(name, f)
        self.assertTrue(any(x.startswith("NEW:") and "Coriolis" in x for x in f))
        self.assertTrue(any(x.startswith("HARD:") for x in f))


class JsonCopies(unittest.TestCase):
    def test_sentence_links_and_tags(self):
        orig = ["The solver is tuned on the CPU.", "Energy is read from counters."]
        copy = {"text": "x", "sentences": [
            {"shown": "Counters give the energy reading.", "color": "red",
             "original": "Energy is read from counters.", "alternatives": ["Counters give the energy reading.", "We read energy from counters."]},
            {"shown": "On the CPU the solver gets tuned.", "color": "emerald",
             "original": "The solver is tuned on the CPU.", "alternatives": ["The CPU solver is tuned."]},
        ]}
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "v01.json"
            path.write_text(json.dumps(copy), encoding="utf-8")
            per, _ = json_candidates(path, orig)
        self.assertEqual(per[0][0], ("On the CPU the solver gets tuned.", "HUMAN"))
        self.assertEqual(per[1][0], ("Counters give the energy reading.", "AI:red"))
        # The shown sentence is not listed again as an alternative.
        self.assertEqual([t for t, tag in per[1] if tag == "ALT"], ["We read energy from counters."])

    def test_report_marks_base_copy(self):
        scripts = Path(__file__).resolve().parent.parent / "scripts"
        orig = "The solver is tuned on the CPU. Energy is read from counters."

        def copy(pct, color):
            return {"score": {"pct": pct}, "text": "x", "sentences": [
                {"shown": "On the CPU the solver gets tuned.", "color": color,
                 "original": "The solver is tuned on the CPU.", "alternatives": []},
                {"shown": "Counters give the energy.Counters give it.", "color": "emerald",
                 "original": "Energy is read from counters.", "alternatives": []}]}

        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "orig.txt").write_text(orig, encoding="utf-8")
            (d / "v01.json").write_text(json.dumps(copy(82, "red")), encoding="utf-8")
            (d / "v02.json").write_text(json.dumps(copy(95, "emerald")), encoding="utf-8")
            subprocess.run([sys.executable, str(scripts / "align_versions.py"), str(d / "orig.txt"),
                            str(d / "v01.json"), str(d / "v02.json"), "--out", str(d / "a.md")],
                           check=True, capture_output=True)
            report = (d / "a.md").read_text(encoding="utf-8")
        self.assertIn("| v02 (base) | 95 | 0/2 |", report)
        self.assertIn("BASE", report)
        self.assertIn("GLUED", report)


if __name__ == "__main__":
    unittest.main()
