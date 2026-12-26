# All skills

All 28 skills in the `agent-traffic-control` plugin, grouped by the moment they belong to. To search by
error message or by what you see on screen, use
[the symptom page](../plugins/agent-traffic-control/skills/find-by-symptom/SYMPTOMS.md) instead. 21 are listed for Claude and
7 are hidden; a hidden skill is reached by opening its file.

Looking for a name that is not here? [MOVED.md](MOVED.md) says where every old one went.

| Skill | Role |
|---|---|
| [**find-by-symptom**](../plugins/agent-traffic-control/skills/find-by-symptom/) | The index: search by what you see, then open the skill it names. |

## The six buckets

### A. Claiming and handing over work

| Skill | Role |
|---|---|
| [**gh-issue-claim-coordination**](../plugins/agent-traffic-control/skills/gh-issue-claim-coordination/) | Claim an issue with an assignee, a `wip` label and this session's id, so a second session stops even on the same GitHub login. The bundled `claim.py` posts the claim, reads it back and prints `CLAIMED` or `STOP`. Stale-claim sweep and release included. |
| [**verify-live-prod-before-shipping-superseded-fix**](../plugins/agent-traffic-control/skills/verify-live-prod-before-shipping-superseded-fix/) | A parallel session already shipped a (often better) fix for the same live-prod artifact while you built yours — verify current prod state before redoing or overwriting. Also covers the case where you built NOTHING and the deliverable is an ASSESSMENT ("do not deploy"): pin the base SHA at the start and diff it against main before publishing the verdict. |
| [**recover-killed-session-from-transcript-and-worktree**](../plugins/agent-traffic-control/skills/recover-killed-session-from-transcript-and-worktree/) | Recover a prior session's work, plan, and failure-cause from its transcript + worktree after it crashed or was killed mid-task. If that session itself is resumed, the [`resume-gate`](../plugins/agent-traffic-control/hooks/resume-gate/) hook warns you; a new session gets no warning. |
| [**usage-limit-handoff-one-page-with-paste-in-starters**](../plugins/agent-traffic-control/skills/usage-limit-handoff-one-page-with-paste-in-starters/) | An account's usage limit is near and another account must pick up live workstreams. Start the handover early; one durable page, workstreams in start order, a paste-in starter line each, a "live right now" section for loops, holds and uncommitted edits, and a pointer in the memory index. |

### B. Worktrees and shared checkouts

| Skill | Role |
|---|---|
| [**pre-dispatch-agent-isolation-parameter-not-prompt**](../plugins/agent-traffic-control/skills/pre-dispatch-agent-isolation-parameter-not-prompt/) | Before fanning out agents that will commit, confirm the dispatch CALL carries `isolation: "worktree"` — a prompt sentence telling each agent it is isolated creates nothing — and make every agent print its toplevel + branch as its first bash call. Prevention only — the recovery pages it links are what this looks like once it has already happened. |
| [**dispatched-bash-agent-git-checkout-clobbers-uncommitted-edit**](../plugins/agent-traffic-control/skills/dispatched-bash-agent-git-checkout-clobbers-uncommitted-edit/) | A verification/review subagent you dispatched runs `git checkout/restore/stash` and wipes your uncommitted edits — forbid or sandbox destructive git in dispatched agents. |
| [**worktree-does-not-isolate-shared-installed-artefacts**](../plugins/agent-traffic-control/skills/worktree-does-not-isolate-shared-installed-artefacts/) | A worktree isolates the SOURCE TREE only — a simulator install keyed by bundle id, DerivedData keyed by project path or a tool cache keyed by version string is shared by every worktree, so a run can exercise ANOTHER worktree's artefact and say nothing. |
| [**injected-claude-md-is-the-worktrees-copy-not-mains**](../plugins/agent-traffic-control/skills/injected-claude-md-is-the-worktrees-copy-not-mains/) | The instruction file in your context is the copy in the checkout the session STARTED in — a long-lived worktree's can be weeks behind, so every house rule you quote may be retired. The failure inverts: the file on the default branch is usually right and your injected copy is the stale thing, so the bug report points at the wrong artefact. A retired copy is often LONGER (correction notes accumulate until a rewrite deletes them), and compaction re-injects the same bytes. Settle it with `git show origin/main:CLAUDE.md`. |
| [**deploy-from-stale-worktree-silent-rollback**](../plugins/agent-traffic-control/skills/deploy-from-stale-worktree-silent-rollback/) | Deploying from a worktree whose HEAD predates merged PRs silently rolls back prod — build context is the filesystem, not the git ref. |
| [**safe-bulk-worktree-branch-cleanup**](../plugins/agent-traffic-control/skills/safe-bulk-worktree-branch-cleanup/) | Bulk-clean stale worktrees and branches. A program says SAFE, KEEP, ASK or CANNOT READ for each one from its files and its pull request, not from ancestry (`git branch --merged` lies after a squash), and deletes nothing. |

