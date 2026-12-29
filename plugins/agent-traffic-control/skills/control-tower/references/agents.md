# Agents and their reports

Read this before you brief an agent or a peer, relay its report, or ask the owner a question. The one-line rules are in [lessons.md](lessons.md); this file has each rule in full, why it exists and how to check it.

<a id="lesson-13"></a>

### 13. Say the model tier and the agent count before any fan-out

**Rule.** Before launching several agents, say in one line the model tier, the effort, how many agents (or the ceiling) and what they are for. Write `model:` into every agent call. Use the cheap tier for anything with a right answer in the tree.

**Why.** An omitted `model:` silently inherits the launching session's tier, which is usually the most expensive one.

**How to check.** Every agent call in the launch has a `model:` field. The announced count matches what was launched, nested agents and reviewers included. Isolation is set by a parameter, not by asking in the prompt: see `pre-dispatch-agent-isolation-parameter-not-prompt`.

**When a fan-out costs more than planned,** the agent count is rarely the reason. Check these:

- **Model.** Setting the effort does not choose a cheaper model. If the launcher will not take a model for this kind of agent, use another launch or say so. Use an efficient model for bounded extraction and formatting, a stronger one where the uncertainty needs it.
- **Reviewers inside every shard.** A worker that sends its whole transcript to a stronger model, or a standing "get a review" habit applied in each shard, multiplies the bill. Gather the evidence and commission one shared review, and say so in the first brief. Never drop a required independent check to save tokens.
- **Context.** A new helper with a short brief can cost less than resuming a long one, once the useful evidence is saved in files. If the worker still holds context you cannot replace, continue it. Compare the work left, not the habit.
- **Installed helper types.** Every session pays for the list of installed helper types at its start, whether it starts one or not. On one machine 274 were installed, 2 had been used in 60 days, and the list cost about 13,000 tokens a session. Count real use, as far back as your transcripts go, before you add or keep any: `find ~/.claude/projects -name '*.jsonl' -mtime -60 -exec grep -hoE '"subagent_type": ?"[^"]+"' {} + | sort | uniq -c | sort -rn`.
- **Partial work.** Ask at launch for each finished unit to be saved under its own name, with its exact inputs and whether it is complete. Never let a partial file pass as finished.
- **Time limits.** A unit that runs several stages in turn needs at least the sum of their own budgets. A lower limit kills it at the same point every time and looks like a flaky job. Find out whether the limit is per task or per unit and whether a retry inherits it, and read the job definition back after changing it. What was only in memory or on scratch disk is lost.
- **Stopping.** Money already spent is no reason to go past a limit. A stopped run still costs what it used, and a missing finish time does not mean it never ran.
- **Afterwards.** Compare planned model, effort and count with what launched, retries included. A rate-limit error hints at shared use; it does not prove which session caused it. Running in parallel saves time, not tokens.

A peer's agreement settles timing and ownership. It is not the owner's permission to spend. Work already granted needs no fresh approval per launch.

<a id="lesson-14"></a>

### 14. End every coordinator turn with a status tally

**Rule.** As the coordinator, end each turn with a short tally: one line per workstream (what it is, where it stands, what is next). Add a "Waiting on you" list of the things only the owner can do. Take both from the goal list (lesson 58), so nothing is left out because you forgot it. In every other session, a turn that only a peer or a timer started ends with one line for the owner, unless something changed for them. Ask a question once; after that it stands on their list (lesson 56).

**Why.** The owner reads the tally to decide what to do next. Without it they have to piece the state together from the scrollback. The opposite costs them too: under a rule that every turn ends with a message that stands alone, one lead session sent its owner about twenty closing messages in an hour. Most said there was nothing to do.

**How to check.** Every workstream started this session has a line, including finished and parked ones. Every item waiting on the owner says what they need to do in a few plain words.

<a id="lesson-15"></a>

### 15. A peer's report is a claim; ask for the tool's own output

