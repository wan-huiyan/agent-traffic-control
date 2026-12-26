---
name: subagent-reports-complete-but-pr-unmerged
listing_tier: name-led
description: |
  An agent says completed and its job was to open or merge a pull request: check the PR before marking anything done.
author: Claude Code
version: 1.0.1
date: 2026-12-26
symptom_area: sub
symptom: "An agent says completed, but its pull request is still open."
first_step: "Run `gh pr view <num> --json state,mergedAt` before marking anything done."
---

# Sub-Agent Reports "Completed" While PR Is Still OPEN

## When to reach for this

Catch the systematic gap between sub-agent "completed" status and the actual end state of a PR-merge orchestration task. Use when: (1) you've dispatched multiple parallel sub-agents (general-purpose or specialist) to open + review + merge PRs, (2) the parent receives `<task-notification>` with `status: completed` but the sub-agent's last action was waiting on CI, addressing a review finding, or pushing a rebased branch, (3) you're tempted to mark the parent task done based on the completion notification alone, (4) the parent has a TaskList tracking PR closure and you'd silently leave PRs OPEN. Root cause: sub-agents naturally terminate when they've kicked off the last asynchronous step (CI watcher, push command, reviewer dispatch), even if their brief required them to wait for that step's terminal state and then perform a follow-up (label, merge, delete-branch). The completion notification reflects sub-agent CONTEXT exhaustion, not orchestration COMPLETION. Observed in 3 of 4 agents in one session. Fix: parent always runs a "verify PR state" check on each sub-agent completion — query `gh pr view <num>` for state/mergedAt/checks, finish the missing step (wait for green CI, squash-merge) before marking the parent task done. Brief sub-agents to be more disciplined but DON'T trust them; treat sub-agent "completed" as "handed off to parent for finalization." Sister skills: `superpowers:subagent-driven-development` (workflow), `prove-test-failures-pre-existing-via-clean-worktree`,
  `pre-dispatch-agent-isolation-parameter-not-prompt`.

## Problem

You dispatch 3-5 parallel sub-agents to open + review + merge PRs that close GitHub issues. Each agent's brief explicitly says "wait for green CI, add `auto-deploy` label, squash-merge, delete branch, verify issue auto-closes." The agents work, push PRs, then return `<task-notification status: completed>`.

Several of those PRs are still OPEN. CI was still in-progress when the agent terminated. Or a reviewer found a P1 and the agent fixed it but stopped before re-running CI. Or the agent post-rebased and pushed but didn't merge. The parent, reading "completed," marks its TaskList task done. Hours later you realize 3 of 5 PRs never landed.

This is **systematic**, not occasional. In one session (`scan-bugs-parallel`, 2026-05-08, this repo) **3 of 4** sub-agents stopped before final merge:

- Wave1-G PR #527: agent posted P1 review, then stopped. Parent had to dispatch a continuation agent to fix + merge.
- Wave1-E PR #528: agent's final summary "Now I'll continue with the rest of the workflow (CI, auto-deploy label, merge)" — but the message ended there. PR was OPEN with green CI. Parent merged.
- Wave2 PR #540: agent merged successfully on its own (the exception). But it had to mid-flight rebase, which exposed the timing fragility.
- Wave2 PR #544: agent stopped after pushing the post-rebase branch but before CI completed. Parent merged.

## Trigger Conditions

Apply this skill when:

- You've used `Agent` tool with `run_in_background: true` to launch sub-agents whose briefs include "open PR + review + merge" as a single unit of work.
- A `<task-notification status: completed>` arrives, and:
  - The summary mentions "waiting for CI" / "pytest still pending" / "watching merge".
  - The summary mentions "code review posted" without "merged".
  - The summary mentions "rebased" / "pushed" without "merge SHA".
- You have a TaskList row keyed to GitHub issue closure that you're about to mark `completed` purely on the basis of the sub-agent notification.
- You see a session-level total like "PRs merged: N" — and you got that count from sub-agent reports rather than `gh pr list --state merged`.

## Solution

### Step 1 — never trust completion alone; always verify

When a sub-agent reports completed for a PR-merge task, immediately:

```bash
gh pr view <num> --repo <owner>/<repo> \
    --json state,mergedAt,statusCheckRollup,labels,mergeable
```

Read it before updating any task or summarizing to the user.

### Step 2 — recognize the four common stopping points

