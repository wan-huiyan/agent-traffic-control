---
name: parallel-impl-agent-dies-mid-stream-verify-working-tree
listing_tier: short
description: |
  Use when a subagent, fan-out or workflow run stalled, hit a rate limit, came back empty or says completed: find what it really left (edits, commits, files, pull request, review) before you rerun, finish or merge. Also when a reviewer's blocking finding cites lines you don't know.
author: Claude Code
version: 2.0.0
date: 2026-12-26
symptom_area: sub
symptom: "`API Error: Response stalled mid-stream`, or an agent marked completed whose file is untouched."
first_step: "Check that it has stopped, then `git status` and a search for each expected change, before committing anything."
---

# The helper stopped, or says it is done: what is really there?

A helper is any subagent, background agent or workflow run. `completed` only means that its turn ended:
some were marked completed with no file touched, others failed with everything written. Look at what it
left, not at its status or its summary.

## Has it really stopped?

Check this before you take over, finish its last step or start a replacement. A frozen helper can wake
up, and one that says completed can leave a loop behind that still pushes or merges. Two workers on one
branch overwrite each other, open a second pull request, or release twice.

- Look at your list of running agents and background tasks. If the helper, or anything it started, is
  there, wait for it or stop it by its task id. If you cannot tell, ask the helper, unless it froze: a
  message can wake it, so stop it by its task id first.
- Did several freeze together (billing, network, an MCP server)? Read
  [stalled-agents-that-wake-up.md](references/stalled-agents-that-wake-up.md) before you start replacements.

## What is really there?

