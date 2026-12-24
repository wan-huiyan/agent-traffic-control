# A replace edit that deleted neighbouring blocks

Short version in [../SKILL.md](../SKILL.md). Use after any agent edit to a large file with repeated
structure: views, handlers, routes, test classes, config sections.

## What happens

The plan says "remove the old banner from view A and add the new one". The text the agent chose to
match begins in view A and ends at a near-identical closing line further down. The replace removes
everything in between. The agent's report ("removed the old banner, added the new one") is true, and
it read back only the region it meant to change.

Measured on 30 November 2026: one such edit removed about 240 unrelated lines, including a whole
second view. It was caught before the commit because the orchestrator compared the file's declared
types and line count with the plan's intended removals. Two types the plan never named were missing.

A build or a test finds this only if something still refers to the lost blocks.

## Before you dispatch

1. Name every declaration that should disappear, and roughly how many lines should go. "Remove
   `OldBanner` (about 30 lines)" can be checked. "Tidy up the banner code" cannot.
2. Commit the file and note the commit id: that is the copy to compare with and to restore. If it
   must stay uncommitted, save a full copy of the file outside the repo first.
3. Tell the agent to paste the outline diff and the line count into its report. A pasted diff cannot
   be produced without doing the check; "done" can.

## If the outline lost something

Restore the file from the commit before the agent ran. `git checkout <sha> -- <file>` discards every
uncommitted edit in that file, so copy the file aside first. If your own edits were not committed,
restore from the full copy you saved instead.

```bash
f="<file>"; sha=<commit before the agent ran>
copy=$(mktemp) && cp "$f" "$copy" && echo "damaged file kept in $copy" && git checkout "$sha" -- "$f"
```

Then make the change yourself or dispatch again with a match that occurs once:

```bash
grep -cF '<one line of the text you will match>' "$f"   # must print 1
```

Do not patch the damaged file back together by hand: you can restore an old copy of a block over a
newer one. Afterwards run the tests that cover the file's other blocks, not only the changed one.

A separate worktree does not help. It protects other sessions from the agent, not the file.
