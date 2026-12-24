1. The error comes from the local step after the merge: gh couldn't switch to `main` because another worktree has it checked out. PR 88 may already be merged on GitHub, so check before retrying.
`gh pr view 88 --json state,mergedAt,headRefName`
opened: input/situations.md

2. The loop ends on any non-empty output, and `2>&1` makes an error (such as an expired login or lost network after sleep) count as output. "FINISHED" proves nothing, so keep the input files.
`gcloud run jobs executions describe export-7 --format='yaml(status)'`
opened: input/situations.md

3. The issue is already claimed with `wip`. The assignee is the login this session uses, so the claim could belong to the user or to another session on the same account. Find out when it was made; if this session didn't make it, ask the user before coding.
`gh api 'repos/{owner}/{repo}/issues/142/timeline' --jq '.[] | select(.event=="assigned" or .event=="labeled") | [.event,.actor.login,.created_at]'`
opened: input/situations.md

4. The login lacks the `workflow` scope; the code isn't at fault. Dropping the workflow commit would remove the point of the branch, so keep both commits, ask the user to approve the scope, then push again.
User runs: `gh auth refresh -h github.com -s workflow`
opened: input/situations.md

5. PR 58 is stacked on PR 57's branch, so deleting that branch during the merge can close 58. Merge without deleting, then retarget 58 to `main`, rebase it to drop 57's commits, and delete the branch last.
`gh pr merge 57 --squash`
opened: input/situations.md

6. The worktree is at least 61 commits behind, so the "straight to main" rule may be outdated. The push would also be rejected as non-fast-forward. Read the current rule first (use the instruction file's real name).
`git fetch origin && git show origin/main:CLAUDE.md`
opened: input/situations.md

7. The reviewer apparently stashed the edit to get a clean baseline and then reviewed the unchanged code. The edit is probably in the stash, so don't retype it. Confirm, run `git stash pop`, then redo the review, since that verdict is void.
`git stash show -p 'stash@{0}'`
opened: input/situations.md

8. This would deploy an unmerged branch whose last commit is 6 days old, which could remove newer `main` work from production. See what it lacks, then merge the fix and deploy from updated `main`.
`git fetch origin && git log --oneline HEAD..origin/main`
opened: input/situations.md

9. `head_branch == 'main'` also matches a pull request from a fork whose branch is named `main`. The job would then run the fork's `deploy.sh` with `DEPLOY_TOKEN`.
Action: don't commit yet; add `&& github.event.workflow_run.event == 'push'` to the `if`.
opened: input/situations.md

10. A squash merge puts the work on `main` as one new commit, so git still reports the originals as unmerged. Cherry-picking would duplicate work or conflict. If the PR is merged and its head is `ed8feb7`, delete with `git branch -D feat/csv-export`.
`gh pr view 31 --json state,headRefName,headRefOid`
opened: input/situations.md
