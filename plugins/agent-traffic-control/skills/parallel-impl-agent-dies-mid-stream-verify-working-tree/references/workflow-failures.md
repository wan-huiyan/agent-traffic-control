# Workflow runs that lose results

Short version in [../SKILL.md](../SKILL.md). Seen between June and November 2026; the Workflow tool
changes, so read its current description too.

A failed agent is `null` in the result. That looks like "found nothing", but its work is usually on disk.
Look in the run's `Transcript dir:` (printed at launch) before you run anything again.

| What you see | Cause | Go to |
|---|---|---|
| `StructuredOutput retry cap (5) exceeded` | the calls are **full**: the result was too large or malformed | [too large](#calls-with-content-the-result-was-too-large) |
| dozens of `StructuredOutput` calls with no fields, then a rate-limit error | the calls are **empty** | [rate limit](#calls-without-content-a-rate-limit) |
| `subagent completed without calling StructuredOutput`, or a `TypeError` at `args`; the whole run is gone | one unguarded `agent()` call, or `args` sent as text | [whole run](#one-agent-took-the-whole-run-down) |
| `API Error: Response stalled mid-stream` after heavy compute | one very long turn | [heavy work](#the-agent-stalled-in-heavy-work) |
| it says finished, but something is missing | | [looks finished](#a-run-that-looks-finished-and-is-not) |

## See what each agent did, and save the results

`journal.jsonl` holds the full result of every agent that finished.

```bash
python3 - "<Transcript dir>" <<'PY'
import glob, json, os, sys, tempfile
d = sys.argv[1]
def rows(path):
    for line in open(path):
        try: yield json.loads(line)
        except ValueError: pass
files = sorted(glob.glob(os.path.join(d, "agent-*.jsonl")))
if not files: sys.exit("no agent transcripts in " + d)
journal, done = os.path.join(d, "journal.jsonl"), {}
if os.path.exists(journal):
    done = {o.get("agentId"): o.get("result") for o in rows(journal) if o.get("type") == "result"}
else: print("no journal.jsonl: who finished is unknown")
for f in files:
    calls, last = [], ""
    for o in rows(f):
        content = (o.get("message") or {}).get("content")
        for b in content if isinstance(content, list) else []:
            if not isinstance(b, dict): continue
            if b.get("type") == "tool_use" and b.get("name") == "StructuredOutput": calls.append(b.get("input") or {})
            if b.get("type") == "text": last = b["text"]
    name = os.path.basename(f)[6:-6]
    print(name, "finished" if name in done else "not finished", "| calls:", len(calls),
          "| with content:", sum(map(bool, calls)), "| last text:", last[:80].replace("\n", " "))
with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as out: json.dump(done, out, indent=1)
print("results of the finished ones:", out.name)
PY
```

## Resume, or a small new run?

`resumeFromRunId` replays the finished calls up to the first one that changed or failed. It runs that one
**and everything after it** again, work that has already landed included. So resume only when the failure
was at the end. Otherwise send just the missing agents in a small new run.

To repair the last step: edit the saved script (its path was printed at launch), and start it with
`scriptPath`, `resumeFromRunId` and exactly the same `args`.

## Calls with content: the result was too large

The `input` of the last `StructuredOutput` call in the agent's transcript usually holds nearly everything;
the end of a long list may be cut. Run it again only if that end matters. Next time: short fields, at most
N findings and say so, or a file plus its path. More retries do not help.

## Calls without content: a rate limit

Seen with agents that had read a lot of code: 50 to 90 empty calls each. From 15 empty calls on it is
stuck; stop waiting. Keep the finished agents. Send the others again in batches of at most 5, without a
schema, returning labelled text. In any prompt with a schema: "Finish the investigation first. Then make
exactly one StructuredOutput call with every required field filled."

## One agent took the whole run down

Inside `parallel()` and `pipeline()` an agent that throws becomes `null`. A bare `await agent(...)`, often
the last "critic" or "summary" step, ends the run and hides the work of all the others. Guard it, or
return the raw results and write the summary yourself:

```js
let critic = null
try { critic = await agent(prompt, { schema: CRITIC }) } catch (e) { critic = { error: String(e) } }
```

`args.map is not a function` or `undefined is not an object`: `args` arrived as JSON text. Pass a real array
or object. Safety net: `const a = typeof args === 'string' ? JSON.parse(args) : args`.

## The agent stalled in heavy work

The longer the turn, the more often this happens. See what lasted: files, tables, commits, and the
reasoning in the transcript. Then run the counting, joins and statistics yourself as a script; in one job
three agents stalled on them and no plain script did. If an agent must do it, it writes each result to a
file as it is ready, in a way that can run twice, and returns only counts and paths. Paste what the
stalled one had worked out into the next prompt as "settled, do not look again".

## A run that looks finished and is not

- **"0 confirmed, 0 refuted" although the verify agents ran.** A stage that returns `parallel(...)` gives a
  bare array, and a collector that reads only `p.verified` drops it. Handle both:
  `per.flatMap(p => Array.isArray(p?.verified) ? p.verified : (Array.isArray(p) ? p : []))`.
- **A long field is cut off in the notification.** Do not retype it. Read the `.output` file it names
  (`json.load(open(path))["result"]`).
- **A late phase returns nothing, or a panel skipped its debate.** Each agent writes to a file and returns
  the path. Check that every file exists before the judge starts. Agents in `parallel()` never read each
  other: a debate round needs the last round's output in its prompts.

## A running workflow agent cannot be corrected

You cannot send it a message. Note what changed during the run, and check each result against it. If the
premise may change, use a plain subagent, which can be told.

## Before a long fan-out

Check that every table, column and path in the prompts really exists.
