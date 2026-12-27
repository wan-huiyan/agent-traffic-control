---
name: safe-bulk-worktree-branch-cleanup
listing_tier: rich
description: |
  Bulk delete accumulated git worktrees and branches without losing anything — "this repo is messy
  with worktrees", "too many branches", "tidy it up but keep X". Use when `git worktree list` or
  `git branch -a` prints dozens of stale entries. The trap: `git branch --merged` and `git
  merge-base --is-ancestor` report a squash merged branch as NOT merged, so they call almost
  everything unmerged and you stop, or delete believing you are losing work. Compare each
  tip with the commit its pull request merged instead. Saves uncommitted work, makes backup refs.
  Not for one branch that will not merge.
author: Claude Code
version: 1.3.0
date: 2026-12-26
symptom_area: wt
symptom: "Dozens of old worktrees and branches, and `git branch --merged` calls squash-merged ones unmerged."
first_step: "Run the skill's `scripts/cleanup_plan.py`. It deletes nothing and says SAFE, KEEP, ASK or CANNOT READ for each one, with the reason."
---
# Safe Bulk Worktree & Branch Cleanup

Deleting many worktrees and branches goes wrong in two ways:

1. **Git calls squash-merged work unmerged.** A squash merge makes a new commit, so `git branch --merged`
   and `git merge-base --is-ancestor` never find the old tip on the trunk.
2. **Git deletes some things without a word.** A plain `git worktree remove` stops at changed and untracked
   files, but it **deletes ignored files: `.env`, local settings, an output folder that is the only copy of
   a result**. If your settings hide untracked files (`status.showUntrackedFiles=no`), it deletes those too.
   It also drops the only pointer to commits made on a detached `HEAD`. `--force` throws everything away.

## 1. Run the program

It answers one question for every worktree and branch: can this go without losing anything? It deletes and
changes nothing. With `--keep`, name what the user wants to keep, and long-lived branches such as `develop`:
one with nothing new on it is SAFE, because SAFE is about lost work, not about use.

```bash
git fetch --all --no-prune
python3 "${CLAUDE_SKILL_DIR}/scripts/cleanup_plan.py" --keep <branch or worktree>
```

| Answer | What to do |
|---|---|
| **SAFE** | It may go, after step 3. If the line says "true only while that branch stays", keep that branch |
| **KEEP** | Leave it, or first save what the line names (step 2) and run the program again |
| **ASK** | Show the user the line: ignored files, a lock, submodules, a missing folder, names that differ only in capitals, a pull request closed without merging (GitHub closes a live one when its base is deleted) |
| **CANNOT READ** | Nothing is known. Do what the line says and run it again. Never read it as SAFE |

Exit status 4 means that something was not read, 2 a wrong call. Read all of the output, not its tail.
`--help` lists the options, for instance `--recent-hours` and, for a fork, `--github`.

A branch that is checked out is KEEP. So clean up twice: first the worktrees, then run it again for the branches.

**What it can't see:**
- a session that uses a worktree and has written nothing for 24 hours. Ask before you remove one
- a worktree kept at one commit for a measurement: it looks unused. Ask, and never move it to another commit
- what is inside an ignored or untracked folder. It names only the folder
- what a clean filter strips on commit, such as notebook outputs: git calls the file clean
- commits that only a reflog remembers, for instance after `git reset`
- a merge that was undone later: the commits count as merged
- other clones, other computers, and branches of other remotes (`--remote <name>`)
- pull requests outside GitHub. Without them no branch is SAFE. By hand, a tip is safe if the trunk, as the remote
  has it now, contains it, or if a pull request merged into the trunk contains exactly this tip. Never delete the
  source or target branch of an open request: that can close it

## 2. Save what is in no commit

Read what is there, then commit it on a **salvage branch** of its own:

```bash
git -C "<path>" status --short --ignored --untracked-files=normal
git -C "<path>" add -f "<each ignored file worth keeping>"
git -C "<path>" switch -c "salvage/<worktree name, without spaces>" && git -C "<path>" add -A &&
  git -C "<path>" commit -m "chore: salvage uncommitted worktree files"
```

- `!!` marks an ignored file. `add -A` skips it, so add each one with `-f`, or copy a `.env` somewhere safe.
  Look inside `.claude/` too: it can hold settings or skills.
- Do not push a salvage branch unread: it can hold secrets.
- Now the program says `changed 0.1 hours ago`, because of you. If that is the only reason left, the worktree may go.
  Don't lower `--recent-hours` for all of them: that number protects other people's worktrees.
- If git warns `adding embedded git repository`, that folder was not saved. Move it out, then add and commit again.
  Git says nothing about a repository inside a **tracked** folder. The program names it: move its `.git` out.
- `add -A` also skips files that git was told not to watch. First run both, one after the other, because together
  only one works: `git update-index --no-assume-unchanged <file>`, `git update-index --no-skip-worktree <file>`.
- Leave a worktree alone while a live session uses it, or while another worktree is inside it: both would go.

**Only one worktree, and no program?** These two must show nothing that you want to keep. The first lists changed and
ignored files (`!!`), the second the commits that only this folder points at:

```bash
git -C "<path>" status --short --ignored --untracked-files=normal
git -C "<path>" log --oneline HEAD --not --branches --tags --remotes
```

