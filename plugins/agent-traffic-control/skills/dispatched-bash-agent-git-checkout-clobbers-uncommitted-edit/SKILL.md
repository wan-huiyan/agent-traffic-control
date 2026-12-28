---
name: dispatched-bash-agent-git-checkout-clobbers-uncommitted-edit
listing_tier: short
description: |
  A review or audit agent with shell access says your edit is missing, or before sending one into a worktree with uncommitted work: its git checkout, restore or stash can revert your file.
author: Claude Code
version: 1.3.0
date: 2026-12-26
symptom_area: sub
symptom: "A review agent reports your edit as \"missing\" or \"not persisted\" although you just wrote it."
first_step: "Run `git status --short`; an agent's `git checkout` or `git restore` may have reverted it. Re-apply it and commit."
---

# A dispatched Bash agent's `git checkout` reverts your uncommitted worktree edit

## When to reach for this

A verification/review/audit subagent YOU dispatched (Workflow agents, Explore, general-purpose, code-reviewer — anything with Bash) runs a file-level `git checkout <path>` / `git restore <path>` / `git stash` to compare your work against HEAD, and silently REVERTS your uncommitted working-tree edit in the shared worktree. The agent then reports that edit as "missing / not persisted / blocker", and sibling agents pile onto the phantom. Use when: (1) a review or verification agent reports a file/entry/line you KNOW you just wrote is "missing", "not in the file", "not persisted", or "only in the diff not the file"; (2) its evidence cites "a subsequent git checkout shows…" or "git diff shows it but the working tree doesn't"; (3) a harness "file was modified, either by the user or by a linter" reminder names a file you edited but didn't touch since; (4) your own passing test suite REQUIRES the thing the agent says is missing (the decisive tell — if tests that need it passed, it WAS there). Prevention: commit BEFORE dispatching Bash-capable agents onto a shared worktree. ALSO covers the SELF-INFLICTED variant: YOU run `git checkout -- <file>` / `git restore <file>` to RESTORE a source file after a mutation test (deliberately breaking a guard to prove a test reddens, then reverting) — but the file had UNCOMMITTED edits you needed to keep, so the checkout silently discards them and reintroduces failures. Safe only when the file is clean-vs-HEAD; if it has uncommitted edits, back up with `cp` and restore from the copy.

## Problem

You dispatch one or more Bash-capable subagents (a `Workflow` fan-out, `Explore`,
`general-purpose`, `code-reviewer`, etc.) to review/verify work in the **same git
worktree** where you have **uncommitted edits**. An agent, investigating "is X
present / persisted?", runs a **file-level** git command to compare against HEAD:

```
git checkout analysis/SQL/foo.toml     # or: git restore <path> / git stash
```

This reverts your uncommitted edit to that file back to HEAD. The agent then reads
the reverted file, finds your change gone, and reports a **false "missing / not
persisted / blocker"** finding. In a multi-agent review, other agents reading the
same now-reverted file repeat the phantom — so a majority can "fail" on something
that was actually correct and committed-in-spirit.

