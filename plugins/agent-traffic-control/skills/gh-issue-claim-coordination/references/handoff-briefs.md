# Handoff briefs are shared state

Short version in [../SKILL.md](../SKILL.md). A brief and the index that lists it are read by every
session. No test reads them, so nothing fails when they are out of date.

## Seen in one repo on one day

- A session carried out a brief in full and merged it. It changed neither the brief nor the index
  row, which still said "live, unclaimed, TAKE THIS ONE". A person noticed before it was done twice.
- Another brief still said "task 1: classify the marks" after the marks had been classified. Doing it
  again would have made a second, competing result.
- Three briefs had no index row for a day, so nobody who read only the index could find them.

## Retire: the file

Put this above the original text. Leave the text itself as it was: it is the record of what was asked.

```markdown
> ## DONE <date>, PR #<N>. Do not carry this out again.
> <the result in a few lines, with the numbers that changed>
> Read the result instead: <link>
```

## Retire: the index row

```markdown
| `<brief>.md` | ... | **DONE <date>, PR #N.** <the outcome in one line>; #<issue> closed |
```

The brief can only be retired after the merge, which is later than most wrap-up checklists run. Keep
it on your list until then.

## Register a new brief

The row says what it is in one line, what it is blocked on (or "nothing"), and its issue number.
**Only one row may say "next".** When the top row retires, choose the new "next" on purpose.

## Check the index against the folder

```bash
dir=docs/handoffs; index=next_session_prompt.md
comm -23 <(ls "$dir" | grep '\.md$' | grep -vx "$index" | sort) \
         <(grep -oE '[A-Za-z0-9._-]+\.md' "$dir/$index" | sort -u)      # briefs with no row

grep -oE '#[0-9]+' "$dir/$index" | tr -d '#' | sort -un | while read -r n; do
  s=$(gh issue view "$n" --json state --jq .state) || { echo "could not read #$n"; continue; }
  [ "$s" = OPEN ] || echo "#$n is $s: check the row that names it"
done
```

If the text beside the table gives a count of rows, count again, or drop the number.
