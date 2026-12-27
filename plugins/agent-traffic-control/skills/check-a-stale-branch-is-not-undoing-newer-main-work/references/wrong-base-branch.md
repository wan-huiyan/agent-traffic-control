# A pull request that carries somebody else's commits

`git checkout -b docs/handoff` starts from where you stand. On a feature branch, the new branch carries the
feature's commits too. Squash-merging it lands the feature under a docs title, without its own review, and
**deploys it** if a merge to `main` starts a deploy. Title and description look harmless. Only the file list
shows it.

```bash
git fetch origin
# only commits you meant to ship
git log origin/main..HEAD --oneline
# only files you meant to ship
git diff --name-only origin/main...HEAD
```

Do not test "is the merge base equal to `origin/main`?". That is also true for a branch cut from a feature
branch that is up to date.

| You see | It is | Do |
|---|---|---|
| source files in a docs pull request, and the feature is still open | the feature's commits came along | [replant the branch](#the-feature-is-not-merged-yet) |
| a conflict and many files, and the feature was already squash-merged | its old commits, which are on `main` under another id | [start a clean branch](#the-feature-was-already-squash-merged) |
| you were told "push this branch at this commit", and there are more unpushed commits under it | work nobody has reviewed, and your pull request would be the first to publish it | Stop and ask. It is not your branch to trim, and its owner may need those commits |

## The feature is not merged yet

```bash
# must be empty: it lists pushes that you do not have
git fetch origin <docs branch> && git log --oneline <docs branch>..origin/<docs branch>
bk="backup/<docs branch>-$(date +%Y%m%d-%H%M%S)"
git branch "$bk" <docs branch> && echo "backup: $bk" \
  && git rebase --onto origin/main <feature branch> <docs branch>
# all of your commits and no others. One missing? Take it from the backup
git log --oneline origin/main..HEAD
git diff --name-only origin/main...HEAD
git merge-base --is-ancestor origin/<docs branch> "<backup name printed above>" \
  && git push --force-with-lease origin <docs branch>
```

The backup gets a new name each time. No push means that the pull request has commits you lack, or that you
named an old backup.

## The feature was already squash-merged

Pick the commits. Do not copy whole files, which would undo newer edits on `main`:

```bash
git switch --no-track -c <docs branch>-clean origin/main \
  && git cherry-pick <each docs commit, oldest first> \
  && git push -u origin <docs branch>-clean
```

Open the new pull request, and only then close the old one with a link to it. Check again, and correct the
description if it lists work that is no longer in it.

## So that it does not happen

Name the base every time. `--no-track` matters: without it, a plain push can go to `main`.

```bash
git switch --no-track -c docs/handoff origin/main
git worktree add --no-track -b docs/handoff <new folder> origin/main
```
