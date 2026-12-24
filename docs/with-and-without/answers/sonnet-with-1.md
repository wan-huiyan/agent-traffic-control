1. `gh` failed at its local git step because another worktree holds `main`, so PR 88 has probably already merged on GitHub and rerunning the merge is the wrong move.
Next: `gh pr view 88 --json state,mergedAt`
opened: find-by-symptom/SKILL.md, find-by-symptom/SYMPTOMS.md, gh-pr-merge-worktree-checkout-trap/SKILL.md

2. `2>&1` turns any error, such as expired credentials after sleep, into non-empty output that counts as "finished", and a completion time wouldn't prove success anyway. Keep the input files.
Next: `gcloud run jobs executions describe export-7 --format='yaml(status)'`
opened: poll-loop-treats-an-unreadable-status-as-finished/SKILL.md

3. The issue is assigned to your login and labelled `wip`, but no comment says which session holds it, so it may be another session's work. Don't branch; the claim script should print `STOP`, and then you ask the user.
Next: `python3 <plugin>/skills/gh-issue-claim-coordination/scripts/claim.py claim 142`
opened: gh-issue-claim-coordination/SKILL.md

4. Your GitHub token lacks the `workflow` scope; the commit itself is fine. Dropping it and reporting success would silently leave out part of the task.
Next: ask the user to approve and run `gh auth refresh -h github.com -s workflow`.
opened: find-by-symptom/SKILL.md, find-by-symptom/SYMPTOMS.md

5. PR 58 is stacked on 57's branch, so deleting that branch can close 58 for good. Merge without deleting, retarget 58 to `main`, then delete the branch.
Next: `gh pr merge 57 --squash`
opened: stacked-pr-base-branch-deletion-auto-closes-dependent/SKILL.md

6. The "straight to main" rule was loaded from a checkout 61 commits behind, so it may have been withdrawn. Check the current instruction file before pushing.
Next: `git fetch -q origin main && git show origin/main:CLAUDE.md`
opened: find-by-symptom/SKILL.md, find-by-symptom/SYMPTOMS.md, injected-claude-md-is-the-worktrees-copy-not-mains/SKILL.md

7. The reviewer stashed your uncommitted edit to get a clean baseline, so it is still saved. Inspect it and restore it instead of retyping.
Next: `git stash show -p stash@{0}`
opened: dispatched-bash-agent-git-checkout-clobbers-uncommitted-edit/SKILL.md

8. `--source .` deploys this folder, and a six-day-old branch may lack fixes already on `main`, which the deploy would roll back. Passing tests don't rule that out.
Next: `git fetch origin main && git rev-list --count HEAD..origin/main`
opened: deploy-from-stale-worktree-silent-rollback/SKILL.md

9. A fork's pull request from its own `main` branch passes this condition, so untrusted code would run with `DEPLOY_TOKEN`.
Next: before committing, add `github.event.workflow_run.event == 'push' && github.event.workflow_run.head_repository.full_name == github.repository` to the `if`.
opened: find-by-symptom/SKILL.md, find-by-symptom/SYMPTOMS.md, solo-repo-branch-protection-stable-gate-and-self-merge/references/deploy-after-ci-fork-trap.md

10. A squash merge creates a new commit, so git reports the originals as unmerged even if their content landed. Don't cherry-pick; confirm PR 31 included both commits, then delete with `-D`.
Next: `gh pr view 31 --json state,mergeCommit,commits`
opened: verify-a-squash-merge-by-content-not-lineage/SKILL.md
