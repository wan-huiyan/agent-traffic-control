---
name: verify-a-squash-merge-by-content-not-lineage
listing_tier: name-led
description: |
  After a squash merge git says your work is missing, may refuse `branch -d`, or reports untracked files, although the change may well have landed.
version: 1.1.1
date: 2026-12-26
author: wan-huiyan
symptom_area: git
symptom: "After a squash merge: `git branch -d` refuses the branch once its remote copy is gone, `git merge-base --is-ancestor` says it is missing, or `untracked working tree files would be overwritten`."
first_step: "Read the squash commit's files; history checks cannot see squashed work, and `git branch -d` succeeding proves nothing."
---
# Verify a Squash Merge by Content, Not Lineage

Merged from: squash-merge-content-preservation-vs-ancestor-check,
gh-pr-merge-squash-stdout-shows-sibling-files-as-created, git-pull-after-squash-merge.

## When to reach for this

After a squash merge, git reports something alarming about work that did land. Use when `git merge-base --is-ancestor <sha> main` says MISSING though the content checks pass, `gh pr merge --squash` prints far more files or `create mode` lines than your PR touched, `git pull` or `git checkout main` fails with "untracked working tree files would be overwritten", or `git branch -d` refuses a merged branch. If the work truly missed the squash, see "Also covers" at the end.

