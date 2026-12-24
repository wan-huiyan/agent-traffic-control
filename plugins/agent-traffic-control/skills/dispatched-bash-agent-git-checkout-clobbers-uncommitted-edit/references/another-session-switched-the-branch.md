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
2. Copy your new, untracked files there. Make your edits to tracked files again there; the text of a
   lost edit is still in your conversation.
3. In the shared folder, put back only the files you changed and remove only the untracked files you
   have already copied. Leave the rest: it belongs to the other session.
4. Continue in the worktree (`EnterWorktree` accepts a `path`), and commit early.

Check: `git worktree list` shows your worktree on your branch, the tests pass there, and the shared
folder's `git status` shows only the other session's files.

A shared folder is safe for one session only. Create the worktree before the work starts. If you sent
the agents yourself, the check to run beforehand is in
[`pre-dispatch-agent-isolation-parameter-not-prompt`](../../pre-dispatch-agent-isolation-parameter-not-prompt/SKILL.md).

## `Unable to create '.../index.lock': File exists`

In a shared folder this lock is often left by a git command that was killed, and it stops every
session there. Before you remove it, both checks must hold:

```bash
lock="$(git rev-parse --git-path index.lock)"
python3 -c "import os,sys,time;print(round(time.time()-os.path.getmtime(sys.argv[1])),'s old,',os.path.getsize(sys.argv[1]),'bytes')" "$lock"
ps -axo pid,etime,args | grep -E '[g]it (commit|add|push|merge|rebase|checkout|gc|maintenance)'
```

Minutes old, 0 bytes and no git process: remove the lock, then commit named paths. The other session
may take the lock first, so try again a few times with a short pause. Removing a lock that a live git
process holds can corrupt the index.

## Other things a shared checkout does to you

- **`index.lock: File exists`.** Remove it only if it is stale: `lsof <lock>` prints nothing and the
  file is old. If it keeps coming back, git's background maintenance is making it: run your writes as
  `git -c gc.auto=0 -c maintenance.auto=false ...`.
- **A post-commit hook that works in the background** (look in `.git/hooks/post-commit` for `&` or
  `nohup`) races your next command: a sibling worktree says `fatal: unable to read <sha>`, or a rebase
  says it was rescheduled. It may also commit by itself. Stage named paths, do not amend, and
  run a long rebase with `git -c core.hooksPath=/dev/null rebase origin/main`.
- **A notice that a file "was modified by the user or a linter"** put back a value you set on
  purpose. Read `git diff`, restore only those lines (not the whole file), and tell the user.
