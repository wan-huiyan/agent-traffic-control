---
name: safe-bulk-worktree-branch-cleanup
listing_tier: rich
description: |
  Bulk delete accumulated git worktrees and branches without losing anything — "this repo is messy
  with worktrees", "too many branches", "tidy it up but keep X". Use when `git worktree list` or
  `git branch -a` prints dozens of stale entries. The trap: `git branch --merged` and `git
  merge-base --is-ancestor` report a squash merged branch as NOT merged, so they call almost
  everything unmerged and you stop, or delete believing you are losing work. Compare each
  tip with the commit its pull request merged instead. Saves uncommitted work, makes backup refs.
  Not for one branch that will not merge.
author: Claude Code
version: 1.2.1
date: 2026-12-26
symptom_area: wt
symptom: "Dozens of old worktrees and branches, and `git branch --merged` calls squash-merged ones unmerged."
first_step: "Compare each branch tip with the commit its pull request merged, and commit what is unsaved before removing a worktree."
---
# Safe Bulk Worktree & Branch Cleanup

## Problem

A repo accumulates dozens of git worktrees and branches, and the user wants them
cleaned up "without losing progress." Bulk-deleting is risky in two ways:

1. **Ancestry tests lie about squash-merged branches.** `git branch --merged`
   and `git merge-base --is-ancestor` only detect merge-commit / fast-forward
   merges. A squash merge creates a *new* commit on the trunk — the original
   branch tip is never an ancestor. In a squash-merge repo (PR titles ending
   `(#NN)`), these tools flag *almost every* merged branch as "NOT merged."
2. **Removing a worktree can delete work.** Plain `git worktree remove` refuses
   when files are modified or untracked, and `--force` throws both away. Even
   the plain command deletes ignored files, and drops the only pointer to
   commits made on a detached `HEAD`.

## Context / Trigger Conditions

- User: "this repo is messy with all the worktrees", "clean up the branches",
  "review the rest and help me clean up without losing progress".
- `git worktree list` or `git branch -a` shows dozens of stale entries.
- A bulk branch/worktree deletion where the user named something to keep.

## Solution

### 1. Inventory (read-only)

```bash
# prune only after step 5: it can drop the last copy
git fetch --all --no-prune
# prunable = directory gone
git worktree list
git branch -a --sort=-committerdate
# per-worktree check for files that are in no commit, ignored ones count:
git worktree list --porcelain | sed -n 's/^worktree //p' | while IFS= read -r w; do
  [ -d "$w" ] || { echo "MISSING (prunable) :: $w"; continue; }
  s=$(git -C "$w" status --porcelain --ignored) || { echo "CANNOT READ :: $w"; continue; }
  echo "$(printf '%s' "$s" | grep -c .) not committed :: $w"
done
```

### 2. Classify each branch — the verify-before-delete gate

**Never delete the head or base branch of an OPEN pull request**, whatever the checks
below say: that can close it. For the rest, check the local branch and its remote copy
separately, because their tips can differ. A tip is **safe to delete** if ANY holds:
- **Merged into the trunk**: `git merge-base --is-ancestor <sha> origin/<trunk>` exits 0.
- **On a remote branch you are keeping**: `git branch -r --contains <sha>` lists one that
  `git ls-remote --heads origin` still shows. A remote copy you also delete does not count.
- **Its pull request was merged into the trunk, with nothing added since**: see step 3.

If NONE holds, the work may exist nowhere else → **keep it** (or push it first).

### 3. Resolve squash merges via PR state — NOT ancestry

Map every branch to its PR. If you get as many rows as the limit, raise it:

```bash
gh pr list --state all --limit 1000 --json number,headRefName,headRefOid,baseRefName,state
# for a MERGED one: commits the merge did not take
git log --oneline <headRefOid>..<sha>
```

- PR **MERGED** into the trunk → safe only if that `git log` succeeds and prints nothing.
  `Invalid revision range` = the merged commit is not here: `git fetch origin pull/<n>/head`.
- PR **MERGED** into another branch → keep, until you have found the content on the trunk.
- PR **CLOSED** (unmerged) → ask the user. GitHub closes a live one if its base is deleted.
- PR **OPEN** → **keep** its branch (`headRefName`) and its base (`baseRefName`).
- **No PR ever** → no merge trail; treat as unverified → keep, or confirm with user.

### 4. Salvage untracked files before removing worktrees

Leave alone any worktree a live session is using. In each one you intend to remove and
step 1 did not list as 0, read what is there and commit it on its own **salvage branch**:

```bash
git -C "<path>" status --short --ignored
# each ignored file worth keeping
git -C "<path>" add -f "<file>"
git -C "<path>" switch -c "salvage/<worktree name, without spaces>" && git -C "<path>" add -A &&
  git -C "<path>" commit -m "chore: salvage uncommitted worktree files"
```

In the first list, a line that starts with `!!` is an ignored file: removing the worktree deletes it, and `add -A`
skips it. Look inside `.claude/` too: it can hold settings or skills. If `git worktree list` shows another
worktree inside this one, leave this one alone: removing it deletes both. If git warns `adding
embedded git repository`, that folder was not saved: move it out, then add and commit again. Do
not push a salvage branch unread; it can hold secrets.

