"""The overnight skill merges only what the user allowed, still answers to its phrases, and its comparison with
the baseline never says "nothing new fails" when the tests did not run."""
import os
import pathlib
import re
import subprocess
import tempfile
import unittest

SKILL = (pathlib.Path(__file__).resolve().parents[2]
         / "plugins/agent-traffic-control/skills/overnight-multi-issue-implementation/SKILL.md")
RULE = "merges only what the user said it may merge at the start"


class OvernightSkill(unittest.TestCase):
    def setUp(self):
        self.text = SKILL.read_text(encoding="utf-8")
        self.flat = " ".join(self.text.replace("**", "").split())

    def test_the_rule_is_stated(self):
        self.assertIn(RULE, self.flat)

    def test_nothing_promises_or_assumes_merging(self):
        for claim in ("ships them to merged", "Auto-merge is authorized", "own PR + auto-merge cycle"):
            self.assertNotIn(claim, self.flat)

    def test_trigger_phrases_stay(self):
        front = " ".join(self.text.split("---")[1].split())
        for phrase in ("implement these issues overnight", "autonomously", "wake up to merged PRs",
                       "two-PR overnight plan", "triage this backlog first", "some of these might be stale",
                       "apply the owner's rulings", "Merges only what the user allowed at the start"):
            self.assertIn(phrase, front)


class BaselineComparison(unittest.TestCase):
    """The page's own commands, with a stand-in for pytest that prints a given report and ends with a given status."""
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = pathlib.Path(tmp.name)
        fake = self.dir / "pytest"
        fake.write_text('#!/bin/sh\ncat "$REPORT"; exit "$STATUS"\n', encoding="utf-8")
        fake.chmod(0o755)
        blocks = [b for b in re.findall(r"```bash\n(.*?)```", SKILL.read_text(encoding="utf-8"), re.S) if "failing()" in b]
        self.assertEqual(len(blocks), 1, "could not check: the block was not found")
        self.setup, rest = blocks[0].replace("<folder>", '"%s"' % self.dir).split("# once, before the chain\n")
        self.before, self.after = rest.split("# after each PR\n")

    def run_it(self, commands, report, status):
        (self.dir / "report").write_text(report, encoding="utf-8")
        env = dict(os.environ, PATH="%s:%s" % (self.dir, os.environ["PATH"]), REPORT=str(self.dir / "report"), STATUS=str(status))
        return subprocess.run(["bash", "-c", self.setup + commands], env=env, capture_output=True, text=True, timeout=20).stdout

    def compare(self, before, after):
        self.run_it(self.before, *before)
        return self.run_it(self.after, *after)

    OLD = "FAILED tests/a.py::old - assert 1 == 2\n1 failed, 9 passed\n"

    def test_the_same_failures_and_a_clean_suite_are_identical(self):
        self.assertIn("IDENTICAL", self.compare((self.OLD, 1), (self.OLD.replace("1 == 2", "3 == 4"), 1)))
        self.assertIn("IDENTICAL", self.compare(("10 passed\n", 0), ("10 passed\n", 0)))

    def test_a_swap_with_the_same_count_shows(self):
        out = self.compare((self.OLD, 1), (self.OLD.replace("::old", "::new"), 1))
        self.assertNotIn("IDENTICAL", out)
        self.assertIn("tests/a.py::new", out)

    def test_a_broken_fixture_shows(self):
        out = self.compare(("10 passed\n", 0), ("ERROR tests/a.py::x - fixture\n9 passed, 1 error\n", 1))
        self.assertNotIn("IDENTICAL", out)
        self.assertIn("ERROR tests/a.py::x", out)

    def test_tests_that_did_not_run_are_never_identical(self):
        broken = "ERROR tests/a.py - ImportError\nInterrupted: 1 error during collection\n"
        out = self.compare(("10 passed\n", 0), (broken, 2))
        self.assertNotIn("IDENTICAL", out)
        self.assertIn("NOT MEASURED", out)
        # nor when the baseline itself was never measured, also with an older list still there
        for before in ((broken, 2), ("no tests ran\n", 5)):
            self.assertNotIn("IDENTICAL", self.compare(before, ("10 passed\n", 0)))


if __name__ == "__main__":
    unittest.main()
