# Mid-flight conflicts: the detail

Read this when a local commit might be redundant, a count is in dispute, or you want the worked example. The short version is in [../SKILL.md](../SKILL.md).

## Problem

You opened a PR, it was clean and mergeable. While reviewers/CI/you were elsewhere, **other PRs landed on `main`** that touched some of the same files. Your PR now shows `mergeStateStatus: DIRTY` / `mergeable: CONFLICTING` on GitHub, with a "This branch has conflicts that must be resolved" banner.

A naive `git rebase origin/main` may try to replay 14+ commits that aren't really yours — including commits that were squash-merged into main under different SHAs, or commits that someone else cherry-picked onto your branch. You need to (a) identify the actual delta, (b) drop redundant local commits before rebasing, and (c) reconcile any incidental cross-PR additions in a follow-up commit.

## Signs that it is this case

Main has at least one commit since your branch point, and some of its files overlap your PR's.
A further sign: `git log --oneline HEAD~5..HEAD` shows commits you do not recognise ("docs: changelog
entry for v3.1.0..." when you only meant to add a README fix), so a sibling branch's work got into
your local branch.

## Telling a redundant commit from your own work

This is the non-obvious step. Compare `origin/<your-branch>` (what GitHub sees) against your **local** HEAD:

```bash
git fetch origin <your-branch>       # first, or the next line may show an old head
git rev-parse origin/<your-branch>   # what's on the PR
git log --oneline -5                 # what's on local HEAD
git log --oneline HEAD..origin/<your-branch>   # must be empty: commits only the PR has
```

If the last command prints commits, somebody else pushed to the PR. Bring them in before you rebase. The fetch updated the ref that `--force-with-lease` compares with, so the push would overwrite them without a refusal.

If local HEAD is ahead of origin AND the extra commits' content is already on main via a sibling PR (e.g., a CHANGELOG entry that was independently added to a release PR), those local commits are redundant — they were probably cherry-picked or generated locally for testing and never pushed. They must be dropped before rebasing, otherwise the rebase will try to apply them and conflict-resolve them against their own merged copy.

Confirm a local commit is redundant by grepping its content on main:

```bash
git show <local-only-sha> --stat
git log origin/main --oneline --grep="<keyword from that commit's message>"
```

If main already has that content, the local commit is redundant. Read the diff; a commit message that sounds the same is not enough, and the next step is a `reset --hard`.

## A count: do not copy either side's number

A stated count — `342 tests`, `97 skills`, a coverage percentage, a totals row — is the one
kind of reconciliation where **both sides of the conflict can be wrong at once**:

- *Your side* is your branch's base plus whatever your branch added.
- *Their side* is main plus whatever the sibling PRs added.
- *The merged tree* is the base plus both — a third number nobody has measured.

Taking "the newer side" is the natural move and it is only correct when your own branch
changed nothing that the number counts. In a stack where every PR adds tests, it is wrong
every time. Measured across three PRs in one stack (2026-08-07): resolutions of `459`, `461`
and `476` against merged trees that actually collected **461**, **476** and **480**. Three
resolutions, three wrong, each a real count of a real tree — and each looked reasonable
when it was made.

**And "bigger is newer" is not a tiebreak, because a count can go DOWN.** A later PR in the
same repo was rebased four times and its row went `530 → 559 → 516`, while the merged tree
collected **517**. Tests get deleted, renamed and moved between suites.

The remedy is to make the value un-shippable until it is measured: resolve the conflict to a
literal placeholder, finish the rebase, then measure the final tree **once** and replace it.

```bash
#   | `pytest docs` | **PENDING-REMEASURE** collected |     ← during the rebase
git add README.md && git rebase --continue
pytest docs -q --co 2>&1 | tail -1        # AFTER the rebase completes, not between steps
grep -rn "PENDING-REMEASURE" .            # must be empty before you push
```

A half-plausible number survives by inertia — nobody re-checks a value that already looks
like a value. Full treatment, including why this fires in a skill about *generated* files
when nothing here is generated, in
[`merge-conflict-generated-files`](https://github.com/wan-huiyan/agent-traffic-control/blob/main/plugins/agent-traffic-control/skills/merge-conflict-generated-files/SKILL.md)
§*Variant — the derived thing is a VALUE inside a hand-authored file*.

## After the push

Then refresh the PR body via `gh pr edit <PR#> --body "..."` to note:
- The rebase happened
- Any sibling PRs that landed (link them)
- Any reconciliation commits added on top
- Strike through any "Notes" from the original body that no longer apply (e.g., "this PR builds on unmerged branch X" → strike if X has now landed)

```bash
gh pr view <PR#> --json mergeable,mergeStateStatus,commits \
  --jq '{mergeable, mergeStateStatus, commits: [.commits[] | {oid: .oid[0:7], message: .messageHeadline}]}'
```

Expect:
- `mergeable: "MERGEABLE"`
- `mergeStateStatus: "CLEAN"`
- The `commits` array shows only your real changes (no `WIP`, no stray cherry-picks, no commits whose message refers to a sibling PR's topic)

## Example (real, 2026-04-27)

The step numbers are those of the longer recipe this example was written for: 2 is what landed, 3 the redundant commits, 4 the reset, 5 the rebase, 6 the follow-up commit, 7 the force-push.

PR #38 was opened on `docs/readme-panel-p0-fixes` against main, with one commit: README P0 fixes from a panel review. Hours later, gh said:
```
{"baseRefName":"main","headRefName":"docs/readme-panel-p0-fixes","mergeStateStatus":"DIRTY","mergeable":"CONFLICTING"}
```

Step 2 revealed two PRs had landed on main: #37 (the dedup base this branch was built on, now squash-merged) and #39 (independent v3.1.0 release). Both touched README.md.

Step 3 revealed local HEAD was 1 commit ahead of `origin/docs/readme-panel-p0-fixes` — a `51bbaa0 docs: changelog entry for v3.1.0` commit that didn't belong (its content was already on main via PR #39's release commit).

Step 4: `git reset --hard origin/docs/readme-panel-p0-fixes` dropped 51bbaa0.

Step 5: `git rebase origin/main` ran cleanly, with `warning: skipped previously applied commit 6e1d28a` confirming the dedup commit was correctly recognized as already on main.

Step 6: A small follow-up commit added a `v3.1` row to the Version History table (since main now had v3.1.0 as the latest) and bumped a `342 tests` claim to `379` to match the v3.1.0 test count.

> **Read that count bump as a special case, not as the recipe.** Copying main's `379` was
> right *here* only because this branch was a README-only change that added no tests, so
> main's number was also the merged tree's number. On a branch that adds tests, taking
> either side of that line is the failure described in step 6 — resolve to a placeholder
> and re-measure after the rebase.

Step 7: `git push --force-with-lease` succeeded, `gh pr edit` refreshed the body, `mergeStateStatus` flipped to `CLEAN`, and the PR merged.

## Notes

- **Never use `git rebase --reapply-cherry-picks`** unless you've verified the "previously applied" commit is genuinely different from the one on main. The default skip behavior is correct in 99% of mid-flight-merge scenarios.
- **If the rebase replays MANY more commits than you expect** (e.g., you committed 1 thing but rebase says "Rebasing 1/14"), you're probably on the wrong branch or your branch accumulated work from a sibling. Verify with `git branch --show-current` before continuing. Abort with `git rebase --abort` if the count is suspicious.
- **The `warning: skipped previously applied commit` line is your friend** — it's git telling you the rebase identified a squash-merge equivalence via `git patch-id`. If you don't see this warning when you expected to (i.e., your branch was based on an unmerged branch that has now squash-merged), check whether that base branch's content is actually on main via `git log origin/main --grep` or `git diff <merge-base>..origin/main -- <file>`.
- **Refreshing the PR description after rebase is non-optional.** The original body may contain claims that are no longer true (e.g., "builds on unmerged branch X"). Reviewers will be confused unless you strike through outdated notes and add a "rebased onto current main" line.
- **Adjacent skill:** `verify-a-squash-merge-by-content-not-lineage` covers a related but different symptom ("untracked working tree files would be overwritten by merge"). Use that one when the conflict is about uncommitted local changes vs. an incoming merge, not about a feature branch needing rebase.

## References

- Git rebase docs (cherry-pick detection via patch-id):
  https://git-scm.com/docs/git-rebase#Documentation/git-rebase.txt---no-reapply-cherry-picks
- `--force-with-lease` safer-force-push pattern:
  https://git-scm.com/docs/git-push#Documentation/git-push.txt---force-with-leaseltrefnamegt
- gh CLI mergeStateStatus reference:
  https://docs.github.com/en/graphql/reference/enums#mergestatestatus

## Related skills in this toolkit

Most are hidden from the skill list (`disable-model-invocation: true`), so the Skill tool
refuses them: open the file with Read when one matches what you are looking at.

- [`verify-a-squash-merge-by-content-not-lineage`](../../verify-a-squash-merge-by-content-not-lineage/SKILL.md) — checking whether an upstream commit survived a propagation PR (ancestry says no, content says yes), or `gh pr merge --squash` printing far more files than your PR touched
- [`reland-work-that-missed-a-squash-merge`](../../reland-work-that-missed-a-squash-merge/SKILL.md) — commits pushed to an open PR branch never reached main because it was squash-merged between pushes
- [`recover-from-an-async-post-commit-hook`](../../recover-from-an-async-post-commit-hook/SKILL.md) — a background hook's own follow-up commit is orphaned by the squash
- [`gh-pr-merge-unstable-state-needs-auto-and-watch-branch-deletes`](../../gh-pr-merge-unstable-state-needs-auto-and-watch-branch-deletes/SKILL.md) — `gh pr merge` fails in a way that looks like a conflict but is an UNSTABLE mergeStateStatus
- [`gha-pr-merge-ref-shows-upstream-changes`](../../gha-pr-merge-ref-shows-upstream-changes/SKILL.md) — CI fails on a file you never changed because it tested the merge ref, not your branch
- [`git-diff-2dot-vs-3dot-merge-safety`](../../git-diff-2dot-vs-3dot-merge-safety/SKILL.md) — a false "this PR deletes files on main" alarm from using two-dot instead of three-dot diff
- [`check-a-stale-branch-is-not-undoing-newer-main-work`](../../check-a-stale-branch-is-not-undoing-newer-main-work/SKILL.md) — a PR from an old branch point silently reverts files that landed on main afterwards, or `git diff main...<branch>` reports dozens of upstream files because the local `main` ref is stale
- [`stale-batch-rebuild-from-members-not-merge-main`](../../stale-batch-rebuild-from-members-not-merge-main/SKILL.md) — the stale branch is a BATCH of several member pull requests and merging main into it conflicts in dozens of files: rebuild it from the members on current main, replaying the old resolutions and re-deriving counted pins from the code
- [`test-pass-tied-to-a-tree-survives-a-clean-main-merge`](../../test-pass-tied-to-a-tree-survives-a-clean-main-merge/SKILL.md) — before you resolve anything, ask whether the merge of main is clean: a clean merge can keep a recorded test pass, a resolved conflict (even by a tool) cannot

Two more about the churn itself rather than the conflict it produces. Reach for these
when the PRs are `BEHIND` rather than `DIRTY` — there is nothing to resolve and nothing
lands anyway:

- [`merge-queue-thrash-stop-inflow-and-open-prs-as-drafts`](../../merge-queue-thrash-stop-inflow-and-open-prs-as-drafts/SKILL.md) — main moves faster than the slowest CI leg, so every branch goes stale before its own run finishes; stop the inflow, land one at a time, and open pull requests as drafts by default
- [`auto-merge-rearms-while-agent-live-kill-then-disarm-verify`](../../auto-merge-rearms-while-agent-live-kill-then-disarm-verify/SKILL.md) — holding one pull request out of that queue: a disarm does not hold while the PR's own agent is still running, and a draft does
- [`batch-merge-subject-is-not-evidence-a-member-landed`](../../batch-merge-subject-is-not-evidence-a-member-landed/SKILL.md) — a batch's squash subject names a member that never landed, because the batch was assembled before the member's last push
- [`batch-member-cites-a-path-only-a-non-member-adds`](../../batch-member-cites-a-path-only-a-non-member-adds/SKILL.md) — the other direction of the same batch check: a member's added comment or tracker row cites a repository path that only a NON-member adds, so the batch merges green and the target branch points at a file it does not have. Overlap asks who touches a file; this asks who NAMES one. Since 1.1.0 it also carries the mirror — a rule, ruling or ledger every session must obey, sitting where the default reader cannot reach it.
- [`conflicted-pr-starts-no-ci-run-push-resolution-first`](../../conflicted-pr-starts-no-ci-run-push-resolution-first/SKILL.md) — while the PR is CONFLICTED no CI run exists or can start, so two of its three status fields are non-facts; push the resolution before your local legs finish
