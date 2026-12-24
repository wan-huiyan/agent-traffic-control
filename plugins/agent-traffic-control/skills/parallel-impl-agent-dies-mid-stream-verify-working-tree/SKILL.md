---
name: parallel-impl-agent-dies-mid-stream-verify-working-tree
listing_tier: name-led
description: |
  An agent ends with a stalled or empty reply yet shows completed, or before committing work from parallel agents.
author: Claude Code
version: 1.4.0
date: 2026-12-24
symptom_area: sub
symptom: "`API Error: Response stalled mid-stream`, or an agent marked completed whose file is untouched."
first_step: "Check `git status` and grep for each expected change before committing anything."
---

# Parallel impl agent dies mid-stream — verify the working tree, not "completed"

## When to reach for this

A dispatched parallel implementation subagent can die mid-stream and leave ZERO durable output while the harness still reports the task "completed". Use when: (1) you fanned out 2+ foreground impl agents (Agent/Task tool) to edit code in one repo, (2) one returns `API Error: Response stalled mid-stream` / an empty or truncated final message, possibly alongside a background "<task> completed (exit code 0)" notification, (3) you're about to integrate or commit their combined work. The "completed" status is a LIE here — the agent may have written nothing (target file untouched, no test created, its self-made todos all still pending). ALWAYS reconcile each agent's CLAIMED work against the actual working tree (`git status`, grep the target file for the expected change) before integrating; the healthy sibling's work is usually intact, so finish the dead agent's task yourself if one finalize-only message to it brings nothing. Sister to subagent-reports-complete-but-pr-unmerged (work done, integration skipped) and to a stall that later resolves, where the original wakes up and races its replacement (see "Also covers" below). Pairs with agents that do not commit while one integrator adds their work path by path, which is what makes this degrade gracefully. ALSO covers the INVERSE outcome — see "Variant: the agent died but the work SURVIVED" — where a long single-owner pipeline agent commits+pushes per stage, so a mid-stream death leaves finished stages already on the remote. There, redoing the task from scratch duplicates landed work: reconcile against `origin/<branch>` and open PRs BEFORE the working tree, re-dispatch only the missing stages, never `resumeFromRunId` (it re-runs everything downstream), and after the SAME stage dies 3 times do it in the main loop. AND the REVIEWER/ANALYST variant — see "Variant: the dead agent's product was its final MESSAGE" — where the right move is neither redo nor re-dispatch: the agent's transcript survives, the failure notification carries its partial result, and a SendMessage resume ("finalize from what you have; no advisor consults; no re-reading") recovers the complete deliverable in one cheap turn.

## Problem
You dispatch N foreground implementation agents in parallel (disjoint files). One comes
back with `API Error: Response stalled mid-stream` (or an empty/truncated report), and the
harness may even emit a background "<task> completed (exit code 0)" line. If you trust that
and integrate, you ship a hole: the agent wrote NOTHING — its target route is untouched, no
test file exists, the todos it created for itself are all still `pending`.

## Context / Trigger Conditions
- 2+ parallel `Agent`/`Task` impl agents editing code in one repo.
- One returns a stall/timeout/empty final message; `subagent_tokens` ~0; a "completed" status.
- You're about to run a combined `git add`/commit or a whole-repo check across both outputs.

## Solution
1. **Reconcile claimed-vs-actual before integrating.** For each agent: `git status --short`
   and grep its target for the expected change (e.g. `grep -n buildResponse handler.ts`).
   A missing edit + no new test file = the agent died; "completed (exit 0)" was the harness
   reporting the shell wrapper exited, NOT the work landing.
2. **Try one message, then finish the task yourself.** A mid-stream API death may leave nothing
   to resume. If you still have the agent's id, send one finalize-only message and leave its files
   alone until it answers or fails. Otherwise you have full context: do it in the main loop (or
   redispatch a fresh agent with the same brief).
3. **It degrades gracefully because of the orchestration guardrails:** agents do NOT commit
   and do NOT run whole-repo type-check (avoids git-index races + cross-agent `tsc`
   false-positives on half-written files); the orchestrator does path-scoped
   `git add <exact files>` per unit + the full check at integration. So the survivor's work
   is clean and committable independent of the casualty.

## Variant: the agent died but the work SURVIVED (checkpointed pipelines)

The headline case above is the *shared-file* orchestration, where agents deliberately don't
commit — so a death means zero durable output. The **inverse** case is just as common and the
recovery is completely different: a long, single-owner pipeline agent whose stages each
`git commit && git push` before moving on. When that agent dies mid-stream, the finished stages
are **already on the remote**. Treating it like the headline case — redoing the task from
scratch — duplicates work and can clobber pushed commits.

**So the reconcile step (Solution 1) has to look in the right place.** Working-tree-only checks
lie here in the other direction: the agent's worktree may be gone or reset while its commits sit
safely on `origin`. Check, in this order:

```sh
git fetch origin
# which stages actually landed?
git log --oneline origin/main..origin/<branch>
# did it get as far as opening a PR?
gh pr list --head <branch> --state all
# committed on this machine, never pushed?
git log --oneline <branch> --not --remotes=origin
# only NOW look at the tree
git -C "<the agent's worktree>" status --short
```

Then **re-dispatch only the missing stages**, with a brief that states what's already committed.

**Do not use workflow resume.** `resumeFromRunId` re-runs everything downstream of the first
changed call, not just the failed stage — for a checkpointed pipeline that means re-doing landed
work. A targeted mini-workflow covering only the gap is correct.

