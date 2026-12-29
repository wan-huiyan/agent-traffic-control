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
version: 1.2.0
date: 2026-12-28
symptom_area: pr
symptom: "Broken code reached `main` by a direct push, or a required check never turns green."
first_step: "Require one stable aggregation check by its exact run name."
---
# Solo-Repo Branch Protection: Stable Gate + Self-Merge

You want nothing red on main, you are the only maintainer, so you can't ask for a second reviewer, and you must not lock yourself out. CI that runs after a push can't stop that push; only protection on the server can. Three facts are easy to get half right.

### Trap 1 — Matrix check-runs aren't named after the workflow

A workflow `name: Tests` with a job `test` and `strategy.matrix.node-version: [20, 22]` makes check-runs named **`test (20)`** and **`test (22)`**, not `Tests`. Require `Tests`, and nothing can ever merge, because that check never exists. Require `test (20)` and `test (22)`, and the next change of the matrix **blocks all merges** without a word.

So add one stable **gate job** and require only that. It needs `if: always()` and must look at `needs.test.result`: without `if: always()` it is skipped when a test fails, GitHub counts a skipped job as Success, and failing tests could merge. A whole *workflow* that a path or branch filter skips is the other case: its check stays Pending and blocks the merge, so do not filter this one.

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

Push it, let it run once, and see that the name exists: `gh api repos/<owner>/<repo>/commits/main/check-runs --jq '.check_runs[].name'`.

<a id="trap-2--required_status_checks-alone-does-not-block-direct-pushes"></a>

### Trap 2 — required_status_checks alone does not stop an administrator's direct push

Required checks do stop a direct push of a commit that has not passed them (GH006). But by default no protection rule applies to administrators, and on a solo repo that is you: set `enforce_admins: true`. A commit that already passed on another branch can still be pushed directly. To block that too, also require a pull request (`required_pull_request_reviews` must be present and not null). Source: GitHub's [About protected branches](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches).

### Trap 3 — Solo self-merge

**`required_approving_review_count: 0` is the whole of it.** A pull request is required, but no approval, so you can merge your own once the check is green. GitHub does not let you approve your own pull request, so any value of 1 or more locks a solo maintainer out.

**`enforce_admins` does the opposite:** it applies the rules to administrators too and so takes your bypass away. It makes the gate real, and it is the switch to flip in an emergency. It never lets you merge.

### Apply it

The PUT replaces any protection `main` already has, so read that first and carry over what you want to keep (404 means there is none, or that you are not an administrator):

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

It needs the `repo` scope (`gh auth status`). GitHub's newer rulesets are separate and apply as well: `gh api repos/<owner>/<repo>/rules/branches/main` lists them. A local `pre-push` hook that runs the tests tells you sooner, but only the server decides.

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

If the push succeeds, protection is off and `main` has one extra commit that changes no file. Leave that commit there (no force push), and check the branch name and the settings above.

## Notes

- **When CI itself is broken and you must get past the gate,** switch off as little as possible: `gh api -X DELETE repos/<owner>/<repo>/branches/main/protection/enforce_admins` gives you back your administrator's bypass and leaves the rest. Switch it on again as soon as CI works, with `-X POST` on the same address. Deleting the whole protection opens `main` to any push until you run the PUT again. Neither switches off a ruleset.
- **For several repositories,** first confirm that each one has its own `test-gate` check; without it nothing can merge there.
- `strict: true` means that a branch must be up to date with main before it merges. If it is behind, `gh pr update-branch <num>` merges main in without a force push.

## Related skills in this toolkit

- [`stacked-pr-base-branch-deletion-auto-closes-dependent`](../stacked-pr-base-branch-deletion-auto-closes-dependent/references/when-gh-refuses.md): `gh pr merge` refuses with advice about conflicts while a check is only pending.
- [`deploy-from-stale-worktree-silent-rollback`](../deploy-from-stale-worktree-silent-rollback/references/merged-but-not-deployed.md): merged and green, but production never got it.
- [`control-tower`](../control-tower/references/ci.md): a required check that is red on purpose, on drafts for example, makes `gh pr checks` exit non-zero on a healthy pull request (lesson 71). A filter that skips a job on pull requests only moves its minutes (lesson 72).

## Also covers

Also covers: workflow-run-deploy-gate-fork-pr-ref-name-escalation.

A `workflow_run` deploy job trusts the triggering branch name `main`. A fork can name its branch `main`
too, so its pull request can start your deploy with your credentials. Also require a push event from your
own repository: [references/deploy-after-ci-fork-trap.md](references/deploy-after-ci-fork-trap.md).
