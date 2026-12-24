---
name: pr-hijack-via-stale-worktree-branch-ref
description: |
  Recover another session's open PR after a FORCE push from a stale worktree replaced its
  branch with yours. Use when: (1) `git push` answered `rejected` with `(fetch first)` or
  `(non-fast-forward)` on a branch you thought was new, before you force anything, (2) `gh pr
  create` errors with `a pull request for branch "<branch>" into branch "main" already exists`
  pointing to a PR you didn't author, (3) `gh pr view N --json commits` on that PR shows YOUR
  commit instead of the one the title describes, (4) your worktree's session-start git status
  banner was stale (showed branch X but the branch was Y). Recovery requires `git push
  --force-with-lease`, a destructive op that needs the user's explicit authorization.
author: Claude Code
version: 1.0.0
date: 2026-05-12
disable-model-invocation: true
symptom_area: git
symptom: "`! [rejected]` with `(fetch first)` on a branch you thought was new, or another author's pull request now shows your commit."
first_step: "Do not force. Pick a new branch name; if already forced, ask the user before restoring the old commit."
---
> **Retired on 2026-12-24 (version 2.0.0):** git already rejects the plain push; only a force push does the damage. The plugin no longer installs this page.

# PR-Hijack via Stale Worktree Branch Ref

## Problem

In a long-lived git worktree (for example `.claude/worktrees/<name>/`), you create a local
branch with `git checkout -b X origin/main` although `X` already exists on the remote with an
open PR from an earlier session.

**A plain `git push -u origin X` does not overwrite it.** Git rejects the push:

```
 ! [rejected]        X -> X (fetch first)
error: failed to push some refs to '...'
```

(Tested with git 2.54.0 against a local bare remote. An earlier version of this page said the
plain push succeeds and reports `* [new branch]`; it does not.)

**The damage happens when that rejection is answered with a force push.** `git push --force`,
or `--force-with-lease` after a fetch, replaces the branch. Then:

- the remote branch points at your commit,
- the open PR on that branch lists your commit under the original title and description,
- the original commit is no longer on any remote branch,
- `gh pr create` fails with `a pull request for branch "X" into branch "main" already exists`.

If you have only seen the rejection, nothing is damaged: pick another branch name and push that.

## Context / Trigger Conditions

1. The worktree was used by an earlier session.
2. The session-start git status banner does not match `git status -sb` when you run it.
3. The earlier session opened a PR on a generically named branch (`feat/refactor-foo`).
4. You made a local branch with the same name, and a push was forced.

Confirm it:

```bash
gh pr view N --json title,commits   # your commit under someone else's title
git ls-remote origin <branch>       # the remote tip is your commit
```

## Solution

**Stop before doing anything else.** Recovery requires a destructive
force-push to a remote branch you don't own. Ask the user for explicit
authorization first.

### Step 1 — Locate the original SHA via reflog

```bash
git reflog --date=iso | grep -E "<branch-name>|<keyword-from-pr-title>" | head -10
```

The reflog entry will look like:

```
<orig-sha> HEAD@{<timestamp>}: commit: <ORIGINAL PR TITLE>
<base-sha> HEAD@{<timestamp>}: checkout: moving from <old> to <branch>
```

Verify the orphaned commit is still reachable:

```bash
git cat-file -t <orig-sha>   # should print "commit"
git log --oneline <orig-sha> -3
```

If the reflog is empty or doesn't contain the SHA, you may need to:
- `git fsck --unreachable` (orphan-walk)
- Pull the PR's HEAD via `gh pr view N --json headRefOid`

### Step 2 — Stash your work to a fresh branch FIRST

Critical ordering: create the rescue branch BEFORE resetting the current
branch. Otherwise you'll have nothing to push to a new branch.

```bash
git branch <new-branch-name> <YOUR-SHA>   # e.g., feat/<descriptive-new-name>
git branch -v | grep <descriptive>         # verify both branches exist
```

### Step 3 — Reset the hijacked branch back to the original SHA

```bash
git reset --hard <orig-sha>
git log --oneline -2   # confirm HEAD is now at the original commit
```

### Step 4 — Force-with-lease to restore PR #N

```bash
git push --force-with-lease=<branch>:<YOUR-SHA> origin <branch>
```

