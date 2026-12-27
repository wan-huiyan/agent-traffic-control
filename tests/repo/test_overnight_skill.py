"""The overnight skill merges only what the user allowed, still answers to its phrases, and its comparison with
the baseline never says "nothing new fails" when the tests did not run."""
import os
import pathlib
import re
import shutil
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


SHELLS = ["bash"] + (["zsh"] if shutil.which("zsh") else [])


def report(*lines):
    """What pytest 9 prints at its end; without lines, a run in which nothing failed."""
    if not lines:
        return "10 passed in 0.01s\n"
    return "=========== short test summary info ============\n%s\n%d failed in 0.01s\n" % ("\n".join(lines), len(lines))


class BaselineComparison(unittest.TestCase):
    """The page's own commands, with a stand-in for pytest that prints a given report and ends with a given status.
    The lines in the reports are copied from real runs of pytest 9.1. Every comparison runs in bash, and in zsh if it is there."""
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = pathlib.Path(tmp.name)
        fake = self.dir / "pytest"
        fake.write_text('#!/bin/sh\necho "$@" > "$ARGS"; cat "$REPORT"; exit "$STATUS"\n', encoding="utf-8")
        fake.chmod(0o755)
        blocks = [b for b in re.findall(r"```bash\n(.*?)```", SKILL.read_text(encoding="utf-8"), re.S) if "failing()" in b]
        self.assertEqual(len(blocks), 1, "could not check: the block was not found")
        self.setup, rest = blocks[0].replace("<folder>", '"%s"' % self.dir).split("# once, before the chain\n")
        self.before, self.after = rest.split("# after each PR\n")

    def run_it(self, shell, commands, text, status, errors=""):
        (self.dir / "report").write_text(text, encoding="utf-8")
        env = dict(os.environ, PATH="%s:%s" % (self.dir, os.environ["PATH"]), REPORT=str(self.dir / "report"),
                   ARGS=str(self.dir / "args"), STATUS=str(status))
        done = subprocess.run([shell, "-c", self.setup + commands], env=env, capture_output=True, text=True, timeout=20)
        self.assertIn(errors, done.stderr, shell)
        self.assertEqual(bool(errors), bool(done.stderr), done.stderr)
        return done.stdout

    def compare(self, before, after):
        """The answer after the second run. Both shells must give the same one."""
        answers = []
        for shell in SHELLS:
            self.run_it(shell, self.before, *before)
            answers.append(self.run_it(shell, self.after, *after))
        self.assertEqual(len(set(answers)), 1, answers)
        return answers[0]

    def assert_shows(self, before, after, line):
        out = self.compare((report(before), 1), (report(after), 1))
        self.assertNotIn("IDENTICAL", out)
        self.assertIn(line, out)

    OLD = "FAILED tests/a.py::old - assert 1 == 2"

    def test_the_same_failures_and_a_clean_suite_are_identical(self):
        self.assertIn("IDENTICAL", self.compare((report(self.OLD), 1), (report(self.OLD), 1)))
        self.assertIn("IDENTICAL", self.compare((report(), 0), (report(), 0)))

    def test_a_swap_with_the_same_count_shows(self):
        self.assert_shows(self.OLD, self.OLD.replace("::old", "::new"), "tests/a.py::new")

    def test_a_swap_shows_when_the_name_holds_a_dash(self):
        for line in ("FAILED test_p.py::test_case[value - old] - AssertionError: assert 'value - ol...",
                     "FAILED test_p.py::test_case[value - old]",
                     "FAILED a - b/test_d.py::test_old - AssertionError: assert 1 == 2"):
            new = line.replace("old", "new")
            self.assert_shows(line, new, new)

    def test_a_swap_of_two_parts_of_one_test_shows(self):
        line = "SUBFAILED(n='old') test_s.py::T::test_sub - AssertionError: 1 != 2"
        self.assert_shows(line, line.replace("old", "new"), "SUBFAILED(n='new')")

    def test_a_broken_fixture_shows(self):
        out = self.compare((report(), 0), (report("ERROR tests/a.py::x - fixture"), 1))
        self.assertNotIn("IDENTICAL", out)
        self.assertIn("ERROR tests/a.py::x", out)

    def test_tests_that_did_not_run_are_never_identical(self):
        broken = report("ERROR tests/a.py - ImportError") + "Interrupted: 1 error during collection\n"
        out = self.compare((report(), 0), (broken, 2))
        self.assertNotIn("IDENTICAL", out)
        self.assertIn("NOT MEASURED", out)
        # nor when the baseline itself was never measured, also with an older list still there
        for before in ((broken, 2), ("no tests ran\n", 5)):
            for shell in SHELLS:
                self.run_it(shell, self.before, report(), 0)
                self.assertIn("NOT MEASURED", self.run_it(shell, self.before, *before))
                out = self.run_it(shell, self.after, report(), 0, errors="No such file")
                self.assertNotIn("IDENTICAL", out)

    def test_failures_without_a_list_are_not_measured(self):
        # a project can switch the summary off; a log line that starts with ERROR is not a failed test
        hidden = "------ Captured log call ------\nERROR    root:test_log.py:4 same line\n1 failed in 0.01s\n"
        out = self.compare((hidden, 1), (hidden, 1))
        self.assertNotIn("IDENTICAL", out)
        self.assertIn("NOT MEASURED", out)

    def test_pytest_is_asked_for_the_whole_plain_list(self):
        # a project's own settings may stop at the first failure, hide the list or colour it
        self.run_it("bash", self.before, report(), 0)
        self.assertEqual((self.dir / "args").read_text(encoding="utf-8").split(), ["-q", "-rfE", "--color=no", "--maxfail=0"])


if __name__ == "__main__":
    unittest.main()