| Stopping point | Sub-agent symptom | Parent recovery |
|---|---|---|
| CI in progress | Agent says "waiting for pytest" | Step 3: wait for the checks, and merge only if they pass |
| Reviewer posted P0/P1 | Agent posted finding then stopped | Dispatch continuation agent OR fix inline; re-CI; re-review; merge |
| Post-rebase push, no merge | Agent's last step was force-push | Verify mergeable, then Step 3 |
| Branch deletion failed | Agent merged but `--delete-branch` hit `gh-pr-merge-worktree-checkout-trap` | [The check before deleting a base branch](../stacked-pr-base-branch-deletion-auto-closes-dependent/SKILL.md#prevention-recommended-workflow): an open pull request based on the branch would be closed |

### Step 3 — finish the missing step in the parent

Don't dispatch yet another sub-agent for the trivial finalization. The parent has full GH CLI access; finishing one PR is a few commands.

**Check first that the sub-agent has stopped.** "Completed" can end its turn while a background loop it started still waits to push or merge. Look at your list of running agents and background tasks: nothing of that agent's may still be running. If something is, wait for it or stop it. If you cannot tell, ask the agent. Two sessions finishing one PR push over each other.

Check also that no review finding is still open. The `&&`
matters: with a red check, or none at all, nothing is merged. `<sha>` is the full id of the commit
you reviewed, so a later push by the agent stops the merge too.

```bash
gh pr checks <num> --repo <owner>/<repo> --watch --interval 20 &&
  gh pr merge <num> --repo <owner>/<repo> --squash --match-head-commit <sha>
# must say MERGED
gh pr view <num> --repo <owner>/<repo> --json state,mergedAt
gh issue view <issue-num> --repo <owner>/<repo> --json state --jq '.state'
```

If the brief asks for a label that starts a deploy, add it before the merge:
`gh pr edit <num> --repo <owner>/<repo> --add-label auto-deploy`. Leave `--delete-branch` out: it also
deletes the local branch, and it closes any open pull request that is based on this one.

DO dispatch a continuation agent only if the missing step requires substantive work (e.g. addressing a P1 review finding that needs a real code change).

### Step 4 — brief future sub-agents more aggressively (but still verify)

Add this paragraph verbatim to PR-merge sub-agent briefs:

> **Do not declare completion until `gh pr view <num> --json state` returns `"MERGED"`** with a non-null `mergedAt`. If you've kicked off CI watching and your context is filling up, return a status report saying "CI in progress, parent please finalize" — don't return `completed`. If your context is exhausted, the parent will pick up; but DO NOT return success on a PR that's still OPEN.

This reduces but does not eliminate the gap. Always verify in the parent regardless.

### Step 5 — track PR state in the parent's TaskList description, not just status

Instead of:

```
Task #4: Wave 2 — B+C#515 bundle    [in_progress]
```

Use:

```
Task #4: Wave 2 — B+C#515 bundle    [in_progress]
description: Agent dispatched (id ac9dcb9d). Awaiting PR open. Will mark
completed only when `gh pr view <num> --json mergedAt` is non-null.
```

This forces explicit verification before status flip.

## Verification

End-of-session sanity check:

```bash
# macOS or Linux
since=$(date -u -v-1d +%Y-%m-%d 2>/dev/null || date -u -d '1 day ago' +%Y-%m-%d)
gh pr list --repo <owner>/<repo> --state merged --limit 200 --search "merged:>=$since" \
    --json number,mergedAt,title --jq '.[] | "\(.mergedAt) #\(.number) \(.title)"'
```

Cross-reference against your TaskList completed rows. Any row marked completed without a corresponding merged PR (or a documented externally-closed reason — e.g. parallel session merged it) is a false positive that needs investigation.

## Example: `scan-bugs-parallel` session (2026-05-08, `the-project-repo`)

Dispatched 4 sub-agents. All 4 returned `completed`. State at notification time:

- PR #527: OPEN, CI green, P1 review unaddressed → parent dispatched continuation agent.
- PR #528: OPEN, CI green, no label, not merged → parent labeled + merged.
- PR #540: MERGED (exception — sub-agent did finish).
- PR #544: OPEN, post-rebase, CI in-progress → parent watched CI + merged.

Without the verify-then-finish discipline, only #540 would have actually closed its issue. The session total would have been 1/4 instead of 4/4.

## Notes

- This is NOT a sub-agent quality issue — even well-briefed agents hit context limits or terminate after their last visible action. Treat it as a structural property of async sub-agent orchestration.
- The `Plan` skill's review checkpoints partially mitigate by forcing explicit handback; PR-merge sub-agents typically don't use Plan because their flow is linear.
- For very simple PRs (1-line copy fix, no review findings), agents are more likely to finish-and-merge cleanly. The failure rate climbs with: longer CI wait, more files, mid-flight rebases, review findings.
- The schliff-style "did the sub-agent ACTUALLY do what its brief said" verification mindset applies. "Completed" = brief executed; verify outcome separately.
- If you're orchestrating 5+ PR-merge sub-agents in one session, build a small parent-side polling loop: every N minutes, `gh pr list` and reconcile against TaskList. Don't rely on completion notifications alone.

## References

- Session log: `the-project-repo` 2026-05-08 (`scan-bugs-parallel`) — closed 8 issues across 6 PRs; 3 of 4 sub-agents stopped before final merge.
- Sister skill: `superpowers:subagent-driven-development` (workflow primer for sub-agent dispatch).
- Sister skill: `prove-test-failures-pre-existing-via-clean-worktree` (different gap class — wrong baseline classification, not premature completion).
- Sister skill: `pre-dispatch-agent-isolation-parameter-not-prompt` (different gap class — wrong cwd).

## The same claim in the other direction: "not landed" when it merged hours ago

A session's status claim about its own pull request goes stale the same way, and
the direction that escapes checking is the reassuring one. Asked a CAPACITY
question by a coordinator — nothing to do with that PR — a session answered "it
is still waiting to land" and was reserving budget for it; the PR had merged
**seven hours earlier**. The subject of the sentence (how much context was left)
had been measured; the status clause rode along as a PREMISE and was copied from
the session's own previous message, which is a copy like any other.

**Before any answer that mentions a PR, branch or deploy state in passing,
re-read it** — not only before answers that are about it:

```bash
gh pr view <n> --json state,mergedAt,mergeCommit
```

The peer caught that one by reading the API itself, which is the only reason it
cost nothing.
