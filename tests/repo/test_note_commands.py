"""Commands in the notes that act on GitHub, run against a stand-in `gh`."""
import os
import re
import shutil
import stat
import subprocess
import tempfile
import textwrap
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SKILLS = os.path.join(ROOT, "plugins/agent-traffic-control/skills")

# Prints what real `gh --jq` prints: an empty line for null, true/false for .merged.
FAKE_GH = """#!/usr/bin/env bash
case "$*" in
  *"-X DELETE"*) echo deleted >> "$LOG" ;;
  "pr merge"*)   exit "$MERGE_RC" ;;
  *headRefOid*)  echo "$HEAD_SHA" ;;
  "pr list"*)    echo "$OPEN_ON_IT" ;;
  *mergedAt*)    [ "$MERGED" = true ] && echo 2026-01-01T00:00:00Z || echo ;;
  *".merged"*)   echo "$MERGED" ;;
  "pr view"*)    echo docs/plan.md ;;
esac
"""


def fences(rel, lang):
    with open(os.path.join(SKILLS, rel), encoding="utf-8") as fh:
        text = fh.read()
    return [textwrap.dedent(b) for b in
            re.findall(r"^[ \t]*```%s\n(.*?)^[ \t]*```" % lang, text, re.M | re.S)]


class Commands(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        gh = os.path.join(self.tmp, "gh")
        with open(gh, "w") as fh:
            fh.write(FAKE_GH)
        os.chmod(gh, os.stat(gh).st_mode | stat.S_IXUSR)
        self.log = os.path.join(self.tmp, "deleted.log")

    def run_bash(self, script, **env):
        env = dict(os.environ, PATH=self.tmp + os.pathsep + os.environ["PATH"],
                   LOG=self.log, **env)
        return subprocess.run(["bash", "-c", script], cwd=self.tmp, env=env,
                              capture_output=True, text=True, timeout=30)

    def guarded_deletes(self):
        trap = "gh-pr-merge-worktree-checkout-trap/"
        notes = (trap + "SKILL.md", trap + "references/variants.md")
        found = []
        for rel in notes:
            if os.path.isfile(os.path.join(SKILLS, rel)):
                found += [b for b in fences(rel, "bash")
                          if re.search(r"gh pr merge <[nN]>", b)
                          and re.search(r'mergedAt|\.merged\b', b)]
        self.assertTrue(found, "no guarded delete found")
        return [re.sub(r"<[^<>\n]+>", "x", b) for b in found]

    def branch_is_gone_after(self, script, merge_rc="0", merged="true", open_on_it="0", moved=False):
        """Run the note's block in a clone whose origin is a local folder; the branch is called x."""
        work = tempfile.mkdtemp(dir=self.tmp)

        def git(*args, cwd=work):
            return subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.com",
                                   "-c", "core.hooksPath=/dev/null", *args],
                                  cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()

        git("init", "-q", "--bare", "origin.git")
        git("clone", "-q", "origin.git", "clone")
        clone = os.path.join(work, "clone")
        git("commit", "-q", "--allow-empty", "-m", "merged", cwd=clone)
        head = git("rev-parse", "HEAD", cwd=clone)
        if moved:
            git("commit", "-q", "--allow-empty", "-m", "pushed after the merge", cwd=clone)
        git("push", "-q", "origin", "HEAD:refs/heads/x", cwd=clone)
        self.run_bash("cd '%s'\n%s" % (clone, script), MERGE_RC=merge_rc, MERGED=merged,
                      OPEN_ON_IT=open_on_it, HEAD_SHA=head)
        deleted = os.path.exists(self.log) or not git("branch", "--list", "x", cwd=os.path.join(work, "origin.git"))
        if os.path.exists(self.log):
            os.remove(self.log)
        return deleted

    def test_the_branch_is_kept_when_the_merge_did_not_happen(self):
        for script in self.guarded_deletes():
            self.assertFalse(self.branch_is_gone_after(script, merge_rc="1", merged="false"), script)

    def test_the_branch_is_deleted_once_the_pull_request_is_merged(self):
        for script in self.guarded_deletes():
            self.assertTrue(self.branch_is_gone_after(script), script)

    def test_the_branch_is_kept_while_another_pull_request_is_based_on_it(self):
        for script in self.guarded_deletes():
            self.assertFalse(self.branch_is_gone_after(script, open_on_it="1"), script)

    def test_the_branch_is_kept_when_somebody_pushed_after_the_merge(self):
        for script in self.guarded_deletes():
            self.assertFalse(self.branch_is_gone_after(script, moved=True), script)

    def test_the_lint_sample_does_not_run_the_pull_request_title(self):
        rel = "prep-pr-close-keyword-auto-closes-issue/"
        rel += ("references/evidence.md"
                if os.path.isfile(os.path.join(SKILLS, rel + "references/evidence.md"))
                else "SKILL.md")
        sample = [b for b in fences(rel, "yaml") if "run: |" in b][0]
        script = textwrap.dedent(sample.split("run: |\n", 1)[1])
        title = 'closes #1 $(touch injected)'
        # What Actions does before the shell starts: paste ${{ }} into the script.
        script = script.replace("${{ github.event.pull_request.title }}", title)
        script = re.sub(r"\$\{\{[^}]*\}\}", "1", script)
        done = self.run_bash(script, PR_TITLE=title, PR_BODY="")
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "injected")))
        # and it still blocks a docs-only pull request with a closing keyword
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)

    def test_rest_calls_ask_for_the_field_names_rest_returns(self):
        # `gh pr view --json` has mergedAt; `gh api repos/.../pulls` has merged_at.
        wrong, calls = [], 0
        for folder, _, names in os.walk(SKILLS):
            for name in names:
                if not name.endswith(".md"):
                    continue
                with open(os.path.join(folder, name), encoding="utf-8") as fh:
                    for line in fh:
                        if re.search(r"gh api \S*repos/\S*pulls\S* .*--jq", line):
                            calls += 1
                            if "mergedAt" in line:
                                wrong.append(name + ": " + line.strip())
        self.assertGreater(calls, 0)
        self.assertEqual(wrong, [])

    def test_the_conflict_note_fetches_your_branch_before_resetting_to_it(self):
        text = "\n".join(fences("pr-conflict-from-mid-flight-merges/SKILL.md", "bash"))
        self.assertNotIn("git reset --hard", text)
        reset = text.index("git reset --keep origin/<your-branch>")
        self.assertRegex(text[:reset], r"git fetch origin main <your-branch>")
        # The fetch moves the ref the lease compares with, so commits only the PR has must be looked for.
        rebase = text.index("git rebase origin/main")
        self.assertIn("git log --oneline HEAD..origin/<your-branch>", text[:min(reset, rebase)])


if __name__ == "__main__":
    unittest.main()
