---
name: stacked-pr-base-branch-deletion-auto-closes-dependent
listing_tier: name-led
description: |
  Before deleting a base branch in a stack, or when a dependent PR shows CLOSED and `gh pr reopen` fails.
author: Claude Code
version: 1.4.0
date: 2026-12-24
symptom_area: pr
symptom: "A dependent pull request shows `CLOSED` after you deleted its base branch, and `gh pr reopen` fails."
first_step: "Open a new pull request from the same head branch against `main`."
---

# Stacked PR: Base-Branch Deletion Auto-Closes the Dependent PR

## When to reach for this

Recover from the trap where deleting a base PR's branch auto-closes any open dependent stacked PR, and the closed PR cannot be reopened or retargeted. Use when: (1) you set up a stacked PR pair (PR2's `base` field = PR1's branch instead of `main`), (2) you merged PR1 via squash, (3) PR1's remote branch got deleted — via ANY route: `gh pr merge <N> --squash --delete-branch`, `gh api -X DELETE refs/heads/<branch>`, or `gh pr merge` followed by separate branch cleanup — (4) the dependent PR2 is now reported as `state: CLOSED` even though you never closed it, (5) `gh pr reopen N` fails with `Could not open the pull request`, (6) `gh pr edit N --base main` fails with `Cannot change the base branch of a closed pull request`. The only recovery for the stacked-PR case is to open a fresh PR from the same head branch with base=main. **v1.2.0 (2026-05-19) adds the recoverable single-PR variant**: if the deleted branch was the HEAD of a single, in-flight, NEVER-MERGED PR (e.g. user deleted the branch after a failed merge attempt that returned `GraphQL: Pull Request is not mergeable` because `mergeable: UNKNOWN`), the PR closes with `mergedAt: null, mergeCommit: null` and is RECOVERABLE by pushing the branch back + `gh pr reopen <N>` — no fresh PR needed. Root-cause prevention: never delete a branch until its own pull request reads exactly `MERGED` and no open pull request uses it as its base. Sister skill to `gh-pr-merge-worktree-checkout-trap` (one upstream cause).

## Problem

You have a stacked PR pair:

- **PR1** — `base: main`, `head: feature-pr1`
- **PR2** — `base: feature-pr1`, `head: feature-pr2` (stacked on PR1)

You squash-merge PR1. The merge succeeds. You then run:

```bash
gh api -X DELETE repos/<owner>/<repo>/git/refs/heads/feature-pr1
```

…to clean up the orphaned remote branch (because `gh pr merge --delete-branch`
failed locally with the worktree-checkout-trap and you used the API as a
workaround). Within seconds, PR2 silently transitions to `state: CLOSED`:

```bash
$ gh pr view <PR2> --json state,closed,mergedAt,baseRefName
{"baseRefName":"feature-pr1","closed":true,"mergedAt":null,"state":"CLOSED"}
```

You never closed PR2. The PR's `head` branch still exists with all the work.
But:

```bash
$ gh pr reopen <PR2>
API call failed: GraphQL: Could not open the pull request. (reopenPullRequest)

$ gh pr edit <PR2> --base main
GraphQL: Cannot change the base branch of a closed pull request. (updatePullRequest)
```

GitHub refuses to reopen the PR (its base branch no longer exists), and
refuses to retarget a closed PR. The PR is effectively a dead reference —
all comments, reviews, and history land on a record that nothing can resurrect.

## Why this happens

When a PR's base branch is deleted, GitHub's behavior is asymmetric:

- **If the base branch is deleted via the GitHub UI's "delete branch" button
  on a merged PR**, GitHub usually auto-retargets dependent open PRs to the
  default branch (typically `main`).
- **If the base branch is deleted via the Git Refs API directly**
  (`DELETE /repos/.../git/refs/heads/<branch>`), GitHub does NOT auto-retarget.
  Instead, it auto-closes any open PR whose `base` field referenced the now-
  missing branch.

The closed PR cannot be reopened because GitHub validates that the base ref
exists at reopen time. It cannot be retargeted because the reopen happens
before the retarget — both are blocked by the missing-base validation.

## Context / Trigger Conditions

You are in this trap if **all** of these are true:

1. You used a stacked PR setup (PR2 explicitly opened with `--base <PR1-branch>`,
   not `main`).
2. PR1 squash-merged (PR1 is in `state: MERGED`).
3. PR1's remote branch got deleted via **any programmatic route**:
   - `gh pr merge <N> --squash --delete-branch` (the normal merge-and-cleanup)
   - `gh api -X DELETE repos/<owner>/<repo>/git/refs/heads/<branch>` (the
     workaround when `gh pr merge --delete-branch` failed locally with the
     worktree-checkout-trap)
   - Any other CLI/API-driven branch deletion
   Only the GitHub web UI's "Delete branch" button on the merged PR page
   triggers stacked-PR auto-retarget. Every other route auto-closes the
   dependent.
