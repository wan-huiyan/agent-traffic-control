# Old names: where each one is now

Version 2.0.0 (2026-12-24) went from 124 skills to 27 in this plugin. Nothing was deleted: notes were
merged into a longer skill, retired to [`archive/`](../archive/), or moved to a second plugin that is now
retired too. If somebody's note cites one of the names below, this table says where to look.

To get an old skill back as it was, see [the changelog entry for 2.0.0](CHANGELOG.md).

## Merged into another skill (54)

What each note taught is in the skill named on the right, rewritten shorter, in its main page or its
`references/` folder. The old wording is at tag v1.60.0.

| Old name | Now part of |
|---|---|
| `agent-replace-edit-silently-deletes-neighbouring-blocks` | [`parallel-impl-agent-dies-mid-stream-verify-working-tree`](../plugins/agent-traffic-control/skills/parallel-impl-agent-dies-mid-stream-verify-working-tree/references/replace-edit-deleted-blocks.md#compare-the-outline) |
| `auto-merge-rearms-while-agent-live-kill-then-disarm-verify` | [`control-tower`](../plugins/agent-traffic-control/skills/control-tower/SKILL.md) |
| `batch-member-cites-a-path-only-a-non-member-adds` | [`control-tower`](../plugins/agent-traffic-control/skills/control-tower/SKILL.md) |
| `batch-merge-subject-is-not-evidence-a-member-landed` | [`control-tower`](../plugins/agent-traffic-control/skills/control-tower/SKILL.md) |
| `ci-leg-skipping-moves-minutes-it-does-not-remove-them` | [`control-tower`](../plugins/agent-traffic-control/skills/control-tower/SKILL.md) |
| `claude-code-projects-jsonl-worktree-fanout` | [`recover-killed-session-from-transcript-and-worktree`](../plugins/agent-traffic-control/skills/recover-killed-session-from-transcript-and-worktree/SKILL.md) |
| `clean-merge-lands-line-guard-on-a-value-neither-branch-predicted` | [`check-a-stale-branch-is-not-undoing-newer-main-work`](../plugins/agent-traffic-control/skills/check-a-stale-branch-is-not-undoing-newer-main-work/SKILL.md) |
| `concurrent-session-checkout-clobbers-shared-worktree` | [`dispatched-bash-agent-git-checkout-clobbers-uncommitted-edit`](../plugins/agent-traffic-control/skills/dispatched-bash-agent-git-checkout-clobbers-uncommitted-edit/SKILL.md) |
| `conflicted-pr-starts-no-ci-run-push-resolution-first` | [`control-tower`](../plugins/agent-traffic-control/skills/control-tower/SKILL.md) |
| `credit-stall-mid-orchestration-revive-collision` | [`parallel-impl-agent-dies-mid-stream-verify-working-tree`](../plugins/agent-traffic-control/skills/parallel-impl-agent-dies-mid-stream-verify-working-tree/references/stalled-agents-that-wake-up.md#is-it-alive) |
| `db-access-review-subagent-needs-explicit-probe-budget` | [`design-subagent-with-plan-schema-executes-and-deploys-live-infra`](../plugins/agent-traffic-control/skills/design-subagent-with-plan-schema-executes-and-deploys-live-infra/SKILL.md) |
| `docs-branch-off-feature-branch-smuggles-code` | [`check-a-stale-branch-is-not-undoing-newer-main-work`](../plugins/agent-traffic-control/skills/check-a-stale-branch-is-not-undoing-newer-main-work/SKILL.md) |
| `executed-prompt-not-retired-sibling-redoes-it` | [`gh-issue-claim-coordination`](../plugins/agent-traffic-control/skills/gh-issue-claim-coordination/SKILL.md) |
| `factcheck-subagent-needs-complete-sources` | [`parallel-impl-agent-dies-mid-stream-verify-working-tree`](../plugins/agent-traffic-control/skills/parallel-impl-agent-dies-mid-stream-verify-working-tree/SKILL.md#give-a-checker-the-full-source-and-the-diff) |
| `fan-out-cost-control` | [`control-tower`](../plugins/agent-traffic-control/skills/control-tower/SKILL.md) |
| `flask-debug-cross-worktree-edit-stale` | [`deploy-from-stale-worktree-silent-rollback`](../plugins/agent-traffic-control/skills/deploy-from-stale-worktree-silent-rollback/references/old-content-from-another-checkout.md#a-local-dev-server-keeps-serving-the-old-page) |
| `gh-pr-checks-exit-code-folds-a-by-design-red-wait-on-the-row` | [`control-tower`](../plugins/agent-traffic-control/skills/control-tower/SKILL.md) |
| `gh-pr-merge-unstable-state-needs-auto-and-watch-branch-deletes` | [`stacked-pr-base-branch-deletion-auto-closes-dependent`](../plugins/agent-traffic-control/skills/stacked-pr-base-branch-deletion-auto-closes-dependent/references/when-gh-refuses.md) |
| `git-diff-2dot-vs-3dot-merge-safety` | [`check-a-stale-branch-is-not-undoing-newer-main-work`](../plugins/agent-traffic-control/skills/check-a-stale-branch-is-not-undoing-newer-main-work/SKILL.md) |
| `git-stash-pop-pulls-unrelated-stash` | [`dispatched-bash-agent-git-checkout-clobbers-uncommitted-edit`](../plugins/agent-traffic-control/skills/dispatched-bash-agent-git-checkout-clobbers-uncommitted-edit/SKILL.md) |
| `harness-read-write-base-repo-path-in-worktree-stale-tree` | [`deploy-from-stale-worktree-silent-rollback`](../plugins/agent-traffic-control/skills/deploy-from-stale-worktree-silent-rollback/references/old-content-from-another-checkout.md#read-and-grep-disagree-on-line-numbers) |
| `isolate-subagent-verification-from-live-worktree` | [`dispatched-bash-agent-git-checkout-clobbers-uncommitted-edit`](../plugins/agent-traffic-control/skills/dispatched-bash-agent-git-checkout-clobbers-uncommitted-edit/SKILL.md) |
| `large-redesign-parallel-branch-collision-audit` | [`check-a-stale-branch-is-not-undoing-newer-main-work`](../plugins/agent-traffic-control/skills/check-a-stale-branch-is-not-undoing-newer-main-work/SKILL.md) |
| `merge-conflict-generated-files` | [`pr-conflict-from-mid-flight-merges`](../plugins/agent-traffic-control/skills/pr-conflict-from-mid-flight-merges/SKILL.md) |
| `merge-queue-thrash-stop-inflow-and-open-prs-as-drafts` | [`control-tower`](../plugins/agent-traffic-control/skills/control-tower/SKILL.md) |
| `merged-pr-not-deployed-gate-label-missing` | [`deploy-from-stale-worktree-silent-rollback`](../plugins/agent-traffic-control/skills/deploy-from-stale-worktree-silent-rollback/references/merged-but-not-deployed.md#find-out-whether-a-deploy-ran) |
| `multi-worktree-file-url-stale-content` | [`deploy-from-stale-worktree-silent-rollback`](../plugins/agent-traffic-control/skills/deploy-from-stale-worktree-silent-rollback/references/old-content-from-another-checkout.md#a-file-bookmark-still-shows-the-old-page-after-the-merge) |
| `orchestrator-rule-too-strict-stalls-agent-silently` | [`control-tower`](../plugins/agent-traffic-control/skills/control-tower/SKILL.md) |
| `parallel-gate-legs-killed-for-memory-count-cannot-see-ram` | [`control-tower`](../plugins/agent-traffic-control/skills/control-tower/SKILL.md) |
| `parallel-pr-scope-overlap-tiebreaker-delta-check` | [`gh-issue-claim-coordination`](../plugins/agent-traffic-control/skills/gh-issue-claim-coordination/references/two-pull-requests-same-job.md#read-both-diffs-before-you-choose) |
| `parallel-pr-template-fork-duplicates-moved-section` | [`check-a-stale-branch-is-not-undoing-newer-main-work`](../plugins/agent-traffic-control/skills/check-a-stale-branch-is-not-undoing-newer-main-work/SKILL.md) |
| `parallel-session-coedit-via-source-mtime-and-idempotent-rebuild` | [`pr-conflict-from-mid-flight-merges`](../plugins/agent-traffic-control/skills/pr-conflict-from-mid-flight-merges/SKILL.md) |
| `reland-work-that-missed-a-squash-merge` | [`check-a-stale-branch-is-not-undoing-newer-main-work`](../plugins/agent-traffic-control/skills/check-a-stale-branch-is-not-undoing-newer-main-work/references/after-a-squash-merge.md#the-work-really-is-missing-from-main) |
| `scheduled-fallback-check-cites-stale-task-id` | [`poll-loop-treats-an-unreadable-status-as-finished`](../plugins/agent-traffic-control/skills/poll-loop-treats-an-unreadable-status-as-finished/SKILL.md) |
| `session-context-runs-out-mid-brief-measure-first-hand-back-early` | [`usage-limit-handoff-one-page-with-paste-in-starters`](../plugins/agent-traffic-control/skills/usage-limit-handoff-one-page-with-paste-in-starters/SKILL.md) |
| `session-handoff-number-collision-with-unmerged-sibling` | [`pr-conflict-from-mid-flight-merges`](../plugins/agent-traffic-control/skills/pr-conflict-from-mid-flight-merges/references/same-number-twice.md#before-you-take-a-number) |
| `shared-file-redesign-parallel-author-serial-integrate` | [`check-a-stale-branch-is-not-undoing-newer-main-work`](../plugins/agent-traffic-control/skills/check-a-stale-branch-is-not-undoing-newer-main-work/SKILL.md) |
| `shell-pinned-to-deleted-worktree-cwd-blocks-git` | [`safe-bulk-worktree-branch-cleanup`](../plugins/agent-traffic-control/skills/safe-bulk-worktree-branch-cleanup/SKILL.md) |
| `stacked-pr-review-per-base-diff-and-attach` | [`stacked-pr-base-branch-deletion-auto-closes-dependent`](../plugins/agent-traffic-control/skills/stacked-pr-base-branch-deletion-auto-closes-dependent/references/review-a-stack.md) |
| `stale-batch-rebuild-from-members-not-merge-main` | [`control-tower`](../plugins/agent-traffic-control/skills/control-tower/SKILL.md) |
| `subagent-bash-cd-wrong-worktree` | [`pre-dispatch-agent-isolation-parameter-not-prompt`](../plugins/agent-traffic-control/skills/pre-dispatch-agent-isolation-parameter-not-prompt/SKILL.md) |
| `subagent-driven-branch-ref-froze-stranded-commits` | [`check-a-stale-branch-is-not-undoing-newer-main-work`](../plugins/agent-traffic-control/skills/check-a-stale-branch-is-not-undoing-newer-main-work/references/after-a-squash-merge.md#the-work-really-is-missing-from-main) |
| `subagent-pre-existing-misattribution` | [`prove-test-failures-pre-existing-via-clean-worktree`](../plugins/agent-traffic-control/skills/prove-test-failures-pre-existing-via-clean-worktree/SKILL.md) |
| `subagent-read-stale-worktree-needs-head-pin` | [`pre-dispatch-agent-isolation-parameter-not-prompt`](../plugins/agent-traffic-control/skills/pre-dispatch-agent-isolation-parameter-not-prompt/SKILL.md) |
| `test-pass-tied-to-a-tree-survives-a-clean-main-merge` | [`control-tower`](../plugins/agent-traffic-control/skills/control-tower/SKILL.md) |
| `verify-pytest-imports-worktree-not-primary-checkout` | [`worktree-does-not-isolate-shared-installed-artefacts`](../plugins/agent-traffic-control/skills/worktree-does-not-isolate-shared-installed-artefacts/SKILL.md) |
| `waiter-pgrep-matches-its-own-command-line` | [`poll-loop-treats-an-unreadable-status-as-finished`](../plugins/agent-traffic-control/skills/poll-loop-treats-an-unreadable-status-as-finished/SKILL.md) |
| `workflow-deterministic-compute-as-script-not-stall-prone-agent` | [`parallel-impl-agent-dies-mid-stream-verify-working-tree`](../plugins/agent-traffic-control/skills/parallel-impl-agent-dies-mid-stream-verify-working-tree/references/workflow-failures.md#the-agent-stalled-in-heavy-work) |
| `workflow-run-deploy-gate-fork-pr-ref-name-escalation` | [`solo-repo-branch-protection-stable-gate-and-self-merge`](../plugins/agent-traffic-control/skills/solo-repo-branch-protection-stable-gate-and-self-merge/SKILL.md) |
| `workflow-schema-agent-retry-cap-oversized-payload` | [`parallel-impl-agent-dies-mid-stream-verify-working-tree`](../plugins/agent-traffic-control/skills/parallel-impl-agent-dies-mid-stream-verify-working-tree/references/workflow-failures.md#calls-with-content-the-result-was-too-large) |
| `workflow-schema-agents-empty-loop-under-ratelimit` | [`parallel-impl-agent-dies-mid-stream-verify-working-tree`](../plugins/agent-traffic-control/skills/parallel-impl-agent-dies-mid-stream-verify-working-tree/references/workflow-failures.md#calls-without-content-a-rate-limit) |
| `workflow-standalone-schema-agent-crash-and-args-string` | [`parallel-impl-agent-dies-mid-stream-verify-working-tree`](../plugins/agent-traffic-control/skills/parallel-impl-agent-dies-mid-stream-verify-working-tree/references/workflow-failures.md#one-agent-took-the-whole-run-down) |
| `worktree-outer-ls-mistaken-for-main-state` | [`pre-dispatch-agent-isolation-parameter-not-prompt`](../plugins/agent-traffic-control/skills/pre-dispatch-agent-isolation-parameter-not-prompt/SKILL.md) |
| `worktree-write-abs-path-lands-in-parent-checkout` | [`pre-dispatch-agent-isolation-parameter-not-prompt`](../plugins/agent-traffic-control/skills/pre-dispatch-agent-isolation-parameter-not-prompt/SKILL.md) |

## Retired to `archive/` (41)

Not installed by the plugin. Each page starts with one line saying why it was retired.

| Old name | Read it at | One check kept in |
|---|---|---|
| `agent-refusal-with-evidence-beats-literal-compliance` | [archive/agent-refusal-with-evidence-beats-literal-compliance](../archive/agent-refusal-with-evidence-beats-literal-compliance/SKILL.md) | [`control-tower`](../plugins/agent-traffic-control/skills/control-tower/SKILL.md) |
| `cjk-structured-llm-output-truncates-json-needs-2x-tokens` | [archive/cjk-structured-llm-output-truncates-json-needs-2x-tokens](../archive/cjk-structured-llm-output-truncates-json-needs-2x-tokens/SKILL.md) | nowhere |
| `code-reviewer-subagent-no-bash-blocked-on-pr-diff` | [archive/code-reviewer-subagent-no-bash-blocked-on-pr-diff](../archive/code-reviewer-subagent-no-bash-blocked-on-pr-diff/SKILL.md) | [`parallel-impl-agent-dies-mid-stream-verify-working-tree`](../plugins/agent-traffic-control/skills/parallel-impl-agent-dies-mid-stream-verify-working-tree/SKILL.md#give-a-checker-the-full-source-and-the-diff) |
| `cross-worktree-spec-handoff-via-checkout-paths` | [archive/cross-worktree-spec-handoff-via-checkout-paths](../archive/cross-worktree-spec-handoff-via-checkout-paths/SKILL.md) | nowhere |
| `durable-script-copy-still-imports-the-session-scratchpad` | [archive/durable-script-copy-still-imports-the-session-scratchpad](../archive/durable-script-copy-still-imports-the-session-scratchpad/SKILL.md) | [`usage-limit-handoff-one-page-with-paste-in-starters`](../plugins/agent-traffic-control/skills/usage-limit-handoff-one-page-with-paste-in-starters/SKILL.md) |
| `extract-workflow-markdown-from-output-json` | [archive/extract-workflow-markdown-from-output-json](../archive/extract-workflow-markdown-from-output-json/SKILL.md) | [`parallel-impl-agent-dies-mid-stream-verify-working-tree`](../plugins/agent-traffic-control/skills/parallel-impl-agent-dies-mid-stream-verify-working-tree/references/workflow-failures.md#a-run-that-looks-finished-and-is-not) |
| `flatten-workflow-parallel-arrays-before-collecting` | [archive/flatten-workflow-parallel-arrays-before-collecting](../archive/flatten-workflow-parallel-arrays-before-collecting/SKILL.md) | [`parallel-impl-agent-dies-mid-stream-verify-working-tree`](../plugins/agent-traffic-control/skills/parallel-impl-agent-dies-mid-stream-verify-working-tree/references/workflow-failures.md#a-run-that-looks-finished-and-is-not) |
| `gh-pr-create-orchestration-cwd-wrong-head` | [archive/gh-pr-create-orchestration-cwd-wrong-head](../archive/gh-pr-create-orchestration-cwd-wrong-head/SKILL.md) | [`pre-dispatch-agent-isolation-parameter-not-prompt`](../plugins/agent-traffic-control/skills/pre-dispatch-agent-isolation-parameter-not-prompt/SKILL.md) |
| `gh-pr-pickup-designated-branch-supersede` | [archive/gh-pr-pickup-designated-branch-supersede](../archive/gh-pr-pickup-designated-branch-supersede/SKILL.md) | [`gh-issue-claim-coordination`](../plugins/agent-traffic-control/skills/gh-issue-claim-coordination/references/two-pull-requests-same-job.md#taking-over-another-pull-request-on-a-different-branch-name) |
| `gh-squash-merge-closes-only-one-issue` | [archive/gh-squash-merge-closes-only-one-issue](../archive/gh-squash-merge-closes-only-one-issue/SKILL.md) | [`stacked-pr-base-branch-deletion-auto-closes-dependent`](../plugins/agent-traffic-control/skills/stacked-pr-base-branch-deletion-auto-closes-dependent/SKILL.md#closing-words-before-an-issue-number) |
| `gha-pr-merge-ref-shows-upstream-changes` | [archive/gha-pr-merge-ref-shows-upstream-changes](../archive/gha-pr-merge-ref-shows-upstream-changes/SKILL.md) | [`pr-conflict-from-mid-flight-merges`](../plugins/agent-traffic-control/skills/pr-conflict-from-mid-flight-merges/SKILL.md) |
| `git-auto-maintenance-recurring-worktree-index-lock` | [archive/git-auto-maintenance-recurring-worktree-index-lock](../archive/git-auto-maintenance-recurring-worktree-index-lock/SKILL.md) | [`dispatched-bash-agent-git-checkout-clobbers-uncommitted-edit`](../plugins/agent-traffic-control/skills/dispatched-bash-agent-git-checkout-clobbers-uncommitted-edit/SKILL.md) |
| `git-worktree` | [archive/git-worktree](../archive/git-worktree/SKILL.md) | [`safe-bulk-worktree-branch-cleanup`](../plugins/agent-traffic-control/skills/safe-bulk-worktree-branch-cleanup/SKILL.md) |
| `guard-refuses-a-step-hand-it-to-the-person` | [archive/guard-refuses-a-step-hand-it-to-the-person](../archive/guard-refuses-a-step-hand-it-to-the-person/SKILL.md) | [`control-tower`](../plugins/agent-traffic-control/skills/control-tower/SKILL.md) |
| `handoff-prompt-stale-user-hint-newer-state` | [archive/handoff-prompt-stale-user-hint-newer-state](../archive/handoff-prompt-stale-user-hint-newer-state/SKILL.md) | [`recover-killed-session-from-transcript-and-worktree`](../plugins/agent-traffic-control/skills/recover-killed-session-from-transcript-and-worktree/SKILL.md) |
| `inherited-scope-doc-names-may-not-exist` | [archive/inherited-scope-doc-names-may-not-exist](../archive/inherited-scope-doc-names-may-not-exist/SKILL.md) | [`parallel-impl-agent-dies-mid-stream-verify-working-tree`](../plugins/agent-traffic-control/skills/parallel-impl-agent-dies-mid-stream-verify-working-tree/references/workflow-failures.md#before-a-long-fan-out) |
| `job-reports-success-while-its-worker-was-oom-killed` | [archive/job-reports-success-while-its-worker-was-oom-killed](../archive/job-reports-success-while-its-worker-was-oom-killed/SKILL.md) | [`poll-loop-treats-an-unreadable-status-as-finished`](../plugins/agent-traffic-control/skills/poll-loop-treats-an-unreadable-status-as-finished/SKILL.md) |
| `lesson-that-recurs-after-being-written-becomes-a-check` | [archive/lesson-that-recurs-after-being-written-becomes-a-check](../archive/lesson-that-recurs-after-being-written-becomes-a-check/SKILL.md) | [`learning-loop`](../archive/research-lanes/skills/learning-loop/SKILL.md#when-the-same-mistake-comes-back), itself retired since |
| `main-bash-cwd-persists-nested-worktree` | [archive/main-bash-cwd-persists-nested-worktree](../archive/main-bash-cwd-persists-nested-worktree/SKILL.md) | [`pre-dispatch-agent-isolation-parameter-not-prompt`](../plugins/agent-traffic-control/skills/pre-dispatch-agent-isolation-parameter-not-prompt/SKILL.md) |
| `multi-agent-skill-silent-phase-compression` | [archive/multi-agent-skill-silent-phase-compression](../archive/multi-agent-skill-silent-phase-compression/SKILL.md) | [`parallel-impl-agent-dies-mid-stream-verify-working-tree`](../plugins/agent-traffic-control/skills/parallel-impl-agent-dies-mid-stream-verify-working-tree/references/workflow-failures.md#a-run-that-looks-finished-and-is-not) |
| `multi-phase-skill-disk-reading-strategy` | [archive/multi-phase-skill-disk-reading-strategy](../archive/multi-phase-skill-disk-reading-strategy/SKILL.md) | [`parallel-impl-agent-dies-mid-stream-verify-working-tree`](../plugins/agent-traffic-control/skills/parallel-impl-agent-dies-mid-stream-verify-working-tree/references/workflow-failures.md#a-run-that-looks-finished-and-is-not) |
| `opus-ratelimit-fanout-retry-on-sonnet-throttled-waves` | [archive/opus-ratelimit-fanout-retry-on-sonnet-throttled-waves](../archive/opus-ratelimit-fanout-retry-on-sonnet-throttled-waves/SKILL.md) | [`parallel-impl-agent-dies-mid-stream-verify-working-tree`](../plugins/agent-traffic-control/skills/parallel-impl-agent-dies-mid-stream-verify-working-tree/SKILL.md#before-you-run-anything-again) |
| `peer-cited-platform-limit-may-be-a-conflation` | [archive/peer-cited-platform-limit-may-be-a-conflation](../archive/peer-cited-platform-limit-may-be-a-conflation/SKILL.md) | [`parallel-impl-agent-dies-mid-stream-verify-working-tree`](../plugins/agent-traffic-control/skills/parallel-impl-agent-dies-mid-stream-verify-working-tree/SKILL.md#two-sessions-that-repeat-one-summary-are-one-witness) |
| `peer-window-grant-copy-the-parser-and-stay-quiet-while-live` | [archive/peer-window-grant-copy-the-parser-and-stay-quiet-while-live](../archive/peer-window-grant-copy-the-parser-and-stay-quiet-while-live/SKILL.md) | [`control-tower`](../plugins/agent-traffic-control/skills/control-tower/SKILL.md) |
| `pr-hijack-via-stale-worktree-branch-ref` | [archive/pr-hijack-via-stale-worktree-branch-ref](../archive/pr-hijack-via-stale-worktree-branch-ref/SKILL.md) | nowhere |
| `pr-plan-bucket-triage-before-sizing` | [archive/pr-plan-bucket-triage-before-sizing](../archive/pr-plan-bucket-triage-before-sizing/SKILL.md) | nowhere |
| `recover-from-an-async-post-commit-hook` | [archive/recover-from-an-async-post-commit-hook](../archive/recover-from-an-async-post-commit-hook/SKILL.md) | [`dispatched-bash-agent-git-checkout-clobbers-uncommitted-edit`](../plugins/agent-traffic-control/skills/dispatched-bash-agent-git-checkout-clobbers-uncommitted-edit/SKILL.md) |
| `relayed-claim-widens-and-two-relays-are-one-witness` | [archive/relayed-claim-widens-and-two-relays-are-one-witness](../archive/relayed-claim-widens-and-two-relays-are-one-witness/SKILL.md) | [`parallel-impl-agent-dies-mid-stream-verify-working-tree`](../plugins/agent-traffic-control/skills/parallel-impl-agent-dies-mid-stream-verify-working-tree/SKILL.md#two-sessions-that-repeat-one-summary-are-one-witness) |
| `remote-queue-quiet-check-what-you-promised-it` | [archive/remote-queue-quiet-check-what-you-promised-it](../archive/remote-queue-quiet-check-what-you-promised-it/SKILL.md) | [`poll-loop-treats-an-unreadable-status-as-finished`](../plugins/agent-traffic-control/skills/poll-loop-treats-an-unreadable-status-as-finished/SKILL.md) |
| `rule-cited-by-title-proposes-work-the-ledger-says-is-built` | [archive/rule-cited-by-title-proposes-work-the-ledger-says-is-built](../archive/rule-cited-by-title-proposes-work-the-ledger-says-is-built/SKILL.md) | [`gh-issue-claim-coordination`](../plugins/agent-traffic-control/skills/gh-issue-claim-coordination/references/two-pull-requests-same-job.md#before-you-build-what-a-rule-asks-for) |
| `running-job-queue-ignores-in-place-edits` | [archive/running-job-queue-ignores-in-place-edits](../archive/running-job-queue-ignores-in-place-edits/SKILL.md) | [`poll-loop-treats-an-unreadable-status-as-finished`](../plugins/agent-traffic-control/skills/poll-loop-treats-an-unreadable-status-as-finished/SKILL.md) |
| `session-handoff-detect-prior-orphan-pr` | [archive/session-handoff-detect-prior-orphan-pr](../archive/session-handoff-detect-prior-orphan-pr/SKILL.md) | [`usage-limit-handoff-one-page-with-paste-in-starters`](../plugins/agent-traffic-control/skills/usage-limit-handoff-one-page-with-paste-in-starters/SKILL.md) |
| `shared-mutable-index-rmw-race-use-marker-blob-per-item` | [archive/shared-mutable-index-rmw-race-use-marker-blob-per-item](../archive/shared-mutable-index-rmw-race-use-marker-blob-per-item/SKILL.md) | [`control-tower`](../plugins/agent-traffic-control/skills/control-tower/references/test-machine.md), lesson 2 |
| `subagent-external-wait-orchestrator-takeover` | [archive/subagent-external-wait-orchestrator-takeover](../archive/subagent-external-wait-orchestrator-takeover/SKILL.md) | [`poll-loop-treats-an-unreadable-status-as-finished`](../plugins/agent-traffic-control/skills/poll-loop-treats-an-unreadable-status-as-finished/SKILL.md) |
| `subagent-watchdog-stall-on-ui-template-track` | [archive/subagent-watchdog-stall-on-ui-template-track](../archive/subagent-watchdog-stall-on-ui-template-track/SKILL.md) | nowhere |
| `task-framing-claims-need-subagent-grep-verify` | [archive/task-framing-claims-need-subagent-grep-verify](../archive/task-framing-claims-need-subagent-grep-verify/SKILL.md) | [`control-tower`](../plugins/agent-traffic-control/skills/control-tower/SKILL.md) |
| `ui-test-fails-in-setup-before-launch-is-not-a-regression` | [archive/ui-test-fails-in-setup-before-launch-is-not-a-regression](../archive/ui-test-fails-in-setup-before-launch-is-not-a-regression/SKILL.md) | [`prove-test-failures-pre-existing-via-clean-worktree`](../plugins/agent-traffic-control/skills/prove-test-failures-pre-existing-via-clean-worktree/SKILL.md) |
| `wip-branch-linter-revert-system-reminder-trap` | [archive/wip-branch-linter-revert-system-reminder-trap](../archive/wip-branch-linter-revert-system-reminder-trap/SKILL.md) | [`dispatched-bash-agent-git-checkout-clobbers-uncommitted-edit`](../plugins/agent-traffic-control/skills/dispatched-bash-agent-git-checkout-clobbers-uncommitted-edit/SKILL.md) |
| `workflow-agent-unreachable-mid-flight-check-output-not-brief` | [archive/workflow-agent-unreachable-mid-flight-check-output-not-brief](../archive/workflow-agent-unreachable-mid-flight-check-output-not-brief/SKILL.md) | [`parallel-impl-agent-dies-mid-stream-verify-working-tree`](../plugins/agent-traffic-control/skills/parallel-impl-agent-dies-mid-stream-verify-working-tree/references/workflow-failures.md#a-running-workflow-agent-cannot-be-corrected) |
| `workflow-parallel-fanout-omits-sequential-phases` | [archive/workflow-parallel-fanout-omits-sequential-phases](../archive/workflow-parallel-fanout-omits-sequential-phases/SKILL.md) | [`parallel-impl-agent-dies-mid-stream-verify-working-tree`](../plugins/agent-traffic-control/skills/parallel-impl-agent-dies-mid-stream-verify-working-tree/references/workflow-failures.md#a-run-that-looks-finished-and-is-not) |
| `worktree-historical-test-replay-missing-dirs` | [archive/worktree-historical-test-replay-missing-dirs](../archive/worktree-historical-test-replay-missing-dirs/SKILL.md) | [`prove-test-failures-pre-existing-via-clean-worktree`](../plugins/agent-traffic-control/skills/prove-test-failures-pre-existing-via-clean-worktree/SKILL.md) |

## Retired on 2026-12-26 (version 2.5.0): the `research-lanes` plugin and its two skills

Version 2.0.0 had moved these two skills to a second plugin. The marketplace no longer offers it. If you
installed it, it gets no more updates, and it stops loading once Claude Code refreshes this marketplace.
`/plugin` then says that it was removed from the marketplace. To take your copy away:
`/plugin uninstall research-lanes@wan-huiyan-agent-traffic-control`. To go on using the two skills, copy both
folders from [archive/research-lanes/skills](../archive/research-lanes/skills/), side by side, into your own
skills folder (`~/.claude/skills/`).

| Old name | Read it at | One check kept in |
|---|---|---|
| `research-lanes` | [archive/research-lanes](../archive/research-lanes/), the whole plugin | see its two skills below |
| `learning-loop` | [archive/research-lanes](../archive/research-lanes/skills/learning-loop/SKILL.md) | nowhere |
| `research-lane-coordinator` | [archive/research-lanes](../archive/research-lanes/skills/research-lane-coordinator/SKILL.md) | [`worktree-does-not-isolate-shared-installed-artefacts`](../plugins/agent-traffic-control/skills/worktree-does-not-isolate-shared-installed-artefacts/SKILL.md#tests-that-rewrite-real-project-files) |

## Retired on 2026-12-26 (version 2.5.0): the context-routing experiment

It was never a skill, and nothing switched it on. It sat in the plugin's `context-routing/` folder.

| Old name | Read it at | One check kept in |
|---|---|---|
| `context-routing` | [archive/context-routing](../archive/context-routing/README.md), with its tests and its GitHub workflow file | nowhere |

## Merged on 2026-12-26 (version 2.6.0): three pages about helpers

They answered one question: a helper stopped, or says it is done, and what is really there? One page answers
it now. The full old wording is at tag v2.3.1, in `plugins/agent-traffic-control/skills/`.

| Old name | Now part of |
|---|---|
| `parallel-subagent-fanout-rate-limit-recover-from-disk` | [`parallel-impl-agent-dies-mid-stream-verify-working-tree`](../plugins/agent-traffic-control/skills/parallel-impl-agent-dies-mid-stream-verify-working-tree/SKILL.md#files-decide-reruns-from-the-disk), and its `references/workflow-failures.md` |
| `subagent-reports-complete-but-pr-unmerged` | [`parallel-impl-agent-dies-mid-stream-verify-working-tree`](../plugins/agent-traffic-control/skills/parallel-impl-agent-dies-mid-stream-verify-working-tree/SKILL.md#finish-its-pull-request) |
| `code-review-subagent-fabricates-specifics-to-inflate-severity` | [`parallel-impl-agent-dies-mid-stream-verify-working-tree`](../plugins/agent-traffic-control/skills/parallel-impl-agent-dies-mid-stream-verify-working-tree/SKILL.md#is-what-a-checker-says-true) |

## Moved here on 2026-12-26 (version 2.7.0): the overnight skill

It came from the [overnight-workflows](https://github.com/wan-huiyan/overnight-workflows) repository, which is archived.
Its version there was 1.7.0. The last two names were written for that repository in August 2026 and never released.

| Old name | Now part of |
|---|---|
| `overnight-review-panel-blocked-reviewer-reads-as-clean` | [`overnight-multi-issue-implementation`](../plugins/agent-traffic-control/skills/overnight-multi-issue-implementation/references/reviewer-inputs.md) |
| `subagent-review-tier-calibration-for-overnight-pr-chains` | [`overnight-multi-issue-implementation`](../plugins/agent-traffic-control/skills/overnight-multi-issue-implementation/references/review-tiers.md) |
| `plant-the-failure-before-you-trust-the-check` | [`overnight-multi-issue-implementation`](../plugins/agent-traffic-control/skills/overnight-multi-issue-implementation/references/make-the-check-fail-first.md) |
| `cross-lane-audit-quote-verbatim-and-pin-the-commit` | [`overnight-multi-issue-implementation`](../plugins/agent-traffic-control/skills/overnight-multi-issue-implementation/references/two-lanes-that-check-each-other.md) |

## Merged on 2026-12-26 (version 2.8.0): four pages about git and pull requests

Each was about the same moment as the page it is now part of. The full old wording is at tag v2.6.0, in
`plugins/agent-traffic-control/skills/`.

| Old name | Now part of |
|---|---|
| `verify-a-squash-merge-by-content-not-lineage` | [`check-a-stale-branch-is-not-undoing-newer-main-work`](../plugins/agent-traffic-control/skills/check-a-stale-branch-is-not-undoing-newer-main-work/references/after-a-squash-merge.md) |
| `synthetic-id-collision-rebase` | [`pr-conflict-from-mid-flight-merges`](../plugins/agent-traffic-control/skills/pr-conflict-from-mid-flight-merges/references/same-number-twice.md) |
| `gh-pr-merge-worktree-checkout-trap` | [`stacked-pr-base-branch-deletion-auto-closes-dependent`](../plugins/agent-traffic-control/skills/stacked-pr-base-branch-deletion-auto-closes-dependent/SKILL.md#did-it-merge) |
| `prep-pr-close-keyword-auto-closes-issue` | [`stacked-pr-base-branch-deletion-auto-closes-dependent`](../plugins/agent-traffic-control/skills/stacked-pr-base-branch-deletion-auto-closes-dependent/SKILL.md#closing-words-before-an-issue-number) |

## Merged on 2026-12-26 (version 2.9.0): two pages into the deploy page

They asked the same question as the deploy page: is what you are about to use, or replace, really the current version?
The full old wording is at tag v2.6.0, in `plugins/agent-traffic-control/skills/`.

| Old name | Now part of |
|---|---|
| `verify-live-prod-before-shipping-superseded-fix` | [`deploy-from-stale-worktree-silent-rollback`](../plugins/agent-traffic-control/skills/deploy-from-stale-worktree-silent-rollback/SKILL.md#2-has-somebody-else-changed-what-is-live). Its note on two pull requests for one job is in [`gh-issue-claim-coordination`](../plugins/agent-traffic-control/skills/gh-issue-claim-coordination/references/two-pull-requests-same-job.md) |
| `injected-claude-md-is-the-worktrees-copy-not-mains` | [`deploy-from-stale-worktree-silent-rollback`](../plugins/agent-traffic-control/skills/deploy-from-stale-worktree-silent-rollback/references/old-content-from-another-checkout.md#your-claudemd-is-the-copy-from-where-the-session-started) |

## Merged on 2026-12-28 (version 2.15.0): the blind comparison

Only a coordinator needs this page, and it was hidden, so it is a part of `control-tower` now, at two thirds of its length.
The full old text is at tag v2.14.0.

| Old name | Now part of |
|---|---|
| `owner-judges-two-versions-blind` | [`control-tower`](../plugins/agent-traffic-control/skills/control-tower/references/blind-comparison.md) |

## Merged on 2026-12-28 (version 2.16.0): nineteen lessons of `control-tower`

No skill moved. Each of these lessons keeps its number, its heading and its link, and says in one line where its
text is now. The full old wording is at tag v2.15.0.

| Lessons | Now part of |
|---|---|
| 11, 20, 28 | [`poll-loop-treats-an-unreadable-status-as-finished`](../plugins/agent-traffic-control/skills/poll-loop-treats-an-unreadable-status-as-finished/SKILL.md) |
| 17, 32 | [lesson 2](../plugins/agent-traffic-control/skills/control-tower/references/test-machine.md#lesson-2) |
| 10, 29, 35 | [lesson 9](../plugins/agent-traffic-control/skills/control-tower/references/laptop.md#lesson-9) |
| 53 | [lesson 15](../plugins/agent-traffic-control/skills/control-tower/references/agents.md#lesson-15) |
| 25 | [lesson 26](../plugins/agent-traffic-control/skills/control-tower/references/batches.md#lesson-26) |
| 23, 40 | [lesson 46](../plugins/agent-traffic-control/skills/control-tower/references/batches.md#lesson-46) |
| 33 | [lesson 48](../plugins/agent-traffic-control/skills/control-tower/references/agents.md#lesson-48) |
| 52 | [lesson 60](../plugins/agent-traffic-control/skills/control-tower/references/owner-goals.md#lesson-60) |
| 44 | [lesson 74](../plugins/agent-traffic-control/skills/control-tower/references/laptop.md#lesson-74) |
| 45 | [lesson 76](../plugins/agent-traffic-control/skills/control-tower/references/landing.md#lesson-76) |
| 36 | [lesson 79](../plugins/agent-traffic-control/skills/control-tower/references/landing.md#lesson-79) |
| 31 | [the rules for briefs](../plugins/agent-traffic-control/skills/control-tower/references/agents.md#rules-for-briefs-and-shared-windows) |
| 12 | retired: one line stays |

| Page | Where it is now |
|---|---|
| `control-tower-pitfalls` | The stories behind the lessons, `references/pitfalls.md` until then: [archive/control-tower-pitfalls](../archive/control-tower-pitfalls/pitfalls.md) |