**The 3-strike escalation rule.** If the *same stage* dies three times, stop re-dispatching and do
it in the main loop in small, individually-verified steps. Three failures on one stage is evidence
the stage is too large for one agent context (oversized payload, long tool chains, big file
rewrites), and a fourth dispatch will fail the same way. Breaking the stage into individually verified steps can recover progress
without repeating the same oversized dispatch.

**Design implication — pick the guardrail that matches the work.** Neither pattern is universally
right:

| Work shape | Guardrail | Failure mode it buys |
|---|---|---|
| N agents editing SHARED files in parallel | agents do NOT commit; orchestrator integrates path-scoped | death = no output, but no index races or half-written cross-checks |
| ONE agent, long serial pipeline, stall-prone | agent commits + pushes per stage | death = partial-but-durable progress; resume by re-dispatching the gap |

Choose per-stage commits whenever the work is long enough that a mid-stream death is likely and
the agent owns its files exclusively.

## Verification
`git status` + a grep of each target shows exactly the expected edits from the SURVIVING
agents and nothing from the dead one; after you finish the dead one's task, the full suite +
type-check pass before any commit.

## Variant: the dead agent's product was its final MESSAGE (reviewer/critic/analyst) — resume-finalize, don't redo

When the stalled agent is a REVIEWER, CRITIC, or ANALYST — its deliverable is a structured
final message, not file edits — the impl-agent playbook (verify tree, redo the task) wastes
the whole review: there is no working tree to check, and re-dispatching re-pays the full
read-and-reason cost. The recovery is different and nearly free:

1. **Read the failure notification's `<result>` before deciding anything.** A mid-stream
   stall often lands AFTER the analysis is done and BEFORE the write-up — the partial result
   in the notification can already contain findings that matter to the result.
2. **SendMessage the SAME agent id** — it resumes from its full transcript — with a
   finalize-only prompt: "Your run stalled mid-stream. FINALIZE now from what you already
   have — do NOT consult any advisor, spawn subagents, or re-read files; write the findings
   list directly in the specified format." Closing the expensive paths matters: the stall
   often happened INSIDE one of them (an advisor consult), and an unconstrained resume can
   stall the same way again.
3. **Name the specific partial-result threads you want finalized** ("include your positions
   on X, Y, Z from your interrupted notes") so nothing silently drops between the partial
   and the final.

Synthetic example: a reviewer finishes its analysis but stalls while writing
its final report. A finalize-only message to the same resumable agent asks it to
write from its existing notes. This recovers the deliverable without repeating
its reading. This is distinct from `resumeFromRunId`, a workflow-level operation
that can repeat downstream work.

**Sub-variant — interrupted by a session or credit limit:** if the platform retains
the agent transcript, it may be possible to resume after the limit resets. Inspect
the partial result first. Use "finalize" when analysis is complete and "continue"
when an identified computation or verification step remains. Specify the missing
step and avoid unnecessary re-reading or additional delegation.

If the branch or input artifacts changed during the interruption, state that delta
in the resume message. Re-check affected conclusions against the changed inputs.
Transcript recovery depends on platform support; when no resumable transcript
exists, redispatch only the missing work from the recovered evidence.

## Notes
- The lie is specifically "completed (exit 0)" on the shell *wrapper*, not on the agent's
  work. Same family as subagent-reports-complete-but-pr-unmerged — different gap: there the
  code exists but the PR isn't merged; here the code was never written.

## References
- See also: subagent-reports-complete-but-pr-unmerged.

## Also covers

Also covers: agent-replace-edit-silently-deletes-neighbouring-blocks, credit-stall-mid-orchestration-revive-collision.

### An agent's edit deleted blocks you never mentioned

An agent's diff deletes far more lines than planned, or a function you never mentioned is gone. In a
large file with similar blocks, its search-and-replace matched text that starts in one block and ends
in another. The edit tool reports success and the file may still compile.

```bash
f="<large file, relative to this folder>"; base=<commit before the agent ran>
decl='^[[:space:]]*([[:alnum:]_@()]+[[:space:]]+)*(struct|class|enum|protocol|extension|func|def|function|interface|type) '
# an error here means nothing was compared
git cat-file -e "${base}:./$f" && {
  diff <(git show "${base}:./$f" | grep -E "$decl") <(grep -E "$decl" "$f")
  # deletions should match the plan’s size
  git diff --stat "$base" -- "$f"
}
```

In the first list, every line that starts with `<` is a declaration that is gone, and must be a planned removal.
Anything missing that the plan did not remove is a stop: copy the file aside, restore it, and redo the
change with a match that occurs once. Steps and the measured case: [references/replace-edit-deleted-blocks.md](references/replace-edit-deleted-blocks.md).

### Agents froze on a billing or connection failure

Do not start replacements yet. Agents frozen by a credit, network or MCP failure can wake up when it
clears, and then two agents work on one branch. For each old agent, check three things first:

```bash
# macOS. On Linux use stat -L -c with the format %y %s
stat -L -f "%Sm  %z bytes" "<the agent's output file>"
git -C "<worktree>" status -sb; git -C "<worktree>" log --oneline origin/main..HEAD
gh pr list --state all --head <branch> --json number,state,mergedAt
```

Changed in the last 2 minutes: it is alive, wait. No change for more than 5 minutes: probably stalled,
unless its last call is a long command such as a test run. Stop the old agent before you start a
replacement. Merged: nothing to redo. Which state means what, and the brief for a replacement:
[references/stalled-agents-that-wake-up.md](references/stalled-agents-that-wake-up.md).