| It was making | Find out | Then |
|---|---|---|
| unsaved edits | In its folder: `git status --short`, search each file for every expected change, and compare the deletions in `git diff --stat <commit before it ran>` with the plan. Plain `git diff` misses new, staged and committed work | None there: [send one message](#one-message-to-a-helper-that-stopped-early), else do it yourself. More lines gone than planned: [replace-edit-deleted-blocks.md](references/replace-edit-deleted-blocks.md) |
| commits | the remote, then unpushed commits, then the folder: [commands](#commits-look-at-the-remote-too) | Send out only the missing steps, and say what is already committed. Not with `resumeFromRunId`: it runs everything after the failed step again |
| files | which expected files are missing, empty or broken: [commands](#files-decide-reruns-from-the-disk) | Rerun only those |
| a pull request | `gh pr view <n> --json state,mergedAt,mergeable,statusCheckRollup` | Still open: [finish it](#finish-its-pull-request). CLOSED without `mergedAt`: not landed; find out who closed it and why before you redo it |
| a message or a review | the partial `<result>` in the failure notice, then its transcript | [Send one message](#one-message-to-a-helper-that-stopped-early); then [check its details](#check-the-details-of-a-blocking-finding) |
| a workflow result | `journal.jsonl` in the run's `Transcript dir:` | [workflow-failures.md](references/workflow-failures.md) |

**Empty is not "nothing found".** A missing, empty, `null` or "blocked" result means that you do not know
yet. Counted as "no problems", it hides both the finding and the work.

### Commits: look at the remote too

A helper that pushes after each stage can die with most of its work on the remote and an empty folder.
Whoever checks only the folder does the work twice and can overwrite the pushed commits.

```bash
git fetch origin || echo "FETCH FAILED: the remote is unknown"
git log --oneline origin/main..origin/<branch>
gh pr list --head <branch> --state all
# committed here, never pushed
git log --oneline <branch> --not --remotes=origin
# what its folder holds, also on no branch or on a branch with another name
git -C "<its folder>" status -sb
git -C "<its folder>" log --oneline HEAD --not --remotes=origin
```

If `origin/<branch>` does not exist, it was never pushed, or it was deleted after a merge. The pull request
list says which. If its folder is on a branch with another name, ask again with that name.

### Files: decide reruns from the disk

A helper usually writes its file first and dies on its last message. In one run 20 helpers reported a
failure, and more than half of them had written their file.

```bash
# how many you sent out
N=28
for n in $(seq -w 1 "$N"); do
  f="<folder of this run>/chunk_$n.json"
  [ -s "$f" ] || { echo "MISSING $n"; continue; }
  # for JSON files only
  python3 -m json.tool "$f" >/dev/null 2>&1 || echo "BROKEN $n"
done
```

- Give each helper a fixed absolute path, in a new folder for each run: an old file would count as done.
- Look inside very small files. They can be stubs.
- Commit the files if the session may end before the rest is there.

## Before you run anything again

- **"Server is temporarily limiting requests (not your usage limit) · Rate limited"**: too many at once.
  Rerun only what is missing, at most 5 at a time (what worked on one account, not a published limit), on
  a smaller model if it can do the task. Next time send one small group first, to prove the prompt.
- **"You've hit your session limit · resets ..."**: until that time every retry dies at once. Wait, then
  rerun only what is missing.
- **One step died three times**: do not send it a fourth time. It is too big for one helper. Split it, or
  do it yourself in small checked steps.
- **Several helpers in one folder** do not commit, or they race for git's index. You add the exact files
  of each. Run the full tests when nobody is writing, and before you commit.
- **One helper with a long job** commits and pushes after each stage, so that a death costs one stage.

## One message to a helper that stopped early

After `API Error: Response stalled mid-stream` or an empty last message, write to the same agent, by its id.
It still has all it read; a new one pays for that again. Leave its files alone until it answers or fails.

> Your run was cut off. Finalize now from what you have, as <format>. Include your position on <points from
> the partial result>. Do not consult an advisor, start helpers or read files again.

It often stalled in one of those three, and would again. If one named check is still missing, write
"continue with <that check>" instead. If the branch or the input has changed since, say what changed, and
check the conclusions it touches. If the agent cannot be resumed, give a new one the partial result and
only the missing part.

## Finish its pull request

Helpers often stop while checks run, after posting a finding, or after a push. First make sure that it
[has stopped](#has-it-really-stopped) and that no review finding is open. Then:

```bash
gh pr checks <n> --watch --interval 20 &&
  gh pr merge <n> --squash --match-head-commit <sha>
# must say MERGED
gh pr view <n> --json state,mergedAt
```

- The `&&` merges nothing after a red check, or when there is no check. `<sha>` is the full id of the
  commit you reviewed, so a later push stops the merge.
- Leave out `--delete-branch`. It also deletes the local branch, and it can close every open pull
  request based on this one ([check first](../stacked-pr-base-branch-deletion-auto-closes-dependent/SKILL.md#delete-the-branch-only-through-this-check)).
- A label that starts the deploy goes on before the merge. Afterwards check that the issue is closed.
- In the next brief: "Done means that `gh pr view` says MERGED. If you stop earlier, say what is left."
- Your own status goes old too. One session wrote "still waiting to land" seven hours after the merge.
  Read the state again before you mention it. Count merges with
  `gh pr list --state merged --limit 200 --search "merged:>=<date>"`, not from reports: without a limit it
  shows only 30.

## Is what a checker says true?

### Check the details of a blocking finding

Open every cited line, name and count in the commit that was reviewed. One finding was called blocking
because of calls at three line numbers, and those lines held unrelated code. Zero search hits prove
nothing until the search covers both quote styles and calls split over lines.

- Details wrong, point right: lower the severity if it rested on those details. A real bug with one wrong
  line number stays as serious as it was. Say in the pull request what you changed.
- Details right: fix those cases, and claim no more than you found. Both wrong: drop it.

### Give a checker the full source and the diff

A fact-checker that got a summary, or some of the files, says "unsupported" or "fabricated" when it means
"I was not shown it". Read its caveats, and search the complete originals before you delete a claim.

- Give complete originals, or paths it can open, never your notes about them. With several checkers, each
  one needs every source for its claims, or the source written beside each number.
- If you must cut a source, name what is missing and ask for UNVERIFIABLE there.
- A reviewer without a shell cannot run `gh pr diff`. It comes back blocked, or reviews `main`. Blocked is
  not clean. Write `git diff <base>...<branch>` (three dots) to a file, give it that file and a
  checkout of the branch, and say that it has no shell.

### Two sessions that repeat one summary are one witness

- Before you pass on "nothing does X", search for X yourself.
- "The platform does not allow it" needs a source. Ask for it before you drop the option.
- After a run, check what happened (processes started, rows written), not what was asked for.

Also covers: agent-replace-edit-silently-deletes-neighbouring-blocks, code-review-subagent-fabricates-specifics-to-inflate-severity,
credit-stall-mid-orchestration-revive-collision, factcheck-subagent-needs-complete-sources,
parallel-subagent-fanout-rate-limit-recover-from-disk, subagent-reports-complete-but-pr-unmerged,
workflow-deterministic-compute-as-script-not-stall-prone-agent, workflow-schema-agent-retry-cap-oversized-payload,
workflow-schema-agents-empty-loop-under-ratelimit, workflow-standalone-schema-agent-crash-and-args-string.
