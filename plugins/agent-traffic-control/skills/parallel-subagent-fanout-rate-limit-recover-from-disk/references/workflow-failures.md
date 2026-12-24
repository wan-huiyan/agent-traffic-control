# Workflow runs that lose results

Short version in [../SKILL.md](../SKILL.md). The failures were seen between June and November 2026; the
Workflow tool changes, so read its current description too.

## See what each agent did

```bash
python3 - "<Transcript dir>" <<'PY'
import glob, json, os, sys
d = sys.argv[1]
files = sorted(glob.glob(os.path.join(d, "agent-*.jsonl")))
if not files:
    sys.exit("no agent transcripts in " + d)
done, journal = set(), os.path.join(d, "journal.jsonl")
if os.path.exists(journal):
    for line in open(journal):
        try: o = json.loads(line)
        except ValueError: continue
        if o.get("type") == "result": done.add(o.get("agentId"))
else:
    print("no journal.jsonl: finished is unknown")
for f in files:
    calls, last = [], ""
    for line in open(f):
        try: msg = json.loads(line).get("message") or {}
        except ValueError: continue
        content = msg.get("content")
        for b in content if isinstance(content, list) else []:
            if not isinstance(b, dict): continue
            if b.get("type") == "tool_use" and b.get("name") == "StructuredOutput": calls.append(b.get("input") or {})
            if b.get("type") == "text": last = b["text"]
    name = os.path.basename(f)[6:-6]
    print(name, "finished" if name in done else "not finished", "| calls:", len(calls),
          "| with content:", sum(map(bool, calls)), "| last text:", last[:80].replace("\n", " "))
PY
```

Get the results of the finished ones without running anything:

```bash
python3 -c 'import json,sys
for l in sys.stdin:
    o = json.loads(l)
    if o.get("type") == "result": print(json.dumps(o["result"]))' < "<Transcript dir>/journal.jsonl"
```

## Calls with content, but refused: the result was too large

The agent did its work and could not hand it over. The last call in its transcript (`input` of the last
`StructuredOutput` block) usually holds nearly everything; the end of a long list may be cut. Its last
texts often say why: "payload too large". Run it again only if the missing end matters.

Next time: short field names and one-line notes, at most N findings and say so in the prompt, one small
object per item instead of one giant list, or a file plus its path. Raising the number of retries does not
help.

## Calls without content: a rate limit

In the transcript the agent called StructuredOutput with empty input, many times over.

Seen with agents that had read a lot of code: 50 to 90 empty calls each, while a light agent in the same
run was fine. Send the failed ones again as plain agents that return labelled text, without a schema, in
batches of at most 5. In the prompt of any agent with a schema: "Finish the investigation first. Then
make exactly one StructuredOutput call with every required field filled."

15 or more calls with none filled means the agent is stuck; stop waiting for it.

## One agent took the whole run down

A run that dies at once with `TypeError: undefined is not an object` or `args.map is not a function`
was probably given `args` as a JSON string. Pass a real array or object.

Inside `parallel()` and `pipeline()` an agent that throws becomes `null`. A bare `await agent(...)`, often
the last "critic" or "summary" step, ends the run and hides the work of all the others. Guard it:

```js
let critic = null
try { critic = await agent(prompt, { schema: CRITIC }) } catch (e) { critic = { error: String(e) } }
// or: const [critic] = await parallel([() => agent(prompt, { schema: CRITIC })])   // failure -> null
```

Safer still: return the raw results from the script and write the summary yourself.

To repair a run that failed at that last step, edit the saved script (its path was printed at launch) and
start it with `scriptPath`, `resumeFromRunId` and exactly the same `args`. The finished agents come from
the cache.

`args` as text: fix the call. If the list is fixed, write it into the script. As a safety net:
`const a = typeof args === 'string' ? JSON.parse(args) : args`.

## The agent stalled in the middle of heavy work

The longer the turn and the larger the return, the more often this happens. In one job three agent turns
stalled, and none of the plain Python runs of the same work did.

1. See what lasted: tables, files, commits, and the reasoning in the transcript.
2. Put counting, joins, statistics and labelling into a script and run it yourself. Keep agents for what
   needs judgement: design, review, wording.
3. If an agent must do it: write each result to a file or table as it is ready, in a way that can be run
   twice, and return only counts and paths.
4. Paste what the stalled agent had already worked out into the next prompt as "settled, do not look
   again". Split one long job into two short agents.

## More ways a run looks finished when it is not

- **"0 confirmed, 0 refuted" although the verify agents ran.** A stage that returns `parallel(...)`
  gives a bare array, and a collector that reads only `p.verified` drops it. Handle both shapes:
  `per.flatMap(p => Array.isArray(p?.verified) ? p.verified : (Array.isArray(p) ? p : []))`.
- **A long result field is cut off in the notification.** Do not retype it. Parse the `.output` file
  the notification names (`json.load(open(path))["result"]`) and write the field from there.
- **"Server is temporarily limiting requests (not your usage limit)"** kills most of a wide burst.
  Run only the missing items again, in batches of at most 5, on a smaller model if it can do the task.
- **A late phase returns nothing, or a panel skips its debate rounds.** Have each agent write its
  output to a file and return the path and a short summary. Before the judge starts, check that every
  required file exists. Agents in `parallel()` never read each other: a debate round needs the last
  round's output fed into its prompts.
- **A running workflow agent cannot be sent a correction.** Note what changed during the run and
  check each result against it. If the premise may change, use a plain subagent.
- **Before a long fan-out**, check that every table, column and path the prompts cite really exists.
