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


def comment_at(line, quote=""):
    """Where a shell comment starts in the line (-1 if none), and the quote still open at its end."""
    i = 0
    while i < len(line):
        c = line[i]
        if quote == "'":
            quote = "" if c == "'" else quote
        elif c == "\\":
            i += 1
        elif quote:
            quote = "" if c == '"' else quote
        elif c in "'\"":
            quote = c
        elif c == "#" and (i == 0 or line[i - 1] in " \t;("):
            return i, quote
        i += 1
    return -1, quote


def notes_zsh_trips_over(text):
    """Notes in shell blocks that break a paste into interactive zsh, where # does not start a comment
    and a note on its own line is a command that fails."""
    bad = []
    fence = r"^[ \t>]*```[ \t]*(?:bash|sh|zsh|shell)\b[^\n]*\n(.*?)^[ \t>]*```"
    for block in re.findall(fence, text, re.M | re.S):
        lines = [re.sub(r"^[ \t]*>[ \t]?", "", line) for line in block.split("\n")]
        quote, here, cases, before = "", None, 0, ""
        for n, line in enumerate(lines):
            if here:
                here = None if line.strip() == here else here
                continue
            at, quote = comment_at(line, quote)
            code = (line[:at] if at >= 0 else line).strip()
            if at >= 0 and not line.lstrip().startswith("#!"):
                after = next((x for x in lines[n + 1:] if x.strip() and not x.lstrip().startswith("#")), "")
                if (code or cases or re.search(r"['\"`(){}<>|&;\\!]", line[at:])
                        or re.search(r"(&&|\|\|?|\\)$", before)
                        or re.match(r"[^;&|]*(\$\?|pipestatus|PIPESTATUS)", after)):
                    bad.append(line.strip())
            cases += len(re.findall(r"(?:^|[;&|(]|\bdo|\bthen)\s*case\s", code)) - len(re.findall(r"\besac\b", code))
            before = code or before
            start = re.search(r"(?<!<)<<-?\s*['\"]?([A-Za-z_]\w*)", re.sub(r"\$?\(\(.*?\)\)", "", code))
            here = start.group(1) if start and not quote else None
    return bad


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
        page = "stacked-pr-base-branch-deletion-auto-closes-dependent/"
        notes = [page + "SKILL.md"] + [page + "references/" + n
                                       for n in sorted(os.listdir(os.path.join(SKILLS, page, "references")))]
        found = []
        for rel in notes:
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
        rel = "stacked-pr-base-branch-deletion-auto-closes-dependent/references/closing-words.md"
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
        text = "\n".join(fences("pr-conflict-from-mid-flight-merges/references/rebasing.md", "bash"))
        self.assertNotIn("git reset --hard", text)
        reset = text.index("git reset --keep origin/<your-branch>")
        self.assertRegex(text[:reset], r"git fetch origin main <your-branch>")
        # The fetch moves the ref the lease compares with, so commits only the PR has must be looked for.
        rebase = text.index("git rebase origin/main")
        self.assertIn("git log --oneline HEAD..origin/<your-branch>", text[:min(reset, rebase)])

    def test_the_conflict_note_merges_and_never_forces_a_push(self):
        text = "\n".join(fences("pr-conflict-from-mid-flight-merges/SKILL.md", "bash"))
        self.assertLess(text.index("git fetch origin main <your-branch>"),
                        text.index("git log --oneline HEAD..origin/<your-branch>"))
        self.assertLess(text.index("git log --oneline HEAD..origin/<your-branch>"), text.index("git merge origin/main"))
        self.assertNotRegex(text, r"--force|git reset|git rebase")

    def test_no_note_shares_a_line_with_a_command(self):
        def caught(block):
            return len(notes_zsh_trips_over("```bash\n" + block + "\n```\n"))

        for fine in ("# fine: a = b?\necho '# text'", "cat <<EOF\n# don't\nEOF", "echo $((1<<n)) ${#a}",
                     "# a note\ngit x; echo \"exit=$?\"", "case $a in\n  x) ;;\nesac\n# after it\nls"):
            self.assertEqual(caught(fine), 0, fine)
        for bad in ("git pull  # sync", "# don't", "git x\n# a note\necho \"exit=$?\"", "# !! means ignored", "# {a: null}",
                    "case $a in\n  # a note\n  x) ;;\nesac", "true &&\n# a note\nls", "ls |\n# a note\nwc",
                    "read a <<<foo\ngit push  # a", "x=$((1<<n))\ngit push  # a"):
            self.assertEqual(caught(bad), 1, bad)
        self.assertEqual(len(notes_zsh_trips_over("```bash title=\"x\"\nls  # a\n```\n> ```bash\n> ls  # a\n> ```\n")), 2)
        bad = []
        for top in ("plugins", "docs", "README.md", "CONTRIBUTING.md"):
            top = os.path.join(ROOT, top)
            files = [top] if os.path.isfile(top) else [
                os.path.join(d, n) for d, _, names in os.walk(top) for n in names if n.endswith(".md")]
            for path in files:
                with open(path, encoding="utf-8") as fh:
                    bad += [os.path.relpath(path, ROOT) + ": " + x for x in notes_zsh_trips_over(fh.read())]
        self.assertEqual(bad, [], "put the note in the text, or on its own line without quotes or ( ) < > | & ;")

    def test_a_rebase_that_was_not_aborted_never_reaches_the_reset(self):
        block, = [b for b in fences("pr-conflict-from-mid-flight-merges/references/rebasing.md", "bash") if "rebase --abort" in b]
        self.assertRegex(block, r'git rebase --abort && git branch "\$bk" <branch> && ')
        self.assertLess(block.index("rebase --abort"), block.index("reset --keep"))


