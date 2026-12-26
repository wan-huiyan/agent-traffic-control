# A replace edit that deleted neighbouring blocks

Short version in [../SKILL.md](../SKILL.md). Use after any agent edit to a large file with similar blocks
(views, handlers, routes, test classes, config), and always when more lines are gone than planned.

The text that the agent matched began in one block and ended at a near-identical line in another, so the
replace removed everything in between. The edit tool reports success, the agent's report is true for the
part it meant to change, and a build or test only notices if something still uses the lost blocks. One
such edit removed about 240 unrelated lines, a whole second view included.

## Compare the outline

```bash
f="<large file, relative to this folder>"; base=<commit before the agent ran>
decl='^[[:space:]]*([[:alnum:]_@()]+[[:space:]]+)*(struct|class|enum|protocol|extension|func|def|function|interface|type) '
# an error here means nothing was compared
git cat-file -e "${base}:./$f" && {
  diff <(git show "${base}:./$f" | grep -E "$decl") <(grep -E "$decl" "$f")
  # the deletions should match the size in the plan
  git diff --stat "$base" -- "$f"
}
```

A line that starts with `<` is a declaration that is gone. If the plan did not remove it, stop.

## Restore it

`git checkout <sha> -- <file>` wipes every uncommitted edit in that file, so copy the file aside first. If
your own edits were never committed, restore from the full copy you saved instead.

```bash
f="<file>"; sha=<commit before the agent ran>
copy=$(mktemp) && cp "$f" "$copy" && echo "damaged file kept in $copy" && git checkout "$sha" -- "$f"
```

Do not patch the damaged file by hand: you can put an old copy of a block over a newer one. Make the
change again with a match that occurs once (`grep -cF '<one line of it>' "$f"` must print 1), then run the
tests for the file's other blocks too.

## Before the next one

1. Commit the file and note the commit id. If it must stay uncommitted, save a full copy outside the repo.
   A separate worktree does not help: it protects other sessions, not this file.
2. Name every declaration that should go, and about how many lines: "remove `OldBanner`, about 30 lines".
3. Ask for the outline diff itself in the report. "Done" can be written without looking.
