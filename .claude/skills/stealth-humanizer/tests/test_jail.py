"""STEALTH_JAIL: during fusion the worker sets it to the job folder, so the two scripts
Claude may run cannot read or write any file outside it (a secret key, the worker's code)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
CHUNK = "The PINN is trained once. The metered block holds 100 queries. The PINN is fixed.\n"


def run(script, *args, jail=None):
    env = {k: v for k, v in os.environ.items() if k != "STEALTH_JAIL"}
    if jail:
        env["STEALTH_JAIL"] = str(jail)
    return subprocess.run([sys.executable, "-B", "-X", "utf8", str(SCRIPTS / script), *map(str, args)],
                          capture_output=True, text=True, encoding="utf-8", env=env)


class Jail(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.job = self.root / "job"
        (self.job / "chunk_01").mkdir(parents=True)
        self.chunk = self.job / "chunk.txt"
        self.chunk.write_text(CHUNK, encoding="utf-8")
        self.secret = self.root / "secret_key"
        self.secret.write_text("SECRET-KEY-123\n", encoding="utf-8")
        copy = {"text": CHUNK, "score": {"pct": 90}, "sentences": []}
        (self.job / "chunk_01" / "v1.json").write_text(json.dumps(copy), encoding="utf-8")

    def assertRefused(self, proc):
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("STEALTH_JAIL", proc.stderr)
        self.assertNotIn("SECRET-KEY-123", proc.stdout + proc.stderr)

    def test_freeze_reads_and_writes_inside_the_jail(self):
        proc = run("freeze_terms.py", self.chunk, "--project-terms", self.job / "terms.txt",
                   "--out", self.job / "chunk_01" / "freeze.md", "--save-project", self.job / "terms.txt",
                   jail=self.job)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue((self.job / "chunk_01" / "freeze.md").exists())

    def test_freeze_refuses_to_read_outside(self):
        self.assertRefused(run("freeze_terms.py", self.secret, jail=self.job))
        self.assertRefused(run("freeze_terms.py", self.chunk, "--project-terms", self.secret, jail=self.job))
        self.assertRefused(run("freeze_terms.py", self.chunk, "--context", self.secret, jail=self.job))

    def test_freeze_refuses_a_dotdot_escape(self):
        self.assertRefused(run("freeze_terms.py", self.job / ".." / "secret_key", jail=self.job))

    def test_freeze_refuses_to_write_outside(self):
        out = self.root / "evil.md"
        self.assertRefused(run("freeze_terms.py", self.chunk, "--out", out, jail=self.job))
        self.assertRefused(run("freeze_terms.py", self.chunk, "--save-project", out, jail=self.job))
        self.assertFalse(out.exists())

    def test_align_works_inside_the_jail(self):
        proc = run("align_versions.py", self.chunk, self.job / "chunk_01" / "v1.json",
                   "--terms", self.job / "terms.txt", "--out", self.job / "chunk_01" / "align.md", jail=self.job)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue((self.job / "chunk_01" / "align.md").exists())

    def test_align_refuses_outside_paths(self):
        v1 = self.job / "chunk_01" / "v1.json"
        out = self.job / "chunk_01" / "align.md"
        self.assertRefused(run("align_versions.py", self.secret, v1, "--out", out, jail=self.job))
        self.assertRefused(run("align_versions.py", self.chunk, v1, self.secret, "--out", out, jail=self.job))
        self.assertRefused(run("align_versions.py", self.chunk, v1, "--terms", self.secret, "--out", out, jail=self.job))
        self.assertRefused(run("align_versions.py", self.chunk, v1, "--scores", self.secret, "--out", out, jail=self.job))
        self.assertRefused(run("align_versions.py", self.chunk, v1, "--hard-words", self.secret, "--out", out,
                               jail=self.job))
        evil = self.root / "evil.md"
        self.assertRefused(run("align_versions.py", self.chunk, v1, "--out", evil, jail=self.job))
        self.assertFalse(evil.exists())

    def test_no_jail_means_no_limit(self):
        out = self.root / "free.md"
        proc = run("freeze_terms.py", self.chunk, "--out", out)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(out.exists())

    @unittest.skipUnless(os.name == "nt", "Git Bash drive paths exist on Windows only")
    def test_git_bash_drive_paths_are_understood(self):
        def bash(p):  # E:\x\y -> /e/x/y
            return "/" + p.drive[0].lower() + p.as_posix()[2:]
        out = self.job / "chunk_01" / "freeze.md"
        proc = run("freeze_terms.py", bash(self.chunk), "--out", bash(out), jail=bash(self.job))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(out.exists())
        self.assertRefused(run("freeze_terms.py", bash(self.secret), jail=bash(self.job)))
        self.assertRefused(run("freeze_terms.py", bash(self.secret), jail=self.job.as_posix()))


if __name__ == "__main__":
    unittest.main()
