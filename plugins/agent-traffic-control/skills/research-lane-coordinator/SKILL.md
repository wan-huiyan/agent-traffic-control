---
name: research-lane-coordinator
description: Coordinate research lanes, evidence and PR handoffs. Use for multi-session research; skip routine edits.
disable-model-invocation: true
symptom_area: other
symptom: "Several research lanes need one record of evidence and handoffs."
first_step: "Keep one progress record linking each goal to its evidence, owner and next step."
---
# Research Garden

The stable invocation name remains `research-lane-coordinator` so existing links and task prompts keep working.

Use this as a working aid, not a fixed ceremony. Scale coordination to the question; one agent is enough when work cannot profitably split. The user's goals and current repository instructions take precedence over examples and workflow preferences here.

## Start from the real state

Read the owner's goals and latest handoff, then reconcile relevant current code, merged work, open PRs, active writers and saved experiments. Keep one progress record linking each original goal to its evidence, limitation, owner and next action. A side discovery must not erase an unfinished goal.

For lane ownership, worker briefs and the boundary with a separate PR-queue coordinator, read [coordination](references/coordination.md). Use the project's existing queue and release procedure. Research acceptance, merged content and verified deployment are separate claims.

For model choice, reasoning escalation, context reuse and fan-out cost, read [dispatch and effort](references/dispatch-and-effort.md). These are choices within the host and owner’s permissions, not a fixed model ladder.

## Explore different questions in parallel

Select independent angles that could change the decision: for example, whether the measurements represent the intended outcome; whether better alternatives can be constructed; whether a learned selector chooses better alternatives; and whether data/feedback reaches the next experiment intact. These are examples, not mandatory lanes.

Give each worker a bounded question, pinned baseline and inputs, owned files, evidence required, resource limit and stop condition. Include relevant prior failures and owner corrections. Use small briefs and durable artifacts rather than copying the full session into every worker. Never override a worker's higher-priority instructions to save time. Honor the host's delegation and model-selection permissions.

Check exact outputs before accepting summaries. Preserve failed attempts and incomplete-search limits. Investigate conflicting signals before increasing model capacity or tightening a gate. Keep tuning separate from held-out evaluation and report the population and data versions beside each result.

## Convert progress into a decision

Compare alternatives under the same meaningful conditions. A better pooled score does not necessarily improve the user-facing shortlist or delivered result. When owner judgment is needed, show distinct, exactly identified alternatives using the agreed review method; never inherit a grade from a changed artifact.

Choose the next useful experiment, prepare a tested implementation for the queue coordinator, or document the limiting evidence. Do not continue a losing branch solely to keep agents busy. At a stop, preserve process state, artifacts, resource use and exact continuation steps outside temporary-only storage.

## Improve this workflow when experience warrants it

After a material failure, owner correction, contradiction, surprising result or handoff that reveals a material gap, use [Learning Loop](../learning-loop/SKILL.md). Capture evidence first; reproduce or qualify the proposed cause; compare a narrow change with the current procedure; retain, revise or retire the guidance based on outcomes. Do not add a permanent rule merely because a single run disappointed.

Routine handoffs need only a continuity checkpoint; no correction event is required when nothing material was learned. A user request to improve this workflow can itself authorize the relevant local correction; do not ask again when that scope is already clear. It does not authorize unrelated memory changes.

When a measurement run ends, read the layer that failed before reporting it: a job can list as SUCCEEDED while the work inside it produced nothing, because a forked worker was killed for memory and the parent recorded the failure and exited 0. See [`job-reports-success-while-its-worker-was-oom-killed`](../job-reports-success-while-its-worker-was-oom-killed/SKILL.md) for the counters that make such a kill counted rather than inferred, and for why per-process peak figures cannot be summed.

Before a lane's finding reaches the owner, check it against the document it came from rather than against your own summary of it: a claim that was true in an audit arrives wider in the page built from it when a verb changes on the way. See [`relayed-claim-widens-and-two-relays-are-one-witness`](../relayed-claim-widens-and-two-relays-are-one-witness/SKILL.md) for the word-for-word diff that catches it, for why a figure-checking verifier passes it, and for why two sessions repeating a claim from one shared summary are one witness rather than two.

This is an event-driven loop within authorized work, not a background scheduler or permission to rewrite arbitrary memory. Local workflow edits can proceed within an explicit maintenance grant; publishing, changing owner policies or touching unrelated memory requires the applicable authority. For memory-hygiene compatibility, use [the integration notes](references/memory-hygiene.md).

## Related skills

- [`usage-limit-handoff-one-page-with-paste-in-starters`](../usage-limit-handoff-one-page-with-paste-in-starters/SKILL.md): open with Read when the account's usage limit is near and another account must pick up the live lanes.
