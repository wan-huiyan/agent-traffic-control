---
name: prove-test-failures-pre-existing-via-clean-worktree
description: |
  After making a change you run the test suite and it shows failures — especially in files/areas
  your diff never touched, or a count that "feels unrelated." Before you either panic-debug them OR
  wave them off as "probably pre-existing," PROVE it: run the exact failing tests against clean
  checkouts (throwaway `git worktree`s) of the commit your branch started from and of origin/main.
  Failing at the start = pre-existing (ship + note them); passing there = your branch caused it.
  Use when: (1) a broad/full test run after your edit reports failures and you must decide
  "mine or pre-existing?"; (2) you're tempted to attribute failures to your
  change without evidence, or to dismiss them without evidence; (3) you can't `git checkout main`
  because you're in a worktree where main is checked out elsewhere, or you have uncommitted work;
  (4) an agent reports "N pre-existing failures" task after task, or calls a failure "introduced by
  this PR", without naming the commit it compared with.
author: Claude Code
version: 1.1.1
date: 2026-12-26
disable-model-invocation: true
symptom_area: other
symptom: "Tests fail in files your change never touched."
first_step: "Run the same tests in a clean worktree of the commit your branch started from, and of `origin/main`, before calling them old failures."
---

# Prove test failures are pre-existing against a clean main worktree — don't guess "mine or theirs"

## Problem
You finish a change, run the test suite (or a broad blast-radius set), and it reports failures. Two
failure modes follow, both costly:
1. **False attribution → wasted debugging.** You assume your change broke them and burn time
   investigating failures your diff never caused.
2. **Unproven dismissal → shipped regression.** You wave them off as "probably pre-existing" with no
   evidence, and a real regression you DID introduce slips through under that cover.

The honest move is neither — it's a 30-second proof.

## Context / Trigger conditions
- A post-change test run shows failures, particularly in modules/areas your diff did NOT touch.
- You're about to write "these are pre-existing, unrelated to my change" in a PR/handoff — but haven't
  proven it.
- You're in a git **worktree** where `main` is checked out in another worktree (so `git checkout main`
  fails with `fatal: 'main' is already used by worktree at ...`), and/or you have uncommitted changes,
  so the usual "switch to main and run" is awkward.

## Solution
1. **Spin two throwaway clean checkouts**: the commit your branch started from, which decides whether
   the failure is yours, and today's `origin/main`, which says whether it is still there:
   ```sh
   # a new folder: another session may be using a fixed name
   base="$(mktemp -d)"; echo "$base"
   # leaves your tree alone
   git fetch origin --quiet && start=$(git merge-base origin/main HEAD) &&
     git worktree add --detach "$base/start" "$start" && git worktree add --detach "$base/main" origin/main
   ```
   If this fails, stop: there is no baseline yet. A worktree beats `git stash`: your edits and
   untracked files stay put, and it works from a worktree that can't switch to main.
2. **Run the EXACT failing tests in both** (the specific node ids, not the whole suite):
   ```sh
   ( cd "<printed folder>/start/<test-root>" && <runner> <exact::failing::test::ids> )
   ( cd "<printed folder>/main/<test-root>" && <runner> <exact::failing::test::ids> )
   ```
   Also run one test that passes on your branch. If it fails there, the baseline is broken (a missing
   dependency, say) and identical failures prove nothing.
3. **Compare:**
   - **Fails at the start too, in the same way** → pre-existing. Ship your change; note "N failures
     pre-existing at <start commit>, not introduced here" in the PR/handoff (with the proof). If it
     passes on `origin/main`, main has mended it since: merge main in and it should go. A comparison
     with main alone would have blamed your change.
   - **Passes at the start** → your branch caused it. Now debug — you know exactly which. If it fails on
     `origin/main` as well, main broke it separately; that does not clear your branch.
4. **Clean up:** `git worktree remove "<printed folder>/start"`, then the same for `main`. If it refuses
   because the tests left files behind, add `--force`, for these two folders only.

## Verification
- The failing test ids (and the pass/fail tally) at the commit your branch started from match your
  post-change run for the flagged set, AND the tests covering the area you actually changed pass.
- Your PR/handoff states the pre-existing failures explicitly so a reviewer doesn't re-flag them.

