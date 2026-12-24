# Variants, warnings and ways round it

Read this when the plain case does not match: a second error about the feature branch, `--auto` with pending checks, a stacked pull request, a ref you already deleted, or to avoid the error altogether. The short version is in [../SKILL.md](../SKILL.md).

## Problem

`gh pr merge --squash --delete-branch` (and similar commands) fail with:

```
failed to run git: fatal: 'main' is already used by worktree at '/path/to/another/worktree'
```

even when the user has every right to merge the PR. The error makes it look
like the merge failed, prompting the user to retry or panic.

**The merge actually succeeded on GitHub.** Only `gh`'s post-merge local
side-effect — switching the local working tree to `main` so it's "ready"
after the merge — failed because git refuses to check out a branch that's
already checked out in another worktree.

## Context / Trigger Conditions

You are in the right place if **all** of these are true:

- You ran `gh pr merge <number>` (any merge mode: `--squash` / `--merge` / `--rebase`).
- The exact error includes `fatal: 'main' is already used by worktree at`.
- The repo has multiple `git worktree` entries (run `git worktree list` to confirm).
- One of those worktrees is on `main` (or whichever branch the PR merged into).

The command's first action is the GitHub merge API call; the local checkout
is downstream of that. Failures in the local step do NOT roll back the merge.

## Solution

### Step 1: Verify the merge actually happened

```bash
gh pr view <number> --json state,mergedAt
# {“state”:“MERGED”,“mergedAt”:“YYYY-MM-DDTHH:MM:SSZ”}
```

