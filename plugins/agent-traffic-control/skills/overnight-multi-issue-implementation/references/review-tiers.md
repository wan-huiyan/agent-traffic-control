# How much review each pull request needs

For a long chain (10 or more) of independent tasks from one written plan. A full two-stage
review of every task means 20 or more reviewer dispatches, each blocking the next task.
The three tiers and the table of signals are in SKILL.md. This file has the rest.

## When not to tier

- The plan has fewer than 5 tasks: the overhead is bigger than the saving.
- All tasks edit the same shared file: a lightly checked task can still break a later one.
- The user asked for a strict review of every pull request.

## Choosing and changing a tier

- Choose per pull request, from the implementer's report, not once for the whole chain.
- `DONE_WITH_CONCERNS`, or a report of significant content drops (controls or sections
  removed), moves the task up at least one tier, even when the change looks mechanical.
- A fix is re-reviewed at the same tier as the original. It gets no free pass.
- The first and the last pull request of a chain are always Tier 1.
- If the top model is overloaded (three or more 529 errors in a row), a smaller model may
  run the Tier 3 checks only; Tiers 1 and 2 stay on the top model. Note it in the summary.

## Tier 3 markers

The recipe in SKILL.md fits server-rendered templates. For a React or Next.js chain the
markers are different (`data-testid` kept, `onClick` paired with `onKeyDown`). Write the
project's markers into the implementation plan.

```bash
# -E for alternation: BSD grep (macOS) reads `\|` in a basic pattern as literal text
git show origin/<branch-name>:path/to/template | grep -cE "url_for|<existing-field-name>"
# inline style block size, if the plan caps it
git show origin/<branch-name>:path/to/template | awk '/{% block extra_css %}/,/{% endblock %}/' | wc -l
```

## After the chain

1. Run the full test suite on the final `main` and compare the failing set with the one
   taken before the chain.
2. List the merged pull requests (`gh pr list --state merged --limit <n>`). File a follow-up
   issue for every important finding that was not fixed before its merge.
3. Count the tiers used (see "Tier distribution sanity-check" in SKILL.md).

## The run these rules came from

A 14-task page redesign, 16 pull requests. Of the 14 tasks, none got a Tier 1 review, 4 got
Tier 2 and 10 got Tier 3 (script checks only); a final end-to-end sweep came on top. One pull
request came back with changes requested. Two misses in hindsight: the first task was Tier 2 and
should have been Tier 1, and a task that removed many controls was checked by script only.
The "first and last are Tier 1" and "content drops move up a tier" rules come from these.
