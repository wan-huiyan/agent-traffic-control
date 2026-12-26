# A pull request closed because a branch was deleted

`gh pr view <n> --json state,mergedAt,isDraft,baseRefName,headRefName` says `CLOSED`, `mergedAt` is null, and nobody closed
it. Which branch is gone?

```bash
# prints nothing for a branch that is gone
git ls-remote origin refs/heads/<head branch> refs/heads/<base branch>
```

## Its own branch is gone: put it back and reopen

This works, with all comments and reviews. GitHub keeps the last commit, so you need no copy of your own:

```bash
git fetch origin refs/pull/<n>/head && git push origin FETCH_HEAD:refs/heads/<branch>
gh pr reopen <n>
gh pr view <n> --json state,mergeable,mergeStateStatus
```

- Your local branch can be older or newer than that commit, so push `FETCH_HEAD`. If the push is refused, the branch exists
  again with other commits. Look at those first.
- GitHub also has a "Restore branch" button on the page of a closed pull request.
- If it was a draft, ask whether that was a hold before you make it ready.
- Merge when the checks are green, and only then delete the branch, through
  [the check](../SKILL.md#delete-the-branch-only-through-this-check).

## Its base branch is gone: open a new one

`gh pr reopen` says `Could not open the pull request`, and `gh pr edit --base main` says `Cannot change the base branch of a
closed pull request`. The work is safe if the head branch still exists. If that is gone too, restore it first with the
fetch and push above, but without the reopen.

```bash
gh pr create --base main --head <head branch> --title "<the same title>" --body-file <file with the old text>
gh pr update-branch <new>
gh pr diff <new>
```

- Write "Replaces #<old>" in the text, and link the old reviews. Comments do not move over.
- `update-branch` merges `main` in. Before that, the diff also shows what the lower pull request changed. Afterwards only
  this one's own work should be in it.

**Can the closed one be brought back after all?** Not known. GitHub's documentation does not say, and nobody here has tried to
put the base branch back first. If its reviews matter, it is worth one try, and it overwrites nothing:

```bash
git fetch origin refs/pull/<lower>/head && git push origin FETCH_HEAD:refs/heads/<base branch>
gh pr reopen <n> && gh pr edit <n> --base main
```
