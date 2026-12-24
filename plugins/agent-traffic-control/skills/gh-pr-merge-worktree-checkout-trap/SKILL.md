---
name: gh-pr-merge-worktree-checkout-trap
description: |
  Diagnose and bypass `gh pr merge --squash --delete-branch` failing with
  "failed to run git: fatal: 'main' is already used by worktree at ..." when
  another git worktree has main checked out. Use when: (1) you run gh pr merge
  and see this exact error, (2) you have multiple worktrees in the repo (e.g.
  `.claude/worktrees/*`), (3) the error appears even though the GitHub merge
  itself looks fine. The merge SUCCEEDED on GitHub — only gh's local-side
  effect (post-merge `git checkout main`) failed. Verify via
  `gh pr view N --json state,mergedAt`; if state=MERGED, you're done. This
  also applies to `gh pr checkout` and any other `gh` subcommand that tries
  to touch the local main branch while another worktree has it claimed.
  v1.2.0 (2026-05-26) adds the sequential-error variant: if you re-run from
  the main-repo worktree after the first error, you can then hit "cannot
  delete branch <feature-branch> used by worktree at <feature-worktree>" —
  same one-checkout-per-branch invariant, this time applied to the feature
  branch. Cleanup order: `git worktree remove` BEFORE `git branch -D`.
  v1.3.0 (2026-05-27) adds the `--auto --delete-branch` enable-time
  variant: when checks are still pending, `gh pr merge N --auto --squash
  --delete-branch` fails locally (same "main is already used by worktree"
  message) BEFORE the auto-merge intent is registered server-side —
  `gh pr view N --json autoMergeRequest` returns null. Workaround: drop
  `--delete-branch` (`gh pr merge N --auto --squash`), then
  clean up with the gated block in "The check" after the merge lands. The post-merge
  variant in v1.0-1.2 succeeds the merge first then chokes on cleanup;
  this v1.3 variant chokes BEFORE the server-side enable, so verifying
  with `--json autoMergeRequest` (not just `state`) is required.
  v1.7.0 (2026-12-24) adds three refusals that are not about worktrees: "add
  the `--auto` flag" with conflict advice when there is no conflict, a draft,
  and a pull request that closed because its branch was deleted too early.
author: Claude Code
version: 1.7.0
date: 2026-12-24
disable-model-invocation: true
symptom_area: pr
symptom: "`fatal: 'main' is already used by worktree at` after `gh pr merge`."
first_step: "Run `gh pr view <N> --json state,mergedAt`. The merge usually succeeded; only the local checkout failed."
---

# `gh pr merge` Worktree-on-Main Checkout Trap

## When to use

`gh pr merge` (`--squash`, `--merge` or `--rebase`, often with `--delete-branch`) fails with
`fatal: 'main' is already used by worktree at '...'`, and `git worktree list` shows another worktree
on that branch. Also `gh pr checkout` and other `gh` commands that need a branch another worktree
holds, and a second error, `cannot delete branch <feature-branch> used by worktree at`.

## The rule

The error comes from `gh`'s local git step, not from GitHub. Usually the merge already happened.
Read the PR before retrying or cleaning up, and never delete the branch until it reads merged.

## The check

```bash
gh pr view <number> --json state,mergedAt,autoMergeRequest
```

