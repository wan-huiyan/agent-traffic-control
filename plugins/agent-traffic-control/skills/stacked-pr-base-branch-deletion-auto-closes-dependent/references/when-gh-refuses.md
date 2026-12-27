# `gh pr merge` refuses, or prints an error

## "Add the `--auto` flag" and "resolve the merge conflicts locally"

`gh pr merge` prints the same advice for several states, also when there is no conflict. Read the state, not the advice:

```bash
gh pr view <n> --json state,isDraft,mergeable,mergeStateStatus
gh pr checks <n>
```

| `mergeStateStatus` | It means | Do |
|---|---|---|
| `BLOCKED` | a required check or review is missing, running or failed | wait or fix it, or use `--auto` |
| `BEHIND` | the branch must take in `main` first | `gh pr update-branch <n>` |
| `DIRTY` | a real conflict | [pr-conflict-from-mid-flight-merges](../../pr-conflict-from-mid-flight-merges/SKILL.md) |
| `UNSTABLE` | no conflict, but a check that is not required is red or running | read that check first: `gh` merges at once here, with or without `--auto` |
| `CLEAN` | ready | merge |
| `UNKNOWN` | GitHub is still working it out, often after a push | ask again in a few seconds. Do not clean up yet |

- The state can change between the refusal and your next look.
- `Pull Request is still a draft`: ask its author whether the draft is a hold. Only if not, `gh pr ready <n>`.
- `Base branch was modified. Review and try the merge again.`: it is **not** merged. Wait, and merge again.

## Before you use `--auto`

- The repository must allow auto-merge.
- It waits only for **required** checks. `CLEAN`, `HAS_HOOKS` and `UNSTABLE` count as ready, so there it merges at once
  (read in the source of `gh` 2.63.2 and 2.102.0).
- Afterwards `gh pr view <n> --json state,autoMergeRequest` must show a request, or `MERGED`. In May 2026
  `gh pr merge <n> --auto --squash --delete-branch` failed in a worktree and had switched nothing on. Without
  `--delete-branch` it worked.
- A required check that never reports, for instance because a `paths` filter did not match, keeps it `BLOCKED` for ever.
  `gh pr checks <n>` shows which one.

## Going past the rules

`--admin` merges past missing reviews and red required checks. Use it only with the owner's yes for that merge. The API
does the same without saying so: with admin rights, a direct call skips the refusal that `gh` gives. So keep the first line:

```bash
test "$(gh pr view <number> --json mergeStateStatus -q .mergeStateStatus)" = "CLEAN" && \
gh api repos/<owner>/<repo>/pulls/<number>/merge --method PUT --field merge_method=squash
```

It touches nothing on your computer and deletes no branch.

## Errors that name a worktree

Git lets only one worktree hold a branch.

| Message | It means |
|---|---|
| `failed to run git: fatal: 'main' is already used by worktree at` | A `gh` before 2.99.0, with `--delete-branch`. It usually had merged, and then failed to switch to `main`, and left the remote branch. `gh pr checkout` can print it too |
| `cannot delete branch '<branch>' used by worktree at` | The same, one step later: the branch's own worktree must go first |
| `skipping local delete` | A `gh` since 2.99.0. It left your copy alone, but **goes on to delete the remote branch** |

The message of the newer `gh` suggests `git worktree remove ... && git branch -D ...`. Read
[safe-bulk-worktree-branch-cleanup](../../safe-bulk-worktree-branch-cleanup/SKILL.md) before you paste that: it deletes
ignored files such as `.env`. To read `main` without holding it, use `git worktree add --detach <new folder> origin/main`.
