---
name: stale-batch-rebuild-from-members-not-merge-main
description: |
  A batch pull request (several member pull requests merged into one branch so
  they test and land together) has gone stale because a large batch landed on
  main, and merging main into it conflicts in dozens of files. Do not resolve
  that merge. Build a fresh branch from current main and merge the members in
  order, replaying the old batch's already-made resolutions with git merge-file
  and re-deriving every counted figure from the code on the merged tree. Use
  when a batch's merge of main lists many conflicted files, when each member
  also conflicts on its own, when the conflicts are mostly counts pinned in
  tests (registry sizes, totals) that both sides changed, or when some members
  are stacked on others or have since closed.
version: 1.0.0
date: 2026-11-30
author: wan-huiyan
disable-model-invocation: true
symptom_area: git
symptom: "Merging `main` into a batch branch conflicts in dozens of files."
first_step: "Do not resolve it; rebuild the batch from current `main`, one member at a time."
---
# A Stale Batch: Rebuild It From Its Members, Do Not Merge Main Into It

## Problem

A batch pull request is one branch made by merging several member pull
requests together, so they share one test run and land as one squash commit.
While it waited, a different large batch landed on main. Now:

```bash
git merge origin/main      # on the old batch branch
# CONFLICT ... in 46 files
```

The obvious move is to work through the 46 files. That is the slow and risky
path. The old batch is already a merge of N members **plus** a set of conflict
resolutions made against the old main. Merging new main into it stacks a third
layer on top, and every conflict mixes three histories: the members' changes,
the old resolutions, and new main. You cannot tell from a conflict block which
layer a line came from, so it is easy to keep a stale resolution or drop a
member's line.

**Measured, 30 November 2026.** Merging main into a stale batch conflicted in
**46 files**. Each member, merged into main alone, conflicted too, in **6 to 45
files**. Nearly all of the conflicts were counted pins in tests: assertions on
the size of a registry, a total of entries, a list length. Both main and the
members had added entries, so both sides changed the same number.

## Context / Trigger Conditions

1. A batch branch was built on an older main and has not landed.
2. Main has since moved a long way, usually because another batch landed.
3. `git merge-tree --write-tree --name-only origin/main <batch head>` exits 1
   and lists many files.
4. The conflicted lines are mostly numbers: counts, totals, sizes, ids.
5. Some members are stacked (member B was branched from member A), or some
   members have since been closed.

## Solution

### Step 1 — List the members and drop the ones that no longer belong

```bash
for n in <member numbers>; do
  gh pr view "$n" --json number,state,headRefOid,title \
    --jq '"\(.number) \(.state) \(.headRefOid) \(.title)"'
done
```

Skip any member whose state is CLOSED. Record the head commit of each one that
is still open; you will merge exactly those commits.

### Step 2 — Collapse stacked members to their top

If member B was built on member A, B's head already contains A. Merging both
merges A twice and can produce conflicts with itself. Check each pair:

```bash
git merge-base --is-ancestor <A head> <B head> && echo "B contains A: merge B only"
```

Keep only the top of each stack, and note in the batch description that it
carries the members below it.

### Step 3 — Build a fresh branch from current main and merge members in order

```bash
git fetch origin
git switch -c batch-b-rebuild origin/main
git merge --no-ff <member 1 head>     # resolve, commit
git merge --no-ff <member 2 head>     # resolve, commit
# ...
```

Use the same order as the old batch, so that each resolution you replay in
Step 4 meets the same neighbours it was made against.

### Step 4 — Replay the old batch's resolutions instead of redoing them

The old batch already holds a resolved copy of every file its members touched,
made against the older main. You can three-way merge that copy onto your new
branch, using the old main as the common base, so the hunks main never touched
come across as they were:

```bash
f=<conflicted file>
git show <old main>:"$f"       > /tmp/base      # what the old batch was built on
git show HEAD:"$f"             > /tmp/current   # new main plus the members merged so far
git show <old batch head>:"$f" > /tmp/old-batch # the old batch's resolved file
git merge-file -p /tmp/current /tmp/base /tmp/old-batch > "$f"; echo "conflicts=$?"
```

