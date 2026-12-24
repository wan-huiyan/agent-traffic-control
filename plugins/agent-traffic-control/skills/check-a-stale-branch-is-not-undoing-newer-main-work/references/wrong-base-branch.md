# A pull request that carries somebody else's commits

Read this when a small "docs" or "chore" pull request also contains source files, when `git log origin/main..HEAD` shows commits you did not write for it, or when you are asked to push a branch another session named. The short version is in [../SKILL.md](../SKILL.md).

## What happened

`git checkout -b docs/handoff` starts from where you stand. If that is a feature branch, the new branch carries the feature's commits too. Squash-merging it lands the feature under a docs title, past its own review, and deploys it if a merge to main triggers a deploy. Title and description look harmless, so reviewers may wave it through. Only the file list shows it.

| You see | It is | Do |
|---|---|---|
| Source files in a docs pull request, and the feature's own pull request is still open | The feature's commits came along | Replant the branch (below) |
| The docs pull request is `CONFLICTING` and lists many files, and the feature was already squash-merged | The feature's old commits, whose content is on main under another sha | Start a clean branch (below) |
| You were told "push `<branch>` (`<sha>`) and open a pull request titled X", and there are commits under the tip that were never pushed | Work nobody reviewed, and your pull request would be the first to publish it | Stop and ask. It is not your branch to trim, and the peer may need those commits |

A message that names a head says nothing about what lies beneath it. Compare it with the file list before you push.

## The check

Before opening or merging any pull request that claims to be docs only:

```bash
git fetch origin main
git log origin/main..HEAD --oneline             # only commits you meant to ship
git diff --name-only origin/main...HEAD         # three dots: what the pull request proposes
files=$(gh pr diff <n> --name-only) && [ -n "$files" ] || echo "COULD NOT CHECK"
printf '%s\n' "$files" | grep -v '^docs/'       # anything printed is not docs
```

Do not use "the merge base equals `origin/main`" as the test. It is also true for a branch cut from a feature branch that is itself up to date.

## The fix

**The feature is not merged yet.** Take off everything the feature branch holds and put the rest on main:

```bash
git fetch origin <docs branch> && git log --oneline <docs branch>..origin/<docs branch>   # must be empty: pushes you do not have
bk="backup/<docs branch>-$(date +%Y%m%d-%H%M%S)"
git branch "$bk" <docs branch> && echo "backup: $bk" \
  && git rebase --onto origin/main <feature branch> <docs branch>
git log origin/main..HEAD --oneline             # all of your commits and no others; one missing? take it from the backup
git diff --name-only origin/main...HEAD
git merge-base --is-ancestor origin/<docs branch> "<backup name printed above>" \
  && git push --force-with-lease origin <docs branch>
```

The backup gets a new name each time you run this. No push means that the pull request has commits you lack, or that you named an old backup.

**The feature was already squash-merged.** A fresh branch is quicker. Pick the commits rather than copying whole files, which would undo newer edits on main:

```bash
git switch --no-track -c <docs branch>-clean origin/main \
  && git cherry-pick <each docs commit, oldest first> \
  && git push -u origin <docs branch>-clean \
  && gh pr close <n> --comment "Closing: this branch was cut from the feature's old tip. Reopening clean."
```

Then run the check again, and correct the pull request's description if it listed work that is no longer in it.

## Prevention

Name the base every time:

```bash
git checkout --no-track -b docs/handoff origin/main     # --no-track: otherwise a plain push may go to main
git worktree add --no-track -b docs/handoff /absolute/path/docs-handoff origin/main
```

## Example

A handoff pull request, briefed as "two files", held six: a 254-line rewrite of a route, a Dockerfile and 161 lines of tests came from the open feature branch it was cut from. Merging it would have deployed the feature before its planned live check. `git rebase --onto` took it back to two files in about 90 seconds.