## 3. Make backup refs before deleting

A list of commit ids is not enough, because git deletes commits that nothing points to. The program ends
with commands that point a ref at every branch, remote branch and worktree commit. Run them and read the
list they print.

To restore: `git branch <name> <keep>/heads/<name>`, or for a remote branch `git push origin
<keep>/remotes/origin/<name>:refs/heads/<name>`. If two names differ only in capitals, use
`<keep>/commits/<sha>`: on many disks the names share one file. The refs live in this clone only: keep it. They do not
hold ignored or uncommitted files.

## 4. Delete, worktrees first

```bash
git -c status.showUntrackedFiles=normal worktree remove "<path>"
git worktree prune -n -v
```

If git refuses, go back to step 2, never to `--force`. Run `git worktree prune` only if every folder that
the second command lists is really gone. For a moved one, run `git worktree repair "<new path>"` first.
You can't remove the worktree you are inside: give the user that command. Removing it anyway breaks your
shell: see [Also covers](#also-covers).

Then run the program again, and delete the branches that are SAFE now. Others share the remote, so **confirm
with the user before you delete remote branches**. `<sha>` is the commit in the program's line.

```bash
git branch -D <branch> ...
git push --force-with-lease=refs/heads/<branch>:<sha> origin --delete refs/heads/<branch>
git fetch --prune origin
```

- **`-D`, not `-d`:** the program decides, not git. `git branch -d` deletes even a never-merged branch, with only a
  warning, while the remote branch it tracks still holds the commits, and refuses squash-merged ones once that is gone.
- The push is refused if somebody pushed after you looked. Leave that branch. Keep `refs/heads/`: a short name can
  delete a tag. A line with "already gone from the remote" needs no push, only the fetch.
- `--prune` drops what this clone remembers of deleted remote branches. That can be the last
  copy: it comes last, after a `git branch <name> <sha>` for each line that says `git fetch --prune` would or may drop it.
- In zsh, `for b in $LIST` runs once over the whole string. Use `bash -c '...'` or `${=LIST}`.

Check at the end: `git worktree list` and `git branch -a` show everything that had to stay, and
`git fsck --connectivity-only --no-progress` finds nothing broken.

## Example

By hand, one session went from **27 to 5 worktrees, 79 to 11 local branches and 39 to 6 remote branches.**
`git merge-base --is-ancestor` had called 32 of 33 remote branches unmerged. Of those 33, 21 had a merged pull
request, 5 a closed one and 7 none.

## Related skills in this toolkit

- [`check-a-stale-branch-is-not-undoing-newer-main-work`](../check-a-stale-branch-is-not-undoing-newer-main-work/references/after-a-squash-merge.md) — for a KEEP or ASK whose content may have landed another way, and for files that block a pull after a squash merge
- [`deploy-from-stale-worktree-silent-rollback`](../deploy-from-stale-worktree-silent-rollback/SKILL.md) — before a deploy: is this folder current, and does it contain what is live?
- [`check-a-stale-branch-is-not-undoing-newer-main-work`](../check-a-stale-branch-is-not-undoing-newer-main-work/SKILL.md) — a docs-only follow-up PR ships the parent feature's code because the branch was cut from the wrong place
- [`poll-loop-treats-an-unreadable-status-as-finished`](../poll-loop-treats-an-unreadable-status-as-finished/SKILL.md) — before removing a worktree you check whether its owning session is still alive, and a process search can match a shell that only mentions the words

## Before you delete a duplicate clone or worktree

The program sees the worktrees of one clone, not a second clone. There, run `git -C "<dir>" fetch`, then
check all six. The first shows ignored files, such as `.env`, which go without a word. The third and fourth also list
squash merged work, so confirm by content. The fifth: deleting a clone breaks every worktree made from it. The last
finds other repositories inside: check each one too.

`git -C "<dir>" status --short --ignored --untracked-files=normal`, `git -C "<dir>" stash list`,
`git -C "<dir>" log --oneline origin/main..HEAD`, `git -C "<dir>" branch --no-merged origin/main`,
`git -C "<dir>" worktree list`, `find "<dir>" -mindepth 2 -name .git`.

## Also covers

Also covers: shell-pinned-to-deleted-worktree-cwd-blocks-git.

### Every command fails after a worktree was removed

Your shell was standing in a folder that no longer exists: you removed the worktree, or the harness
cleaned it up after the merge. The end of the message says what to do.

- **`No such file or directory`** (`fatal: Unable to read current working directory: No such file or
  directory`): `cd <a folder that exists>` fixes it. Tested on macOS on 2026-12-24.
- **`Operation not permitted`** (`fatal: Unable to read current working directory: Operation not
  permitted`; in Python `PermissionError: [Errno 1] Operation not permitted`): seen once, in June 2026,
  in Claude Code on macOS. `pwd` printed the right folder after `cd`, and `git` in the same command still
  failed. `git -C`, making the folder again and switching the sandbox off did not help. Start a new
  shell: a new session, or a terminal the user opens. Try `cd` once, then stop trying.

Until then, Write and Edit still work, because they take full paths. Finish the files, and give the user
the exact git commands. Whatever was pushed or merged before is safe.

To avoid it, finish the git work of a worktree before its branch is merged and deleted, and run the
removal from the main checkout.
