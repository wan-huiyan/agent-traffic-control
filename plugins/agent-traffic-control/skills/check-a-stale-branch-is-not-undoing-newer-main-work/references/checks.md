# The checks in detail

## Two dots, three dots

`git diff origin/main..branch` compares two tips, so all that `main` gained since you branched looks like
your deletion. `git diff origin/main...branch` starts where the branch began and shows what the branch
itself does, which is what a merge applies. Three dots do show real deletions.

Three dots against an old `main` still show too much. In a repository with several worktrees the local `main`
is often far behind: one commit of 6 files showed as 92 files that way. Fetch, and write `origin/main`. Do not
try to repair the local `main` from inside a worktree.

A reviewer who says that your pull request "also carries" a subsystem may have measured like this, or have
read whole files for context. To settle it:

```bash
# what your last commit changed
git show --stat HEAD
# how many commits the branch really has
git log origin/main..HEAD --oneline
# what GitHub will merge
gh pr diff <n> --name-only
```

If these agree and nothing is deleted, it was a false alarm: go on, without a rebase. The reviewer's findings on
your real lines still count. `MERGEABLE` and `CLEAN` mean only that there is no conflict, not that nothing is
lost.

## Are the files older than the parent?

If your branch differs from an old commit of `main` by fewer files than from its own parent, its files are
older than its parent:

```bash
for c in HEAD~1 <a few older commits of main>; do
  echo "$c: $(git diff --name-only "$c" HEAD | wc -l) files"
done
```

## Rows and values in a shared file

In a file that everybody edits (a tracker, a changelog, a page with figures) no file is deleted, the stat
looks like any large edit, and a validator passes with any set of rows. So:

- **Compare with `origin/main` as it is now,** not with the commit you started from. Against that one the
  branch always looks clean.
- **Compare the text of each row, not only its id.** A row can stay while its text goes back to an older
  version.
- **Search both trees for a value that exists only since the newer change:**
  `git show origin/main:<file> | grep -cF '<new value>'`, then the same with your branch. A search for a bare
  `50%` also matched "Target: >50%", so it said yes everywhere.
- **See the check fail once,** on a commit from before the newer change. A mistyped path also prints nothing,
  and a check that has only ever said "clean" may not be running.
- These commands read commits, not the file on disk. Commit before you check.

With two pull requests on one file: if `gh pr view <second> --json baseRefOid` is older than the first one's
`mergeCommit`, the second was made without the first. Check it.

## Is this local commit already on `main`?

You see `Your branch and 'origin/main' have diverged`, or a commit that you expected on `main` is in
`git log origin/main..<branch>`. A squash or a rebase gives the same change a new id. Ask this before any
`reset --hard`:

```bash
git switch --no-track -c probe/empty-pick origin/main && git cherry-pick <sha>
```

| After it | It means |
|---|---|
| a new commit with the expected change | missing from `main`: open a pull request for it |
| "The previous cherry-pick is now empty" | already on `main`. Run `git cherry-pick --abort` |
| a real conflict | not known: partly there, or a later commit in the same squash changed those lines again. Read the lines on `main`, then run `git cherry-pick --abort` |

Then `git switch - && git branch -D probe/empty-pick`. If the leftover is your local `main`,
`git branch -f main origin/main` puts it right, but it drops every commit that `git log origin/main..main`
lists, so check each one first. It works only while no worktree has `main` checked out.
