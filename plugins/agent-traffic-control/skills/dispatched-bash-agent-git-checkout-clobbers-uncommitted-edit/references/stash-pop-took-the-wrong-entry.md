# `git stash pop` took an entry that is not yours

Short version in [../SKILL.md](../SKILL.md). Checked with git in a scratch repo on 2026-12-24: a clean
`git stash` exits 0 and saves nothing, a worktree can pop an entry made in another worktree, and the
recovery below restores the entry.

## Which of two cases

- **The pop met conflicts.** Git prints `The stash entry is kept in case you need it again.` Nothing
  is lost.
- **The pop was clean.** Git prints `Dropped refs/stash@{0} (<40-character id>)`. The entry is gone
  from the list. Put it back first, before you clean anything:

  ```bash
  git stash store -m "restored: <its old message>" <that id>
  git stash list        # it is back
  ```

  If the id has scrolled away, `git fsck --unreachable --no-reflogs | grep commit` lists candidates;
  read each with `git log -1 <id>`.

## Then clean up

```bash
git status -s                          # what the pop changed
git reset -q HEAD                      # unstage; also clears "both modified"
git checkout -- <file1> <file2>        # only the files the pop touched
```

If one of those files also held your own uncommitted edits, copy it aside first. New files the pop
created stay untracked; remove them by name. Do not drop the entry: another session may want it.

## Avoid it

```bash
before=$(git rev-parse -q --verify refs/stash)
git stash push -m "<why>"
after=$(git rev-parse -q --verify refs/stash)
# ...the risky step...
[ "$before" != "$after" ] && git stash pop       # pop only if something was saved
```

Another session can push an entry in between, so with parallel sessions commit to a throwaway branch
or copy the file instead.
