# After a squash merge: what is really on `main`?

## Did it land?

```bash
git fetch origin
gh pr view <n> --json state,mergeCommit -q '.state, .mergeCommit.oid'
# which files it brought, but not whether your last version is in it
git show --stat <merge commit>
# the next two in the folder that holds the work, to find late commits and edits that were never committed
git status -sb
# a line with + is in your folder and not on main
git diff origin/main -- <your files>
# the same for the commits of your branch, because the folder may have left it
git diff origin/main <your branch> -- <your files>
```

- Read the merge commit, not the newest commit on `main`: that one may be somebody else's.
- The first line of `git status -sb` names the branch that the folder is on. After `gh pr merge --delete-branch` that
  can be `main`, and then only the last command shows a late commit. If the branch is gone, find its last commit
  with `git reflog` and use that id.
- Output from the last two is not a loss by itself: somebody may have edited the file since. Read it. A line
  with `-` is only on `main`: somebody added it, or you deleted it too late.
- **No output proves something only if the path is right.** A mistyped path prints nothing too. New files that
  git does not track appear only in `git status`.
- Do not compare `main` with the pull request's own last commit instead. That says "no difference" while a
  commit or an edit that never reached the pull request is missing.
- `gh pr merge` can print files that you never touched as `create mode`. Usually they are other people's,
  landed since you branched. The pull request carried them only if `git show --stat <merge commit>` lists
  them too.
- A merge commit with two parents (`git log -1 --format=%P <merge commit>`) is no squash. There an ancestor
  check does work, so suspect a wrong commit id.
- A rebase merge gives your commits new ids too, so an ancestor check fails there as well.
- Do not cite the commit ids of the branch as "on main". They are not, and they stop working when the branch
  goes. Cite the pull request.
- `git branch -d` refuses a squash-merged branch once its remote copy is gone. While the remote copy exists,
  it deletes a branch that was **never** merged, with only a warning. Neither answer says that it landed.

## The work really is missing from `main`

A squash takes what the pushed branch held at that moment. Nothing errors, and the pull request says `MERGED`.

| Look | It means |
|---|---|
| `git status --short` lists files you fixed during the review | the edits were never committed |
| the branch has commits after the last one in `gh pr view <n> --json commits -q '.commits[].oid'` | they came after the merge |
| `git rev-parse HEAD` and `git rev-parse <branch>` differ | they were made on a detached `HEAD`, so no branch and no push ever had them |

If commits sit on a detached `HEAD`, put a branch on them before anything else: `git branch <rescue name> HEAD`.
Git deletes commits that nothing points to.

```bash
git fetch origin
# the commits left behind, oldest first
git log --reverse --topo-order --format='%h %s' <last landed commit>..<branch or rescue name>
# uncommitted edits come along, unless they clash
git switch --no-track -c <topic>-followup origin/main
git cherry-pick <oldest> <next>
# only the missing work
git diff --stat origin/main...HEAD
```

- Name each commit. The range `oldest..newest` leaves out the oldest. Take merge commits one at a time.
- If git refuses to switch, commit the edits on the old branch and cherry-pick that commit. If they are no longer
  in the folder, take them from your conversation.
- `git log origin/main..<branch>` does not find what is missing: after a squash it lists every commit.
- `git rebase --onto` across a squash dropped a commit once without an error. Two later tests kept it. If you
  use it, make a backup branch first and compare afterwards with `git range-diff`. If a commit is gone:
  `git reflog <branch>`, then `git branch <rescue name> <sha>`.
- If other files moved meanwhile, fix those paths in the same pull request, so that `main` is not half broken
  in between.
- At the end, repeat what the user saw fail.

**So that it does not happen,** before every merge: `git status --short` shows nothing you meant to ship, and
`git rev-parse HEAD <branch> origin/<branch>`, after a fetch, prints one id three times. If the ids differ, stop and
push the right commit first. For a detached `HEAD` that is `git push origin HEAD:<branch>`, but only if
`git merge-base --is-ancestor <branch> HEAD` succeeds. Before each push to a
pull request, check that it is still open. Where one agent follows another in the same worktree, each starts
with `git symbolic-ref -q HEAD || echo DETACHED`: one of them can leave `HEAD` detached, and every later commit
is then on no branch.

## Untracked files block the pull or the checkout

`error: The following untracked working tree files would be overwritten by merge` (or `by checkout`): `main`
now has files under names that you hold as untracked files. Git says it even when they are the same.

**Yours may differ from the copy on `main`.** `rm`, `git clean -fd` and `git reset --hard` would destroy
it without a word. A plain `git stash` leaves untracked files where they are, and after `git stash -u` the pop fails
on the same files. Move them out and compare:

```bash
cd "$(git rev-parse --show-toplevel)" && git fetch origin --quiet
bak=$(mktemp -d) && echo "backups in: $bak"
git checkout --no-overwrite-ignore main 2>&1 | sed -n "s/^$(printf '\t')//p" | while IFS= read -r f; do
  if git ls-files --error-unmatch -- "$f" >/dev/null 2>&1; then
    echo "TRACKED, has your uncommitted edits, left alone: $f"; continue
  fi
  if git show "origin/main:$f" 2>/dev/null | cmp -s - "$f"; then echo "IDENTICAL to origin/main: $f"
  else echo "DIFFERS, has content of its own: $f"; fi
  mkdir -p "$bak/$(dirname "$f")" && mv "$f" "$bak/$f"
done
git checkout --no-overwrite-ignore main && git merge --no-overwrite-ignore --ff-only origin/main
```

- Already on `main`? Then put `git merge --no-overwrite-ignore --ff-only origin/main` in the loop instead of
  the checkout. Use the command that was blocked.
- Keep `--no-overwrite-ignore`. Without it git replaces an **ignored** file that `main` tracks, and does not
  say so.
- Commit files listed as TRACKED on their own branch, and run it again. Each run prints a new folder.
- Read each file that DIFFERS (`git diff --no-index "<backup folder>/<file>" "<file>"`), and move what you
  keep: the backup folder is temporary.

The last resort, with `main` checked out, is `git reset --hard origin/main`. It throws away uncommitted edits,
unpushed commits, and untracked or ignored files that `main` also has. Use it only when, after a fetch,
`git status --porcelain --ignored` and `git log --oneline origin/main..main` both print nothing. For an
ignored file (`!!`), `git cat-file -e "origin/main:<path>"` succeeding means that `main` has it too: copy
yours out first.
