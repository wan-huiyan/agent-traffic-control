---
name: safe-bulk-worktree-branch-cleanup
listing_tier: rich
description: |
  Bulk delete accumulated git worktrees and branches without losing anything — "this repo is messy
  with worktrees", "too many branches", "tidy it up but keep X". Use when `git worktree list` or
  `git branch -a` prints dozens of stale entries. The trap: `git branch --merged` and `git
  merge-base --is-ancestor` report a squash merged branch as NOT merged, so they call almost
  everything unmerged and you stop, or delete believing you are losing work. Gate on the pull
  request's state instead. Salvages untracked files before `git worktree remove` discards them.
  Not for one branch that will not merge.
author: Claude Code
version: 1.2.0
date: 2026-12-24
symptom_area: wt
symptom: "Dozens of old worktrees and branches, and `git branch --merged` calls squash-merged ones unmerged."
first_step: "Decide by pull request state, and save untracked files before removing a worktree."
---
# Safe Bulk Worktree & Branch Cleanup

## Problem

A repo accumulates dozens of git worktrees and branches over many sessions.
The user wants them cleaned up "without losing progress." Bulk-deleting is
risky in two non-obvious ways:

1. **Ancestry tests lie about squash-merged branches.** `git branch --merged`
   and `git merge-base --is-ancestor` only detect merge-commit / fast-forward
   merges. A squash merge creates a *new* commit on the trunk — the original
   branch tip is never an ancestor. In a squash-merge repo (PR titles ending
   `(#NN)`), these tools flag *almost every* merged branch as "NOT merged."
   Trusting them either blocks the cleanup or, worse, makes you think real
   work would be lost.
2. **`git worktree remove` silently discards untracked files.** Removing a
   worktree never deletes commits (the branch + history persist), but any
   *uncommitted / untracked* files in that worktree's directory are gone.

## Context / Trigger Conditions

- User: "this repo is messy with all the worktrees", "clean up the branches",
  "review the rest and help me clean up without losing progress".
- `git worktree list` shows many `.claude/worktrees/*` or `/tmp/*` entries.
- `git branch -a` shows dozens of stale `feature/*`, `claude/*`, `docs/*` branches.
- A bulk branch/worktree deletion where the user named something to keep.

## Solution

### 1. Inventory (read-only)

```bash
git worktree list                              # prunable = directory gone
git branch -a --sort=-committerdate
git fetch --all --prune                        # refresh remote-tracking refs
# per-worktree uncommitted check:
git worktree list --porcelain | awk '/^worktree /{print $2}' | while read w; do
  [ -d "$w" ] && echo "$(git -C "$w" status --porcelain | wc -l) dirty :: $w" \
              || echo "MISSING (prunable) :: $w"
done
```

### 2. Classify each branch — the verify-before-delete gate

A branch is **safe to delete** (zero progress lost) if ANY holds:
- **Tip is on a remote**: `git branch -r --contains <sha>` is non-empty.
- **Merged into the trunk**: `git merge-base --is-ancestor <sha> origin/<trunk>`.
- **Has a MERGED or CLOSED PR**: see step 3.

If NONE holds, the branch has local-only unmerged work → **keep it** (or push
it first). Do not delete it on the user's "without losing progress" instruction.

### 3. Resolve squash merges via PR state — NOT ancestry

When ancestry says "not merged," do not conclude work is unmerged. Map every
branch to its PR and use the PR's state:

```bash
gh pr list --state all --limit 300 --json number,headRefName,state,mergedAt
```

- PR **MERGED** → branch work is in the trunk (as a squash commit) → safe delete.
- PR **CLOSED** (unmerged) → team chose not to merge → stale → safe delete.
- PR **OPEN** → **keep** the branch; deleting it auto-closes the PR.
- **No PR ever** → no merge trail; treat as unverified → keep, or confirm with user.

### 4. Salvage untracked files before removing worktrees

For every worktree with untracked/modified files you intend to remove, copy
those files out first. A dedicated **salvage branch** keeps them durable:

```bash
git checkout -b salvage/worktree-cleanup-$(date +%F)
mkdir -p _salvage/<worktree-name>/ && cp <files> _salvage/<worktree-name>/
git add -f _salvage && git commit -m "chore: salvage untracked worktree files"
```

Ignore `?? .claude/` — that is Claude Code's per-worktree session dir, not content.

### 5. Write a SHA recovery manifest BEFORE deleting

Record `branch  full-sha  status` for every branch you will delete. Commit it
on the salvage branch. This makes every deletion 100 % reversible:
`git branch <name> <sha>` (then `git push origin <name>` for remotes).

### 6. Execute in order

```bash
# worktrees first (frees their branches for deletion)
git worktree remove --force <path>     # repeat; --force handles leftover untracked
git worktree prune                     # clears entries whose dir is already gone
# then branches
git branch -D <branch> ...             # -D (not -d): -d refuses squash-merged branches
git push origin --delete <b1> <b2> ... # remote branches, one push, multiple refs
```

