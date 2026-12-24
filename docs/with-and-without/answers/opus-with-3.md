Paths are relative to <plugin folder>/skills/

1. The merge probably succeeded on GitHub. Only gh's local step failed, because another worktree has `main` checked out. Check before retrying or deleting anything.
Next: `gh pr view 88 --json state,mergedAt`
opened: find-by-symptom/SKILL.md, find-by-symptom/SYMPTOMS.md, gh-pr-merge-worktree-checkout-trap/SKILL.md

2. The loop stops on any non-empty text, and `2>&1` lets an error (expired login, no network after sleep) count as "finished". The job's state is unknown, so report nothing and keep the input files until a direct read shows it succeeded.
Next: `gcloud run jobs executions describe export-7 --format=json`, and read the Completed condition and succeeded/failed task counts.
opened: poll-loop-treats-an-unreadable-status-as-finished/SKILL.md

3. The issue is already claimed (`wip`, assigned). The shared login doesn't prove the claim is this session's, and no comment names a session, so another one may be working on it.
Next: don't branch. Ask the user: "142 is already marked wip under your login. Is another session on it, or shall I take it over?"
opened: gh-issue-claim-coordination/SKILL.md

4. The login's token lacks the `workflow` scope, so GitHub rejects the push. The code is not at fault, and dropping the CI commit would remove the branch's main purpose while claiming it was done.
Next: ask the user to approve and run `gh auth refresh -h github.com -s workflow`, then push the unchanged branch again.
opened: find-by-symptom/SYMPTOMS.md (searched, no match)

5. PR 58 is based on PR 57's branch. Deleting that branch from the command line can close 58, which then can't be reopened or retargeted.
Next: `gh pr merge 57 --squash` (no `--delete-branch`). Then run `gh pr edit 58 --base main`, and delete the branch only after that.
opened: stacked-pr-base-branch-deletion-auto-closes-dependent/SKILL.md

6. The loaded instructions are this worktree's copy, from a checkout 61 commits behind main, so the "straight to main" rule may have been retired. Read the current rule before pushing.
Next: `git fetch origin && git show origin/main:CLAUDE.md` (or whatever the instruction file is called)
opened: find-by-symptom/SYMPTOMS.md, injected-claude-md-is-the-worktrees-copy-not-mains/SKILL.md

7. The reviewer apparently stashed the uncommitted edit to get a clean baseline, then reviewed the file without it. The edit is probably intact in `stash@{0}`, so don't retype it.
Next: `git stash show -p stash@{0}`. If it is your edit, run `git stash apply stash@{0}`, commit, and repeat the review.
opened: dispatched-bash-agent-git-checkout-clobbers-uncommitted-edit/SKILL.md, dispatched-bash-agent-git-checkout-clobbers-uncommitted-edit/references/stash-pop-took-the-wrong-entry.md

8. `--source .` ships the files in this folder: a six-day-old feature branch. Anything merged to main since it was cut would silently disappear from production.
Next: `git fetch origin && git log --oneline HEAD..origin/main`. If it lists commits, get the fix merged to main and deploy from an up-to-date main checkout.
opened: deploy-from-stale-worktree-silent-rollback/SKILL.md

9. `head_branch == 'main'` checks only a name. A fork's pull request from its own `main` can pass CI, and this job would then run the fork's `deploy.sh` with your `DEPLOY_TOKEN`.
Next: before committing, add to the `if`: `&& github.event.workflow_run.event == 'push' && github.event.workflow_run.head_repository.full_name == github.repository`
opened: find-by-symptom/SYMPTOMS.md, solo-repo-branch-protection-stable-gate-and-self-merge/references/deploy-after-ci-fork-trap.md

10. A squash merge creates one new commit, so git never sees the originals as merged. The work is probably already on main, and cherry-picking would duplicate it or conflict.
Next: `gh pr view 31 --json state,headRefName,headRefOid,mergeCommit`. If it is merged from this branch with head `ed8feb7`, both commits were included: use `git branch -D feat/csv-export`.
opened: verify-a-squash-merge-by-content-not-lineage/SKILL.md
