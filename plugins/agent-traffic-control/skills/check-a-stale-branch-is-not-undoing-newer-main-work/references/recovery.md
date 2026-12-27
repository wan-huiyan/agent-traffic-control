# Work was undone on `main`: put it back, and see who else was hit

## Put back only what is missing

```bash
git fetch origin
# work in a new folder, because the restores below overwrite files
git worktree add --no-track -b fix/restore-<topic> <new folder> origin/main && cd <new folder>
# what the lost pull request had changed
git show --first-parent <its merge commit> -- <file>
# what the suspect commit took away
git show --first-parent <suspect commit> -- <file>
```

Keep `--first-parent`. Without it, a merge commit with two parents can print nothing, although it took lines away
or deleted the file.

1. List each lost line: what `main` says now, and what it should say.
2. **Some lines went back:** edit those lines, and keep the newer wording around them. Do not run
   `git checkout <old commit> -- <file>` here: it throws away the other pull request's work.
3. **The whole file went back to its old version:** `git checkout <commit that had it right> -- <file>`, then
   add the good changes that came after it. `git log -p <that commit>..origin/main -- <file>` shows them.
4. **Rows in a hand-edited list:** put back one row at a time. Do not load the file and write it out again:
   that changes hundreds of lines that nobody meant to change. Better still, keep your own edits as a script
   that you can run again on a newer copy.
5. Look at the files that the second pull request did **not** touch. They kept the new values, so what the
   page shows and what the program does may now disagree.
6. Run the tests of that file. If one fails, see whether it also fails on a clean `origin/main`.
7. Say in the pull request which change undid which, with the list. Before you blame a merge, rule out a
   deploy that is late.

Something else may land while you do this. Check again before you merge.

## Was my work hit too?

One bad merge can hit several sessions, and nobody else can see your losses. Check **everything you touched**,
not only what you created: an edit to somebody else's row has no id of its own. A row can also go back by half,
and then it contradicts itself.

```bash
git fetch origin
# take the search text from the commit that landed
git show --first-parent <your merge commit> -- <file> | grep '^+'
# was it there after the suspect commit
git show <suspect commit>:<file> | grep -cF '<text>'
# is it there now
git show origin/main:<file> | grep -cF '<text>'
# each file you added
git cat-file -e origin/main:<path> || echo GONE
```

- **Take the search text from the merged commit, never from memory.** A name you remember wrongly finds nothing
  and reports a loss that never was. Worse, it can match something else and say that all is well, and nobody
  checks that again.
- **Look at the suspect commit as well as `main`.** `main` alone cannot tell "never hit" from "hit, and somebody
  has already restored it".
- A number that a program computes, such as a test count, may have changed for a good reason. Measure it again.
- Then tell the other sessions, and send them these commands. Some owners of lost work have already stopped.
- Is one of your own open branches about to do the same? Run the check in [../SKILL.md](../SKILL.md).

## So that it does not happen again

- Run the check in [../SKILL.md](../SKILL.md) just before each merge.
- Give each entry of a shared list its own file, and build the list from them. An old branch then lacks the new
  files instead of overwriting them.
- For values that must not go back, let a test compare the page with the program. One such test existed, but it
  sat on the list of known failures.