You cannot remove the worktree you are currently inside — hand the user that
one command. Removing it anyway breaks your shell: see [Also covers](#also-covers).

## Verification

```bash
git worktree list          # only the intended survivors
git branch -a              # keepers + trunk + protected open-PR branches
git fsck --connectivity-only --no-progress   # no corruption
```
Confirm protected items survived (the branch the user named, `main`, every
open-PR branch).

## Example

Session result: **27→5 worktrees, 79→11 local branches, 39→6 remote branches.**
Mid-run, `git merge-base --is-ancestor` flagged 32 of 33 remote branches as
"NOT MERGED" — alarming until recognised as the squash-merge artefact. Re-gating
on `gh pr list --state all` showed 21 MERGED + 5 CLOSED + 7 no-PR: all genuinely
stale. Every deleted SHA was recorded on a `salvage/worktree-cleanup-*` branch.

## Notes

- **Removing a worktree ≠ deleting a branch.** `git worktree remove` leaves the
  branch and all commits intact. The only loss surface is untracked files.
- **`git branch -d` vs `-D`:** `-d` refuses branches it thinks are unmerged
  (i.e. all squash-merged ones). Use `-D` *after* you have independently
  verified safety via step 2/3 — never as a shortcut to skip verification.
- **The cheapest independent verification is a TREE comparison, and it needs
  no API call.** `-d`'s refusal is right about the graph and wrong about the
  content: the squash commit is not a descendant of the branch, so the
  ancestry test fails even though every byte landed. The tree settles it —

  ```bash
  git diff --quiet <branch head> <the squash commit on main>   # exit 0 = identical
  ```

  Exit 0 means the landed tree is byte-identical to the branch tip, which is
  stronger than "the PR says merged": it proves *these* bytes are on `main`,
  not that something with this branch's name was merged. Measured on one
  branch, 2026-09-17: head `c0b54b49d` against squash commit `cbe5df614`,
  identical, so `-D` was safe. Find the squash commit with
  `gh pr view <n> --json mergeCommit` or by subject on `main`.
- **Read the refusal, not the tail.** `git branch -d <branch> | tail -1` shows
  only git's `hint: Disable this message with …` line — which is printed
  *because* it refused, and which reads exactly like a successful run. Same
  for any `2>&1 | tail -n` pipeline over a bulk delete: git's advice is the
  last thing on the stream and the error is above it. Read the exit status, or
  the whole output, and re-list the branches afterwards.
- **zsh word-splitting trap:** if your shell is zsh (the Claude Code Bash tool
  often is), `for b in $LIST` does NOT split a space-separated string — it
  iterates once over the whole blob. Wrap loops over string lists in
  `bash -c '...'`, or use zsh's `${=LIST}`. A silent off-by-everything bug.
- **Confirm before pushing remote deletions** — it is an outward action on a
  shared repo. Protect `main`, the default branch, and every open-PR branch.
- See also: `gh-pr-merge-worktree-checkout-trap` (merging when a sibling
  worktree holds the base branch), `git-recover-lost-branch` (post-hoc
  recovery), `verify-a-squash-merge-by-content-not-lineage` (other squash-merge
  effects).

## References

- `git worktree` docs — https://git-scm.com/docs/git-worktree
- `git branch --merged` / `--is-ancestor` only detect ancestor merges, not
  squash or rebase merges — https://git-scm.com/docs/git-merge-base

## Related skills in this toolkit

Most are hidden from the skill list (`disable-model-invocation: true`), so the Skill tool
refuses them: open the file with Read when one matches what you are looking at.

- [`pr-hijack-via-stale-worktree-branch-ref`](../pr-hijack-via-stale-worktree-branch-ref/SKILL.md) — a force push from a long-lived worktree replaced another session's branch and its open PR
- [`deploy-from-stale-worktree-silent-rollback`](../deploy-from-stale-worktree-silent-rollback/SKILL.md) — a deploy built from a stale worktree silently rolled back recently merged fixes in production
- [`check-a-stale-branch-is-not-undoing-newer-main-work`](../check-a-stale-branch-is-not-undoing-newer-main-work/SKILL.md) — a docs-only follow-up PR ships the parent feature's code because the branch was cut from the wrong place
- [`poll-loop-treats-an-unreadable-status-as-finished`](../poll-loop-treats-an-unreadable-status-as-finished/SKILL.md) — before removing a worktree you check whether its owning session is still alive, and a process search can match a shell that only mentions the words

## Before you delete a duplicate clone or worktree

`git worktree remove` deletes ignored files without asking, and an ignored output folder can be the
only copy of a result. Check all four: `git -C <dir> status --short --ignored`,
`git -C <dir> stash list`, `git -C <dir> log --oneline origin/main..HEAD` and
`git -C <dir> branch --no-merged origin/main`. After squash merges the last two also list work that
did land, so confirm by content.

## Also covers

Also covers: shell-pinned-to-deleted-worktree-cwd-blocks-git.

### Every command fails after a worktree was removed

Your shell was standing in a folder that no longer exists: you removed the worktree, or the harness
cleaned it up after the merge. The end of the message says what to do.

- **`No such file or directory`** (`fatal: Unable to read current working directory: No such file or
  directory`): `cd <a folder that exists>` fixes it. Tested on macOS on 2026-12-24.
- **`Operation not permitted`** (`fatal: Unable to read current working directory: Operation not
  permitted`; in Python `PermissionError: [Errno 1] Operation not permitted`): seen once, in June 2026,
  in Claude Code on macOS. `pwd` printed the right folder after `cd`, and `git` in the same command still
  failed. `git -C`, making the folder again and switching the sandbox off did not help. Start a new
  shell: a new session, or a terminal the user opens. Try `cd` once, then stop trying.

Until then, Write and Edit still work, because they take full paths. Finish the files, and give the user
the exact git commands. Whatever was pushed or merged before is safe.

To avoid it, finish the git work of a worktree before its branch is merged and deleted, and run the
removal from the main checkout.