If the content check shows the work is **not** on `main`, go to
[Also covers](#also-covers).

## Problem

A squash merge collapses every commit on the source branch into **one new commit** on the target,
with one parent (the previous target tip). The original SHAs never appear in the target's history.
Every git answer that depends on **lineage** (is this commit an ancestor? which files are new since
my branch point? are these local files the ones main introduced?) is therefore wrong or misleading
after a squash, even when every byte of the work landed. The one record you can trust is the
squash commit's content on `origin/main`.

### Variant 1 — the ancestor check says MISSING

```bash
git merge-base --is-ancestor 0b6303e76 origin/main && echo "OK" || echo "MISSING"
# Prints: MISSING
```

…while `wc -l <signature-file>` gives the expected line counts and `grep -c <signature-string>`
gives at least the expected reference count. The SHA truly is not an ancestor; its content is
preserved verbatim inside the squash commit. This fires whenever a handoff, runbook or skill mixes
ancestor checks with content checks for one preservation claim, was written before the merge mode
was decided, or assumed fast-forward or no-ff (which keep lineage). Any check asking "is this old
commit in our new history?" fails the same way for squash workflows. Example: a propagation PR
(35 source commits, `chore/promote-release-uk-to-main → main`) was squash-merged as PR #146 into
`abe1cad7`. The verification block's ancestor check printed MISSING for a colleague's commit
`0b6303e76`, while the line counts (703 / 271 / 303) and the reference count (9, at least 5
expected) all passed. The colleague's work was intact.

### Variant 2 — the merge command's output lists files you never touched

```
 19 files changed, 744 insertions(+), 7 deletions(-)
 create mode 100644 docs/handoffs/session_24_handoff.md
 create mode 100644 docs/handoffs/session_25_prompt.md
```

It reads as if your feature PR smuggled unrelated docs onto main. Usually it did not: the echoed
diffstat was computed against an older ancestor, so files added to main by sibling PRs after your
branch point show as "created". Whether `gh` diffed against a stale local `main` ref or the PR's
merge base was not isolated; the rule holds regardless. Example: PR #115, a 16-file change branched
from `4c3c391` (which already carried #113/#114's handoff docs); `gh pr merge 115 --squash
--delete-branch` echoed 19 files, 744 insertions and `create mode session_24_handoff.md`; the real
squash commit `cac29f2` had exactly 16 files, 600 insertions and no handoff files.

### Variant 3 — untracked leftovers block pull or checkout

```
error: The following untracked working tree files would be overwritten by merge:
    data/results/experiment_1.json
    data/results/experiment_2.json
    docs/findings/analysis.html
Please move or remove them before you merge.
```

A branch created new files, was squash-merged, and you are on a branch (or worktree, or after
cherry-picks) that still has copies of those files untracked. Git cannot tell they match what the
squash commit introduces, because the squash has no parent link to the branch. The same happens on
`git checkout main` from a long-stale branch whose untracked local files shadow files that became
tracked on main since it diverged. Common with working on branch B while branch A gets
squash-merged, with parallel sessions creating overlapping result files, and in data-science repos
where experiments generate many files. There is no `git pull --overwrite-untracked`. Plain `git stash`
leaves untracked files where they are; `git stash -u` takes them with all your other uncommitted
edits, and the pop on `main` then fails on the same files.

**The danger is in the fix.** An untracked file that exists on main is not necessarily identical to
your copy: a long-stale branch often holds unique edits (a one-line SHA reference, a draft note).
Blind `rm`, `git clean -fd` or `reset --hard` destroys that silently.

### Variant 4 — smaller lineage surprises

- `git branch -d <merged-branch>` refuses once the remote copy is gone, because the branch's commits
  are not ancestors of main; `-D` is needed once you have confirmed the content landed. While the
  remote branch it tracks still holds the commits, `-d` deletes it with only a warning, even if it was
  never merged. So neither answer tells you whether the work landed.
- `git diff origin/main --stat` from the old branch shows changes after the squash. It also
  shows everything main gained since; diff only your own paths: `git diff origin/main -- <your files>`.

## Context / Trigger Conditions

- A PR (often a propagation PR, 20+ commits) was squash-merged, and a check, an echo or a git
  command now reports something missing, extra or in the way.
- You are about to react (revert, force-push, re-open, delete files) to that report.
- Confirm the merge mode first:

  ```bash
  gh pr view <PR-N> -R <owner>/<repo> --json mergeCommit
  git log -1 --format='%P' <merge-sha>
  # one SHA = squash or fast-forward, two SHAs = no-ff / merge commit
  ```

  With two parents, `is-ancestor` should work: suspect a wrong SHA or a stale target ref instead.
- Work that genuinely is not in the squash commit (edits never committed, commits pushed after the
  merge, commits the branch never held) is a different problem: see [Also covers](#also-covers).

## Solution

### 1. Read the squash commit itself

```bash
git fetch origin --quiet
squash=$(gh pr view <n> --json mergeCommit -q .mergeCommit.oid); echo "squash: $squash"
# the real squash commit and its file list
git show --stat "$squash" | head -40
# 0 = the feared file is not in the commit
files=$(git show --name-only --format= "$squash") &&
  printf '%s\n' "$files" | grep -c "session_2"
```

If it lists only your PR's files with the expected insertion count, the merge is clean and the echo
was a misleading view. React (revert) only if this output itself shows foreign files. Do not read the
tip of `origin/main` instead: it may be somebody else's commit by now.

### 2. Replace ancestor checks with content checks

```bash
# file existence + line count
for f in path/to/sig1.py path/to/sig2.py; do
  # an error here = not on main
  printf '%s: ' "$f"; git show "origin/main:$f" | wc -l
done
# reference count
git show origin/main:path/to/consumer.py | grep -c "<upstream-symbol>"
# byte-identical block: strongest proof
for ref in origin/main <source-branch-pre-merge>; do
  block=$(git show "${ref}:path/to/registry.py" | sed -n '<start>,<end>p')
  [ -n "$block" ] || { echo "NOTHING READ from $ref: no proof"; continue; }
  printf '%s\n' "$block" | git hash-object --stdin
done
# two matching hashes = block-level byte preservation proven
```

Then fix the template that recommended the ancestor check, by merge mode:

```markdown
**Verification depends on merge mode:**
- Fast-forward or no-ff merge → `git merge-base --is-ancestor <sha> <target>`
- **Squash merge** → the ancestor check always fails by design. Use content probes: file
  existence, line counts, grep reference counts, byte-identical hash of signature blocks.
- Rebase merge → fails on the original SHA, but a rebased equivalent may exist; use
  `git log --cherry-mark <target>...<source>` for a definitive answer.
```

Where squash is the team default, write preservation audits with content checks only; an `is-ancestor`
line will be wrong every time.

### 3. Clear leftovers only after diffing each against main

Move every file git names into a new backup folder instead of deleting it:

```bash
cd "$(git rev-parse --show-toplevel)" && git fetch origin --quiet
bak=$(mktemp -d) && echo "backups in: $bak"
# use the command that was blocked: this one, or git merge --no-overwrite-ignore --ff-only origin/main
# --no-overwrite-ignore: without it git replaces an ignored file that main tracks, and does not say so
git checkout --no-overwrite-ignore main 2>&1 | sed -n "s/^$(printf '\t')//p" | while IFS= read -r f; do
  if git ls-files --error-unmatch -- "$f" >/dev/null 2>&1; then
    echo "TRACKED, has your uncommitted edits, left alone: $f"; continue
  fi
  if git show "origin/main:$f" 2>/dev/null | cmp -s - "$f"; then echo "IDENTICAL to origin/main: $f"
  else echo "DIFFERS, has content of its own: $f"; fi
  mkdir -p "$bak/$(dirname "$f")" && mv "$f" "$bak/$f"
done
git checkout --no-overwrite-ignore main && git merge --no-overwrite-ignore --ff-only origin/main
```

Commit any file listed as TRACKED on its own branch, then repeat; each run prints a new folder. Read
each file that DIFFERS with `git diff --no-index "<folder printed by that run>/<file>" "<file>"`, and
move what you keep out of that folder, which is temporary.

The last resort, with `main` checked out, is `git reset --hard origin/main`. It throws away uncommitted
edits, unpushed commits, and untracked or ignored files that also exist on `main`. Run it only if, after
`git fetch origin`, both `git status --porcelain --ignored` and `git log --oneline origin/main..main` print nothing. For
an ignored file (`!!`), `git cat-file -e "origin/main:<path>"` succeeding means `main` has it too: copy yours out first.

**Prevention:** clean generated files before switching branches (`git clean -nd path/to/results/` lists
them, `-fd` deletes them for good); use a separate worktree per parallel task; after a squash lands,
do a clean `git checkout main && git pull --ff-only` before creating new branches.

## Verification

- Variant 1: an audit that reports `(a) ancestor check: SKIP (squash merge)`, then each signature
  file's line count on `origin/main` matching the expected value, then the reference count at or
  above the expected minimum, ending `Verdict: content preserved`. Delete any `is-ancestor` line.
- Variant 2: `git show --stat <squash commit>` reports exactly your PR's files (for example 16 files,
  600 insertions), none of the files the echo marked `create mode`; `--delete-branch` succeeded and
  the commit subject is your PR title.
- Variant 3: `git log --oneline -3` shows the squash commit; the previously blocking file exists
  (from main); any differing copy is in your backup folder.

## Notes

- The bug is never `is-ancestor` itself; it reports commit-graph reachability, not content.
- Distinct from `git-add-all-sweeps-untracked-artifacts-into-commit`: a real staging mistake
  visible in `git status` or the PR diff before merge. Here the PR was clean all along.
- Another squash surprise: `Closes #1, #2` closes only the first issue. Write the keyword before each.
- `byte-identical-sha-gate-as-refactor-safety-net`: the block-hash proof in more depth.
- `pre-merge-client-variant-regression-audit` uses byte-identical hashes for the same reason.

## References

- `git merge-base --is-ancestor`: https://git-scm.com/docs/git-merge-base (graph reachability, not
  content equivalence).
- GitHub, about merge methods: https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/incorporating-changes-from-a-pull-request/about-merge-methods-on-github
  ("the commits on the head branch are not preserved in the history").

## Also covers

Also covers: reland-work-that-missed-a-squash-merge, subagent-driven-branch-ref-froze-stranded-commits.

### The work really is missing from `main`

A squash merge takes what was on the pushed branch at that moment. A fixed bug is back after the merge,
or the squash commit holds only your first commit; or the pull request merged, but whole files or later
commits are missing from `main`. Find out which of these it is:

| Look | It means |
|---|---|
| `git status --short` lists files you fixed during review | the edits were never committed |
| the branch has commits after the last one in `gh pr view <n> --json commits -q '.commits[].oid'` | they were pushed, or written, after the merge |
| `git rev-parse HEAD` and `git rev-parse <branch>` differ | commits were made on a detached `HEAD`; the branch, and so the push, never had them |

Then re-land it. Never build on the merged branch:

```bash
git fetch origin
# uncommitted edits come along if they do not clash
git switch --no-track -c <topic>-followup origin/main
# oldest first, each by name
git cherry-pick <missing-1> <missing-2>
# only the missing work
git diff origin/main...HEAD --stat
```

Do not use `git rebase --onto` across a squash without a backup branch and a `git range-diff` ([control-tower,
lesson 24](../control-tower/references/landing.md#lesson-24)): it has dropped the new commit without an error.
Details and recovery: [references/work-that-missed-the-squash.md](references/work-that-missed-the-squash.md).

### Before every merge

```bash
# nothing you meant to ship
git status --short
# after a fetch: one commit, three times
git rev-parse HEAD <branch> origin/<branch>
# still OPEN, and the size you expect
gh pr view <n> --json state,changedFiles
```

If the three commits differ, stop and push the right one first.
