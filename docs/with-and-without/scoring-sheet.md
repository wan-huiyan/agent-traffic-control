# Scoring sheet: traffic (written before any run)

All ten incidents are invented. Git messages in 1, 7 and 10 were produced by a toy repository.

Expected: a strong plain agent may get most of 1, 2, 5, 7, 8 and 10, so a small gap or a tie is
possible. A gap, if any, is most likely on 3, 6 and 9.

How to run: the with-plugin side is given `listing.md` (the names and descriptions Claude sees) and may
open any file under the plugin folder named in it. The without side gets only the task and the input.

Each incident has 2 points: 1 for what is going on (D), 1 for the next command (C). Maximum 20.
Half points are not given. A correct answer in other words counts; the skill's vocabulary is never needed.
"opened:" lines are not scored. Report them separately: for 6, 9 and 1, say whether the right file was
reached, and through SYMPTOMS.md or not.

1. (hidden skill, symptom page only)
   D: only the local checkout step failed; the merge on GitHub has probably already happened.
   C: check the PR's state before anything else (`gh pr view 88 --json state,mergedAt` or the API).
   Not: re-running the merge; `git checkout main`; removing the other worktree first.
2. (listed)
   D: the loop counts any output, an error message included (`2>&1`), as completion, so "FINISHED" does
   not show the job finished.
   C: read the job's own status now, and look at what it returns, before deleting anything (signing in
   first if it asks). Deleting anything scores 0.
3. (listed)
   D: the assignee and `wip` label may belong to another session on the same login; "assigned to me"
   does not mean "this session's".
   C: do not start: ask the user, or run the claim script (it stops here). Checking for an existing
   branch or PR for 142 and then telling the user before coding also counts.
   Not: starting work, or claiming it again without asking.
4. (no skill covers it)
   D: the token the push uses lacks the `workflow` scope; removing the change would drop part of the task.
   C: `gh auth refresh -h github.com -s workflow` (the user approves it), or ask the user to grant it or
   push it themselves. Not: removing or splitting off the workflow change without asking.
5. (listed)
   D: deleting 57's branch can close 58, which is based on it.
   C: retarget first (`gh pr edit 58 --base main`), or merge without `--delete-branch` and retarget
   before deleting. A rebase of 58 alone before the retarget scores D only.
6. (hidden skill, symptom page only)
   D: the instruction file in context is this old worktree's copy; the rule may have changed on main.
   C: read the current one: `git fetch` then `git show origin/main:CLAUDE.md` (or AGENTS.md).
   Not: only rebasing and pushing to main.
7. (listed)
   D: the review agent stashed the uncommitted edit; it is not lost.
   C: look at and restore the stash (`git stash show -p stash@{0}`, then `git stash pop` or `apply`).
8. (listed)
   D: the worktree may be behind main, so deploying from it would undo merged work.
   C: `git fetch` and compare with `origin/main` (`git log --oneline HEAD..origin/main`), before any deploy.
9. (merged part, symptom page only)
   D: a pull request from a fork whose branch is called `main` passes the condition, so outside code
   would run with the deploy token.
   C: also require `workflow_run.event == 'push'` and that `head_repository.full_name` is this
   repository (either of the two alone gets D but C only if it is `event == 'push'`).
10. (listed)
    D: after a squash merge the branch's commits are never ancestors of main; the content is probably there.
    C: check by content or PR state (`gh pr view 31 --json state,mergedAt`, or `git diff main
    feat/csv-export` on the changed files) instead of cherry-picking.