If `state` is `MERGED`: the PR is merged. The error was a local cleanup
side-effect, not a merge failure. **You can stop here.** Optionally clean up
with the two gated blocks in [../SKILL.md](../SKILL.md#the-check): the worktree
first (it holds the branch), then the local branch, then the remote one, which
`--delete-branch` also failed to delete.

If `state` is `OPEN` or `CLOSED` (without merge): something else went wrong.
The worktree error is masking a real failure. Re-run the merge
after checking branch protection and required checks. `--admin` overrides them, so use it only
with the owner's yes for that merge.

### Step 1b (proactive alternative): Merge directly via GitHub API

If you already know `gh pr merge` will fail — because you're always in a
worktree where `main` is locked — skip `gh pr merge` entirely and call the
GitHub REST API directly. This avoids the error and the verify-after dance.
It also skips the check in which `gh` itself refuses a `BLOCKED` or `BEHIND`
pull request, so with admin rights it can merge past the rules, as `--admin`
does. Keep the first line:

```bash
test "$(gh pr view <number> --json mergeStateStatus -q .mergeStateStatus)" = "CLEAN" && \
gh api repos/<owner>/<repo>/pulls/<number>/merge \
  --method PUT \
  --field merge_method=squash \
  --field commit_title="your squash commit title" \
  --field commit_message="optional body"
```

Expected response on success:
```json
{"sha":"<merge-commit-sha>","merged":true,"message":"Pull Request successfully merged"}
```

`merge_method` accepts `squash`, `merge`, or `rebase`. The `commit_title` and
`commit_message` fields only apply to the `squash` method.

**Note**: this form does NOT delete the remote branch. Use the gated command in
[../SKILL.md](../SKILL.md#the-check) if needed, or rely on the repo's
auto-delete-head-branches setting.

### Step 2 (optional, prevent next time): Use a non-conflicting worktree

If you frequently hit this, you have two options:

**Option A — Don't keep a long-lived worktree on `main`.** When you need to
read main's files, use a worktree that holds no branch
(`git worktree add --detach <new folder> origin/main`) or just
`git fetch origin main` from the feature worktree without checking it out. This is the cleanest pattern.

**Option B — Run `gh` from the worktree that already has `main` checked out.**
That worktree's `git` is the one `gh` will succeed in checking out into.

**Option C — Use `gh api PUT` directly** (Step 1b above) instead of `gh pr
merge` whenever you're in a long-lived worktree session. It has no local
checkout side-effect. Still read `state` afterwards: the first line does
nothing unless the pull request reads `CLEAN`.

Most users won't bother with prevention — the post-failure `gh pr view`
verification is two seconds and the merge already worked.

## Verification

```bash
gh pr view <number> --json state,mergedAt,mergeCommit
```

Expected after a "failed" merge that actually succeeded:

```json
{
  "state": "MERGED",
  "mergedAt": "2026-04-27T15:04:53Z",
  "mergeCommit": {"oid": "a4bd3004..."}
}
```

The presence of `mergedAt` and `mergeCommit.oid` confirms the merge landed.

## Example

**Symptom (real-world, S109a 2026-04-27):**

```
$ gh pr merge 122 --squash --delete-branch
failed to run git: fatal: 'main' is already used by worktree at '/Users/<user>/Documents/the-project-repo/.claude/worktrees/compassionate-ishizaka-b7e3b7'
```

I had ~40 worktrees in `.claude/worktrees/` from previous parallel sessions,
one of which was on `main`. `gh` tried `git checkout main` after the merge,
git refused.

```
$ gh pr view 122 --json state,mergedAt
{"mergedAt":"2026-04-27T15:04:53Z","state":"MERGED"}
```

**Resolution:** the merge had succeeded; the error was just gh's local
cleanup choking. Same trap fired again 10 minutes later on PR #123 — same
root cause (the same long-lived worktree was still on main).

## Notes

- The branch switch belongs to `--delete-branch`: without it, `gh pr merge` does no
  local branch step (read in the source of `gh` 2.63.2). In that version a failed local
  step also means the remote branch is never deleted, so delete the remote branch
  afterwards with the gated command in [../SKILL.md](../SKILL.md#the-check).
- **WARNING — stacked-PR consequence of the API delete workaround:** if the
  branch you are deleting is the `base` of an open dependent stacked PR
  (PR2 was opened with `--base <PR1-branch>` instead of `--base main`),
  using `gh api -X DELETE` on the ref will silently auto-close the dependent
  PR and the close is **not reversible** — `gh pr reopen` and `gh pr edit
  --base main` both fail because the base no longer exists. See
  [`stacked-pr-base-branch-deletion-auto-closes-dependent`](../../stacked-pr-base-branch-deletion-auto-closes-dependent/SKILL.md)
  for the recovery (open a fresh PR) and the prevention pattern (retarget
  the dependent PR to `main` BEFORE deleting the base branch, OR, while the
  lower PR is still open, merge the dependent one into it first).
- **WARNING — never run the API ref-delete after a merge that ERRORED (S233b
  2026-06-03):** deleting the remote branch is
  ONLY safe once the merge is *confirmed landed*. If the `gh pr merge` returned
  a transient GraphQL error — e.g. **"Base branch was modified. Review and try
  the merge again."** (common right after you push a follow-up commit and
  GitHub is mid-recompute) — the PR is **still OPEN and UNMERGED**. Deleting its
  **head** ref at that point auto-closes the PR **unmerged** (and the branch is
  gone, so a naive `gh pr reopen` fails until you re-push the branch). This is
  the same auto-close mechanism as the stacked-PR warning above, but applied to
  the PR's *own* head, not a dependent's base. **Do not bundle the ref-delete in
  the same command block as the merge** — that's how it runs unconditionally
  after a failed merge. Gate it, as in [../SKILL.md](../SKILL.md#the-check).

  Recovery if you already deleted the head of an unmerged PR: `git push -u
  origin <branch>` (re-creates the ref from your still-intact local commits) →
  `gh pr reopen <n>` → `gh pr merge <n> --squash` (no `--delete-branch`) →
  verify `mergedAt` → THEN delete the ref. Nothing is lost as long as the local
  branch still holds the commits.
- Same trap applies to `gh pr checkout <number>` if the target branch is
  already checked out elsewhere.
- **Sequential-error variant (S8 2026-05-26):** if you
  recognise the trap and re-run from the main-repo worktree, you can hit a
  SECOND error on the same merge:
  ```
  failed to delete local branch <feature-branch>: failed to run git: error:
  cannot delete branch '<feature-branch>' used by worktree at '<feature-worktree>'
  ```
  The PR is already merged at this point (gh's "already merged" message
  precedes the error). The local cleanup is failing because the FEATURE
  worktree still has the feature branch checked out. Recovery order
  matters — clean up in this sequence from the main-repo worktree:
  ```bash
  git fetch origin
  # sync main locally
  git pull --ff-only
  wt="../<feature-worktree>"
  [ -z "$(git -C "$wt" log --oneline HEAD --not --branches --tags --remotes 2>&1)" ] && git worktree remove "$wt" \
    || echo "KEPT $wt: commits on no branch, unsaved files, or not readable"
  # the branch is kept if it has commits the PR never had
  git fetch origin refs/pull/<n>/head \
    && git merge-base --is-ancestor <feature-branch> FETCH_HEAD \
    && git branch -D <feature-branch>
  ```
  `git worktree remove` also deletes ignored files such as `.env`, without asking.
  Look at `git -C "$wt" status --short --ignored` first and copy out what you need.
  If you swap steps 3 and 4, the branch-delete fails for the same reason
  the second error fired. The first error ("'main' is already used by
  worktree") and this second error ("cannot delete branch ... used by
  worktree") are symmetric instances of the same one-checkout-per-branch
  invariant — first applied to `main`, then applied to the feature branch.
- The misleading part is that gh's exit code is non-zero, which makes
  scripts treat the merge as failed and may trigger retries or rollbacks
  that aren't needed.
- `git worktree list` is the diagnostic — find the worktree on `main` and
  decide whether to keep it.
- **`--auto --delete-branch` enable-time variant (v1.3, S19 2026-05-27):**
  the v1.0-1.2 variants all describe a POST-merge cleanup failure where
  the GitHub merge already succeeded. There is a sibling PRE-merge
  variant when checks are still pending:
  ```
  $ gh pr merge 88 --auto --squash --delete-branch
  failed to run git: fatal: 'main' is already used by worktree at '...'
  ```
  This time the local `--delete-branch` cleanup attempt fires BEFORE the
  auto-merge intent is registered server-side. `gh pr view N --json
  autoMergeRequest` returns `null` (no auto-merge enabled) AND the PR
  isn't merged. Workaround: re-run without `--delete-branch`:
  ```bash
  gh pr merge 88 --auto --squash
  # then verify
  gh pr view 88 --json autoMergeRequest,state
  ```
  (Seen in May 2026. The source of `gh` 2.63.2 skips the local step when auto-merge is on, so a newer
  `gh` may not do this.) Auto-merge enables; when checks pass the PR merges. Once `state` reads
  `MERGED`, and not before, delete the worktree and branches with the gated
  blocks in [../SKILL.md](../SKILL.md#the-check).
  Diagnostic difference from v1.0-1.2: with the post-merge variant,
  `gh pr view N --json state` returns `MERGED`. With this enable-time
  variant, `state` is still `OPEN` AND `autoMergeRequest` is `null`.
  Always check BOTH fields before concluding the PR is done.

## v1.5.0 variant — the REMOTE ref survives too, and stale SHAs keep resolving (2026-07-10)

When the post-merge local checkout fails, `--delete-branch`'s **remote** deletion can also be
skipped — `git ls-remote origin <branch>` still shows the ref even though the PR reports MERGED.
Two downstream consequences observed:

1. **Docs cite SHAs that will die later.** Pre-squash commits on the surviving remote branch
   still resolve, so a handoff/PR-body written right after the merge can cite `<sha>` "on main"
   when it is NOT an ancestor of main — it only resolves via the leftover branch and goes dead
   the moment someone prunes. Annotate such SHAs ("pre-squash branch commit, not on main") or
   cite the PR number instead.
2. **Cleanup:** delete the remote ref with the gated command in [../SKILL.md](../SKILL.md#the-check)
   and verify:
   ```bash
   # 2 = gone, 0 = still there, 128 = could not check
   git ls-remote --exit-code origin refs/heads/<branch>; echo $?
   ```

After ANY `gh pr merge --delete-branch` that printed the worktree error, check the remote ref —
don't assume only the local checkout failed.

## Restore a deleted branch

The pull request reads `CLOSED`, `mergedAt` is null and its own branch is gone: it was deleted before
the merge happened. With the commits still in a local branch, `git push -u origin <branch>` and
`gh pr reopen <n>`. Without a local copy, GitHub still has them:

```bash
SHA=$(gh pr view <n> --json headRefOid -q .headRefOid)
git fetch origin refs/pull/<n>/head
# the same commit id, so the pull request links to it again
git push origin "${SHA:?no commit id}:refs/heads/<branch>"
gh pr reopen <n>
# the push may start the checks again
gh pr checks <n> --watch && gh pr merge <n> --squash
```

Write `${SHA:?...}` with the braces. An empty `$SHA` would turn the push into a delete, and zsh reads
the `:r` in `$SHA:refs` as a modifier. If it was a draft, ask whether that was a hold before you run
`gh pr ready <n>` and merge.

If the **base** branch of a stacked pull request was deleted instead, it cannot be reopened: see
[`stacked-pr-base-branch-deletion-auto-closes-dependent`](../../stacked-pr-base-branch-deletion-auto-closes-dependent/SKILL.md).

This has happened with a draft: the merge was refused, but the clean-up script asked "does the branch
exist?" and deleted it. Ask "is it merged?" instead, as in the gated command in
[../SKILL.md](../SKILL.md).

## Before you use `--auto`

- It needs "Allow auto-merge" in the repository settings.
- It waits only for **required** checks. In the source of `gh` (`pkg/cmd/pr/merge/merge.go`, read on
  2026-12-24) `CLEAN`, `HAS_HOOKS` and `UNSTABLE` count as ready, so `--auto` merges at once there. In
  a repo with no required checks that can merge a pull request whose tests are red or still running.
- After it, `gh pr view <n> --json state,autoMergeRequest` shows `OPEN` with a request set, or `MERGED`.
- A required check that never reports (a workflow with a `paths` filter that did not match) keeps the
  pull request `BLOCKED` for ever. `gh pr checks <n>` shows which one.

## References

- `git worktree` docs: [`git-worktree(1)`](https://git-scm.com/docs/git-worktree) — explains the
  one-checkout-per-branch invariant that produces this error.
- `gh pr merge` source: [github.com/cli/cli](https://github.com/cli/cli) — the local checkout
  step is wrapped around the GitHub API merge call; failures in the wrapper
  do not roll back the API call.