| You see | It means |
|---|---|
| `state` is `MERGED` | Done. Only the local step failed. |
| `OPEN`, `autoMergeRequest` set | Auto-merge is on; wait. |
| `OPEN`, `autoMergeRequest` null, after `--auto --delete-branch` | Nothing was registered. Run `gh pr merge <n> --auto --squash` without `--delete-branch`, after reading [Before you use `--auto`](references/variants.md#before-you-use---auto). |
| not merged otherwise | A real failure: check branch protection and required checks. `--admin` overrides them, so only with the owner's yes. |

After `MERGED`, clean up in this order (the worktree holds the branch, so it goes first):

```bash
wt=".claude/worktrees/<your-feature-worktree>"
[ -z "$(git -C "$wt" log --oneline HEAD --not --branches --tags --remotes 2>&1)" ] && git worktree remove "$wt" \
  || echo "KEPT $wt: commits on no branch, unsaved files, or not readable"
# the branch is kept if it has commits the PR never had
git fetch origin refs/pull/<n>/head \
  && git merge-base --is-ancestor <feature-branch> FETCH_HEAD \
  && git branch -D <feature-branch>
# the remote branch often survives the error
git ls-remote origin refs/heads/<branch>
```

The first check matters for a worktree on a detached HEAD: its commits are on no branch, and removing it
loses them without a message. Put a branch on them first. `git worktree remove` refuses while the worktree holds uncommitted or untracked files. Save those; do
not add `--force`. It does delete ignored files such as `.env`, so copy out any you need. If the branch
is kept, `git log FETCH_HEAD..<feature-branch>` shows what never reached the PR.

Deleting the remote branch has three traps. If an open stacked PR uses it as its base, that PR closes
and cannot be reopened: retarget it to `main` first. If the merge did not happen, deleting closes
your own PR unmerged. If somebody pushed after the merge, their commits go too. So never put the
delete in the same command block as the merge without a gate:

```bash
# NO --delete-branch: it half-runs on error
gh pr merge <n> --squash
head=$(gh pr view <n> --json headRefOid -q .headRefOid)
# deletes only if it is merged, no open PR is based on it, and nobody pushed since
test "$(gh api repos/<owner>/<repo>/pulls/<n> --jq .merged)" = "true" \
  && test "$(gh pr list --base <branch> --state open --json number -q length)" = "0" \
  && git push --force-with-lease="<branch>:$head" origin --delete <branch>
```

To avoid the error altogether, leave out `--delete-branch`: `gh` then does no local branch step (read
in the source of `gh` 2.63.2).

## Example

`gh pr merge 122 --squash --delete-branch` printed the error from a repo with about 40 worktrees,
one of them on `main`. `gh pr view 122 --json state,mergedAt` showed `MERGED`. Nothing to redo.

## Read more

- [references/variants.md](references/variants.md): when the plain case does not match (the second
  error, `--auto` with pending checks, a branch already deleted from an unmerged PR, commit ids that
  only resolve through the leftover branch), or to stop hitting this.

## Also covers

Also covers: gh-pr-merge-unstable-state-needs-auto-and-watch-branch-deletes.

### `gh pr merge` refuses, and no worktree is named

`gh pr merge` says to add the `--auto` flag and "Run the following to resolve the merge conflicts
locally", although you just pushed a clean resolution. `gh` prints the same two lines for three
different states, so read the state, not the advice:

```bash
gh pr view <n> --json state,isDraft,mergeable,mergeStateStatus
gh pr checks <n>
```

| `mergeStateStatus` | It means | Do |
|---|---|---|
| `BLOCKED` | a required check or review is missing, pending or failed | wait or fix it; `gh pr merge <n> --squash --auto` merges when the rules are met |
| `BEHIND` | the branch must be brought up to date first | update it, or `--auto` |
| `DIRTY` | a real conflict | resolve it |
| `UNSTABLE` | no conflict, but a check that is not required is pending or red | read that check first: `gh` merges at once here, with or without `--auto` |
| `CLEAN` | ready | merge |
| `UNKNOWN` | GitHub is still computing, usually after a push | ask again in a few seconds |

- `Pull Request is still a draft`: ask its author whether the draft is a hold. If not, `gh pr ready <n>`, then merge.
- The state can change between the refusal and your next look.
- A pull request that shows `CLOSED` with `mergedAt` null lost its branch before the merge. It can be
  recovered, even without a local copy: [references/variants.md](references/variants.md#restore-a-deleted-branch).
