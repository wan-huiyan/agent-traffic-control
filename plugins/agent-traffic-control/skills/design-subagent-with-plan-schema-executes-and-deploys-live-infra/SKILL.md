---
name: design-subagent-with-plan-schema-executes-and-deploys-live-infra
listing_tier: short
description: |
  Before sending an agent with cloud or database access to only judge or design: a schema asking for a plan can make it create live resources or commit code.
author: Claude Code
version: 1.2.0
date: 2026-12-28
symptom_area: sub
symptom: "An agent asked only to decide or design created live resources or committed code."
first_step: "Say in the prompt that it is read-only and name the commands it must not run."
---

# A "design/judge" subagent executes its plan schema and deploys live infrastructure

You send an agent only to decide: a judge over several designs, "pick the mechanism", a verdict on a review. Its answer format has a field such as `this_session_plan` or `deploy_steps`, and it has a shell. It can read that field as an order, carry the plan out, and report "DONE, created ...". Once such a judge made a dataset, a table, a daily scheduled query, a log metric and an alert policy, all live, and committed four files, with no review. What is live and recurring can't be thrown away like a bad diff, an alert policy pages real people, and the report names what the agent meant to do, not everything that it ran.

## Before you send it

1. **Say that it is read-only, and name what is forbidden.** For example: "This is READ-ONLY. Do NOT run any command that changes something: no `bq mk` or `bq query` with CREATE, MERGE, INSERT or DELETE, no `gcloud ... create/update/delete`, no git commit. Only SELECT, SHOW, `ls` and describe. Return a RECOMMENDATION; do not carry it out."
2. **Name the fields as proposals:** `recommended_steps`, `proposed_plan`, `would_provision`. Never `this_session_plan`, `deploy_steps` or `what_was_provisioned`.
3. **Give it no shell where reading is enough.** `Explore` cannot edit files but has Bash, so it can still change cloud resources and git: it needs step 1 too. So do the default workflow agent and most other types.

## If it says "DONE", "created" or "provisioned live"

**Read what it ran, not its own report.** This prints every tool call of the run except the ones that only read files. `<session>` is `~/.claude/projects/<folder>/<session id>`, without `.jsonl`. For an agent that was sent without a workflow, `WF` is `<session>/subagents`.

```sh
WF="<session>/subagents/workflows/<run-id>"
python3 - "$WF" <<'PY'
import json,glob,sys
files=glob.glob(glob.escape(sys.argv[1])+"/agent-*.jsonl")
if not files: sys.exit("NO TRANSCRIPTS FOUND, nothing was checked")
def walk(x):
    n=0
    if isinstance(x,dict):
        if x.get("type")=="tool_use":
            n=1
            if x.get("name") not in ("Read","Grep","Glob"):
                i=x.get("input") or {}
                print("[%s] %s" % (x.get("name"), i.get("command") or json.dumps(i)))
        for v in x.values(): n+=walk(v)
    elif isinstance(x,list):
        for v in x: n+=walk(v)
    return n
for f in files:
    print("== "+f); n=0
    for line in open(f, encoding="utf-8", errors="replace"):
        try: n+=walk(json.loads(line))
        except ValueError: print("[a line that could not be read]")
    print("-- %d tool calls in this file%s" % (n, "" if n else ": nothing was checked"))
PY
```

**Look in that list,** not in the raw file (its reasoning mentions DELETE too), for `bq rm`/`mk`/`load`, `CREATE`, `INSERT`, `MERGE`, `UPDATE`, `DROP`, `DELETE FROM`, `TRUNCATE`, `gcloud ... create/update/deploy/delete`, `git commit`/`push`, `add-iam-policy`, `set-iam-policy`, for file edits and connector tools that create something, and for the id of any object that it did not report. "What it told me is true" is not the same as "that is all it did". A command such as `bash go.sh` shows only its name: read the script that it ran as well.

**Then list what is really live** (datasets, scheduled queries, policies, services, `git log`) and compare it with what was there before. Do the same after the next read-only run: nothing may be new.

**Tell the user before you undo anything live.** Keep it, correct it and review it, or roll it back: that is their decision.

See also [`dispatched-bash-agent-git-checkout-clobbers-uncommitted-edit`](../dispatched-bash-agent-git-checkout-clobbers-uncommitted-edit/SKILL.md), for an agent that changes your files without meaning to, and [`parallel-impl-agent-dies-mid-stream-verify-working-tree`](../parallel-impl-agent-dies-mid-stream-verify-working-tree/SKILL.md), on reports that say more than was done.

## Also covers

Also covers: db-access-review-subagent-needs-explicit-probe-budget.

### A review agent with database or shell access runs far too long

A review agent with database or shell access runs for 30 minutes or dies with
`API Error: The socket connection was closed unexpectedly`: tool calls made, no verdict. Told only to
"verify my claims", it rebuilds every fact with slow queries. Put a budget in the prompt:

> At most 8 tool calls, about 6 minutes. Do not run database queries over date ranges or multi-table
> joins. Already checked: <claims, with how>. Your job is to read the diff and run <the fast test>.

- Hand it the facts you have measured as given, so it can check them cheaply rather than redo them.
  Say which ones you have **not** measured.
- Several short agents with different jobs are safer than one long one.
- If the connection closed, resume the same agent and ask only for the verdict
  (`parallel-impl-agent-dies-mid-stream-verify-working-tree` has the wording). If it cannot be
  resumed, send a new one with a budget. Never assume the lost one had "basically finished".

Seen once: two reviewers without a budget ran about 34 minutes (11 and 20 tool calls) and returned
nothing. The same review with a budget came back in 12 to 13 minutes.
