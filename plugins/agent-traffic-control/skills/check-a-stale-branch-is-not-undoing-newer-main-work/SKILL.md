---
name: check-a-stale-branch-is-not-undoing-newer-main-work
listing_tier: name-led
description: |
  Before or after merging a branch cut from an old main: a small PR touches files you never changed, or merged work has vanished.
version: 1.1.0
date: 2026-12-24
author: wan-huiyan
symptom_area: git
symptom: "A small pull request touches dozens of files you did not change, or work that already merged has vanished from `main`."
first_step: "Fetch, then compare with three dots: `git diff --stat origin/main...HEAD`."
---
# Check a Stale Branch Is Not Undoing Newer Main Work

Merged from: pr-from-stale-branch-silently-reverts-newer-main-files,
stale-base-pr-silently-reverts-upstream-content, stale-base-drops-rows-from-a-shared-ledger,
worktree-stale-local-main-ref-inflates-pr-diff.

## When to reach for this

A branch built on an out-of-date main is about to merge, or has merged, and may undo work that landed since. Use when a green, conflict-free PR deletes files you never touched, newer values or a whole redesign vanish after a sibling PR merged, rows of a shared ledger (tracker, registry, CHANGELOG) disappear or revert, or when `git diff main...HEAD` or a reviewer says your small PR touches dozens of files you did not change. Also use it when a polish PR says "all numbers preserved", "zero logic changes" or "preserves all findings" while another PR was refreshing the same file, or when a small pull request shows files you never changed or merged work has vanished from `main`.

## The rule

The question is not "am I behind?" It is "**does my branch record removing or reverting something
main has?**" Measure against fetched `origin/main`, with three dots, files and content.

Being behind alone undoes nothing. What does is a **stale tree under a current parent** (for
example `git reset --soft origin/main` from an old base, then commit). It merges cleanly, CI is
green, and every behindness check passes: `merge-base --is-ancestor` is true, `HEAD..origin/main`
is 0, and `git merge origin/main` says "Already up to date".

## The check

```sh
git fetch origin main -q
git diff --stat origin/main...HEAD                         # only files you meant to touch
git diff --diff-filter=D --name-only origin/main...HEAD    # only files you meant to delete
```

- **Far too many files?** It may be a false alarm (two dots, or a stale local `main`). Compare
  `git show --stat HEAD` with `gh pr view <N> --json files -q '.files[].path'`.
- **A shared file or ledger?** An empty deletion list proves nothing: rows or values can roll back
  inside a file. Compare ids **and bodies** with main's, or grep both trees for values that exist
  only after the newer change. Make the check fail once before you trust it.

If it finds a loss, do not merge. Restore deleted paths with
`git checkout origin/main -- <each deleted path>`; rebuild a ledger from main's copy and replay
your own edits. Merging main in does not fix a stale tree. If it already merged, recover only what
is missing; `git revert <merge>` also removes that PR's good changes.

## Example

One pull request refreshed figures in a template and three other files. A "simplify copy" pull
request, built from the older content and saying "All numbers preserved", merged four minutes
later with no conflict. A grep of main for the new values returned nothing: eight lines had gone
back. Eight targeted edits restored the values and kept the new wording.

## Read more

- [references/checks.md](references/checks.md): before trusting a diff or a ledger. The ledger
  script, the value grep, how to confirm a stale tree, how to see each check fail.
- [references/how-it-happens.md](references/how-it-happens.md): to tell which of the four shapes
  you have (deleted files, reverted values or design, lost ledger rows, false alarm).
- [references/recovery.md](references/recovery.md): after a bad merge, when auditing as the possible
  victim, or when setting up a gate to prevent it.

## See also

- `git-diff-2dot-vs-3dot-merge-safety`: the operator rule.
- `pr-conflict-from-mid-flight-merges` and `merge-conflict-generated-files`: when git does conflict.
- `large-redesign-parallel-branch-collision-audit`: the audit across many branches, before planning.
