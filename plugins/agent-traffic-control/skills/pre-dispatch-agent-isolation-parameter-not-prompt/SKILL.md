---
name: pre-dispatch-agent-isolation-parameter-not-prompt
listing_tier: short
description: |
  Telling an agent in its prompt it has "your own isolated worktree" creates nothing — isolation
  is the dispatch call's `isolation: "worktree"` parameter. Before fanning out agents that will
  commit, read the CALL back and make each prove where it landed. Prevention, not cleanup.
author: Claude Code
version: 1.2.0
date: 2026-12-28
symptom_area: sub
symptom: "You are about to send agents that will commit, and the prompt says each has its own worktree."
first_step: "Check the dispatch call really sets `isolation: \"worktree\"`; prompt text creates nothing."
---
# Agent isolation is a parameter, not a sentence in the prompt

"You are running in your own isolated git worktree" in a prompt creates nothing. The worktree comes from the dispatch call's `isolation: "worktree"` parameter. Without it every agent works in one shared checkout, and each reports as if it were isolated, because you told it so.

Nothing errors. The damage looks like ordinary results: a commit on another agent's branch, a branch that changes under a session in the middle of its work, a test total that is one off (446 tests where the branch has 445, because another agent had just committed one).

Check it before you send two or more agents that will commit, check out, rebase or push; before you reuse an old prompt or plan, because the parameters are not part of the text you copy; and before you send even one agent into a folder where another session is working. A shared checkout is fine when only you commit. Agents that only read have another risk, the wrong checkout: see [Also covers](#also-covers).

## Before you send them

1. **Read the call back, not the prompt.** `isolation: "worktree"` stands in every call whose agent will write. The new worktree starts from the remote's default branch, usually `origin/main`, not from your branch. If the agents need work of yours that is not on main yet, commit it, and put the commit id in the prompt with the order to check it out first (`git switch --no-track -c <branch-for-agent-n> <sha>`). Or set `worktree.baseRef` to `"head"` in the settings, which starts from your last commit. Keep the sentence in the prompt as well: it tells the agent what to assume.
2. **No such parameter? Make the worktree yourself** and pass its absolute path:

   ```bash
   git fetch origin main &&
   git worktree add --no-track -b <branch-for-agent-n> "/abs/path/outside/repo/agent-<n>" origin/main
   ```

   Without `--no-track` the new branch has `origin/main` as its upstream, and with `push.default=upstream` a plain `git push` then goes to `main`.
3. **Let every agent prove where it is,** as its first command, with both values repeated in its final report:

   ```bash
   # which checkout am I in?
   git rev-parse --show-toplevel
   # on which branch?
   git branch --show-current
   ```

   Two agents that name the same folder share one tree. An agent on a branch that you did not give it is already in somebody else's work. None of the folders may be your own checkout. `git worktree list` shows one line per writing agent, each on its own branch.

**If they are already running:** a number that moves with no merge in between is a question about the place, before it is one about what changed. It is a real measurement, only not of the tree that the agent should be in. Run `git rev-parse --show-toplevel` in the agent that reported it before you look for the difference.

## Related

- [`dispatched-bash-agent-git-checkout-clobbers-uncommitted-edit`](../dispatched-bash-agent-git-checkout-clobbers-uncommitted-edit/SKILL.md): the damage afterwards, when agents or sessions did share a folder.
- [`check-a-stale-branch-is-not-undoing-newer-main-work`](../check-a-stale-branch-is-not-undoing-newer-main-work/references/after-a-squash-merge.md): the pull request merged, but half the work is missing.
- [`parallel-impl-agent-dies-mid-stream-verify-working-tree`](../parallel-impl-agent-dies-mid-stream-verify-working-tree/SKILL.md): an agent says it is done, and the pull request is still open.
- [`control-tower`](../control-tower/references/agents.md#lesson-73): a guard in a brief that covers the whole repository, so that the agent waits for ever.

## Also covers

Also covers: subagent-bash-cd-wrong-worktree, subagent-read-stale-worktree-needs-head-pin, worktree-outer-ls-mistaken-for-main-state, worktree-write-abs-path-lands-in-parent-checkout.

All four are one mistake: a command, a read or a write reached a different checkout, and nothing failed.
Two lines for the prompt of every agent that works in a worktree:

> Work only in `<absolute worktree path>`. Your shell does not keep `cd` between commands: use
> `git -C "<that path>"` and absolute paths under it.
> First run `git -C "<that path>" rev-parse HEAD`. If it is not `<sha>`, stop and tell me.

| What you see | What happened | First step |
|---|---|---|
| An agent reports a commit id that is not on the target worktree's branch. | its `cd` was lost, and it committed in the folder it was started in | `git branch --contains <sha>` |
| An agent's file and line numbers do not match what you read, or it says a feature is missing that exists. | it read an old checkout | trust your own read; ask again with the path and the commit |
| You are about to say a file is on `main` because `ls` showed it in the outer checkout. | the outer folder can be on any branch | `git fetch origin`, then `git cat-file -e origin/main:<path>` (exit 0 = it is there) |
| A file you wrote does not show in `git status` on your branch. | the absolute path skipped `.claude/worktrees/<name>/` | look for it in the main checkout and move it |
| Your changes "vanished" after `cd` to the main checkout. | git shows the folder you are in, not your worktree | `git rev-parse --show-toplevel` before you blame anyone |

Do not check with `git ls-tree origin/main <path>` and its exit status: it exits 0 for a path that does
not exist. How to put each one right: [references/wrong-checkout.md](references/wrong-checkout.md).
