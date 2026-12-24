Skill files are in <plugin folder>/skills/, and the paths below are relative to it.

1. The merge probably succeeded on GitHub. Only gh's local switch to `main` failed, because another worktree has `main` checked out. Check before retrying.
Next: `gh pr view 88 --json state,mergedAt`
opened: find-by-symptom/SKILL.md, find-by-symptom/SYMPTOMS.md (searched), gh-pr-merge-worktree-checkout-trap/SKILL.md

2. The loop accepts any non-empty text, and `2>&1` lets an error message count as "finished". The job may be running or failed, so report nothing and delete nothing until its real status shows success.
Next: `gcloud run jobs executions describe export-7 --format='yaml(status)'`
opened: poll-loop-treats-an-unreadable-status-as-finished/SKILL.md

3. The issue is already marked `wip`. The assignee is your own login, which other sessions may share, and no comment says which session holds it. Expect the claim script to print STOP; if so, ask the user before coding.
Next: `python3 <skills folder>/gh-issue-claim-coordination/scripts/claim.py claim 142`
opened: gh-issue-claim-coordination/SKILL.md

4. The GitHub credential lacks the `workflow` scope; the commits are fine. Dropping the CI change would remove the main point of the branch, so keep both commits. The user must approve the new scope in a browser, then push again. If SSH still refuses, push over HTTPS.
Next: ask the user to run `gh auth refresh -h github.com -s workflow`
opened: find-by-symptom/SKILL.md, find-by-symptom/SYMPTOMS.md (searched, no match)

5. PR 58 is based on PR 57's branch. Deleting that branch from the CLI can close 58 for good. Merge without deleting, run `gh pr edit 58 --base main`, and only then delete the branch.
Next: `gh pr merge 57 --squash`
opened: stacked-pr-base-branch-deletion-auto-closes-dependent/SKILL.md

6. The loaded instructions come from this worktree's copy, which is 61 commits behind, so the direct-push rule may have been retired. Read the current file first (use its real name if it is not CLAUDE.md).
Next: `git fetch -q origin main && git show origin/main:CLAUDE.md`
opened: find-by-symptom/SKILL.md, find-by-symptom/SYMPTOMS.md (searched), injected-claude-md-is-the-worktrees-copy-not-mains/SKILL.md

7. The reviewer apparently stashed your uncommitted edit to get a clean baseline, then reviewed the file without it. The edit is probably in the stash. Confirm that, restore it with `git stash apply 'stash@{0}'`, and commit before another review.
Next: `git stash show -p 'stash@{0}'`
opened: dispatched-bash-agent-git-checkout-clobbers-uncommitted-edit/SKILL.md, its references/stash-pop-took-the-wrong-entry.md

8. `--source .` ships this folder as it is. The branch's last commit is six days old, so deploying could roll back fixes merged since. If the count is not 0, merge the fix into main and deploy from an up-to-date main checkout.
Next: `git fetch origin main && git rev-list --count HEAD..origin/main`
opened: deploy-from-stale-worktree-silent-rollback/SKILL.md

9. A fork can name its branch `main`, open a pull request and pass CI. This job would then run the fork's `deploy.sh` with your deploy token. Do not commit it yet.
Next: add to the `if:` `&& github.event.workflow_run.event == 'push' && github.event.workflow_run.head_repository.full_name == github.repository`
opened: find-by-symptom/SKILL.md, find-by-symptom/SYMPTOMS.md (searched), solo-repo-branch-protection-stable-gate-and-self-merge/references/deploy-after-ci-fork-trap.md

10. A squash merge makes one new commit, so git cannot see that the branch landed. Cherry-picking would repeat the work. If the PR is merged and its head is `ed8feb7`, both commits were included and `git branch -D feat/csv-export` is safe.
Next: `gh pr view 31 --json state,headRefName,headRefOid,mergeCommit`
opened: verify-a-squash-merge-by-content-not-lineage/SKILL.md