### C. Parallel pull requests

| Skill | Role |
|---|---|
| [**pr-conflict-from-mid-flight-merges**](../plugins/agent-traffic-control/skills/pr-conflict-from-mid-flight-merges/) | Mid-flight merges of unrelated PRs creating cascading conflicts on your branch — the rebase recipe, plus why a stated COUNT is the one reconciliation where taking either side of the conflict is wrong. |
| [**check-a-stale-branch-is-not-undoing-newer-main-work**](../plugins/agent-traffic-control/skills/check-a-stale-branch-is-not-undoing-newer-main-work/) | A branch cut from an old main silently reverts files or ledger rows that landed afterwards, with no conflict; and the measuring half: a stale local `main` ref makes a correct three-dot diff report dozens of files you never touched. *Merged from four skills on 2026-11-22.* |
| [**synthetic-id-collision-rebase**](../plugins/agent-traffic-control/skills/synthetic-id-collision-rebase/) | Two sessions both claimed the same numeric ID (tracker entry, ADR number, fixture row) — rename + propagate during rebase. |

### D. What agents report

| Skill | Role |
|---|---|
| [**subagent-reports-complete-but-pr-unmerged**](../plugins/agent-traffic-control/skills/subagent-reports-complete-but-pr-unmerged/) | Subagent's "✅ done" doesn't mean the PR landed — verify merge state, not report state. |
| [**owner-judges-two-versions-blind**](../plugins/agent-traffic-control/skills/owner-judges-two-versions-blind/) | Somebody will compare two versions without knowing which is which, while several sessions write to them all day. Agree the size first, lock the rules before any result, and give every session the list of what nobody may say. |
| [**parallel-impl-agent-dies-mid-stream-verify-working-tree**](../plugins/agent-traffic-control/skills/parallel-impl-agent-dies-mid-stream-verify-working-tree/) | A dispatched parallel impl subagent can die leaving ZERO output while the harness still reports "completed" — verify the working tree, don't trust the status. |
| [**code-review-subagent-fabricates-specifics-to-inflate-severity**](../plugins/agent-traffic-control/skills/code-review-subagent-fabricates-specifics-to-inflate-severity/) | A review subagent reports a HIGH/BLOCKING finding citing specific evidence (line numbers, call counts) that doesn't exist — verify the cited specifics before gating a merge; demote on fabrication. |
| [**design-subagent-with-plan-schema-executes-and-deploys-live-infra**](../plugins/agent-traffic-control/skills/design-subagent-with-plan-schema-executes-and-deploys-live-infra/) | A "design/judge" subagent handed a plan schema can execute it and deploy live infrastructure — constrain it to proposing. |
| [**prove-test-failures-pre-existing-via-clean-worktree**](../plugins/agent-traffic-control/skills/prove-test-failures-pre-existing-via-clean-worktree/) | Before panic-debugging (or waving off) test failures in files your diff never touched, prove they're pre-existing by replaying against a clean worktree. |

### E. Merging