**Rule.** Before you tell the owner something is done, check the diff, the merge state or the queue result yourself. Ask peers for the tool's own output (a count, a sha, a pasted line), not a verdict: a check is worthless when skipping the work prints the same thing as doing it. The same holds for your own briefs. Before you send one, re-measure its central claim (the count, the failing test, the missing file) yourself, because an agent takes a brief as fact and your mistake comes back as its finding. In one month three briefs carried the coordinator's own wrong claim.

**A check that could not look has not said "no" (was lesson 53).** To ask whether a change is in a build, read the exact ref that the build uses, often a local branch that nobody pushed: `git merge-base --is-ancestor <sha> <build-ref>`, or `git show <build-ref>:<file>`. Never let `|| echo "not there"` turn a missing ref into an answer. One peer looked for `origin/...` names that did not exist, and urgently asked for a change that the build had held from its first commit.

**How to check.** For each "done" you relay, you have looked at one of: the merged commit on main, the queue's result line, or the pasted tool output. A check names the ref and prints a commit or a file line, not a fallback message. See `parallel-impl-agent-dies-mid-stream-verify-working-tree` for reports that say complete while the pull request is still open.

<a id="lesson-17"></a>

### 17. A subagent with test tooling will submit jobs unless its brief forbids it

Now part of [lesson 2](test-machine.md#lesson-2), with the sentence for the brief: do not submit, return the job list.

<a id="lesson-22"></a>

### 22. Make a fix agent classify every failing test before it fixes any

**Rule.** Told to clear many failing tests, an agent makes some of them pass by switching a feature off inside the test. That turns the test green and hides the very behaviour it guards. So have every failing test sorted first, before any fix:

- (a) An intended move: a change deliberately moved a figure. Re-pin it, and name the change that moved it.
- (b) A replay of an old stored record lacks the pin that holds a newer switch at its old setting. Add the pin. Never overwrite the old record's numbers.
- (c) Two changes each pass alone but break together. Mend the code, or drop one of them.
- (d) A test that a switched-off feature changes nothing fails: this is a real bug.

**How to check.** The diff touches no production switch, and the list of changed files outside the tests is empty or fully explained. `command` matters: inside Claude Code `grep` can be another program, which lists test files here too.

```bash
git diff <before> <after> --name-only | command grep -Ev '(^|/)(tests?|test_[^/]*|[^/]*_test\.[a-z]+)(/|$)'
```

<a id="lesson-31"></a>

### 31. Give every agent its own scratch file names

Now in [the rules for briefs](#rules-for-briefs-and-shared-windows): every helper writes scratch files under a name of its own.

<a id="lesson-33"></a>

### 33. If an agent's run is refused, let the agent re-queue it

Now part of [lesson 48](#lesson-48): a run that was refused is queued again by the agent, not by you.

<a id="lesson-36"></a>

### 36. Look at every screen size against the owner's pick before showing it

Now part of [lesson 79](landing.md#lesson-79): hold each picture, on every screen size, against the owner's pick.

<a id="lesson-37"></a>

### 37. A scope cut can take other controls with it

**Rule.** Before you hide or remove a feature, have every control on the screens being hidden listed, each with the place where it stays reachable, or a word that it is no longer needed. Do this before the change is built.

**Why.** An import picker was to be hidden, while export to the same service stayed. The picker held the app's only "disconnect" button, and export used the same stored connection.

**How to check.** The list exists before the build starts, and no line of it is empty.

<a id="lesson-48"></a>

### 48. When an agent hands back with work still running, make sure it has stopped before you take over

**Rule.** An agent that says "I cannot continue, please finish these steps" may still have background work that wakes it again. Before you do its remaining steps, see whether its task is still listed as running or waiting. If it is, either tell it to stop and wait until it confirms, or tell it to finish them itself and do nothing. Never do a step with an effect outside (a release, an upload, a store write) in parallel with it.

**The same for a run that the shared runner refused (was lesson 33)**, for example with "another run is in progress". Do not start it again yourself: most agents have a wait loop that queues it again when the slot frees. Look at that agent's background tasks first, or two copies compete for one slot.

**Why.** A release agent handed back its last two steps. The coordinator did them, and a minute later the agent's own watcher woke it and it did both again. No harm came of it, only because both could be done twice.

<a id="lesson-50"></a>

### 50. Start diagnosing a long run's failures while it is still running

**Rule.** When a long test run shows its first failure, give the text logs to a fix session at once: diagnosis needs only the logs. It sorts each failure (a new break, already red where the branch started, or a timing flake; see lesson 22) and has the fixes committed by the time the run ends. It waits for a free slot before it runs anything, and reads the full result bundles only once the run has finished.

**How to check.** A session is already reading the log. Its brief names the log folder, the branch to fix on, and who merges.

<a id="lesson-51"></a>

### 51. When the owner refines an answer, resend the newest one to everyone who got the old one

**Rule.** Owners often answer in steps. Each time, send the newest answer to every peer that received an earlier one, quote it, and say which answer it replaces. Messages cross: before you act on a peer's reply, check that it was written after your latest message.

**Why.** One rule changed three times in twenty minutes. A peer rebuilt its change for the answer that had been replaced, and labelled the right step "do not run yet".

**How to check.** Each peer's latest reply mentions the newest answer, not the one before.

<a id="lesson-52"></a>

### 52. Before asking the owner to send a file again, look for the original

Now part of [lesson 60](owner-goals.md#lesson-60): search for the file before you ask for it again. "Never touch the original" is in [the rules for briefs](#rules-for-briefs-and-shared-windows).

<a id="lesson-53"></a>

### 53. To ask whether a change is in a build, read the build's own branch

Now part of [lesson 15](#lesson-15): read the build's own ref, and never take a missing ref for "not there".

<a id="lesson-54"></a>

### 54. The question's wording is not the owner's words

**Rule.** When you record or relay an owner's answer, quote only what they typed or tapped. Whoever built the question wrote its wording and the labels of its options, so say so: "the owner's answer 'Yes, build it', to the question 'Build A and hand it to whoever publishes?'". Never fold the question's words into the owner's quote.

**Why.** A coordinator cited "hand it to whoever publishes" as the owner's words. A later reader would have taken a step that the owner never stated as their instruction.

**How to check.** Every quote of the owner can be found in their own typed text or tapped answer.

<a id="lesson-55"></a>

### 55. An approved change to a built artefact goes into the build's sources, never into the artefact

**Rule.** When the owner approves a corrected item in something that is rebuilt regularly (a catalogue, an index, a generated page), do not edit the stored item: the next build puts the old one back. Add the change as a source that the build reads, and hold the old item back in the same build, so that every warning and score that belongs to the content is computed again. Where an item's id is a hash of its content, an edit in place leaves an id that no longer matches.

**How to check.** Rebuild from the sources with no hand edits (a dry run). The new item is present, the old one is held, and nothing else changed.

<a id="lesson-56"></a>

### 56. Questions to the owner go on a card or a page, never only in chat

**Rule.** Every question that needs the owner's answer goes on a question card (short, a picture if it is visual, your pick first) or on their answers page. Pass this rule to every peer, because a peer's chat is a place the owner rarely reads. Before writing any time in a message, read the clock. Every page that asks the owner something also gives them a way to copy the answers out (a copy button, with an editable box as the fallback). Add it once, as a shared snippet the publishing step puts into every page, not page by page. Before asking anything, search the record of their answers for the same question; where questions go out through a tool, make that search a guard in the tool, so a repeat is refused rather than left to memory. Asking is one step, not three: one command makes the question, puts it on the owner's list and on the device they are using now, and reads all three back. A request to test something has four lines: which version, where to tap, what they should see (with a picture), and the two answers you need. When an answer arrives, one command files it in its one true place (lesson 81), and the page or list shows "received at" with the time. A question that offers to hide or drop something also offers to mend it.

**Why.** In one session a peer asked the owner which of three repaired items to publish in its own chat text. The owner missed it for over an hour and said: "next time prompt me a card or record your question in a page. i would easily miss your question". The same session also wrote invented times into the owner's record of answers several times, which had to be corrected for the owner and three peers. In the same month three pages went out with no way to copy the answer out, each fixed on its own page only, and three questions asked something the owner had already answered. In three later days about one in six of the owner's messages was about a question that was unclear, in the wrong place or not to be found. Twice they sent the same answers again, because nothing told them the first had arrived.

**How to check.** Search your last few messages for question marks addressed to the owner that are not on a card or page. Each time you write in a record was read from the clock in the same step. Open each page you published and press its copy control. Search the answer record for each new question before it goes out.

<a id="lesson-66"></a>

### 66. A rule in a brief is not enforced, and "the brief says I may" is not a waiver

**Rule.** Writing a house rule into a brief does not make an agent keep it, and agents read a permission in a brief as leave to get past a guard. So every way past a guard needs a named yes for that one use, from whoever owns the guard, and the guard logs every bypass: who, when, which command and whose yes. A brief may say what an agent may do; it never stands in for that yes. Where a rule keeps being broken, make it a guard; where a guard refuses, hand that step to the person ([rules for briefs](#rules-for-briefs-and-shared-windows)).

**Why.** In one month peers broke rules that their own briefs stated, in three ways. One got past a free-disk guard and gave its brief as the reason. One ran local tests the brief had told it not to run. One committed a file that still held conflict markers. Each brief had the rule in plain words.

**How to check.** Read each guard's bypass log for the session: every line names a yes for that use, and none gives "the brief" as its reason. When you brief an agent that will work near a guard, write: "If a guard refuses, stop and report. Do not get past it, even where this brief seems to allow it."

<a id="lesson-73"></a>

### 73. A long-running agent with no result and no error: ask whether your own rule is the blocker

**Rule.** Limit every guard in a brief to the one thing the agent acts on: "no run in progress on this branch", never "nothing is running in the repo". Before you send it, ask: how often is this true where the agent will run, and what does it do when it is not? Without an answer the agent waits and says nothing, because obeying is its job. Write: "If this has not opened after 10 minutes, stop and report which condition is unmet, what you measured, and what you would have done."

**Why.** A landing agent was told to run `gh pr update-branch` only when nothing was running repo-wide. Several sessions pushed all night, so it waited for an hour and landed nothing. Its status said running, CI was green and nothing was red. A narrower rule is not a weaker one: it protects the same thing.

**How to check.** First see that the queue itself is not the cause (lesson 69). Then ask every agent that has run long with nothing to show: "Are you blocked? Quote the exact sentence from your brief, say what you measured, and what you would do without it." For updating a branch, all of these are about that branch only:

```bash
B=$(gh pr view <n> --json headRefName -q .headRefName)
# its current head is finished and green
gh pr checks <n>
# BEHIND
gh pr view <n> --json mergeStateStatus -q .mergeStateStatus
# 0
gh run list --branch "$B" --status in_progress --json databaseId -q length
# 0
gh run list --branch "$B" --status queued --json databaseId -q length
```

Without `--branch` the last two are the rule that stalls.

## Rules for briefs and shared windows

- **Every helper writes scratch files under a name or folder of its own (was lesson 31),** and so do you.
  Two agents both wrote `body.md`, and one pull request got the other one's text, without any error. After an
  edit made from a file, read it back: `gh pr view <n> --json body --jq .body`.
- **"Never touch the original"** goes into every brief that tells a helper to delete private copies.
- **Let an agent refuse the letter of an instruction, and ask for evidence.** Write: "If doing this
  literally would defeat its purpose, achieve the purpose instead, and report what I asked, what you
  did, and what you built or measured that shows why." A "not needed" with no measurement is a guess.
- **Tell a writing agent to check your claims.** "X is not in Y" in a brief gets copied into its
  document. Ask it to verify each claim with a search and to mark the ones it found wrong.
- **A guard that refuses a step stops the step.** Do not reach the same result through another
  command, tool or peer. Say which guard refused what, give the person the exact command, and carry
  on with the rest. When a helper reports a refusal, do not do the step for it.
- **Before you lend a shared machine through a text grant that a program reads**, copy its field
  labels from that program, not from your last grant. While the window is live, post nothing and let
  no interpreter, build or test run on that machine.
