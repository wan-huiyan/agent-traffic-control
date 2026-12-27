---
name: pr-conflict-from-mid-flight-merges
listing_tier: rich
description: |
  A pull request that was clean now has conflicts, because others landed on main while it sat open.
  Use when GitHub says "This branch has conflicts that must be resolved", or `gh pr view` says
  CONFLICTING or DIRTY. Merge main in; rebase and force push only as the exception. Also when both
  sides changed a test count or total, when the conflict is in generated files, when two branches
  took the same number or id (migration, ADR, handoff, tracker row) or before you take the next
  one, and when CI fails on a file you did not change.
author: Claude Code
version: 2.1.0
date: 2026-12-27
symptom_area: pr
symptom: "\"This branch has conflicts that must be resolved\" on a pull request that was clean when opened."
first_step: "Fetch, see what landed, then merge `origin/main` in. Never settle a count or an id list by copying one side."
---
# My pull request was clean. Why does it conflict now, and how do I bring `main` in?

Others landed on `main` while it was open, in lines that you also changed. GitHub says "This branch has
conflicts that must be resolved", and `gh pr view` says `CONFLICTING` and `DIRTY`.

## What landed, and what would conflict?

```bash
gh pr view <n> --json mergeable,mergeStateStatus,baseRefName,headRefName
git fetch origin main <your-branch>
# must be empty: commits on the pull request that you do not have
git log --oneline HEAD..origin/<your-branch>
# what landed on main
git log --oneline HEAD..origin/main
# a trial merge that changes nothing, with the files that would conflict
git merge-tree --write-tree --name-only HEAD origin/main
```

- If the first log is not empty, somebody else pushed to your pull request. Bring that in first
  (`git merge origin/<your-branch>`), or your next push is refused, and a forced one deletes their work.
- `UNKNOWN` means that GitHub is still working it out. Ask again in a few seconds.
- `BEHIND` is not a conflict: [control-tower, lesson 69](../control-tower/references/ci.md#lesson-69).
- The pull request shows commits that are not yours: `main` will not take them away. The branch was cut from
  the wrong place: [wrong-base-branch.md](../check-a-stale-branch-is-not-undoing-newer-main-work/references/wrong-base-branch.md).

## Merge `main` in

Commit your own edits first. Then:

```bash
git merge origin/main
```

**Merge; do not rebase, unless you have to.** A merge needs no forced push, so it cannot delete what
somebody else pushed. You settle each conflict once, not once for every commit. And if your branch was built on
another one that was squash-merged since, a merge can be clean where a rebase conflicts. For the exception, read [rebasing.md](references/rebasing.md) first.

| The conflict is in | Do this |
|---|---|
| text or code that people write | Keep what both sides wanted. Read the other pull request if you cannot tell |
| a count: tests, skills, coverage, a total | [Copy neither side](#a-count-copy-neither-side) |
| a list that only grows | Keep every entry of both sides |
| entries or files with the same number or id | Keep both, and [give yours a new number](#two-branches-took-the-same-number) |
| a file that a script writes | Never merge it by hand. Settle its source, then run the script again: [generated-files.md](references/generated-files.md) |

**Taking one whole side drops the other without a word.** And the names swap: in a merge `--ours` is your branch
and `--theirs` is `main`; in a rebase `--ours` is `main` and `--theirs` is your own commit.

Before you push:

```bash
# no output: no conflict marker is left
git grep -nIE '^(<<<<<<<|>>>>>>>)' -- :/
# only files that you meant to change
git diff --stat origin/main...HEAD
git push origin <your-branch>
```

- Run the tests, or at least load every file you settled. A conflict can
  [split one call in two](references/same-number-twice.md#a-conflict-that-splits-one-call-in-two).
- Files or lines missing that others landed? A conflict settled with the old side undoes their work, and
  merging `main` again will not bring it back:
  [check-a-stale-branch-is-not-undoing-newer-main-work](../check-a-stale-branch-is-not-undoing-newer-main-work/SKILL.md).
- A recorded test pass can survive a clean merge, but never a conflict that somebody settled:
  [control-tower, lesson 76](../control-tower/references/landing.md#lesson-76).
- Wait for `MERGEABLE` and `CLEAN`. Then correct the description if a claim in it is no longer true, such as
  "builds on an unmerged branch". `gh pr edit --body` replaces the whole text, so start from the old one.

## A count: copy neither side

Your number is the start plus what you added. Theirs is the start plus what they added. The merged files hold a
third number that nobody has measured. In one stack three such conflicts were settled as 459, 461 and 476, and
the real counts were 461, 476 and 480. The larger number is no safe choice either: counts also go down.

1. Write `PENDING-REMEASURE` in place of the number. A number that looks right is never checked again.
2. Finish the merge.
3. Measure once, on the merged files, for example `pytest docs -q --co | tail -1`. Write that number in and commit.
4. `git grep -n PENDING-REMEASURE HEAD -- :/` must print nothing before you push.

## Two branches took the same number

**The dangerous case shows no conflict.** `0017-a.md` and `0017-b.md` are two files, so git merges both without a
word, and two migrations or decisions now have one number. So look in two places:

- **Before you take the next number, look at every branch,** not only `main` or your folder. An unmerged branch
  may have it already. The commands are in [same-number-twice.md](references/same-number-twice.md).
- **Before you merge, look for doubles** in the trial-merged result.
  [landing_check.py](../check-a-stale-branch-is-not-undoing-newer-main-work/SKILL.md#before-a-branch-merges) prints them,
  but only for file names that begin with the number. For `V025__a.sql`, or for rows in one file, the same page has the
  command. Its pattern must fit your file names, or it finds nothing.

If there is a clash, the one that merged first keeps the number. Renumber yours, together with every reference to
it, and leave the references to the other one alone. Keeping two rows with one id is no solution: most programs
show the first and hide the second.

## CI fails on a file you did not change

On `pull_request`, CI tests your branch **merged with the current `main`**. If the same commit passes on your
machine, `main` has usually moved. Fetch, merge it in, and run the test again.

## More

- [rebasing.md](references/rebasing.md): when a rebase is right, and how to do it without losing commits
- [same-number-twice.md](references/same-number-twice.md): free numbers, doubles, renumbering, handoffs
- [generated-files.md](references/generated-files.md): also for a built page that another session is editing now
- [control-tower, lesson 68](../control-tower/references/batches.md#lesson-68): the old branch is a batch of
  several pull requests. Build it again from its members.
- [control-tower, lesson 70](../control-tower/references/ci.md#lesson-70): no CI run starts while there is a
  conflict, so push the settled merge before your long local tests end.

Also covers: gha-pr-merge-ref-shows-upstream-changes, merge-conflict-generated-files,
parallel-session-coedit-via-source-mtime-and-idempotent-rebuild,
session-handoff-number-collision-with-unmerged-sibling, synthetic-id-collision-rebase.