This is distinct from its siblings:
- Another session on the same folder (see [Also covers](#also-covers)) — an *unknown* session
  flips the *branch* (`git checkout <branch>` / `git switch`). Here the clobberer
  is *an agent you dispatched* running a *file-level* checkout/restore/stash.
- An agent that reads the wrong checkout
  ([`pre-dispatch-agent-isolation-parameter-not-prompt`](../pre-dispatch-agent-isolation-parameter-not-prompt/SKILL.md)) — read agents return stale data
  from the *wrong worktree* (no mutation). Here a single shared worktree is
  *mutated* underneath you.

## Context / Trigger Conditions

- A review/verification agent's finding says a change you made is "missing", "not
  in the file", "not persisted", "appears in git diff but not the working tree".
- The agent's own evidence mentions running `git checkout`/`git restore`/`git stash`
  or "git diff vs file content mismatch".
- A `git status` you run afterward shows a file you edited is **no longer modified**
  (it silently reverted), often with a harness *"file was modified, either by the
  user or by a linter"* reminder.
- **Decisive tell:** your test suite that *requires* the supposedly-missing change
  **passed** before you dispatched the agents. Passing tests that need X prove X
  was present; the agent's git op reverted it after the fact.

## Solution

1. **Don't trust the "missing" verdict — verify the current file state yourself:**
   `grep -c "<the thing>" <file>` and `git status --short`. If it's gone from a
   file you edited but didn't revert, an agent clobbered it.
2. **Re-apply the reverted edit.** Look in `git stash list` first: if the agent
   ran `git stash`, the edit is there. If the [`save-a-copy` hook](#a-hook-that-keeps-a-copy)
   is installed, look in `git for-each-ref refs/save-a-copy`. Otherwise take it from your
   conversation.
3. **Re-run the suite** to confirm green again, then **commit immediately** (stage
   explicit paths; `git add` any new untracked files the agents flagged).
4. **Triage the rest of the review honestly:** separate the *phantom* findings
   (all rooted in the clobbered file) from any *genuine* ones. Agents that ran
   actual code (e.g. executed the function, not just `git checkout`) are more
   trustworthy than agents whose evidence is a git comparison.

### Prevention (the real fix — sequencing)

- **Commit BEFORE dispatching any Bash-capable review/verification agents onto a
  shared worktree.** Committed work cannot be clobbered by a file-level checkout.
  Do not stash instead: that takes your edits out of the files they should review.
- Or **isolate**, after that commit: give the agents a separate worktree (`Agent`/`Workflow`
  `isolation: "worktree"`) and the commit to check out. A new worktree holds only committed
  work, so without the commit they review code that lacks your edits. Or restrict them to
  read-only tools (no Bash) so they cannot run git mutations.
- If you must review uncommitted work in place, explicitly instruct the agents:
  "do NOT run `git checkout`/`git restore`/`git stash`/`git reset` — read the
  working-tree files as-is."

### A hook that keeps a copy

The helper that runs `git checkout` never reads this page, so this plugin also has a hook,
[`save-a-copy`](https://github.com/wan-huiyan/agent-traffic-control/tree/main/plugins/agent-traffic-control/hooks/save-a-copy).
It is off until you install it. Before a git command that can wipe unsaved edits, it copies them
into the repository, outside your branches and the stash list, and prints the command that brings
them back. That command never overwrites newer edits. If it could not copy something, it says
NOT SAVED and asks you. Claude Code's documentation says that such hooks also run for a helper's
commands; this one has not been tried in a live helper yet.

It does **not** cover: files lost through `rm`, `mv`, `>` or an editor; scripts and aliases that call
git inside; edits made earlier in the same command; a folder known only when the command runs, which it
names but does not copy; ignored files such as `.env`, which it asks about but never copies. It does not stop the false "missing" finding either. **So commit first all the same.**

## Variant: self-inflicted — `git checkout` to restore a mutation test (v1.1.0)

No subagent involved. To prove a test genuinely binds, you **mutation-test**: break a
guard in a source file, run the test, confirm it reddens, then **restore** the file:

```
# break the guard, run the test (expect RED), then:
git checkout -- bake_monitor.py     # "restore" — but this reverts to HEAD, not to
                                     # your pre-mutation working-tree state
```

`git checkout -- <file>` restores the file to **HEAD (the last commit)**, NOT to
whatever uncommitted state it had before you mutated it. If you'd made **uncommitted
edits** to that file *after* the last commit (e.g. a fix you applied earlier in the
session but hadn't committed yet), the checkout silently discards ALL of them — and
your suite goes red again on the now-missing edits, looking like a fresh bug.

The trap is **state-dependent and intermittent**: the first few mutation tests in a
session are often safe because the file is still clean-vs-HEAD (nothing uncommitted
to lose), so `git checkout` is a perfect no-op restore. The moment you make an
uncommitted edit to that same file and *then* run another `git checkout`-based
mutation test, it clobbers the new edit. "It worked the last three times" gives false
confidence.

**Prevention — pick by what you're protecting:**
- **`cp` backup** (simplest). It restores the *exact* pre-mutation bytes whatever the test returns:
  ```bash
  f="<file>"; b=$(mktemp) && cp "$f" "$b" && echo "backup: $b" && { ( <mutate>; <test> ); rc=$?; cp "$b" "$f"; echo "test exit: $rc"; }
  ```
  Keep the round brackets: without them a `cd` inside the test makes the restore write to another folder.
  The test must fail, so never join the restore to it with `&&`. If the run is killed, copy the printed backup back by hand.
- **Commit first**, and edit nothing in between, then `git checkout` is safe (it restores to your just-committed state).
- A throwaway in-memory/`sed`-on-a-copy mutation never touches the real file.

**Decisive tell** (same as the dispatched-agent case): a suite that *passed* moments
ago now fails on edits you know you made → `grep -c` the file → the edits are gone →
your last `git checkout`/`git restore`/`git stash` ate them. Recover from `git stash list`
or your conversation, re-run, then commit.

## Verification

- After re-applying: `grep -c` shows your change back in the file; `git status`
  lists it as modified again; the suite is green; you've committed it.
- The clobber can't recur once committed: re-dispatching the same agents leaves
  the committed file untouched.

## Example

S28 of brief-runner: a 4-agent `Workflow` adversarially reviewed an
uncommitted PR in the shared worktree. One `Explore` agent ran
`git checkout analysis/SQL/media_mix.registry.toml` to compare a new `[[template]]`
entry against HEAD — reverting the uncommitted edit. Two of four agents then
returned `verdict: fail, "registry entry missing — git checkout shows only 2
templates"`. But the full test suite (which includes a test asserting the entry
loads and is selected) had passed at 379/11 minutes earlier — proof the entry was
there. Recovery: re-applied the registry edit, re-ran (26 → 379 green), committed,
then re-triaged: the two "fail" verdicts were phantoms; only the edge-case auditor's
findings (which ran real Python) were genuine.

## Notes

- The mechanism is `git checkout <path>` reverting a *single file*, not a branch
  switch — so `git reflog` (the tell when another session switched the branch) shows nothing
  unusual. Diagnose via current file content vs. your passing tests instead.
- Any agent with Bash can run git mutations, foreground or background (incl.
  Workflow `agent()` calls).
- When YOU are the one spawning the clobberer, you control the fix — commit first.

## References / See also
- [references/another-session-switched-the-branch.md](references/another-session-switched-the-branch.md) — branch-switch variant by an unknown session.
- [`pre-dispatch-agent-isolation-parameter-not-prompt`](../pre-dispatch-agent-isolation-parameter-not-prompt/SKILL.md) — read-only stale-worktree variant (no mutation), and how to give each agent its own checkout.

## Also covers

Also covers: concurrent-session-checkout-clobbers-shared-worktree, git-stash-pop-pulls-unrelated-stash, isolate-subagent-verification-from-live-worktree.

### Another session switched the branch under you

A file you just edited reverted, or `git branch --show-current` names a branch you never switched to.
Run `git reflog -5`. A line `checkout: moving from <yours> to <other>` that you did not run means a
second session shares this folder. Do not switch back: move your work to its own worktree. Steps, and
the leftover `index.lock` that stops both sessions:
[references/another-session-switched-the-branch.md](references/another-session-switched-the-branch.md).

### `git stash pop` brought in files you do not recognise

`git stash` on a clean tree prints `No local changes to save`, exits 0 and saves nothing. The
`git stash pop` that follows then takes whatever was on top. The stash is one list, shared by all
branches and worktrees, so that can be another session's work. Read `git stash list` before any pop.
**Do not run `git stash drop` or `git checkout -- .` to tidy up**: a pop without conflicts has already
removed the entry, so your folder may hold the only easy copy. How to put it back:
[references/stash-pop-took-the-wrong-entry.md](references/stash-pop-took-the-wrong-entry.md).

### A verifying agent's total does not match

A verification agent's test total does not match the same command run before or after, with no merge
in between. If you pointed it at the worktree you were editing, it measured the branch plus your
uncommitted edits. Nothing fails and the numbers are real, but nobody will ever merge that tree. Give
it its own checkout of one commit, in its prompt:

```bash
git worktree add --detach <a new folder outside the repo> <sha>
# must print the commit’s sha, then nothing
cd <that folder> && git rev-parse HEAD && git status --short
# ...run the tests here, then: git worktree remove that folder
```

A count without the commit and an empty `git status --short` beside it says nothing about a branch.
Or commit and push first, and dispatch afterwards. If you suspect an earlier number, measure again in
such a checkout and say which number it replaces. A shared Python environment can still import your
main checkout from there: see
[`worktree-does-not-isolate-shared-installed-artefacts`](../worktree-does-not-isolate-shared-installed-artefacts/SKILL.md).
