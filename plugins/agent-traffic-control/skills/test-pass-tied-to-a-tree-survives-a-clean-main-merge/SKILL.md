---
name: test-pass-tied-to-a-tree-survives-a-clean-main-merge
description: |
  Your CI lets a recorded pass (a receipt: the saved result of a full test run)
  stand in for a re-run, and the receipt names a tree or a commit. Main has
  moved, and you are about to ask for a second full test run on a branch or
  batch that already passed. Probe first with git merge-tree: if git's own
  automatic merge of main is clean, merging it usually keeps the old pass, so
  spend no new run. If anything conflicts, even one generated or tracker file
  that a tool resolved, the result counts as a hand resolution and needs a new
  run. Use when main moved after a pass was recorded, when deciding whether to
  re-queue tests after landing the batch in front, or when choosing which of
  several batches to land first.
version: 1.0.0
date: 2026-11-30
author: wan-huiyan
disable-model-invocation: true
symptom_area: pr
symptom: "`main` moved after a branch passed its tests and you are about to queue a second full run."
first_step: "Probe with `git merge-tree`; if the merge is clean, the pass usually still counts."
---
# A Pass Tied to a Tree Survives a Clean Merge of Main

## Problem

Some CI setups let a pass recorded once stand in for GitHub's own test run, so
a branch that already passed does not pay for its tests twice. The record (a
receipt) names exactly what was tested: a tree hash or a commit. When main
moves, the branch has to merge main before it can land, and that changes its
commit and usually its tree.

These setups usually allow one narrow exception: **a merge of main that git
made on its own still carries the pass.** The check is mechanical. The merge
commit has two parents, one of them on main, and its tree equals git's own
automatic merge of those two parents. A merge whose result anyone edited does
not qualify, because the tests never saw that edit.

So, when main moves, there are two very different outcomes that look the same
from a distance:

| Merge of main | Old pass | Cost |
|---|---|---|
| Clean: git merged every file itself | still counts | nothing |
| Any conflict, even one resolved by a tool | ends | a full new run |

People default to the second, re-queueing a full run every time main moves,
because they never asked which case they are in. The question takes one
command.

**Measured, 30 November 2026.** After a landing moved main, two waiting
batches each had a recorded pass. One merged main cleanly and kept its pass, so
no second run was spent on it. The other conflicted in one generated or
tracker file. A tool resolved it correctly, but a tool's resolution is still a
hand resolution to the check, so that batch needed exactly one new full run.

## Context / Trigger Conditions

1. A pass (receipt, cached result, "tested at" record) exists for a branch or
   batch, and it names a tree or commit.
2. Main moved after the pass was recorded.
3. You are about to queue, or ask a peer to queue, a fresh full run.
4. Or several batches are waiting and you are choosing the landing order.

## Solution

### Step 1 — Probe the merge before asking for any run

```bash
git fetch origin
git merge-tree --write-tree --name-only origin/main <branch>
echo "exit=$?"     # 0 = clean; 1 = conflicts, file names listed after the tree hash
```

### Step 2 — Clean: merge normally and keep the pass

```bash
expected=$(git merge-tree --write-tree origin/main <branch> | head -1)
git switch <branch>
git merge --no-edit origin/main
[ "$(git rev-parse 'HEAD^{tree}')" = "$expected" ] && echo "git's own merge: pass still counts"
```

Do not touch any file in that merge commit. Do not amend it, squash it or add
an edit to it. Push it as it is, and say in the pull request that the pass
carries across a clean merge of main.

### Step 3 — Conflict: accept the new run and spend it once

If Step 1 listed any file, the pass ends whatever resolves the conflict: you, a
merge driver, or a script that rebuilds a generated file. Resolve it, then queue
one new full run on the merged head. Do this only after main has stopped moving
for this batch (see the ordering below), or you will pay twice.

### Step 4 — Order landings to spend the fewest runs

When several batches wait, each landing moves main for the ones behind it.

- **Land the batch with the longest test run first.** Each batch behind it
  then merges main; if that merge is clean its pass survives, and if not it
  re-runs. You would rather re-run the shorter ones.
- **Prepare the later batches to merge cleanly.** Keep generated and tracker
  files out of them where you can, or build the next batch on top of the front
  one so the front batch's landing changes nothing it does not already have
  (see `control-tower` lesson 6 for the stacked batch and its byte checks).
- **Probe every waiting batch after each landing** (Step 1), before queueing
  anything.

## Verification

- For a batch you kept the pass on: the merge commit has two parents, one of
  them is on main, and `git rev-parse 'HEAD^{tree}'` equals the first line of
  `git merge-tree --write-tree origin/main <old head>`.
- For a batch you re-ran: Step 1 listed at least one file. Write the file names
  in the pull request so the cost is explained.
- The CI's own receipt check (whatever reads the pass) reports that the pass
  stood in. Read its output; do not assume.

## Example

Two batches had recorded passes on trees built against an older main. After the
batch in front of them landed, the coordinator ran the merge-tree probe on both
before asking for any test time. The first was clean: it was merged, pushed
unedited, and its pass stood in with no new run. The second conflicted in one
generated or tracker file that a tool resolved. The result was correct, but the
check treats any resolved conflict as hand-made, so that batch went back into
the test queue once. If the second batch had the longer test run, landing it
before the first would have been the cheaper order.

## Notes

- **This is about the merge, not the content.** A tool resolution can be
  byte-for-byte what a person would have written and still end the pass. The
  check cannot tell who resolved a conflict, only that git did not.
- **Related coordinator lessons.** `control-tower` lesson 6 (stack batches one
  deep, and keep the next batch's tree unchanged across the front batch's
  landing) and lesson 23 (merge main right before queueing tests, because a
  tool-resolved conflict ends an earlier pass) cover the same mechanism from
  the queue's side. This skill is the decision you make each time main moves.
- **A rebuilt batch is a new tree.** If you rebuild a stale batch from its
  members (`stale-batch-rebuild-from-members-not-merge-main`), no earlier pass
  carries over.
- **Skipping a run moves cost; it does not always remove it.** If your CI runs
  skipped legs on merge or on a schedule, read
  `ci-leg-skipping-moves-minutes-it-does-not-remove-them` before counting the
  saving.
