---
name: pr-conflict-from-mid-flight-merges
listing_tier: rich
description: |
  A pull request that was clean when you opened it now says on GitHub "This branch has conflicts
  that must be resolved", because others landed on main over the days it sat open. Use when `gh pr
  view N --json mergeable,mergeStateStatus` returns CONFLICTING and DIRTY, when your branch
  carries commits you do not recognise, or when some of yours are already on main under a
  different sha from a squash merge. Find which landed and which of yours are redundant, then
  reset to the origin tip, rebase and force push with lease. Also: a stated test count both
  sides added, or conflicts in generated files.
author: Claude Code
version: 1.3.0
date: 2026-12-24
symptom_area: pr
symptom: "\"This branch has conflicts that must be resolved\" on a pull request that was clean when opened."
first_step: "Find which commits already landed, then rebase the rest and push with lease."
---
# PR Conflict from Mid-Flight Merges

## When to use

A PR was clean when opened or last pushed. Other PRs then landed on `main`, and GitHub now says
"This branch has conflicts that must be resolved": `mergeable: "CONFLICTING"`,
`mergeStateStatus: "DIRTY"`. A further sign is commits on your branch that you do not recognise.
If the conflicting files are output a script generates, or another session is editing the same
deliverable right now, use [references/generated-files.md](references/generated-files.md).

Also covers: merge-conflict-generated-files, parallel-session-coedit-via-source-mtime-and-idempotent-rebuild.

## The rule

Rebase only your real work. Find what already landed (a squash merge puts it on main under another
sha) and which local commits are redundant before you rebase. Never settle a stated count by copying
either side. Never hand-merge generated output: resolve its sources, run the generator again and
stage what it writes.

## The check

```bash
gh pr view <PR#> --json mergeable,mergeStateStatus,baseRefName,headRefName
# both: a reset to an old copy of your branch loses pushed work
git fetch origin main <your-branch>
# what landed
git log --oneline $(git merge-base HEAD origin/main)..origin/main
# which files
git diff --name-only $(git merge-base HEAD origin/main)..origin/main
# does local HEAD hold more than the PR?
git rev-parse origin/<your-branch> && git log --oneline -5
# must be empty, see below
git log --oneline HEAD..origin/<your-branch>
git show <local-only-sha> --stat
git log origin/main --oneline --grep="<keyword from that commit's message>"
```

If the PR holds commits your local HEAD lacks, somebody else pushed. Bring them in before you rebase:
after the fetch, `--force-with-lease` no longer protects them.

A local-only commit whose content is already on main is redundant. Compare the content, not only
the message.

## Then

First make a backup branch. It keeps every commit you have now, and the push below checks against it.
It needs a new name each time: an old backup does not hold today's commits.

```bash
bk="backup/<your-branch>-$(date +%Y%m%d-%H%M%S)"; git branch "$bk" && echo "backup: $bk"
```

If local HEAD holds commits the PR does not, reset to the PR's tip, but only when every one of them is
confirmed redundant. If any of them is not, skip the reset and rebase as is.

```bash
[ "$(git rev-parse "<backup name printed above>")" = "$(git rev-parse HEAD)" ] \
  && git reset --keep origin/<your-branch>
```

`--keep` stops if it would overwrite an uncommitted edit; `--hard` would discard it. It does not protect an
ignored file that the other commit tracks, or a staged version of a file you edited again: look at
`git status --short --ignored` first, and copy or commit those.

Then rebase and push:

```bash
git rebase origin/main
# the push at the end: never --force
git merge-base --is-ancestor origin/<your-branch> "<backup name printed above>" \
  && git push --force-with-lease origin <your-branch>
# wait for MERGEABLE, CLEAN
gh pr view <PR#> --json mergeable,mergeStateStatus
```

- No push: the PR has commits you lack, or that is not today's backup.
- `warning: skipped previously applied commit <sha>` is expected: that change is already on main.
  Do not use `--reapply-cherry-picks` unless you have checked the two really differ.
- Far more commits replaying than you expect: check the branch, and `git rebase --abort`.
- Content a sibling PR added that yours now lacks goes in a small follow-up commit.
- Refresh the PR description (`gh pr edit <PR#> --body "..."`): the rebase, the sibling PRs, and
  any claim that is no longer true.

## Reconciling a count

A test total, skill count or coverage figure can be wrong on **both** sides: the merged tree has a
third number nobody has measured. Resolve to a placeholder, finish the rebase, then measure once.
During the rebase the row reads:

```text
| `pytest docs` | **PENDING-REMEASURE** collected |
```

```bash
git add README.md && git rebase --continue
# AFTER the rebase completes, not between steps
pytest docs -q --co 2>&1 | tail -1
# put the measured number in and commit it, then:
# must be empty before you push
git grep -n "PENDING-REMEASURE" HEAD -- :/
```

## Example

A one-commit README PR went DIRTY after two PRs landed. Local HEAD was one commit ahead of the PR,
a changelog entry already on main through a release PR. Resetting to the PR's tip and rebasing ran
cleanly, git skipping one already-applied commit. A follow-up commit added the missing version row.

CI on `pull_request` tests your branch **merged with the current `main`**. A failure in a file you did
not change, which passes locally on the same commit, usually means `main` moved: fetch and rebase.

## Read more

[references/generated-files.md](references/generated-files.md): generated output in a conflict, and
editing a built deliverable beside a live session.

[references/recipe-detail.md](references/recipe-detail.md): when you cannot tell whether a local
commit is redundant, when a count is in dispute, or when the real problem is a neighbour of this one
(work that missed a squash merge, a stale batch, a queue where branches are only `BEHIND`).