`--force-with-lease=<branch>:<YOUR-SHA>` says "only push if the remote
ref is currently exactly YOUR-SHA" — which it is, since you just pushed
it. This guards against clobbering anything a third party may have pushed
since.

After this, `gh pr view N --json commits` should show the original SHA
and the PR is fully restored.

### Step 5 — Push your work to the new branch

```bash
git checkout <new-branch-name>
git push -u origin <new-branch-name>
gh pr create --title "..." --body "..."
```

### Step 6 — Document the collision in the new PR

Cross-link to PR #N in the new PR's "branch history" or "notes for
reviewer" section. Mention the two PRs touch the same page/area but
different code paths. This avoids the reviewer wondering why two PRs on
sister branches exist.

## Verification

After recovery, verify all three sides:

```bash
# Local reflects truth
git log --oneline <original-branch>   # → original SHA on top
git log --oneline <new-branch>        # → your SHA on top

# Remote reflects truth
gh pr view N --json title,commits | python3 -m json.tool
# title and commits should describe ORIGINAL work

gh pr view <NEW-N> --json title,commits
# title and commits should describe YOUR work

# CI on both PRs should re-run automatically after the force-push
gh pr checks N
gh pr checks <NEW-N>
```

## Prevention

1. **A rejected push is the warning.** Run `gh pr list --head <branch>` and `git ls-remote
   origin <branch>` before doing anything else. Never answer it with `--force` on a branch you
   did not check.
2. **Check at session start:** `git status -sb && git log --oneline -3 && git ls-remote origin
   <branch-you-plan-to-create>`. If the branch exists upstream and you did not make it, pick a
   different name.
3. **Put the date or session id in branch names** (`feat/<YYYYMMDD>-foo`).

Do not trust the session-start git status banner; it can be out of date.

## Notes

- This is NOT the same as `check-a-stale-branch-is-not-undoing-newer-main-work`
  (that's about merging a stale PR clobbering main's progress). The trigger
  here is the OPPOSITE direction: your local clobbering the remote on push.
- It is also NOT the same as `gh-pr-merge-worktree-checkout-trap` (failed
  merge due to worktree-locks-main). Here the merge isn't involved; the
  collision happens at push time before any merge.
- Once force-with-lease restores PR #N, CI will re-run. If the original
  author's PR was already approved, the re-trigger will require re-approval
  (GitHub behavior). Warn the author.
- If the original branch had multiple commits and only some were captured
  in your reflog, the recovery is partial — pull `gh pr view N --json
  headRefOid` BEFORE resetting to capture the full upstream tip.
## Example

Real session (2026-05-12, the-project-repo repo, Opus 4.7):

1. Worktree `review-driver` was created from a session ~12:33Z that
   committed `e4796f17 Fix /drivers chevron: filter NULL raw_value rows`
   to `feat/drivers-headline-and-stripe-removal`, pushed, opened PR #761.
2. That session reverted the local branch ref to `origin/main` but left
   the remote branch + PR alone.
3. The next session entered the worktree, ran `/impeccable critique driver
   page`, decided to fix headline + side-stripes, did `git checkout -b
   feat/drivers-headline-and-stripe-removal origin/main` — collided
   with the upstream ref but git locally treated it as new.
4. Committed `5107c97f`; the remote branch ended up pointing at it. (The session's notes say
   the push reported `* [new branch]`. A plain push cannot do that to a branch that still
   exists, so how the ref was replaced is not known.)
5. `gh pr create` returned "a pull request for branch X already exists:
   #761". `gh pr view 761` showed PR #761's title was still the chevron
   fix, but the only commit listed was `5107c97f` (the hijacker).
6. Recovery: `git branch feat/drivers-headline-take 5107c97f` →
   `git reset --hard e4796f17` → `git push --force-with-lease=feat/
   drivers-headline-and-stripe-removal:5107c97f origin feat/
   drivers-headline-and-stripe-removal` → `git checkout feat/drivers-
   headline-take` → `git push -u origin feat/drivers-headline-take` →
   `gh pr create` → PR #762. Total recovery time: ~3 minutes once the
   hijack was diagnosed.

## References

- `git push --force-with-lease`:
  https://git-scm.com/docs/git-push#Documentation/git-push.txt---force-with-leaseltrefnamegt
- `gh-pr-merge-worktree-checkout-trap` (sister skill, different
  worktree-vs-gh failure mode)
