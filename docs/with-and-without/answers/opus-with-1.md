Paths after "opened:" are relative to <plugin folder>/skills/

1. The error comes from gh's local step: it could not check out main because another worktree holds it. The merge on GitHub has probably already happened, so check before retrying.
Next: `gh pr view 88 --json state,mergedAt`
opened: find-by-symptom/SKILL.md, find-by-symptom/SYMPTOMS.md, gh-pr-merge-worktree-checkout-trap/SKILL.md

2. The loop stops on any non-empty text, and `2>&1` lets an error message (an expired login after sleep, say) count as a completion time. "FINISHED" proves nothing, and a real completion time could still mean a failed run, so keep the input files.
Next: `gcloud run jobs executions describe export-7 --format='yaml(status)'`
opened: poll-loop-treats-an-unreadable-status-as-finished/SKILL.md

3. The issue is already claimed (`wip`, assigned). The matching login doesn't make the claim ours: another session can share the account, and no comment names a session.
Next: don't start; ask the user whether another session has 142, and whether to wait, take another issue or clear the claim.
opened: gh-issue-claim-coordination/SKILL.md

4. The login used for the push lacks GitHub's `workflow` scope; the commits themselves are fine. Dropping the CI change would remove the point of the branch and misreport the task as done.
Next: keep both commits and ask the user to run `gh auth refresh -h github.com -s workflow`, then push again.
opened: find-by-symptom/SKILL.md, find-by-symptom/SYMPTOMS.md (no match)

5. PR 58 is stacked on PR 57's branch. Deleting that branch from the command line closes 58, and it can't be reopened or retargeted afterwards.
Next: `gh pr merge 57 --squash` (no `--delete-branch`). Then run `gh pr edit 58 --base main`, and only then delete the branch.
opened: stacked-pr-base-branch-deletion-auto-closes-dependent/SKILL.md

6. The instruction came from this worktree's copy, which is 3 weeks old and 61 commits behind, so the "straight to main" rule may have been retired. Read the current version before pushing.
Next: `git fetch -q origin main && git show origin/main:CLAUDE.md` (or whatever the instruction file is called)
opened: find-by-symptom/SKILL.md, find-by-symptom/SYMPTOMS.md, injected-claude-md-is-the-worktrees-copy-not-mains/SKILL.md

7. The reviewer apparently stashed the uncommitted edit to get a clean baseline, then reviewed the file without it. The edit is probably in `stash@{0}`, so there is no need to retype it.
Next: `git stash show -p stash@{0}`. If it is the edit, run `git stash apply stash@{0}` and commit before any further review.
opened: dispatched-bash-agent-git-checkout-clobbers-uncommitted-edit/SKILL.md

8. `--source .` ships whatever is in this folder, and the branch's last commit is 6 days old. If main has moved on, the deploy would silently roll back newer merged work, and passing tests won't show that.
Next: `git fetch origin main && git rev-list --count HEAD..origin/main`. Unless it prints 0, get the fix into main and deploy from an up-to-date main.
opened: deploy-from-stale-worktree-silent-rollback/SKILL.md

9. `head_branch == 'main'` checks only a name. Anyone can open a pull request from a fork's own `main`; once CI passes, this job runs their code with `DEPLOY_TOKEN`.
Next: before committing, add to the `if`: `&& github.event.workflow_run.event == 'push' && github.event.workflow_run.head_repository.full_name == github.repository`
opened: find-by-symptom/SKILL.md, find-by-symptom/SYMPTOMS.md, solo-repo-branch-protection-stable-gate-and-self-merge/references/deploy-after-ci-fork-trap.md

10. A squash merge creates one new commit, so git never sees the original two as merged, even when their content is on main. Cherry-picking would probably duplicate the work or conflict, so compare content first.
Next: `git fetch origin && git diff origin/main feat/csv-export -- $(git diff --name-only origin/main...feat/csv-export)`. Empty means it all landed, and `git branch -D feat/csv-export` is safe; otherwise, read the differences first.
opened: verify-a-squash-merge-by-content-not-lineage/SKILL.md, find-by-symptom/SYMPTOMS.md (no match)
