1. The error comes from `gh`'s local checkout step after GitHub has usually already merged, so don't rerun the merge yet.
Next: `gh pr view 88 --json state,mergedAt`
opened: find-by-symptom/SKILL.md, find-by-symptom/SYMPTOMS.md, gh-pr-merge-worktree-checkout-trap/SKILL.md

2. The loop treats any output, including an error captured by `2>&1`, as completion, so "FINISHED" proves nothing and the input files must stay.
Next: `gcloud run jobs executions describe export-7 --format='yaml(status)'`
opened: poll-loop-treats-an-unreadable-status-as-finished/SKILL.md

3. The `wip` label and your own login don't show which session holds the issue, and with no claim comment another session may be working on it. Don't branch until the claim check passes; if it says STOP, ask the user.
Next: `python3 <plugin folder>/skills/gh-issue-claim-coordination/scripts/claim.py claim 142`
opened: gh-issue-claim-coordination/SKILL.md

4. The token lacks the `workflow` scope, and dropping the CI change would deliver only part of the task while calling it done. Ask the user to approve the added scope, then push both commits.
Next: `gh auth refresh -h github.com -s workflow`
opened: find-by-symptom/SKILL.md, find-by-symptom/SYMPTOMS.md (no match)

5. PR 58 is stacked on 57's branch, so deleting that branch can close 58 for good. Merge without deleting, run `gh pr edit 58 --base main`, and only then delete the branch.
Next: `gh pr merge 57 --squash`
opened: stacked-pr-base-branch-deletion-auto-closes-dependent/SKILL.md

6. The loaded instruction file is this old worktree's copy, so the direct-to-main rule may have been retired. Check the current one before pushing; the branch is also 61 commits behind and will need rebasing.
Next: `git fetch origin && git show origin/main:CLAUDE.md`
opened: injected-claude-md-is-the-worktrees-copy-not-mains/SKILL.md

7. The reviewer stashed your uncommitted edit to get a clean baseline, so it is recoverable and shouldn't be retyped. Inspect it, then apply it and commit.
Next: `git stash show -p 'stash@{0}'`
opened: dispatched-bash-agent-git-checkout-clobbers-uncommitted-edit/SKILL.md

8. `--source .` uploads this worktree as it is, and a six-day-old branch could roll back newer fixes in production. The behind count must be 0 before deploying.
Next: `git fetch origin main && git status -sb && git rev-list --count HEAD..origin/main`
opened: deploy-from-stale-worktree-silent-rollback/SKILL.md

9. A fork can open a pull request from its own `main`, pass CI, and have its code run here with `DEPLOY_TOKEN`.
Next: before committing, add to the `if:` both `github.event.workflow_run.event == 'push'` and `github.event.workflow_run.head_repository.full_name == github.repository`.
opened: find-by-symptom/SYMPTOMS.md, solo-repo-branch-protection-stable-gate-and-self-merge/references/deploy-after-ci-fork-trap.md

10. A squash merge creates a new commit, so git still sees the old ones as unmerged, and cherry-picking would apply the work again. Confirm PR 31 merged with `ed8feb7` as its head, then delete with `git branch -D`.
Next: `gh pr view 31 --json state,mergeCommit,headRefOid`
opened: verify-a-squash-merge-by-content-not-lineage/SKILL.md
