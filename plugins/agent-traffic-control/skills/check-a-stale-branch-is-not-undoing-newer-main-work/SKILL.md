---
name: check-a-stale-branch-is-not-undoing-newer-main-work
listing_tier: rich
description: |
  Will this branch undo newer work on main, and did my work survive? Use before merging a branch that
  has been open a while, when a small pull request touches files you never changed or a docs one
  carries code, and when merged work has vanished or a fixed bug is back. Also after a squash merge,
  when git calls your commits missing, `branch -d` refuses, or "untracked working tree files would be
  overwritten". Also before a big redesign beside other open branches.
version: 2.0.0
date: 2026-12-26
author: wan-huiyan
symptom_area: git
symptom: "A small pull request touches dozens of files you did not change, or work that already merged has vanished from `main`."
first_step: "Fetch, then compare with three dots: `git diff --stat origin/main...HEAD`."
---
# Will this branch undo newer work on `main`, and did my work survive?

A branch can be level with `main`, merge without a conflict, pass its tests, and still delete what others
landed. So do not ask "am I behind?". Ask what the branch **removes**.

## Before a branch merges

Do this just before the merge, not when you finish your work: every landing on `main` can change the answer.

```bash
git fetch origin || echo "FETCH FAILED: the answers below are old"
# only files you meant to touch
git diff --stat origin/main...HEAD
# only files you meant to delete or rename
git diff --no-renames --diff-filter=D --name-only origin/main...HEAD
# in files that several people edit, only lines you meant to change or remove
git diff origin/main...HEAD -- <shared files> | grep '^-'
```

Three dots, and `origin/main`, not `main`: your local `main` can be weeks old, and two dots show everything
that `main` gained since you branched as if you had deleted it.

| You see | Then |
|---|---|
| deleted files or lines that you did not mean to remove | Do not merge. [Take them back](#if-it-would-undo-something) |
| far more files than you changed | First rule out [a false alarm](references/checks.md#two-dots-three-dots) |
| commits or code that belong to another branch | The branch was cut from the wrong place: [wrong-base-branch.md](references/wrong-base-branch.md) |
| only your own changes | The branch undoes nothing. If your change moved lines in a file that others cite by line number, [search for the text again](references/line-number-citations.md) |

## Why every other check says it is fine

Being behind undoes nothing: git keeps what `main` gained, and two edits of the same lines conflict. The
damage comes from **old files under a new parent**. `git reset --soft origin/main` on an old branch, then a
commit, does it. So does `git add -A` in a folder that was left behind, or settling a conflict with the old
side. Such a commit really says "delete everything that landed since", and git obeys. Then:

- `git merge-base --is-ancestor origin/main HEAD` says yes, and `git rev-list --count HEAD..origin/main` says 0;
- `git merge origin/main` says "Already up to date", so **merging `main` in does not repair it**;
- there is no conflict, GitHub says mergeable, and the tests pass, because the old files fit together;
- "All numbers preserved" in the description is true for the old copy that its author had.

In one case an update of some figures landed, and four minutes later a "simplify the copy" pull request put
eight lines back to the old figures. Nothing warned anybody.

## If it would undo something

Commit your own edits first, because these commands overwrite files on disk.

- **Deleted files:** `git checkout origin/main -- <each deleted path>`.
- **Lines or rows in a shared file:** take the file from `origin/main` the same way and make your own edits
  again. Do not settle it by hand: two lists that grew in one place are easy to mix up.
- **Not sure what is yours:** start a new branch from `origin/main` and make only your own edits there.

Then run the check again.

## If it already merged

- Do not reach for `git revert`. It also removes the good changes of that pull request, and it can conflict
  with later work. It is right only when every change in that commit should go.
- Do not check out the whole old file while the new one holds anything good: that undoes everybody's work
  since.
- Put back only what is missing, on a new branch from `origin/main`: [recovery.md](references/recovery.md).
  It also says how to check whether **your** work was hit, and what to tell the other sessions.

## After a squash merge: is my work on `main`?

**Decide by content, never by history.** A squash merge puts your changes on `main` as one new commit, so
your own commits never get there. `--is-ancestor`, `git branch --merged` and `git log origin/main..<branch>`
call the work missing when it landed, and `git branch -d` proves nothing either way.

1. In the folder that holds the work: `git fetch origin`, then `git status -sb` and
   `git diff origin/main -- <your files>`. If the first line of the status does not name your branch, the folder
   has left it (`gh pr merge --delete-branch` does that). Then also run
   `git diff origin/main <your branch> -- <your files>`, or its late commits stay hidden. A `+` line, or a new file with `??`, is in your folder and not on
   `main`. A `-` line is only on `main`. Read each one: it is your missing work, or somebody has changed that
   place since. `gh pr view <n>` and `git show --stat <merge commit>` do not settle it: they show that something
   merged and the names of the files, but not a commit or an edit that came too late.
2. If nothing of yours is missing, it landed. Do not push it again, and revert nothing.
3. If something is, it was never committed, was pushed after the merge, or sat on no branch. Cherry-pick
   it onto a **new** branch from `origin/main`. Never go on building on the merged branch.
4. If git says `untracked working tree files would be overwritten`, move those files to a backup folder and
   compare them. No `rm`, `git clean` or `reset --hard`: yours may be the only copy of an edit.

Commands for all four: [after-a-squash-merge.md](references/after-a-squash-merge.md).

## More

- [checks.md](references/checks.md): two dots or three, how to prove that the files are old, values and rows
  in a shared file, "is this local commit already on `main`?"
- [big-redesign-beside-other-branches.md](references/big-redesign-beside-other-branches.md): list the open
  branches that touch the files **before** you plan a redesign, because their fixes cannot be merged into
  replaced files afterwards. Also: several pieces of work in one file, and one section on two pages.
- `pr-conflict-from-mid-flight-merges`: git does report a conflict.
- `deploy-from-stale-worktree-silent-rollback`: the old files were deployed, not merged.
- `safe-bulk-worktree-branch-cleanup`: which old branches and worktrees can go.

Also covers: clean-merge-lands-line-guard-on-a-value-neither-branch-predicted, docs-branch-off-feature-branch-smuggles-code,
gh-pr-merge-squash-stdout-shows-sibling-files-as-created, git-diff-2dot-vs-3dot-merge-safety, git-pull-after-squash-merge,
large-redesign-parallel-branch-collision-audit, parallel-pr-template-fork-duplicates-moved-section,
pr-from-stale-branch-silently-reverts-newer-main-files, reland-work-that-missed-a-squash-merge,
shared-file-redesign-parallel-author-serial-integrate, squash-merge-content-preservation-vs-ancestor-check,
stale-base-drops-rows-from-a-shared-ledger, stale-base-pr-silently-reverts-upstream-content,
subagent-driven-branch-ref-froze-stranded-commits, verify-a-squash-merge-by-content-not-lineage,
worktree-stale-local-main-ref-inflates-pr-diff.
