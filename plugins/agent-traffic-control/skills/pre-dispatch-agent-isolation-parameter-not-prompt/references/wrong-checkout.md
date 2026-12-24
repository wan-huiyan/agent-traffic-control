# Work that reached the wrong checkout

Short version in [../SKILL.md](../SKILL.md). The git behaviour here was checked in a scratch repo on
2026-12-24.

## A commit on the wrong branch

An agent's shell starts each command in the folder the agent was started in. `cd <worktree>` in one
command does nothing for the next; the same goes for environment variables and an activated Python
environment. The commit succeeds, on whatever branch the main checkout has. The agent sees its own commit
in `git log` and honestly reports DONE.

```bash
git -C "<worktree>" log --oneline -1        # after every agent that commits: is it the one it reported?
git branch --contains <sha>                 # no? this branch has it
```

Put it where it belongs. Take it off the main checkout only if the cherry-pick worked, it is the last
commit there, and it was not pushed:

```bash
w="<worktree>"; m="<main checkout>"; sha=<sha>
git -C "$w" cherry-pick "$sha" &&
if [ "$(git -C "$m" rev-parse HEAD)" = "$(git -C "$m" rev-parse "$sha")" ] &&
   [ -z "$(git -C "$m" branch -r --contains "$sha")" ]; then
  git -C "$m" reset --keep "${sha}~1"
else
  echo "not the last commit there, or already pushed: use git revert"
fi
```

`--keep` stops rather than overwrite uncommitted edits in that folder; `--hard` would destroy them.
Files that were staged there stay, but are no longer staged. If other commits follow it, or it was
pushed, use `git revert <sha>` there instead.

For a change of two lines, make it yourself: a new agent is not worth the risk.

## An audit of the wrong files

With many worktrees, an agent that only reads can find the right file name in an old checkout. It gives
real line numbers from old code, with no error. Signs: two audits disagree, a feature that has shipped is
"not implemented".

- For "what is on main", tell it to read `git -C "<path>" show origin/main:<file>`, not the folder.
- Ask it to print the commit id at the top of its report.
- Throw away the line numbers and the "missing" claims of a doubtful audit. Keep only what you checked
  yourself. Reviewers of a diff need the same two lines in their prompt.

## "It is on main"

```bash
git fetch origin main --quiet &&
git cat-file -e origin/main:<path> && echo "on main"
git log --all --oneline -- <path>           # on any branch? nothing = never committed
```

Before you publish a note or a pull request text that says files are on `main`, check every path in it:

```bash
grep -oE '[A-Za-z0-9_./-]+\.(md|py|sql|sqlx|html|json)' <your note>.md | sort -u | while read -r p; do
  git cat-file -e "origin/main:$p" 2>/dev/null && echo "on main: $p" || echo "NOT on main: $p"
done
```

Tell agents this too. Asked for "files on main", they run `ls`. Without a fresh local copy, use
`gh api "repos/<owner>/<repo>/contents/<path>?ref=main"`.

## A file written to the main checkout

`/…/<repo>/docs/x.md` is a real folder, so the write succeeds there, on that checkout's branch. Use
paths relative to the worktree, or absolute paths that contain `.claude/worktrees/<name>/`. Then
`ls docs/x.md` from the worktree.

To move a **new** file: `mv -n "<main checkout>/docs/x.md" docs/x.md` (`-n` never overwrites), and check that `git status` in the main
checkout no longer lists it. If you **edited an existing** file there, make the edit again in the worktree
and undo only your own change in the main checkout: it may hold someone else's edits.

## The coordinator's own shell

- A `cd` in your own shell stays for later calls. Give `git worktree add` an **absolute** path, or
  the new worktree can nest inside another one; `../name` lands outside the repository.
- A `git diff -- <path>` that is empty while `git diff --stat` lists the file: the path was resolved
  from a subfolder. Check `pwd`.
- `gh pr create` takes its head from the branch of the folder you run it in. Pass `--head <branch>`.