4. PR2 is now `state: CLOSED` with `mergedAt: null` and `closed: true`.
5. `gh pr reopen <PR2>` fails with `Could not open the pull request`.

## Solution

The dead PR cannot be recovered. Open a fresh PR from the same head branch
against `main`:

```bash
# 1. Verify the head branch still exists with your work
git fetch origin
git ls-remote --exit-code origin refs/heads/feature-pr2
# must print a SHA: your work is still on the remote branch. Prints nothing? Stop, and
# restore it first with step 1 of the variant below (use the dead PR's number).

# 2. (Optional) Verify HEAD diff against main is what you expect
git log origin/main..origin/feature-pr2 --oneline | head

# 3. Open a fresh PR with base=main; reuse the original PR's body
#    (you can copy-paste from the closed PR; comments don't migrate).
gh pr create \
  --base main \
  --head feature-pr2 \
  --title "feat(...): same title as the dead PR" \
  --body "$(cat <<'EOF'
Replaces #<DEAD_PR_NUMBER> (auto-closed when PR1's branch was deleted
post-merge — GitHub couldn't auto-retarget). Now based on main directly.

[... rest of original body ...]

Code-review findings preserved as comments on the closed PR:
https://github.com/<owner>/<repo>/pull/<DEAD_PR_NUMBER>#issuecomment-<ID>
EOF
)"

# 4. Merge main into it. Until then its diff also shows PR1's changes, because
#    PR1 was squashed. This adds a merge commit; it is not a force push.
gh pr update-branch <NEW_PR>

# 5. Read the diff: only PR2's work should be in it
gh pr diff <NEW_PR>
```

When the diff is right and the checks for the newest commit have started:

```bash
gh pr checks <NEW_PR> --watch && gh pr merge <NEW_PR> --squash
```

If step 4 reports a conflict, run `git merge origin/main` in a clean checkout of `feature-pr2`,
resolve it there, and push.

Reviews and comments on the dead PR are NOT auto-migrated. Leave a comment
on the new PR that links to the dead PR's review thread so the audit trail
stays connected.

## Variant: single, non-stacked PR — head-branch deleted mid-merge (RECOVERABLE)

Same mechanism, different scenario, different recovery:

You have a SINGLE PR (not stacked). You try to merge it. GitHub returns
`GraphQL: Pull Request is not mergeable (mergePullRequest)` because the
PR's `mergeable: UNKNOWN, mergeStateStatus: UNKNOWN` — GitHub hadn't
finished computing mergeability for a recent push. You assume the merge
succeeded silently anyway and proactively run `gh api -X DELETE
repos/<owner>/<repo>/git/refs/heads/<branch>` to "clean up". The PR
state flips to `CLOSED` with `mergedAt: null, mergeCommit: null` — the
branch deletion auto-closed the PR before any merge happened.

