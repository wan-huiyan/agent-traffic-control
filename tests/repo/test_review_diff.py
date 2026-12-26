"""Run the reviewer-diff commands from the skill on a scratch repo."""
import os
import pathlib
import re
import subprocess
import tempfile
import unittest

SKILL = (pathlib.Path(__file__).resolve().parents[2]
         / "plugins/agent-traffic-control/skills/overnight-multi-issue-implementation")
ENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
ENV.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com", GIT_COMMITTER_NAME="t",
           GIT_COMMITTER_EMAIL="t@example.com", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")


def block():
    text = (SKILL / "references/reviewer-inputs.md").read_text(encoding="utf-8")
    found = [b for b in re.findall(r"```bash\n(.*?)```", text, re.S) if "git merge-base" in b]
    if len(found) != 1:
        raise AssertionError(f"could not check: {len(found)} diff blocks found")
    return "\n".join(line.strip() for line in found[0].splitlines())


class ReviewerDiff(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = pathlib.Path(self.tmp.name, "repo")
        self.out = pathlib.Path(self.tmp.name, "diffs")
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.commit("a.txt")
        self.git("branch", "same")
        self.git("checkout", "-q", "-b", "feature")
        self.commit("b.txt")
        self.git("checkout", "-q", "main")
        self.commit("added-to-main-later.txt")

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.repo, env=ENV, check=True, capture_output=True, timeout=30)

    def commit(self, name):
        (self.repo / name).write_text(name + "\n")
        self.git("add", "--", name)
        self.git("commit", "-qm", name)

    def run_block(self, base, branch):
        script = (block().replace("<base-branch>", base).replace("<pr-branch>", branch)
                  .replace("<N>", "7").replace("/tmp/diffs", str(self.out)))
        return subprocess.run(["bash", "-c", script], cwd=self.repo, env=ENV,
                              capture_output=True, text=True, timeout=30)

    def test_the_diff_holds_only_what_the_branch_added(self):
        run = self.run_block("main", "feature")
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        diff = (self.out / "pr7.diff").read_text()
        self.assertIn("b.txt", diff)
        self.assertNotIn("added-to-main-later", diff)

    def test_an_empty_diff_is_a_failure(self):
        run = self.run_block("main", "same")
        self.assertEqual(run.returncode, 1, run.stdout)
        self.assertIn("EMPTY DIFF", run.stdout)

    def test_unrelated_histories_are_a_failure(self):
        self.git("checkout", "-q", "--orphan", "stranger")
        self.commit("s.txt")
        run = self.run_block("main", "stranger")
        self.assertEqual(run.returncode, 1, run.stdout)
        self.assertIn("NO SHARED HISTORY", run.stdout)


class TierThreeRecipe(unittest.TestCase):
    def test_branch_diffs_use_three_dots(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        lines = [ln for ln in text.splitlines() if ln.startswith("git diff origin/main") and "<branch-name>" in ln]
        self.assertTrue(lines, "could not check: no branch diff found")
        for line in lines:
            self.assertIn("origin/main...origin/<branch-name>", line)


if __name__ == "__main__":
    unittest.main()
