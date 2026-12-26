---
name: solo-repo-branch-protection-stable-gate-and-self-merge
listing_tier: rich
description: |
  Lock main on a solo repo so nothing red lands and you are not locked out — no second
  reviewer needed. Use when something broken reached main by direct push (CI runs too late to
  block it), or status checks are required and pushes still land. Traps: a matrix names check
  runs `test (20)`/`test (22)`, not the workflow name, so require a stable aggregation gate
  that fails, not skips; admins push past `required_status_checks` by default; and
  `required_approving_review_count: 0` is what lets you self-merge — `enforce_admins` does the
  OPPOSITE, it removes your bypass. Not for an undeployed merge.
author: wan-huiyan
version: 1.1.1
date: 2026-12-26
symptom_area: pr
symptom: "Broken code reached `main` by a direct push, or a required check never turns green."
first_step: "Require one stable aggregation check by its exact run name."
---
# Solo-Repo Branch Protection: Stable Gate + Self-Merge

## Problem

You want main to be unbreakable — no direct pushes, the test check must be green before
anything lands — but you're the only maintainer, so you can't require a second reviewer,
and you don't want a config that deadlocks all merges later. Three traps make the naive
approach wrong.

## Context / Trigger Conditions

- A broken/malformed commit reached `main` because it was pushed directly (CI runs
  *after* the push lands, so a post-push workflow can't block it).
- You set "require status checks to pass" but your own direct pushes still go through.
- You're a solo owner and worry branch protection means you can never merge your own PRs.

## Solution

### Trap 1 — Matrix check-runs aren't named after the workflow

A workflow `name: Tests` with a job `test` and `strategy.matrix.node-version: [20, 22]`
produces check-runs named **`test (20)`** and **`test (22)`** — not `Tests`. If you
require `Tests` (the workflow name) as a status check, it never exists → no merge ever
satisfies it. If you require `test (20)`/`test (22)` directly, then changing the matrix
(drop 20, add 24) silently orphans the required context and **deadlocks all merges**.

Fix: add a stable **aggregation gate job** and require only it. `if: always()` +
checking `needs.test.result` makes it run and FAIL when any matrix leg fails. Without
`if: always()` the gate job is skipped, and GitHub reports a skipped job as Success, so
failing tests could merge. A whole *workflow* skipped by a path or branch filter is the
other case: its check stays Pending and blocks the merge, so do not filter this one.

```yaml
  test-gate:
    if: always()
    needs: test
    runs-on: ubuntu-latest
    steps:
      - name: Verify the test matrix succeeded
        run: |
          if [ "${{ needs.test.result }}" != "success" ]; then
            echo "test matrix did not succeed: ${{ needs.test.result }}"; exit 1
          fi
```
Push this and let it run once, then confirm the check-run name exists:
`gh api repos/<owner>/<repo>/commits/main/check-runs --jq '.check_runs[].name'`.

<a id="trap-2--required_status_checks-alone-does-not-block-direct-pushes"></a>

### Trap 2 — required_status_checks alone does not stop an administrator's direct push

Required status checks do stop a direct push of a commit that has not passed them (GH006). But by
default no protection rule applies to administrators, and on a solo repo that is you: set
`enforce_admins: true`. A commit that already passed on another branch can still be pushed directly.
To block that too, also require a pull request (`required_pull_request_reviews` must be
present/non-null). Source: GitHub's
[About protected branches](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches).

### Trap 3 — Solo self-merge

**`required_approving_review_count: 0` is the whole of it.** A PR is required, but zero
approvals are, so you can merge your own PR once the check is green. GitHub will not let
you approve your own pull request, so any value ≥ 1 deadlocks a solo maintainer outright.

**`enforce_admins` is not part of that and does the opposite of what its placement here
suggests.** The REST docs are explicit: *"Enforce all configured restrictions for
administrators. Set to true to enforce required status checks for repository
administrators."* It APPLIES the rules to admins — it removes the bypass an owner would
otherwise have. So it is what makes the gate real, and it is also the switch you flip to
`false` if you ever need to get past your own protection (see Emergency lift below). It
never grants a merge. Do not cite it as the reason self-merge works.

### Apply it

The PUT replaces any protection `main` already has, so read that first and carry over what
you want to keep (404 means there is none):

```bash
gh api repos/<owner>/<repo>/branches/main/protection
```

```bash
gh api -X PUT repos/<owner>/<repo>/branches/main/protection --input - <<'EOF'
{
  "required_status_checks": { "strict": true, "contexts": ["test-gate"] },
  "enforce_admins": true,
  "required_pull_request_reviews": { "required_approving_review_count": 0 },
  "restrictions": null
}
EOF
```
Needs `repo` scope (`gh auth status`). Pair with a local `.githooks/pre-push` that runs
the suite for fast local failure — protection is the authoritative gate, the hook is the
fast layer.

## Verification

```bash
# config active
gh api repos/<owner>/<repo>/branches/main/protection \
  --jq '{checks:.required_status_checks.contexts, admins:.enforce_admins.enabled, pr:.required_pull_request_reviews.required_approving_review_count}'
# a direct push must be REJECTED with GH006, “must be made through a pull request”. --no-verify skips the local hook, so this tests the SERVER
# The probe is an empty commit on top of origin/main. Your branch, index and files are not touched.
git fetch origin main &&
probe=$(git commit-tree "origin/main^{tree}" -p origin/main -m "protection probe [skip ci]") &&
git push --no-verify origin "${probe}:refs/heads/main"
# happy path still works: branch → gh pr create → wait for test-gate → gh pr merge --squash
```
Expected rejection: `remote: error: GH006: Protected branch update failed ... Changes
must be made through a pull request. ... Required status check "test-gate" is expected.`

If the push succeeds, protection is off and `main` has one extra commit that changes no file.
Leave that commit there (no force push), and check the branch name and the settings above.

## Notes

- **Emergency lift** (don't get locked out if CI itself breaks): `gh api -X DELETE
  repos/<owner>/<repo>/branches/main/protection`, or PUT with `enforce_admins:false` to
  keep an admin bypass. You own the repo, so this state is always recoverable. Run the PUT
  above again as soon as CI works: until then `main` is open to any push.
- `strict: true` means a branch must be up to date with main before merge. If it is
  stale, `gh pr update-branch <num>` merges main in without a force push.
- `gh pr create --fill` aborts if run from the wrong cwd / before the branch is detected;
  pass `--repo`/`--base`/`--head` explicitly.
- To fan out across many solo repos, script the PUT per repo after confirming each has a
  `test-gate`-style stable check. See also `claude-plugin-repo-ci-release`, a plugin in the
  `claude-ecosystem-hygiene` marketplace rather than this one.

## Related skills in this toolkit

- [references/deploy-after-ci-fork-trap.md](references/deploy-after-ci-fork-trap.md) — a deploy gated on `on: workflow_run` and a branch name can be escalated from a fork PR
- [`deploy-from-stale-worktree-silent-rollback`](../deploy-from-stale-worktree-silent-rollback/references/merged-but-not-deployed.md) — the PR merged and CI is green but production never got it — a deploy gate label was missing
- [`control-tower`](../control-tower/SKILL.md) — a filter that makes a leg skip on pull requests moves its minutes to the merge run rather than deleting them

## Neighbouring skills

These were named in this skill's description until v1.18.0. The description is
resident in context on every turn, so a cross-link there costs budget on every
turn and buys nothing -- a user never types another skill's name. They belong
here, where the model reads them once retrieval has already succeeded.

- [`stacked-pr-base-branch-deletion-auto-closes-dependent`](../stacked-pr-base-branch-deletion-auto-closes-dependent/references/when-gh-refuses.md) — also covers `gh pr merge` refusing with conflict advice when a check is pending
- [`control-tower`](../control-tower/SKILL.md) — once the required check is an aggregation context, a repo that reds it on purpose (on a draft, say) makes `gh pr checks` exit non-zero on a healthy pull request, so a background waiter keyed on the exit status reports a failure that is not there

## Also covers

Also covers: workflow-run-deploy-gate-fork-pr-ref-name-escalation.

A `workflow_run` deploy job trusts the triggering branch name `main`. A fork can name its branch `main`
too, so its pull request can start your deploy with your credentials. Also require a push event from your
own repository: [references/deploy-after-ci-fork-trap.md](references/deploy-after-ci-fork-trap.md).