class PageCommandsInARealRepository(unittest.TestCase):
    """Checks whose silence means "all is well" must speak up in the case they are there for."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.repo = os.path.join(self.tmp, "clone")
        self.git("init", "-q", "--bare", "origin.git", cwd=self.tmp)
        self.git("clone", "-q", "origin.git", "clone", cwd=self.tmp)
        self.git("checkout", "-q", "-b", "main")
        self.commit("base", **{"f.txt": "one\ntwo\n"})
        self.git("push", "-q", "origin", "main")

    def git(self, *args, cwd=None):
        return subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.com",
                               "-c", "core.hooksPath=/dev/null", *args],
                              cwd=cwd or self.repo, check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, message, **files):
        for name, text in files.items():
            path = os.path.join(self.repo, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as fh:
                fh.write(text)
        self.git("add", ".")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD")

    def run_block(self, rel, having, **fill):
        """Run the one block that holds `having`, with its <placeholders> filled in; `gh` is not called."""
        block, = [b for b in fences(rel, "bash") if having in b]
        block = "\n".join(line for line in block.split("\n") if not line.startswith(("gh ", "git worktree ")))
        for name, value in fill.items():
            block = block.replace("<%s>" % name.replace("_", " "), value)
        self.assertNotRegex(block, r"(?m)^[^#\n]*<[a-z][^>\n]*>", "a placeholder was not filled in")
        return subprocess.run(["bash", "-c", block], cwd=self.repo, capture_output=True, text=True, timeout=30).stdout

    def test_did_it_land_shows_work_that_came_after_the_squash(self):
        self.git("checkout", "-q", "-b", "feat")
        self.commit("in the pull request", **{"f.txt": "one\ntwo\nlanded\n"})
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--squash", "feat")
        self.git("commit", "-q", "-m", "squash")
        squash = self.git("rev-parse", "HEAD")
        self.git("push", "-q", "origin", "main")
        self.git("checkout", "-q", "feat")
        rel = "check-a-stale-branch-is-not-undoing-newer-main-work/references/after-a-squash-merge.md"

        def look():
            return self.run_block(rel, "git show --stat", merge_commit=squash, your_files="f.txt", your_branch="feat")
        self.assertNotIn("+landed", look())
        self.commit("too late", **{"f.txt": "one\ntwo\nlanded\nlate commit\n"})
        with open(os.path.join(self.repo, "f.txt"), "a") as fh:
            fh.write("never committed\n")
        with open(os.path.join(self.repo, "new.txt"), "w") as fh:
            fh.write("new\n")
        out = look()
        for missing in ("+late commit", "+never committed", "?? new.txt"):
            self.assertIn(missing, out)
        # gh can leave the folder on main, where its files hide the late commit
        self.git("checkout", "-q", "--", "f.txt")
        self.git("checkout", "-q", "main")
        out = look()
        self.assertIn("## main", out)
        self.assertIn("+late commit", out)

    def test_recovery_shows_what_a_merge_with_two_parents_took_away(self):
        old = self.git("rev-parse", "HEAD")
        self.commit("good work", **{"f.txt": "one\nNEW\n", "added.txt": "x\n"})
        self.git("checkout", "-q", "-b", "stale")
        self.git("checkout", "-q", old, "--", "f.txt")
        self.git("rm", "-q", "added.txt")
        self.git("commit", "-q", "-m", "old files under a new parent")
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--no-ff", "-m", "merge", "stale")
        merge = self.git("rev-parse", "HEAD")
        out = self.run_block("check-a-stale-branch-is-not-undoing-newer-main-work/references/recovery.md",
                             "<suspect commit> -- <file>", its_merge_commit=merge, suspect_commit=merge,
                             file="f.txt added.txt")
        self.assertEqual(out.count("-NEW\n"), 2, out)
        self.assertEqual(out.count("deleted file mode"), 2, out)

    def two_branches(self, folder, *names, conflict=False):
        for branch, name in zip(("ours", "main"), names):
            self.git("checkout", "-q", "-B", branch, "origin/main")
            self.commit(name, **{folder + "/" + name: branch}, **({"f.txt": branch} if conflict else {}))
        self.git("push", "-q", "origin", "main")
        self.git("checkout", "-q", "ours")

    def test_the_clash_check_finds_two_files_with_one_number(self):
        rel = "pr-conflict-from-mid-flight-merges/references/same-number-twice.md"
        self.two_branches("docs/adr", "0017-a.md", "0017-b.md")
        out = self.run_block(rel, "uniq -d", folder="docs/adr", file="f.txt",
                             pattern_of_a_row_that_defines_an_id="[0-9]+")
        self.assertEqual(out.split(), ["0017"])

    def test_the_handoff_check_lists_both_sessions_with_one_number(self):
        self.two_branches("docs/handoffs", "session_170_a_handoff.md", "session_170_b_handoff.md")
        self.commit("another number", **{"docs/handoffs/session_170b_c.md": "", "docs/handoffs/session_1701_d.md": ""})
        out = self.run_block("pr-conflict-from-mid-flight-merges/references/same-number-twice.md",
                             "session_<N>", N="170")
        self.assertEqual([os.path.basename(x) for x in out.split()],
                         ["session_170_a_handoff.md", "session_170_b_handoff.md"])

    def test_neither_number_check_is_silent_on_a_conflict(self):
        self.two_branches("docs/handoffs", "session_170_a_handoff.md", "session_170_b_handoff.md", conflict=True)
        rel = "pr-conflict-from-mid-flight-merges/references/same-number-twice.md"
        self.assertIn("NOT CHECKED", self.run_block(rel, "session_<N>", N="170"))
        self.assertIn("NOT CHECKED", self.run_block(rel, "uniq -d", folder="docs/handoffs", file="f.txt",
                                                    pattern_of_a_row_that_defines_an_id="[0-9]+"))

    def test_the_closing_word_search_finds_every_way_to_name_an_issue(self):
        with open(os.path.join(SKILLS, "stacked-pr-base-branch-deletion-auto-closes-dependent/SKILL.md"),
                  encoding="utf-8") as fh:
            search, = re.findall(r"^  (grep -inE '.*')$", fh.read(), re.M)
        lines = {"closes #5": 1, "Fixes: o/r#5": 1, "does not fix #5": 1, "closes GH-5": 1,
                 "closes https://github.com/o/r/issues/5": 1, "prefix #5": 0, "part of #5": 0}
        for line, hits in lines.items():
            out = subprocess.run(["bash", "-c", search], input=line + "\n", capture_output=True, text=True).stdout
            self.assertEqual(bool(out), bool(hits), line)


if __name__ == "__main__":
    unittest.main()
