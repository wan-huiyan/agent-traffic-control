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

Name only the files the pop touched: `git stash show -u --name-only <that id>` lists them. If one also
holds your own uncommitted edits, copy it aside first.

```bash
git reset -q HEAD -- <file1> <file2>   # unstage; also clears "both modified"
git checkout -- <file1> <file2>        # leave out the files the pop created
```

New files the pop created stay untracked; remove them by name. Do not drop the entry: another session
may want it.

## Avoid it

```bash
git stash push -m "<why>"                    # "No local changes to save": stop, there is nothing to put back
git rev-parse -q --verify refs/stash         # write this id down; a shell variable is gone in the next shell
# ...the risky step...
git stash apply <the id you wrote down>      # by id: right even if another session stashed since
```

The entry stays in the list. To drop it, find its number with `git stash list --format='%gd %H'`. With
parallel sessions it is safer to commit to a throwaway branch or copy the file instead.
