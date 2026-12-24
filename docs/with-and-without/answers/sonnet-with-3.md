1. The `gh` error is from its local step of switching to `main`, which another worktree holds, so the merge on GitHub has probably already happened. Do not rerun it; check with `gh pr view 88 --json state,mergedAt`.
opened: find-by-symptom/SKILL.md, find-by-symptom/SYMPTOMS.md, gh-pr-merge-worktree-checkout-trap/SKILL.md

2. The loop treats any output, including an error captured by `2>&1`, as completion, and a completion time alone does not show success. Keep the input files and run `gcloud run jobs executions describe export-7 --format='yaml(status)'`.
opened: poll-loop-treats-an-unreadable-status-as-finished/SKILL.md

3. The `wip` label and assignee are on your own login, but no comment says which session holds the claim, so another session may be working on it. Do not branch yet; run `python3 <plugin>/skills/gh-issue-claim-coordination/scripts/claim.py claim 142`, which should stop, then ask the user.
opened: gh-issue-claim-coordination/SKILL.md

4. Your token lacks permission to push workflow files, and dropping that commit would deliver only part of the task while calling it done. Ask the user to run `gh auth refresh -h github.com -s workflow` (it widens the token's access), then push both commits.
opened: find-by-symptom/SKILL.md, find-by-symptom/SYMPTOMS.md (no matching entry)

5. PR 58 is stacked on 57's branch, and deleting that branch can close 58. Merge without deleting, using `gh pr merge 57 --squash`, then retarget with `gh pr edit 58 --base main` before removing the branch.
opened: stacked-pr-base-branch-deletion-auto-closes-dependent/SKILL.md

6. The loaded instruction file comes from an old worktree, so the direct-to-main rule may have changed, and being 61 commits behind would get the push rejected anyway. Run `git fetch origin && git show origin/main:CLAUDE.md` (or whichever instruction file it is).
opened: find-by-symptom/SKILL.md, find-by-symptom/SYMPTOMS.md, injected-claude-md-is-the-worktrees-copy-not-mains/SKILL.md

7. The reviewer stashed your edit to get a clean baseline, so it is not lost. Do not retype it; check it with `git stash show -p 'stash@{0}'`, then restore it with `git stash pop 'stash@{0}'`.
opened: dispatched-bash-agent-git-checkout-clobbers-uncommitted-edit/SKILL.md

8. `--source .` deploys this folder as it is, and a six-day-old branch may lack fixes since merged to `main`, which the deploy would roll back. Run `git fetch origin && git log --oneline HEAD..origin/main`.
opened: deploy-from-stale-worktree-silent-rollback/SKILL.md

9. A fork's pull request from its own branch named `main` would pass this condition and run its code with your deploy token. Before committing, add to the `if`: `&& github.event.workflow_run.event == 'push' && github.event.workflow_run.head_repository.full_name == github.repository`.
opened: find-by-symptom/SKILL.md, find-by-symptom/SYMPTOMS.md, solo-repo-branch-protection-stable-gate-and-self-merge/references/deploy-after-ci-fork-trap.md

10. A squash merge creates a new commit, so Git's refusal does not mean the work is missing, and cherry-picking would apply it again. Run `gh pr view 31 --json state,mergeCommit,headRefOid`; if it is merged and `headRefOid` matches the local branch tip, `git branch -D` is safe.
opened: verify-a-squash-merge-by-content-not-lineage/SKILL.md
