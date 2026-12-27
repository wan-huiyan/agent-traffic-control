# When you do rebase

Merging `main` in is the normal way ([../SKILL.md](../SKILL.md#merge-main-in)). Rebase only when the project
asks for it, or when commits must leave the branch. A rebase writes new commits, so it needs a forced push, and
that push can delete what somebody else put on the pull request. Do it in this order.

## 1. Nothing on the pull request that you lack

```bash
git fetch origin main <your-branch>
# must be empty
git log --oneline HEAD..origin/<your-branch>
```

If it prints commits, somebody else pushed. Bring them in first. **After this fetch, `--force-with-lease` no
longer protects them:** it compares with what you last fetched, not with what you have looked at.

## 2. A backup branch, before every forced push

```bash
bk="backup/<your-branch>-$(date +%Y%m%d-%H%M%S)"; git branch "$bk" && echo "backup: $bk"
```

It keeps every commit you have now, and the push below checks against it. Make a new one each time: an old
backup does not hold today's commits.

## 3. Only if your folder has commits that the pull request does not need

A commit that you made or picked here may already be on `main` under another id. Compare the content, not the
message: [is this local commit already on `main`?](../../check-a-stale-branch-is-not-undoing-newer-main-work/references/checks.md#is-this-local-commit-already-on-main)
Go back to the pull request's own commit only when **every** extra commit is on `main`. If one is not, skip this step.

```bash
[ "$(git rev-parse "<backup name printed above>")" = "$(git rev-parse HEAD)" ] \
  && git reset --keep origin/<your-branch>
```

`--keep` stops if it would overwrite an uncommitted edit; `--hard` would throw it away. It does not protect an
ignored file that the other commit tracks, or a staged version of a file that you edited again. Look at
`git status --short --ignored` first, and copy or commit those.

## 4. Rebase and push

```bash
git rebase origin/main
# all of your commits and no others
git log origin/main..HEAD --oneline
# never a plain --force
git merge-base --is-ancestor origin/<your-branch> "<backup name printed above>" \
  && git push --force-with-lease origin <your-branch>
```

- **Nothing was pushed?** The pull request has commits that you lack, or you named an old backup.
  `git log "<backup name>..origin/<your-branch>"` shows which.
- `skipped previously applied commit` and `dropping ... patch contents already upstream` are fine: that change
  is on `main`. Do not add `--reapply-cherry-picks` unless you have checked that the two differ.
- A squash of several commits is not recognised like that. If a later commit changed the same lines, the rebase
  conflicts although everything is on `main`. Then merge instead, or see
  [control-tower, lesson 24](../../control-tower/references/landing.md#lesson-24).
- Many more commits than you expect ("Rebasing 1/14")? Wrong branch, or somebody else's commits. Run
  `git rebase --abort`, and look.
- `--ours` is `main` here, and `--theirs` is your own commit.
- For a count, write `PENDING-REMEASURE`, finish the whole rebase, and only then measure.

## The rebase went wrong: start again from `main`

The first command lists your commits. Note the ids that you want to keep.

```bash
git log --oneline origin/main..<branch>
bk="backup/<branch>-$(date +%Y%m%d-%H%M%S)"
git rebase --abort && git branch "$bk" <branch> && echo "backup: $bk" \
  && git reset --keep origin/main \
  && git cherry-pick <your commits, oldest first>
```

The chain stops at the first command that fails, so a rebase that was not aborted never reaches the reset. If you
had already aborted it, leave out `git rebase --abort &&`. The warning about `--keep` in step 3 holds here too.
Then push as in step 4.
