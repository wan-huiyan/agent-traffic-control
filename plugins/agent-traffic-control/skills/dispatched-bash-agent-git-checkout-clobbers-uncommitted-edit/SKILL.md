---
name: dispatched-bash-agent-git-checkout-clobbers-uncommitted-edit
listing_tier: short
description: |
  A review or audit agent with shell access says your edit is missing, or before sending one into a worktree with uncommitted work: its git checkout, restore or stash can revert your file.
author: Claude Code
version: 1.4.0
date: 2026-12-28
symptom_area: sub
symptom: "A review agent reports your edit as \"missing\" or \"not persisted\" although you just wrote it."
first_step: "Run `git status --short`; an agent's `git checkout` or `git restore` may have reverted it. Re-apply it and commit."
---

# A dispatched Bash agent's `git checkout` reverts your uncommitted worktree edit

You send an agent with a shell to review work in a worktree that holds uncommitted edits. To compare a file with the last commit, it runs `git checkout <path>`, `git restore <path>` or `git stash`. Your edit is gone, without any error. The agent then reads the file and reports the edit as "missing", "not persisted" or a blocker, and other agents that read the same file say so too: in one review two of four failed the work for this alone.

**Signs:** `git status --short` no longer lists a file that you edited. The harness says that the file "was modified, either by the user or by a linter". Or tests that need the edit passed before you sent the agents, which proves that it was there. `git reflog` shows no change of branch. A line `reset: moving to HEAD` that you did not cause can be an agent's `git stash`: look in `git stash list`.

## Get it back

1. Don't believe "missing". Look yourself: `git status --short`, and `grep -c "<the thing>" <file>`.
2. Look in `git stash list` first: if the agent ran `git stash`, the edit is there. If the [`save-a-copy` hook](#a-hook-that-keeps-a-copy) is installed, look in `git for-each-ref refs/save-a-copy`. Otherwise take it from your conversation.
3. Run the tests again, then **commit at once**, naming the files, and the new files that the agents pointed out.
4. Sort the findings: those that rest on the reverted file are phantoms. An agent that ran the real code is worth more than one whose evidence is a git comparison.

## Prevent it

- **Commit BEFORE you send any agent with a shell onto a shared worktree.** A checkout of a file cannot wipe committed work. Do not stash instead: that takes your edits out of the files they should review.
- Or **isolate**, after that commit: give the agents a worktree of their own (`isolation: "worktree"`) and the commit to check out. A new worktree holds only committed work, so without the commit they review code that lacks your edits.
- Or give them no shell. Then hand them the diff as a file, or they come back blocked.
- If they must review uncommitted work in place, say: "do NOT run `git checkout`, `git restore`, `git stash` or `git reset`; read the files as they are."

### A hook that keeps a copy

The helper that runs `git checkout` never reads this page, so this plugin also has a hook,
[`save-a-copy`](https://github.com/wan-huiyan/agent-traffic-control/tree/main/plugins/agent-traffic-control/hooks/save-a-copy).
It is off until you install it. Before a git command that can wipe unsaved edits, it copies them
into the repository, outside your branches and the stash list, and prints the command that brings
them back. That command never overwrites newer edits. If it could not copy something, it says
NOT SAVED and asks you. Claude Code's documentation says that such hooks also run for a helper's
commands; this one has not been tried in a live helper yet.

It does **not** cover: files lost through `rm`, `mv`, `>` or an editor; scripts and aliases that call
git inside; edits made earlier in the same command; a folder known only when the command runs, which it
names but does not copy; ignored files such as `.env`, which it asks about but never copies. It does not stop the false "missing" finding either. **So commit first all the same.**

## You do it yourself: `git checkout` after a mutation test

To prove that a test can fail, you break a guard in a source file, run the test, and put the file back with `git checkout -- <file>`. That restores the version you **last staged, or else the last commit**, not the file as it was before you broke it. Every edit that you had not staged is lost, and the tests go red again as if by a new bug. It works as long as the file has no such edits, so "it worked the last three times" proves nothing. If tests that passed a moment ago fail now, look for your edit in the file first, and get it back as above.

- **Copy the file** (simplest). This puts back the exact bytes, whatever the test returns:
  ```bash
  f="<file>"; b=$(mktemp) && cp "$f" "$b" && echo "backup: $b" && { ( <mutate>; <test> ); rc=$?; cp "$b" "$f"; echo "test exit: $rc"; }
  ```
  Keep the round brackets: without them a `cd` inside the test makes the restore write to another folder.
  The test must fail, so never join the restore to it with `&&`. If the run is killed, copy the printed backup back by hand.
- **Or commit first**, and edit nothing in between: then `git checkout` is safe.
- **Or break a copy** of the file, and never touch the real one.

## Also covers

Also covers: concurrent-session-checkout-clobbers-shared-worktree, git-stash-pop-pulls-unrelated-stash, isolate-subagent-verification-from-live-worktree.

### Another session switched the branch under you

A file you just edited reverted, or `git branch --show-current` names a branch you never switched to.
Run `git reflog -5`. A line `checkout: moving from <yours> to <other>` that you did not run means a
second session shares this folder. Do not switch back: move your work to its own worktree. Steps, and
the leftover `index.lock` that stops both sessions:
[references/another-session-switched-the-branch.md](references/another-session-switched-the-branch.md).

### `git stash pop` brought in files you do not recognise

`git stash` on a clean tree prints `No local changes to save`, exits 0 and saves nothing. The
`git stash pop` that follows then takes whatever was on top. The stash is one list, shared by all
branches and worktrees, so that can be another session's work. Read `git stash list` before any pop.
**Do not run `git stash drop` or `git checkout -- .` to tidy up**: a pop without conflicts has already
removed the entry, so your folder may hold the only easy copy. How to put it back:
[references/stash-pop-took-the-wrong-entry.md](references/stash-pop-took-the-wrong-entry.md).

### A verifying agent's total does not match

A verification agent's test total does not match the same command run before or after, with no merge
in between. If you pointed it at the worktree you were editing, it measured the branch plus your
uncommitted edits. Nothing fails and the numbers are real, but nobody will ever merge that tree. Give
it its own checkout of one commit, in its prompt:

```bash
git worktree add --detach <a new folder outside the repo> <sha>
# must print the commit’s sha, then nothing
cd <that folder> && git rev-parse HEAD && git status --short
# ...run the tests here, then: git worktree remove that folder
```

A count without the commit and an empty `git status --short` beside it says nothing about a branch.
Or commit and push first, and dispatch afterwards. If you suspect an earlier number, measure again in
such a checkout and say which number it replaces. A shared Python environment can still import your
main checkout from there: see
[`worktree-does-not-isolate-shared-installed-artefacts`](../worktree-does-not-isolate-shared-installed-artefacts/SKILL.md).
