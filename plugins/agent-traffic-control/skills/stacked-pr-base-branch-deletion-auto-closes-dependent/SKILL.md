---
name: stacked-pr-base-branch-deletion-auto-closes-dependent
listing_tier: rich
description: |
  Merging with gh and deleting branches: did it merge, and what would the deletion close? Use before
  `gh pr merge`, before you delete a remote branch or the base of a stacked pull request, and when
  `gh pr merge` says 'main' is already used by worktree or tells you to add --auto. Also when a pull
  request shows CLOSED though nobody closed it and `gh pr reopen` fails, when an issue closed before
  the work was done ("closes #N", even "does not fix #N"), and to review a stack.
author: Claude Code
version: 2.1.0
date: 2026-12-27
symptom_area: pr
symptom: "A dependent pull request shows `CLOSED` after you deleted its base branch, and `gh pr reopen` fails."
first_step: "Look whether its head branch still exists, then open a new pull request from it against `main`."
---
# Did it merge, and is it safe to delete the branch?

Deleting a branch can close somebody's pull request, and merging can close somebody's issue. GitHub asks
nobody first. So read the state before you act, and give the deletion a step of its own.

## Did it merge?

Read the pull request, not the message or the exit code of `gh`:

```bash
gh pr view <n> --json state,mergedAt,autoMergeRequest
```

| You see | It means |
|---|---|
| `MERGED` | Done. If `gh` printed an error, only a step on your computer failed. Do not merge again, and revert nothing |
| `OPEN`, `autoMergeRequest` set | It merges by itself later. Wait |
| `OPEN`, `autoMergeRequest` null | Not merged, and nothing is planned: [when-gh-refuses.md](references/when-gh-refuses.md) |
| `CLOSED`, `mergedAt` null | Not merged. Often its branch was deleted: [bring it back](references/closed-by-a-deleted-branch.md) |

`fatal: 'main' is already used by worktree at ...` after `gh pr merge` comes from a `gh` before 2.99.0 with
`--delete-branch`. It usually had merged, and then could not switch your folder to `main`. Read the state. The remote branch is usually still there.

## Merge without `--delete-branch`

`gh pr merge <n> --squash`, and nothing more. What `--delete-branch` also does (read in the source of `gh` 2.102.0):

- It deletes the remote branch **without looking for open pull requests that are based on it**.
- It runs `git branch -D`. Commits that you never pushed lose their branch.
- Since 2.99.0, if another worktree holds the branch, it **removes that worktree**. Ignored files in it, such as `.env`,
  go without a word. Before that, it stopped halfway instead, and once it never switched `--auto` on.

**`--auto` waits only for required checks.** In a repository that requires none, it merges at once, also when tests
are red or still running. Look at `gh pr checks <n>` first.

## Delete the branch only through this check

The branch may go only if its pull request is merged, no open one is based on it, and nobody pushed to it since. This
program looks at all three and deletes nothing. If they hold, it prints the command that deletes:

```bash
python3 "${CLAUDE_SKILL_DIR}/../check-a-stale-branch-is-not-undoing-newer-main-work/scripts/landing_check.py" --before-delete <branch>
```

Exit status 1 means no, and 4 means that something could not be read. Do not delete on either. By hand, the merge, the
same check and the deletion:

```bash
gh pr merge <n> --squash
head=$(gh pr view <n> --json headRefOid -q .headRefOid)
test "$(gh api repos/<owner>/<repo>/pulls/<n> --jq .merged)" = "true" \
  && test "$(gh pr list --base <branch> --state open --json number -q length)" = "0" \
  && git push --force-with-lease="refs/heads/<branch>:$head" origin --delete refs/heads/<branch>
```