The exit status is the number of conflicts left. Zero means the old resolution
applied cleanly on top of what main changed. Anything left over is a place where
main and the batch both touched the same lines since the old base; usually a
count.

**Replay a file only at the merge of the LAST member that touches it.** The old
batch's copy carries every member's changes to that file, not only the member
you are merging now. Replayed earlier, it drags a later member's lines into the
wrong merge commit. At an earlier member's merge, resolve that file with the
member's own side, and let the replay at the last member bring in the rest.

This is the same per-file three-way merge that merging main into the old batch
would do. What it buys is scope: one file and one member at a time, with the
hunks that do not overlap kept as they were, instead of 46 files of mixed
history at once.

### Step 5 — Re-derive every counted figure from the code, never by adding diffs

A count pinned in a test is a fact about the tree it runs on. The merged tree is
a new tree, so its count is a number nobody has measured yet. Do not take
either side, and do not add the two sides' increases together: entries can be
removed, renamed or deduplicated on one side.

Resolve each counted pin to a placeholder that cannot pass, finish the merge,
then measure on the merged tree:

```bash
grep -rn "PENDING-RECOUNT" .                 # every pin you still owe
python -c "import registry; print(len(registry.ENTRIES))"   # or whatever the code counts
```

Replace each placeholder with the measured value and run that one test.

### Step 6 — Byte-compare what git merged on its own

A clean automatic merge is not proof of a correct one. For every file the new
batch changes, compare it with the old batch:

```bash
old_base=<old main>; old=<old batch head>; new=HEAD
for f in $(git diff --name-only origin/main "$new"); do
  if git diff --quiet "$old_base" origin/main -- "$f"; then
    # main did not touch this file since the old base: it must be byte-identical
    git diff --quiet "$old" "$new" -- "$f" || echo "DIFFERS, main never touched it: $f"
  fi
done
```

A file that main never touched must come out byte-identical to the old batch.
Any file listed needs reading. For the files main did touch, read
`git diff <old batch head> HEAD -- <file>` and check every hunk is main's
change, not a lost member line.

### Step 7 — Replace the old batch pull request

Open the rebuilt branch as a new pull request listing its members, then close
the old one with a pointer:

```bash
gh pr close <old batch> --comment "Superseded by #<new batch>: rebuilt from members on current main."
```

## Verification

- Every open member's head is an ancestor of the new batch head, and no closed
  member's head is:
  `git merge-base --is-ancestor <member head> HEAD && echo in`.
- `grep -rn "PENDING-RECOUNT" .` prints nothing.
- The Step 6 loop prints nothing, or every file it prints has been read and
  explained.
- The counted-pin tests pass on the merged tree.

## Example

A batch of several members went stale when a larger batch landed. Merging main
into it conflicted in 46 files, and each member merged into main alone
conflicted in 6 to 45. Instead, a fresh branch was cut from main and the members
merged in order. Stacked members went in once, at the top of their stack, and
closed members were left out. Conflicts that the old batch had already resolved
were replayed with `git merge-file`. The rest were counted pins in tests; each
was set to a placeholder and then measured from the code on the merged tree.
Every file git merged on its own was byte-compared with the old batch. The old
batch pull request was closed with a pointer to the new one.

## Notes

- **Why not rebase the old batch?** A rebase replays the members' commits one by
  one and asks you to resolve the same counted pin once per commit that touched
  it. Merging members onto fresh main resolves each pin once per member.
- **Counts are the case where both sides can be wrong.** The full argument, with
  measured examples, is in `pr-conflict-from-mid-flight-merges` (the section on
  reconciling a count).
- **Prevention.** `large-redesign-parallel-branch-collision-audit` is the audit
  to run before a big change lands on shared files, so open branches are not
  left to collide with it.
- **Landing order matters.** A rebuilt batch is a new tree, so any pass recorded
  for the old batch no longer counts. See
  `test-pass-tied-to-a-tree-survives-a-clean-main-merge` for when a merge of
  main keeps a pass and when it does not, and `control-tower` lesson 24 for the
  related case of a follow-up stacked on a single pull request.