## Example (origin, S244, 2026-06-06)
A small client-facing UI change (added a nav pill to 3 templates + a CSS class) was followed by a broad
suite run showing **16 failed, 367 passed** — all 16 in `test_phase5_sidebar.py` (sidebar IA tooltips)
+ `test_actions_phase3.py::test_methodology_card_removed`, none of which the diff touched. Those exact
files in a clean worktree of `origin/main` gave **identical 16 failed, 30 passed**, and they were called pre-existing. That run compared with main only. Today, run them at the commit the branch started from as well: that run is the proof.
Shipped with a note; the PR's reviewer confirmed the failing files were byte-identical on main.

## Notes
- Pair with the project reality that **CI may `--ignore` a test dir** (so the "real gate" is the local
  targeted blast-radius suite), and that **full local suites can HANG on real-DB/network tests** — run
  the suite with `--ignore=<documented-staller>` or just the targeted node ids.
- Reviewer-side analog: `roundtable:agent-review-panel`'s "Codebase State Check" (a review panel must not flag code
  as "missing" when it exists on main but not the reviewed branch). This skill is the author-side twin:
  don't attribute a *failure* to your change without checking the baseline.
- **The baseline worktree is not automatically clean.** A worktree isolates the SOURCE TREE only;
  a shared venv, an installed app keyed by bundle id, or a build cache keyed by project path is shared
  by every worktree on the machine, so the baseline run can silently exercise ANOTHER worktree's
  artefact and hand you a fictional failure set. Check provenance before comparing sets — the source
  paths a test binary compiles in are the cheapest tell. See
  `worktree-does-not-isolate-shared-installed-artefacts`.
- **A baseline run that was KILLED is not a baseline.** Under contention a leg can be
  stopped part-way and write no summary, which the comparison reads as "these tests failed".
  Record the exit status of the baseline run, not just its log, and re-run it if there
  is none. [`leg-guard`](../../hooks/leg-guard/) prevents the collision that causes it
  by refusing to start a leg while a peer's is running.
- **Read each failure's first message before the comparison.** A UI or device test that failed in
  its own setup, before the app launched, says nothing about your change at all. Fix the run first,
  then compare. See [failures that never ran your change](#failures-that-never-ran-your-change).
- See also: `superpowers:using-git-worktrees` (worktree mechanics), `dispatched-bash-agent-git-checkout-clobbers-uncommitted-edit`.

## Failures that never ran your change

- **Many UI or device tests fail at once.** Read the first message of each. If setup refused before
  the app launched (a missing setting, fixture or device), the change never ran. Fix the run first.
- **`pytest` exits 4, "file or directory not found", at an old commit.** A test folder you named did
  not exist yet, and nothing ran at all. Pass only the folders that exist at that commit.

## Also covers

Also covers: subagent-pre-existing-misattribution.

<a id="an-agent-says-which-failures-are-old-without-comparing-with-main"></a>

### An agent says which failures are old, without comparing with the starting commit

Agents keep reporting the same number of "pre-existing" test failures, task after task. Or one reviewer
calls a failure "critical, introduced by this PR". Both can be wrong for the same reason: nobody compared
with the commit the branch started from.

- **"Verified on a clean tree with `git stash`" proves nothing.** The stash holds only uncommitted edits: with your work committed, `git stash` says `No local changes to save` and the same failures are still there.
  If the change that broke the test is already committed on the branch, the "clean" tree still has it.
- **"The PR updated X but forgot the test" is a guess** if the agent read only the current files. An
  earlier pull request may have changed X.

```bash
git fetch origin
# three dots: only your branch’s commits
git diff origin/main...HEAD -- <the test file> <the file it tests>
# and your uncommitted edits
git diff HEAD -- <the test file> <the file it tests>
```

Two empty diffs clear those two files, not the branch. The proof is the run in the clean worktrees above.

**When you send agents:**

1. Before the first task, save the **names** of the failing tests at the commit the branch starts from,
   with its id. After you merge main in, save them again at the main commit you merged. A
   count hides one failure that replaced another.
2. Do not accept "pre-existing" without that commit id. A name that is not on the list is new.
3. Compare names again before the pull request, not only in the last review.
4. If the plan removes an item from a list or menu, search the tests for counts as well as names:
   `grep -rnE "(count|len\(.*\)) *== *[0-9]+" tests/`.

If the failure is old, do not fix it in this pull request. Say so in its text and open an issue. The
reviewer's other findings still count.

Example: in a plan of 12 tasks, task 6 removed a card from a page. Two tests elsewhere still expected
`count == 5`. Tasks 7 to 10 all carried "8 pre-existing failures", checked with `git stash`. The last
reviewer compared with `origin/main`: 5 of the 8 came from task 6.
