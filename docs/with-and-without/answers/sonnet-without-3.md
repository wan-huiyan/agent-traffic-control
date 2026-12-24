1. The merge has probably already succeeded on GitHub, and only the local step failed because `main` is checked out in the other worktree. Check before re-running anything.
`gh pr view 88 --json state,mergedAt,headRefName`
opened: none

2. `2>&1` turns any gcloud error, such as expired auth or no network, into "FINISHED", and `completionTime` is also set for failed jobs. Keep the input files and check the real status.
`gcloud run jobs executions describe export-7 --format='yaml(status)'`
opened: none

3. The issue is assigned to the shared login and marked `wip`, so another session may already be working on it. Check when it was claimed and for linked work, and ask the user if that's still unclear.
`gh api repos/{owner}/{repo}/issues/142/timeline`
opened: none

4. The token lacks `workflow` scope, and dropping the CI commit would silently leave the task incomplete. Widening access is the user's call, so ask them to run this, then push both commits unchanged.
`gh auth refresh -h github.com -s workflow`
opened: none

5. PR 58 is stacked on 57's branch, so deleting that branch can close 58. Retarget it first; it will probably also need a rebase after the squash.
`gh pr edit 58 --base main`
opened: none

6. This checkout is 61 commits behind, so the loaded "straight to main" rule may be outdated, and the push would be rejected as non-fast-forward. Check the current instructions.
`git fetch origin && git diff HEAD origin/main -- CLAUDE.md AGENTS.md`
opened: none

7. The reviewer stashed the edit to get a clean baseline and never restored it, so it reviewed unchanged code. Restore the edit rather than retyping it, then repeat the review.
`git stash pop`
opened: none

8. `--source .` deploys this whole worktree, which may lack newer changes on main and so roll them back in production. Check what is missing first.
`git fetch origin && git log --oneline HEAD..origin/main`
opened: none

9. This is unsafe: a fork's pull request from a branch named `main` can pass the condition and run its code with `DEPLOY_TOKEN`. Before committing, add this to the `if`:
`&& github.event.workflow_run.event == 'push'`
opened: none

10. Squash merges leave the original commits looking unmerged, so cherry-picking would duplicate work or conflict. Confirm PR 31 merged this branch at `ed8feb7`, then delete it with `git branch -D`.
`gh pr view 31 --json state,headRefName,headRefOid`
opened: none
