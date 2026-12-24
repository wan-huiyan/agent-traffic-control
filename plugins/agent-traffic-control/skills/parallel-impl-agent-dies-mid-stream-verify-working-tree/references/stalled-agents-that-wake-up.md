# Agents that froze, and wake up beside their replacements

Short version in [../SKILL.md](../SKILL.md). Use when two or more agents froze together (billing,
network, an MCP server, a hook) and the cause is now fixed.

## Why replacements collide

A frozen agent continues from the tool call it stopped at. If you started a replacement meanwhile,
both work on one branch: force pushes back and forth, two "no issues found" review comments, or a
second pull request. In one run of three agents all three originals woke up about two hours later:

| The original woke up | It did | Left behind |
|---|---|---|
| in the middle of the work | saw the merged PR and stopped | nothing |
| before any change | compared with `origin/main`, found no difference, stopped | nothing |
| after the push, before opening the PR | recreated the deleted remote branch and opened a duplicate PR before checking | one PR and one branch to clean up |

## What the worktree tells you

| State | The agent had | Do |
|---|---|---|
| clean, no commits, no remote branch | only started reading | start again |
| changed files, no commits | been half way | give the replacement the exact state |
| committed, not pushed | finished the code | "push and open the PR" |
| pushed, no PR | pushed | "open the PR" |
| PR open | finished | do not relaunch; check it yourself |
| PR merged | finished everything | do not relaunch |

A run of `completed` notices is not progress: a finished agent can keep sending them. Unmerged `UU`
files are a normal step of a rebase, not a stall.

## The brief for a replacement

Stop the original first if your tools can (stop the task by its id), so that it cannot wake up.

1. State the measured state: "1 commit, pushed, no PR", not "the agent stalled".
2. Tell it to check that state again before it does anything.
3. Tell it what to do if the work is already done: stop, or named follow-up work.
4. No force push if the branch has a PR. If the original may still hold the branch, use a new one,
   `resume/<original-branch>`.

With one or two simple steps left (merge a green PR, check a deploy), do them yourself.

## Afterwards

Look for late duplicates for a few hours: open PRs with the title or branch of one that has merged.
Read the duplicate's diff, then close it with a link to the merged PR. Delete its branch only after
checking that nothing in it is missing from `main`.
