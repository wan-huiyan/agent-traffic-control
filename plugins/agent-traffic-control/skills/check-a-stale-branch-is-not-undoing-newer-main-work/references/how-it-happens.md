# How a stale branch undoes newer work

Read this when you need to know why a clean, green merge lost work, or which of the four shapes you are looking at. The short version is in [../SKILL.md](../SKILL.md).

## Problem

Sibling work lands on main all day. A branch whose content predates some of it can, on merge,
**undo** that work: delete files, put old values back into lines, drop or roll back rows of a
shared ledger. There is usually **no merge conflict**, the PR is `mergeable: MERGEABLE`, CI is
green and the repo's validators pass. The opposite also happens: a correct branch **looks** like it
undoes dozens of files because the diff was measured wrongly. Both are settled by the same check,
measured against fetched `origin/main` at content level.

### What actually causes a silent undo, and what does not

Be precise, because the loose version ("my branch is behind, so it reverts things") is false.

- **Merely being behind does not undo anything.** A branch that never had files B/C/D, and never
  recorded deleting them, does not delete them: GitHub diffs from the **merge base**
  (`git diff origin/main...HEAD`, three dots) and runs a three-way merge, which keeps B/C/D. And a
  branch that edits the **same lines** as a newer main commit **conflicts loudly**.
- **A stale TREE under a current parent does.** The commit then genuinely records the removal,
  and git applies it faithfully with nothing to conflict against. It gets that way by accident:
  - `git reset --soft origin/main` (or `--mixed` then `git add -A`) from a branch whose base was
    old: the pointer lands on current main, the index still holds the old tree, so the commit
    records "delete everything added since";
  - committing a stale worktree with `git add -A`;
  - a branch re-created or re-pointed onto a newer base while its working tree stayed old;
  - a rebase or merge whose conflicts were resolved by taking the stale side.

Measured on a synthetic shared ledger where two sessions append to one file:

| case | merge-tree | rows survive? |
|---|---|---|
| branch appends its own row from a stale base | **exit 1, CONFLICT** | — (loud) |
| branch regenerates the file from a stale copy | **exit 1, CONFLICT** | — (loud) |
| **branch's TREE is stale under a current parent** | **exit 0, clean** | **LOST** |

In the third case the diff from the merge base contains `-{id:'D'}` and `-{id:'E'}` as literal
deleted lines. Git is not choosing your side; it is doing what your commit says.

**Every behindness check passes on the variant that does the damage:**

- `git log --oneline -2` shows your commit directly on top of the newest main commit;
- `git merge-base --is-ancestor origin/main HEAD` → true;
- `git rev-list --count HEAD..origin/main` → 0;
- `git merge origin/main` → "Already up to date.";
- no conflict, `mergeable: MERGEABLE`, CI green.

So the question is never "am I behind?" It is "**does my branch record removing or reverting
something main has?**"

### Variant 1 — whole files deleted

The commit records deleting files that are on main. The removals sit in the diff stat where nobody
reads them; the PR's deletion count is suspiciously high for the work done; the deleted files are
often someone else's analysis, handoff or docs from a sibling session that merged while you
worked. Checks that rely on git raising a conflict miss it entirely.

### Variant 2 — values or a whole design inside a shared file reverted

PR A updates specific lines in a file (new numbers: `50% vs 6%`, `n=117`). PR B, built from pre-A
content, rewrites copy in the same file with the **old** numbers and says "all numbers preserved"
in its body, which is true against its own base. After B merges, the file shows the old values,
while other files A touched and B did not (`app.py`, a JS module, another template) keep A's values.
The result is a display-versus-backend mismatch that no PR diff, CI signal or conflict flagged.

Mechanism note: an earlier version of this lesson said git's three-way merge "takes B's version
wholesale" for overlapping lines. That is wrong: overlapping edits to the same lines conflict. A
silent revert means B's commit genuinely carries the old values relative to the merge base (a
stale tree, as above) or someone resolved the conflict by taking B's side. The detection and
recovery below are the same either way.