Unlike the stacked case above, **this is recoverable** because:
- The PR was never merged (so no irreversible "merged with wrong base" record exists)
- The PR has no dependents (so no closed-PR-with-dependent-PR2 chain)
- GitHub allows `gh pr reopen <N>` on a PR closed by branch deletion
  (it doesn't apply the "cannot reopen merged PRs" rule here because
  the PR isn't merged — just closed)

Recipe:

```bash
# Verify: PR is CLOSED but never merged
gh pr view <N> --json state,mergedAt,mergeCommit
# {"state": "CLOSED", "mergedAt": null, "mergeCommit": null}

# 1. Put the branch back at the PR's last commit. GitHub keeps that commit under
#    refs/pull/<N>/head; your local branch can be older. If the branch exists again
#    with newer commits, the push is refused.
git fetch origin refs/pull/<N>/head &&
git push origin FETCH_HEAD:refs/heads/<branch>
#  * [new branch]  FETCH_HEAD -> <branch>

# 2. Reopen the PR — this works because PR was closed-not-merged
gh pr reopen <N>
# ✓ Reopened pull request ...#<N>

# 3. Wait for mergeability to compute
sleep 5
gh pr view <N> --json mergeable,mergeStateStatus
# {"mergeStateStatus": "CLEAN", "mergeable": "MERGEABLE"}

# 4. Only if it says MERGEABLE: merge once the checks are green
gh pr checks <N> --watch && gh pr merge <N> --squash --subject "..." --body "..."
```

The PR's full history (commits, comments, reviews, labels) survives the
close-and-reopen cycle intact. No need to create a fresh PR.

**Root-cause prevention for this variant: never call `gh api -X DELETE`
on a branch until `gh pr view <N> --json state` reports `MERGED` (not
`OPEN`, not `CLOSED`, not `UNKNOWN`).** A failed merge attempt that
returns `mergeable: UNKNOWN` is GitHub still computing — wait, retry the
merge, don't take recovery actions yet. `MERGED` is needed but not enough: use the
check below.

## Prevention (recommended workflow)

**Delete a branch only through this check.** It deletes only if the branch's own pull request is
merged, no open pull request uses the branch as its base, and nobody pushed to it after the merge
(git then says `stale info` and refuses; it says the same if the branch is already gone, so look with
`git ls-remote origin refs/heads/<branch>`):

```bash
b=<branch to delete>; n=<its pull request>
sha=$(gh pr view "$n" --json state,headRefOid --jq 'select(.state == "MERGED") | .headRefOid')
deps=$(gh pr list --state open --base "$b" --json number --jq length)
if [ -n "$sha" ] && [ "$deps" = 0 ]; then
  git push --force-with-lease="refs/heads/${b}:${sha}" origin ":refs/heads/${b}"
else
  echo "KEEP $b: not merged, still a base, or gh could not tell"
fi
```

Pick ONE of these patterns when working with stacked PRs + worktrees:

### Pattern A — Merge from the top down

While PR1 is still open, merge PR2 into PR1's branch, then merge PR1 into
`main`. PR1 now carries both changes, so review it as one. When both read
`MERGED`, run the check above for `feature-pr1` and then for `feature-pr2`.

**Not after PR1 has merged.** A pull request merges into its base. If PR1 is
already in `main` and PR2 still has `base: feature-pr1`, merging PR2 puts its
work on the old branch: it reads `MERGED` and `main` never gets it. Use
Pattern B then.

### Pattern B — Retarget PR2 to main BEFORE deleting PR1's branch

The usual choice, and the only one once PR1 has merged:

```bash
# 1. Squash-merge PR1
gh pr checks <PR1> --watch && gh pr merge <PR1> --squash

# 2. Only when PR1 reads MERGED: retarget PR2 (works because PR2 is still OPEN at
#    this point), then merge main into it. Until then its diff also shows PR1's
#    changes. Do the same for any other PR based on feature-pr1.
[ "$(gh pr view <PR1> --json state --jq .state)" = MERGED ] &&
  gh pr edit <PR2> --base main &&
  gh pr update-branch <PR2>
```

Then run the check above for `feature-pr1`. If `update-branch` reports a conflict, merge
`origin/main` into PR2's branch in a clean checkout, resolve it and push; the PR stays open and
reviewable throughout.

## Verification

After recovery, verify:

```bash
# Old PR is closed-unmerged (intentional dead state)
gh pr view <DEAD_PR> --json state,mergedAt
# {"state":"CLOSED","mergedAt":null}

# New PR is open against main with the expected diff
gh pr view <NEW_PR> --json state,baseRefName,headRefName
# {"state":"OPEN","baseRefName":"main","headRefName":"feature-pr2"}

# New PR's diff matches what you intended (none of PR1's changes in it)
gh pr diff <NEW_PR> | head -50
```

## Notes

- **The harness/CLI does not warn before this happens.** `gh api -X DELETE`
  on a refs/heads/X executes immediately and the auto-close cascade is a
  GitHub-server-side reaction that lands within ~1 second. There is no
  "this will close N dependent PRs, continue?" prompt.
- **The auto-close on dependent PRs is asymmetric with the UI delete-branch
  button.** If you use the GitHub UI's "Delete branch" button on a merged
  PR's page, GitHub generally auto-retargets dependent open PRs to the
  default branch instead of closing them. **Every other deletion route
  triggers the close cascade**, including `gh pr merge <N> --delete-branch`
  (the normal CLI merge-and-cleanup flow) and `gh api -X DELETE refs/heads/<branch>`.
  The UI button is the sole exception
  because it goes through a different code path that does the retarget
  before the delete.
- **GitHub does NOT silently reopen** dependent PRs even if you re-create
  the deleted ref afterwards. The
  closed state is sticky.
- **Sister skill — upstream cause:** `gh-pr-merge-worktree-checkout-trap`
  documents why operators reach for `gh api -X DELETE` in the first place
  (because `gh pr merge --delete-branch` fails locally when another worktree
  has `main` checked out). That skill says "the merge succeeded; verify
  state=MERGED and move on" — this skill extends that advice with: if you
  also need to clean up the branch AND a stacked PR depends on it, follow
  Pattern A or B above and its check instead of using the API delete directly.
- **Sister skill — different problem:** `verify-a-squash-merge-by-content-not-lineage`
  also covers commits pushed after PR squash-merge — different failure mode
  (stranded commits vs auto-closed PR).

## Example — 2026-05-08 chatbox session

Two-PR stack:
- PR #456 (chatbox hardening), `base: main`, `head: worktree-chatbox-with-data`
- PR #461 (chatbox knowledge gap), `base: worktree-chatbox-with-data`,
  `head: worktree-chatbox-with-data-pr2`

Sequence that hit the trap:

1. PR #456 squash-merged (commit `36111e42` on main). ✓
2. `gh pr merge 456 --squash --delete-branch` — local-side failed with
   "fatal: 'main' is already used by worktree at '...wow-action'"
   (the worktree-checkout-trap; merge succeeded on GitHub, only local
   cleanup failed).
3. To clean up the orphaned remote PR1 branch, ran:
   `gh api -X DELETE repos/wan-huiyan/.../git/refs/heads/worktree-chatbox-with-data`
4. **Within seconds, PR #461 transitioned to `state: CLOSED`.** No notification.
5. `gh pr reopen 461` → `Could not open the pull request`.
6. `gh pr edit 461 --base main` → `Cannot change the base branch of a closed PR`.
7. **Recovery:** opened PR #465 with `--base main --head worktree-chatbox-with-data-pr2`,
   reused the body, linked the review-comment thread on the dead #461.
   PR #465 squash-merged successfully.

Total recovery time: ~5 minutes. Could have been zero with Pattern B
(retarget PR2 to `main` before deleting PR1's branch).

## Example — 2026-05-18 iql-sync session (the `gh pr merge --delete-branch` variant)

Two-PR stack:
- PR #8 (121 IQLs crawled), `base: main`, `head: iql-sync/2026-05-18`
- PR #10 (streaming writes + folder split), `base: iql-sync/2026-05-18`,
  `head: iql-sync/streaming-and-folders`

Sequence that hit the trap:

1. PR #8 squash-merged via `gh pr merge 8 --squash --delete-branch`. ✓
   No worktree conflict; the merge AND the branch deletion both succeeded
   cleanly through gh — no API workaround used.
2. **Within seconds, PR #10 transitioned to `state: CLOSED`** with
   `mergeStateStatus: DIRTY`, `mergeable: CONFLICTING`.
3. `gh pr edit 10 --base main` → `Cannot change the base branch of a closed PR`.
4. `gh pr reopen 10` → `Could not open the pull request`.
5. **Recovery:** `git rebase origin/main` on `iql-sync/streaming-and-folders`
   (git auto-skipped the duplicate squashed commit, leaving just the new
   code on top of main), force-push, `gh pr create --base main --head
   iql-sync/streaming-and-folders` → PR #11. Merged successfully.

**Why this case matters:** the earlier `2026-05-08 chatbox` example
established the trap for the `gh api -X DELETE` route only. This case
proves the trap fires for `gh pr merge --delete-branch` too — the
"normal" CLI flow.

Total recovery time: ~3 minutes (no worktree-checkout-trap to untangle
first; just rebase + new PR).

## References

- GitHub Git Refs API delete behavior:
  https://docs.github.com/en/rest/git/refs#delete-a-reference
- GitHub stacked-PR documentation (auto-retarget on UI delete):
  https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/proposing-changes-to-your-work-with-pull-requests/changing-the-base-branch-of-a-pull-request
- Sister skill: `gh-pr-merge-worktree-checkout-trap` — in this same plugin
  ([source](https://github.com/wan-huiyan/agent-traffic-control/blob/main/plugins/agent-traffic-control/skills/gh-pr-merge-worktree-checkout-trap/SKILL.md))

## Also covers

Also covers: stacked-pr-review-per-base-diff-and-attach.

### You are asked to review a stack of dependent pull requests

Give the reviewer each one's diff against **its own base**. A diff against `main` also holds every pull
request below it, so findings land on the wrong author.

```bash
gh pr list --state open --json number,headRefName,baseRefName     # is it really a stack?
d=$(mktemp -d)                                                    # outside the repo, so no commit picks these up
for n in <bottom> <middle> <top>; do
  gh pr diff $n > "$d/pr-$n.diff"                                 # already uses the declared base
  gh pr view $n --json baseRefName,body > "$d/pr-$n.json"         # what the author meant
done
ls -l "$d"                                                        # an empty file means gh failed
```

- In the prompt, name the base of each diff ("#58, on top of #57's branch"), so that nobody reports code
  as missing when it is in the pull request below.
- Commit the review reports to the **bottom** branch of the stack, not the top one, or as a small docs
  pull request on `main`. On the bottom branch only that pull request's diff grows. The branches above do
  not have the files until they merge or rebase onto it, and their diffs stay clean afterwards too
  (checked with git in a scratch repo on 2026-12-24). If the bottom one has merged, use the docs pull request.
- More than four deep: review the bottom two or three first, as the foundation.