| Skill | Role |
|---|---|
| [**verify-a-squash-merge-by-content-not-lineage**](../plugins/agent-traffic-control/skills/verify-a-squash-merge-by-content-not-lineage/) | After a squash merge, `is-ancestor` says MISSING, the merge output lists files you never touched as created, or untracked leftovers block `git pull`. Check by content, not ancestry. *Merged from three skills on 2026-11-22.* |
| [**gh-pr-merge-worktree-checkout-trap**](../plugins/agent-traffic-control/skills/gh-pr-merge-worktree-checkout-trap/) | `gh pr merge` prints an error because `main` is checked out in another worktree. The merge on GitHub has usually already happened, so check the pull request before running it again. |
| [**stacked-pr-base-branch-deletion-auto-closes-dependent**](../plugins/agent-traffic-control/skills/stacked-pr-base-branch-deletion-auto-closes-dependent/) | When a stacked PR's base branch is deleted (or auto-deleted by GitHub on merge), the dependent PR auto-closes — even if it had unmerged code. Re-target before the base disappears. |
| [**prep-pr-close-keyword-auto-closes-issue**](../plugins/agent-traffic-control/skills/prep-pr-close-keyword-auto-closes-issue/) | A prep/scaffolding PR with a `Closes #X` keyword auto-closes the issue on merge — even though the feature isn't done. Use `Refs #X` for prep PRs; reserve `Closes` for the PR that actually ships the feature. |
| [**solo-repo-branch-protection-stable-gate-and-self-merge**](../plugins/agent-traffic-control/skills/solo-repo-branch-protection-stable-gate-and-self-merge/) | Configure branch protection on a solo-maintained repo so red changes can't reach main, without locking yourself out — stable aggregation gate vs matrix check names, require-PR, self-merge with zero reviewers. |

### F. Queues, fan-outs and waiting

| Skill | Role |
|---|---|
| [**control-tower**](../plugins/agent-traffic-control/skills/control-tower/) | The coordinator's playbook for one session that runs the pull request queue, a serial shared test machine, a shared laptop and many peer agents: batch small pull requests, drop duplicate test jobs, probe candidates against current main, stack batches one deep, take a census when a batch is built and refresh it at the flip, copy results off self-deleting cloud machines as they land, take turns on the laptop in writing, and end each turn with a status tally. It opens with one command, `wake_check.py`, that answers the wake-up checks a program can answer, then what to do for each ACT, the checks that need judgement, and a map of the lessons. |
| [**parallel-subagent-fanout-rate-limit-recover-from-disk**](../plugins/agent-traffic-control/skills/parallel-subagent-fanout-rate-limit-recover-from-disk/) | Large parallel subagent fan-outs hit a server-side rate limit AND the return status lies about what got written — recover the produced files from disk. |
| [**poll-loop-treats-an-unreadable-status-as-finished**](../plugins/agent-traffic-control/skills/poll-loop-treats-an-unreadable-status-as-finished/) | A watch loop on a long-running remote job decides "finished" by taking one field out of the status reply and testing that it is not empty — so an error line, a truncated reply, or the first reading after the machine slept passes the test and a still-running job is reported terminal. Parse a completion fact from a closed set, keep UNKNOWN as its own state, and re-read the job itself before acting on the verdict. |

## The second plugin: `research-lanes`

Optional, installed on its own. `research-lane-coordinator` (Research Garden) keeps one record of
evidence and handoffs across several lines of investigation. `learning-loop` turns an evidenced
failure or correction into one tested change. Neither grants new permissions.

For a direct Codex installation, copy both folders from
[`plugins/research-lanes/skills/`](../plugins/research-lanes/skills/) side by side into the host's
skills directory, so their relative links resolve.

## When NOT to reach for this toolkit

- **Routine single-session work** with no coordination need. The protocols are overhead with no benefit.
- **Cross-team coordination across separate repos** (real merge-queue territory) — out of scope.

## Related

- **[dashboard-audit-toolkit](https://github.com/wan-huiyan/dashboard-audit-toolkit)** — synchronous end-to-end audit for live data dashboards. Pairs naturally with this toolkit when you ship audit fix-bundles via parallel PRs.
- **[overnight-workflows](https://github.com/wan-huiyan/overnight-workflows)** — autonomous overnight loops for review polishing and insight discovery.
- **`superpowers`** (Anthropic) — the `dispatching-parallel-agents` skill there pairs naturally with `gh-issue-claim-coordination` here.
