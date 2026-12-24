# Another session switched the branch in your folder

Short version in [../SKILL.md](../SKILL.md). `git checkout` and `git switch` change the whole folder,
not one session. Commits are safe on their branch. Uncommitted edits can be carried over, reverted or
half lost, and new files can be swept into the other session's next `git add -A`.

## Confirm

```bash
git reflog -5                        # "checkout: moving from <yours> to <other>" that you never ran
git log <your-branch> --oneline -5   # your commits are still there
git status --short                   # files you do not recognise are the other session's
```

## Move out

1. `git worktree add <folder outside the repo> <your-branch>`: your existing branch, not a new one.
2. Copy your new, untracked files there. Make your edits to tracked files again there, from
   `git diff HEAD -- <file>` in the shared folder (with `HEAD` it also shows staged edits) or from your
   conversation.
3. In the shared folder, run `git restore --staged --worktree -- <file>` only where `git diff HEAD -- <file>`
   shows nothing but your own lines, already in your worktree. Without `--staged`, an edit you had staged goes
   into the other session's next commit. Remove only the untracked files you have already copied.
   Leave the rest: it belongs to the other session.
4. Continue in the worktree (`EnterWorktree` accepts a `path`), and commit early.

Check: `git worktree list` shows your worktree on your branch, the tests pass there, and the shared
folder's `git status` shows only the other session's files.

A shared folder is safe for one session only. Create the worktree before the work starts. If you sent
the agents yourself, the check to run beforehand is in
[`pre-dispatch-agent-isolation-parameter-not-prompt`](../../pre-dispatch-agent-isolation-parameter-not-prompt/SKILL.md).

## `Unable to create '.../index.lock': File exists`

In a shared folder this lock is often left by a git command that was killed, and it stops every
session there. Before you remove it, check its age and every running git command:

```bash
lock="$(git rev-parse --git-path index.lock)"
python3 -c "import os,sys,time;print(round(time.time()-os.path.getmtime(sys.argv[1])),'s old')" "$lock"
ps -axo pid=,etime=,args= | awk '/(^|[ \/])git( |$)/ && !/fsmonitor--daemon/' | cut -c1-200
```

The list can also show a shell or script that only mentions git; that is on purpose, so no live one is missed.
Minutes old and no git command in this repo: `rm "$(git rev-parse --git-path index.lock)"`, that one
file, then commit named paths. If you cannot tell which repo a listed command works in,
`lsof -a -p <pid> -d cwd` shows its folder; if it is this one, wait. `lsof "$lock"` proves nothing:
during a commit hook git keeps the lock with no file open. The other session may take the lock first, so try again a few times with a short pause.
Removing a lock that a live git process holds can corrupt the index.

## Other things a shared checkout does to you

- **`index.lock: File exists` keeps coming back** after the steps above. Git's background maintenance
  may be making it: run your writes as `git -c gc.auto=0 -c maintenance.auto=false ...`.
- **A post-commit hook that works in the background** (look in `.git/hooks/post-commit` for `&` or
  `nohup`) races your next command: a sibling worktree says `fatal: unable to read <sha>`, or a rebase
  says it was rescheduled. It may also commit by itself. Stage named paths, do not amend, and
  run a long rebase with `git -c core.hooksPath=/dev/null rebase origin/main`.
- **A notice that a file "was modified by the user or a linter"** put back a value you set on
  purpose. Read `git diff`, restore only those lines (not the whole file), and tell the user.