- **Never put a bare delete behind a merge.** If the merge fails ("Base branch was modified. Review and try the merge
  again"), the delete still runs and closes your own pull request, unmerged. A clean-up script must ask "is it merged?",
  not "does the branch exist?".
- `stale info` means that somebody pushed after the merge, or that the branch is already gone. Look:
  `git ls-remote --exit-code origin refs/heads/<branch>` ends with 0 if it is there, 2 if it is gone, and 128 if it
  could not look. `gh` can print "Deleted remote branch" without deleting: it does so if the pull request had been
  merged before.
- **Your own copy:** `git fetch origin refs/pull/<n>/head && git merge-base --is-ancestor <branch> FETCH_HEAD && git branch -D <branch>`
  keeps the branch if it has commits that the pull request never had.
- **Its worktree goes first,** because it holds the branch. But `git worktree remove` deletes ignored files such as
  `.env`, and drops commits made on a detached `HEAD`. Read
  [safe-bulk-worktree-branch-cleanup](../safe-bulk-worktree-branch-cleanup/SKILL.md) before you remove one.

## Another pull request is based on this branch

A stack: the upper pull request has the lower one's branch as its base. When the lower one reads `MERGED`, and **before**
you delete its branch, move every upper one to `main`:

```bash
gh pr list --base <lower branch> --state open
gh pr edit <upper> --base main && gh pr update-branch <upper>
```

- **Does the repository delete branches by itself after a merge?** Then there is no "before". Ask first with
  `gh repo view --json deleteBranchOnMerge`. If it says `true`, move the upper ones to `main` before you merge the lower
  one. (That case was not tried here.)
- **Do not count on GitHub to do it.** Its documentation says that it moves such pull requests when you delete the
  branch of a merged one. In May 2026 it closed them, twice: once after `gh pr merge --delete-branch`, once after a
  delete through the API. We have not tried it again since. A closed one could be neither reopened nor moved.
- `update-branch` merges `main` in. Until then, the upper one also shows the lower one's changes, because those were
  squashed. On a conflict, merge `origin/main` in its own folder.
- **Never merge the upper one into the old branch after the lower one has merged.** It would read `MERGED`, and `main`
  would never get it. While the lower one is still open, you can: then the lower one carries both, so review it as one.
- To review a stack, compare each one with **its own base**: [review-a-stack.md](references/review-a-stack.md).

## Closing words before an issue number

GitHub closes issue `#N` when a pull request or commit that says `closes #N` reaches the default branch. The words are
`close`, `closes`, `closed`, `fix`, `fixes`, `fixed`, `resolve`, `resolves` and `resolved`, in capitals too and with or
without a colon.

- **It reads the words, not the sentence.** "Does not close" before an issue number, in a commit message, closed that issue. So "does not fix #n"
  and "closes #n later" are no protection.
- **It does not look at the work.** A plan, a prompt or half of the work closes the issue just the same, and whoever comes
  next sees `CLOSED` and skips it.
- Put a closing word only in the pull request that does the whole work. Elsewhere write `#N` or "Part of #N".
- One word closes one issue: "Closes #4, #5" closes only 4. Write "Closes #4, closes #5".

Look before you merge, and read the text of the squash commit as well, because it can differ from the description:

```bash
gh pr view <n> --json title,body,commits -q '.title, .body, (.commits[] | .messageHeadline, .messageBody)' |
  grep -inE '\b(close[sd]?|fix(e[sd])?|resolve[sd]?):?[[:space:]]*([[:alnum:]_./-]*#|GH-|https?://[^[:space:]]*/issues/)[0-9]+'
```

It also finds `GH-5` and full links. GitHub's page on closing words does not say whether those close an issue.

Closed by mistake: `gh issue reopen <N> --comment "<which pull request closed it, and what is still to do>"`. How to find
what closed it: [closing-words.md](references/closing-words.md).

## More

- [when-gh-refuses.md](references/when-gh-refuses.md): "add the `--auto` flag", drafts, `--admin`, `--auto`, worktree errors
- [closed-by-a-deleted-branch.md](references/closed-by-a-deleted-branch.md): get a closed pull request back
- [review-a-stack.md](references/review-a-stack.md) and [closing-words.md](references/closing-words.md)

Also covers: gh-pr-merge-unstable-state-needs-auto-and-watch-branch-deletes, gh-pr-merge-worktree-checkout-trap,
gh-squash-merge-closes-only-one-issue, prep-pr-close-keyword-auto-closes-issue,
stacked-pr-review-per-base-diff-and-attach.
