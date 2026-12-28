---
name: prove-test-failures-pre-existing-via-clean-worktree
description: |
  Tests fail after your change, often in files it never touched. Before you debug them or call them
  "probably pre-existing", PROVE it: run the exact failing tests in clean worktrees of the commit your
  branch started from and of origin/main. Also when an agent reports "N pre-existing failures", or
  "introduced by this PR", without naming the commit it compared with.
author: Claude Code
version: 1.2.0
date: 2026-12-28
disable-model-invocation: true
symptom_area: other
symptom: "Tests fail in files your change never touched."
first_step: "Run the same tests in a clean worktree of the commit your branch started from, and of `origin/main`, before calling them old failures."
---

# Prove test failures are pre-existing against a clean main worktree — don't guess "mine or theirs"

After a change the test suite shows failures. Call them yours without proof, and you spend hours on something you never broke. Call them "probably pre-existing" without proof, and your own regression ships under that name. The proof takes minutes.

## The proof

1. **Make two throwaway clean checkouts:** the commit your branch started from, which decides whether the failure is yours, and today's `origin/main`, which says whether it is still there.

   ```sh
   # a new folder: another session may be using a fixed name
   base="$(mktemp -d)"; echo "$base"
   # leaves your tree alone
   git fetch origin --quiet && start=$(git merge-base origin/main HEAD) &&
     git worktree add --detach "$base/start" "$start" && git worktree add --detach "$base/main" origin/main
   ```

   If this fails, stop: there is no baseline yet. This beats `git stash`: your edits and untracked files stay put, and it works from a worktree that can't switch to main.
2. **Run the EXACT failing tests in both,** by name, not the whole suite:

   ```sh
   ( cd "<printed folder>/start/<test-root>" && <runner> <exact::failing::test::ids> )
   ( cd "<printed folder>/main/<test-root>" && <runner> <exact::failing::test::ids> )
   ```

   Also run one test that passes on your branch. If it fails there, the baseline is broken (a missing dependency, say), and identical failures prove nothing.
3. **Compare.** First read the first message of each failure: one that broke in its own setup says nothing about your change.
   - **It fails at the start too, in the same way:** it is old. Write "N failures pre-existing at <start commit>, not introduced here" into the pull request, with the proof, so that no reviewer raises them again. If it passes on `origin/main`, main has mended it since: merge main in and it should go. A comparison with main alone would have blamed your change. This clears only these failures: the tests for what you changed must pass as well.
   - **It passes at the start:** your branch caused it. If it fails on `origin/main` as well, main broke it separately; that does not clear your branch.
4. **Clean up:** `git worktree remove "<printed folder>/start"`, then the same for `main`. If it refuses because the tests left files behind, add `--force`, for these two folders only.

## What spoils the comparison

- **The baseline worktree is not automatically clean.** A shared Python environment, an installed app or a build cache belongs to the whole machine, so the baseline can run another worktree's code and give you invented failures. See `worktree-does-not-isolate-shared-installed-artefacts`.
- **A baseline run that was KILLED is no baseline.** It writes no summary, which reads as "these tests failed". Record its exit status, not only its log, and run it again if there is none. [`leg-guard`](../../hooks/leg-guard/) stops a second heavy run from starting beside it.
- **CI may leave a test folder out** (`--ignore`), so a green CI does not clear it. And a whole suite can hang on tests that need a real database or the network: run the named tests.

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