### 5. Write a SHA recovery manifest BEFORE deleting

A list of SHAs is not enough, because git deletes commits that nothing points to.
Point a ref at every branch, remote branch and worktree commit:

```bash
keep="refs/cleanup-backup/$(date +%Y-%m-%d-%H%M%S)"
git for-each-ref --format='%(objectname) %(refname:lstrip=1)' refs/heads refs/remotes |
  while read -r sha name; do git update-ref "$keep/$name" "$sha"; done
git worktree list --porcelain | sed -n 's/^HEAD //p' |
  while read -r sha; do git update-ref "$keep/worktrees/$sha" "$sha"; done
# read it: this is the manifest
git for-each-ref "$keep"
```

To restore: `git branch <name> <keep>/heads/<name>`, or for a remote branch `git push origin
<keep>/remotes/origin/<name>:refs/heads/<name>`. The refs live in this clone only: keep it.

### 6. Execute in order

```bash
# worktrees first. That frees their branches for deletion
# repeat for each one. Refused = go back to step 4, never --force
git worktree remove "<path>"
# only lists the entries whose folder is missing
git worktree prune -n -v
```

Leave a worktree that is locked or has submodules, and ask the user. Run `git worktree prune` only if
every folder listed is really gone; for a moved one, run `git worktree repair "<new path>"` first.

```bash
# then branches
# -D, not -d: the checks in step 2 decide, not git
git branch -D <branch> ...
# remote branches: refused if somebody pushed after you checked
git push --force-with-lease=<b1>:<sha> origin --delete <b1>
# safe now: step 5 kept every tip
git fetch --all --prune
```

`git branch -d` is no safety net. While the remote branch it tracks still holds the commits, it deletes
even a never-merged branch, with only a warning. Once that remote copy is gone, it refuses
squash-merged branches.

You cannot remove the worktree you are currently inside — hand the user that
one command. Removing it anyway breaks your shell: see [Also covers](#also-covers).

## Verification

```bash
# only the intended survivors
git worktree list
# keepers + trunk + protected open-PR branches
git branch -a
# no corruption
git fsck --connectivity-only --no-progress
```
Confirm that the branch the user named, `main` and every open-PR branch survived.

## Example

Session result: **27→5 worktrees, 79→11 local branches, 39→6 remote branches.**
`git merge-base --is-ancestor` flagged 32 of 33 remote branches as "NOT MERGED".
`gh pr list --state all` showed 21 MERGED + 5 CLOSED + 7 no-PR. Only the MERGED
ones can pass step 3 without asking the user.

## Notes

- **The cheapest check is a TREE comparison, and it needs no API call:**

  ```bash
  # exit 0 = identical
  git diff --quiet <branch head> <the squash commit on main> --
  ```

  Exit 0 means the landed tree is byte-identical to the branch tip, so `-D` is safe. Exit 1
  settles nothing (`main` may have had other changes by then): use step 3. Find the squash
  commit with `gh pr view <n> --json mergeCommit` or by subject on `main`.
- **Read the refusal, not the tail.** `git branch -d <branch> | tail -1` shows
  only a `hint:` line, printed *because* git refused. Read the whole output.
- **zsh word-splitting trap:** in zsh (the Claude Code Bash tool often is),
  `for b in $LIST` does NOT split a space-separated string; it runs once over the
  whole blob. Wrap such loops in `bash -c '...'`, or use zsh's `${=LIST}`.
- **Confirm with the user before pushing remote deletions**: others share that repo.
- See also: `gh-pr-merge-worktree-checkout-trap`, `verify-a-squash-merge-by-content-not-lineage`.

## References

- https://git-scm.com/docs/git-worktree and https://git-scm.com/docs/git-merge-base

## Related skills in this toolkit

- [`deploy-from-stale-worktree-silent-rollback`](../deploy-from-stale-worktree-silent-rollback/SKILL.md) — a deploy built from a stale worktree silently rolled back recently merged fixes in production
- [`check-a-stale-branch-is-not-undoing-newer-main-work`](../check-a-stale-branch-is-not-undoing-newer-main-work/SKILL.md) — a docs-only follow-up PR ships the parent feature's code because the branch was cut from the wrong place
- [`poll-loop-treats-an-unreadable-status-as-finished`](../poll-loop-treats-an-unreadable-status-as-finished/SKILL.md) — before removing a worktree you check whether its owning session is still alive, and a process search can match a shell that only mentions the words

## Before you delete a duplicate clone or worktree

`git worktree remove` deletes ignored files without asking, and an ignored output folder can be the
only copy of a result. Run `git -C "<dir>" fetch`, then check all five. The third and fourth also list
squash merged work, so confirm by content. The last: deleting a clone breaks every worktree made from it.

`git -C "<dir>" status --short --ignored`, `git -C "<dir>" stash list`,
`git -C "<dir>" log --oneline origin/main..HEAD`, `git -C "<dir>" branch --no-merged origin/main`,
`git -C "<dir>" worktree list`.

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
