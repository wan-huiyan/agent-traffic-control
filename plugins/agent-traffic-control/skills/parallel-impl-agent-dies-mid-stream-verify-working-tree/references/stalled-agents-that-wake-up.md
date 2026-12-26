# Agents that froze, and wake up beside their replacements

Short version in [../SKILL.md](../SKILL.md). For agents that froze together (billing, credit, network, an
MCP server, a hook) when the cause is fixed.

A frozen agent goes on from the tool call it stopped at. With a replacement running, both work on one
branch: force pushes back and forth, two "no issues found" reviews, a second pull request. In one run all
three originals woke up about two hours later. Two saw that the work was merged and stopped. The third
created the deleted remote branch again and opened a duplicate pull request before it checked.

## Is it alive?

```bash
# macOS. On Linux use stat -L -c with the format %y %s
stat -L -f "%Sm  %z bytes" "<the agent's output file>"
```

Changed in the last 2 minutes: alive, wait. No change for more than 5 minutes: probably stalled, unless
its last call is a long command such as a test run. A row of `completed` notices is no progress: a
finished agent can keep sending them. Unmerged `UU` files are a normal step of a rebase, not a stall.

## What it had reached

Read the remote, the pull request and the folder with the commands under "Commits" in the skill.

| State | Do |
|---|---|
| clean, no commits on any branch or on none, no remote branch | start again |
| changed files, no commits | give the replacement the exact state |
| committed, not pushed | "push and open the pull request" |
| pushed, no pull request | "open the pull request" |
| pull request open | do not start another; check it yourself |
| merged | nothing to redo |

## The replacement

Stop the original first, by its task id, so that it cannot wake up. With one or two simple steps left, do
them yourself. Otherwise the brief says:

1. The measured state: "1 commit, pushed, no pull request", not "the agent stalled".
2. Check that state again before doing anything. If the work is already done, stop.
3. No force push if the branch has a pull request. If the original may still hold the branch, use a new
   one, `resume/<original-branch>`.

For a few hours afterwards, look for open pull requests with the title or branch of a merged one. Read the
diff, then close the duplicate with a link to the merged one. Delete its branch only after checking that
nothing in it is missing from `main`.