Adjacent symptoms: "the numbers look wrong" while recent backend changes look fine; backend
constants and test fixtures match A while rendered HTML and snapshot tests use B's text with old
numbers; the difference is small enough not to look like a bug (`50%` → `48%`, `n=117` → `n=408`).
The same thing happens to config keys, enum values, route paths, role names and link labels.

**Complete-file form.** If A rewrote the whole file (hundreds of lines, new structure, new CSS
classes) and B carries the old file, the merge restores the entire pre-A design. Signals: the user
says "I don't see PR A's changes at all" (rule out deploy lag and browser cache first, then confirm
the serving revision is the post-B image); B's description focuses on other files and mentions the
shared one only in passing ("fixed CSS grid"); B's stat for the file is a big `++++----` such as
`1155 +++++---------------` whose net effect restores the old design;
`git diff <A-merge>..origin/main -- <file>` removes all of A's additions.

### Variant 3 — rows dropped from, or rolled back in, a shared ledger

One hand-edited, machine-parseable file that every session appends to: a tracker
(`docs/site/assets/data.js`), a registry, a manifest, a CHANGELOG with structured entries, a
`mkdocs.yml` nav, an owners file. With a stale tree, other sessions' rows vanish on merge, and:

- `git diff --diff-filter=D --name-only origin/main...HEAD` is **empty**: no file was deleted, so a
  file-level gate never fires;
- the diffstat reads `data.js | 800 +++---`, exactly like a legitimate large edit;
- there is no conflict; the validator passes (the payload is valid whichever rows are in it); test
  suites pass (they do not assert the ledger's contents);
- the diff **against your own base** is clean, additions only. That is the check a session
  naturally runs, and it is the wrong one.

And the half that survives an id check: a row can **survive while its body is rolled back**. Your
branch carries an older copy of a task whose `detail` text another session rewrote; their rewrite
is reverted byte for byte while id, status and position stay put.

### Variant 4 — the false alarm: nothing is being undone

`git diff main...HEAD --stat` reports 92 files and 8,000+ insertions when your one commit touched 6.
Three ways to get a big number from a correct branch:

- **Two dots.** `git diff origin/main..HEAD` compares tip to tip, so every file main gained after
  your branch point shows as a deletion. Synthetic example: main gains `docs/setup.md` after
  `feature/help-text` diverges; two-dot shows it missing from the feature tip, three-dot reports
  only the feature's own edits, and a normal merge keeps the file. Three-dot is not the lax
  option: deleting an 80-line file shows `80 deletions` under three-dot too. It reports real
  removals and drops invented ones.
- **A stale local `main` ref.** Three dots measure from the merge base of the two refs, and with
  `main` (not `origin/main`) that is your local ref. In a multi-worktree repo it is whatever the
  primary worktree last pulled, often far behind, because siblings merge on GitHub and nobody
  pulls the parked checkout. The merge base is then ancient and every file landed since appears.
  Even `origin/main` is only as fresh as your last `git fetch`.
- **A reviewer's scope claim.** A code-review subagent says your one-commit PR "also carries a
  subsystem you didn't author", because it read whole files for context and took code already on
  main for your hunks; your own `git diff main...branch` against a stale local main seems to agree.

Fix the operator **and** the ref: three dots against a stale `main` still over-reports.

## Context / Trigger Conditions

- About to `gh pr create` or squash-merge, especially after `git reset --soft`, a rebase, or
  `git add -A` in a worktree left sitting for hours; or the branch has been open more than about an
  hour in a busy repo.
- Many parallel branches and a squash-merge flow, so main moves while your tree stands still; you
  rebased once and believe you are current (the window reopens with every merge).
- Two PRs open on the same file, one refreshing values, one polishing copy; the polish PR's body
  says "all numbers preserved", "zero logic changes" or "preserves all findings".
- The branch edits a file every session appends to.
- After someone else's stale-base incident, when everyone asks "did my work survive?" Also ask
  "is my open branch about to do it to someone else?"
- A diff, stat or reviewer reports far more files than `git show --stat HEAD`.
