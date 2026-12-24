# Work that missed a squash merge

Short version in [../SKILL.md](../SKILL.md). Nothing errors in any of these cases and the pull request
says `MERGED`.

## 1. Edits that were never committed

You fix a bug during a review; the preview reloads and the user confirms. Edit and Write change files
but do not stage them. Later you commit another file and merge. The user reloads: "the bug is back".
`gh pr create` may have warned: `Warning: N uncommitted changes`.

The edits are still in your folder, and they come along when you switch to a new branch:

```bash
git fetch origin
git switch --no-track -c hotfix/<name> origin/<base>
git add <the files that were left behind>
git diff --staged                       # read it before you commit
```

If git refuses to switch because the files differ, commit them on the old branch and cherry-pick that
commit. If the edits were reverted since, take them from your conversation.

Before a merge, decide for each changed file: ship it, keep it local on purpose, or sort it out.

## 2. Commits after the merge

You pushed again after feedback, but the user had already merged; or you added a new commit (a handoff
note, say) on the merged branch. GitHub does not move it to `main`.

```bash
gh pr view <n> --json state,commits -q '.state, .commits[].oid'    # what the merged pull request had
git log --oneline <last of those>..<branch>                        # what came later
```

Do not use `git log origin/main..<branch>` for this: after a squash it lists every commit, landed or
not. Cherry-pick the later ones onto a new branch from `origin/main`. Conflicts are normal if `main`
moved on.

**Do not use `git rebase --onto origin/<base> <old-branch> <new-branch>`.** It has been seen to print
"Successfully rebased and updated refs" and drop the new commit, with nothing to conflict with. The
cause was not found. If it happened: `git reflog <branch>`, then `git branch <rescue-name> <sha>`.

To avoid it: check the state before each push to a pull request branch. If many rounds are likely, say
"still working, please hold the merge".

## 3. Commits on a detached `HEAD`

`git status` may say `HEAD detached at <sha>`, or the prompt may show the same.

Seen in sessions that send one new agent per task into the same worktree. One agent leaves `HEAD`
detached (`git checkout <sha>`, a cherry-pick that was stopped). The next agents commit there: `HEAD`
moves, the branch does not. `git log` starts from `HEAD`, so every check looks right. `git push` sends
the branch, which stopped early. On `main`, files are missing: `ModuleNotFoundError`, "no such file".

```bash
git symbolic-ref -q HEAD || echo DETACHED                       # each agent's first command
git log --reverse --topo-order --format='%H %s' <branch>..HEAD  # the commits left behind, oldest first
git reflog show <branch> | head -1                              # where the branch stopped
```

Before the merge: `git push origin HEAD:<branch>`, if the branch is an ancestor of `HEAD`
(`git merge-base --is-ancestor <branch> HEAD`). After it: cherry-pick every listed commit, by name and
oldest first. The range `oldest..newest` leaves out the oldest. Treat merge commits one at a time.

If other pull requests moved files meanwhile, fix those paths in an extra commit in the **same** pull
request, so that `main` is not half broken in between. Run the tests on the result.

A pull request text that says "24 files changed" when `gh pr diff <n> --name-only | wc -l` says 16 is
the early sign.

## Check the result

```bash
git fetch origin
git show origin/main:<file> | head -20      # the final version, not the first commit's
```

Then repeat what the user saw fail.
