# Agents and their reports

Read this before you brief an agent or a peer, relay its report, or ask the owner a question. The one-line rules are in [lessons.md](lessons.md); this file has each rule in full, why it exists and how to check it. War stories are in [pitfalls.md](pitfalls.md).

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

**Rule.** Before you tell the owner something is done, check the diff, the merge state or the queue result yourself. A check is worthless when skipping the work prints the same thing as doing it. So ask peers for the tool's own output (a count, a sha, a pasted line), not a verdict. The same holds for your own briefs: before you send one, re-measure its central claim (the count, the failing test, the missing file) yourself, because an agent takes a brief as fact and your mistake comes back as its finding.

**Why.** "Done" and "green" are easy to say and cannot be checked. A test count or a commit sha cannot be invented without doing the work. In one month three briefs carried the coordinator's own wrong claim.

**How to check.** For each "done" you relay, you have looked at one of: the merged commit on main, the queue's result line, or the pasted tool output. See `parallel-impl-agent-dies-mid-stream-verify-working-tree` for reports that say complete while the pull request is still open.

<a id="lesson-17"></a>

### 17. A subagent with test tooling will submit jobs unless its brief forbids it

**Rule.** Every brief that involves tests says: "Do not submit to the shared test machine. Return the job list (commit, leg, target) to the coordinator."

**Why.** A subagent that can see the submit tool will use it. One coordinator's own subagent sent eight single-file jobs, about one a minute. They jumped ahead of two landing batches.

**How to check.** Read the brief before you send it and look for that sentence. After a subagent finishes, compare the machine's job list with the jobs you queued. Any job you did not queue came from somewhere else.

<a id="lesson-22"></a>

### 22. Make a fix agent classify every failing test before it fixes any

**Rule.** An agent told to clear many failing tests will make some of them pass by switching a feature off inside the test. So ask it to sort every failing test into one of four kinds first, before any fix:

- (a) An intended move: a change deliberately moved a live figure. Re-pin the figure.
- (b) A missing date pin: a replay of an old stored record lacks the pin that holds a newer switch at its old setting. Add the pin. Never overwrite the old record's numbers.
- (c) An interaction: two changes each pass alone but break together. This needs a code fix, or one of them dropped.
- (d) A switched-off parity test fails: this is a real bug.

Then check that the diff touches no production switch.

**Why.** Turning a feature off in a test turns the test green and hides the very behaviour it was written to guard. The sorting step makes the agent say why each test is red before it is allowed to change anything.

**How to check.** List the non-test files the fix changed. The list must be empty or fully explained. Each re-pin must cite the change that moved the figure:

```bash
# empty, or every line explained
git diff <before> <after> --name-only | grep -Ev '(^|/)(tests?|test_[^/]*|[^/]*_test\.[a-z]+)(/|$)'
```

<a id="lesson-31"></a>

### 31. Give every agent its own scratch file names

**Rule.** When several agents share one scratch folder, every brief says: "Write temporary files under a name or folder unique to you." The coordinator follows the same rule.

**Why.** Two agents both wrote a pull request body to `body.md` in the shared scratch folder. One agent's `gh pr edit --body-file body.md` then put the other agent's text on its own pull request. Nothing failed, so nobody noticed until the agent read the body back.

**How to check.** After any edit made from a file, read the result back from the forge and compare it with what you meant to write:

```bash
gh pr view <n> --json body --jq .body | head -5
```

<a id="lesson-33"></a>

### 33. If an agent's run is refused, let the agent re-queue it

**Rule.** When the shared runner refuses a subagent's job (for example "another run is in progress"), do not start the run again yourself. Ask the agent, or wait for its next report. Most agents already have a wait loop that re-queues the run when the slot frees.

**Why.** A coordinator restarted a refused device test run by hand. The agent had already re-queued its own, so two copies competed for one slot and one had to be stopped.

**How to check.** Before you start a run on an agent's behalf, look at that agent's background tasks. If one is waiting for the same slot, leave it alone. Its loop ends when the slot frees, and that wakes the agent.

<a id="lesson-36"></a>

### 36. Look at every screen size against the owner's pick before showing it

**Rule.** When the owner chose a design option ("the name sits on the grass"), check each photo, on every screen size you were sent, against those exact words before you pass the photos on. A green test run does not show that the pick was met. Tests check that things render and fit, not that a design choice reads the way the owner meant it. Show the photos that are right, and send the rest back with the exact place where they differ.

**Why.** In one session a layout fix passed all its interface tests on a small phone and a large one. On the small phone the label sat on the grass, as the owner had chosen. On the large phone the same label sat on a pale band above the grass. Only looking at the photo showed it.

**How to check.** Write the owner's choice as one sentence. For each photo, say yes or no to that sentence, and name the photo and the spot when it is no.

<a id="lesson-37"></a>

### 37. A scope cut can take other controls with it

**Rule.** When you tell an agent to hide or remove a feature, ask it to list every control that lives on the screens being hidden, and say which of them must stay reachable. Do this before the change is built.

**Why.** An owner asked to hide an import option from a third-party service, because the service no longer allowed it, while keeping export to that service. The import picker held the app's only "disconnect" button, and export used the same stored connection. Hiding the picker would have left users who connected for export with no way to disconnect inside the app. The builder noticed only because it was rewording the privacy page. The fix put a small disconnect button where the export connection is shown.

**How to check.** For each hidden screen, list its buttons and links, and for each one, name where it remains reachable after the change, or confirm that it is no longer needed.

<a id="lesson-48"></a>

### 48. When an agent hands back with work still running, make sure it has stopped before you take over

**Rule.** An agent that says "I cannot continue, please finish these steps" may still have background work that resumes it. Before doing its remaining steps yourself, either tell it explicitly to stop and wait for its confirmation, or tell it to finish them itself and do nothing. Never do side-effecting steps (a release, an upload, a store write) in parallel with it.

**Why.** In one session a release agent handed back twice saying it could not survive the store's processing wait, asking for its last steps to be done by someone else. The coordinator set the release notes and attached the build to the tester group; a minute later the agent, resumed by its own watcher, did the same two steps again and rewrote the build record. It was harmless only because both steps were idempotent.

**How to check.** Before taking over: is the agent's task still listed as running, or waiting on background work? If yes, message it first.

<a id="lesson-50"></a>

### 50. Start diagnosing a long run's failures while it is still running

**Rule.** When a full test run takes hours and failures appear partway, hand them to a fix session at once. It reads the text logs as they grow, sorts each failure (a new break, already red where the branch started, or a timing flake; see 22), and has fixes committed by the time the run ends. It waits for a free slot before running anything, and only reads the full result bundles once the run has finished.

**Why.** In one session a store build's full run finished half its test groups with nine failures and about three hours still to go. The plan was to rerun each failure alone after the run ended, then fix. The owner asked whether starting now would save time. It did: the diagnosis needs only logs, so the fixes were ready when the run ended instead of starting then.

**How to check.** When a long run reports its first failure, is a session already reading it? Its brief should name the log folder, the branch to fix on, and who merges.

<a id="lesson-51"></a>

### 51. When the owner refines an answer, resend the newest one to everyone who got the old one

**Rule.** The owner often answers in steps ("keep it 90 days", then "keep it forever", then "forever, but wipe the place and phone at 90 days"). Each time, send the latest answer to every peer that received an earlier one, quote it, and say which earlier answer it replaces. Before acting on a peer's reply, check that it was written after your latest message, not before.

**Why.** In one session a retention rule changed three times in twenty minutes. The building peer's replies crossed the coordinator's messages twice. Once it rebuilt the change for the superseded answer and labelled the right step "do not run yet". It cost two extra rounds of messages and one push.

**How to check.** For each peer working on the topic, its last message from you carries the newest answer. Its latest reply mentions that answer, not the one before.

<a id="lesson-52"></a>

### 52. Before asking the owner to send a file again, look for the original

**Rule.** If a file you need was deleted (for example a peer removed a private copy after use, as it should), search where the owner keeps such files before asking for it again. Briefs that tell a peer to delete private inputs should also say "never touch the original".

**Why.** In one session a film session deleted the owner's run file after use, for privacy. The coordinator asked the owner to send it again. A look in the owner's downloads folder found their own export of the same run from another app, with per-point times the first file lacked. The new film was better for it, and the owner didn't have to resend anything.

**How to check.** Before any "please send X again", run one search of the usual folders for X by name and date, and say what you found.

<a id="lesson-53"></a>

### 53. To ask whether a change is in a build, read the build's own branch

**Rule.** A store or release build is often a local branch that was never pushed. Check the commit or file content on the exact ref the build uses (`git merge-base --is-ancestor <sha> <build-ref>`, or `git show <build-ref>:<file>`). Never let `|| echo "not there"` turn a missing ref into an answer.

**Why.** In one session a peer reported that a design change "is on none of the build's branches" and asked for it to be added urgently. The build branches were local, so the peer had checked `origin/...` names that did not exist, and its fallback printed "not there". The change had been in the build since its base commit.

**How to check.** The check names the ref and prints a commit or a file line, not a fallback message.

<a id="lesson-54"></a>

### 54. The question's wording is not the owner's words

**Rule.** When you record or relay an owner's answer, quote only what they typed or tapped. A question's wording and an option's label were written by whoever built the question. Say so: "the owner's answer 'Yes, build it', to the question 'Build A and hand it to whoever publishes?'". Never fold the question's words into the owner's quote.

**Why.** In one session a coordinator cited "hand it to whoever publishes" as the owner's words when they were the asking session's. The asking session corrected it. A later reader would have taken a step the owner never stated as their instruction.

**How to check.** Every quote of the owner in a ruling or a message can be found in their own typed text or tapped answer.

<a id="lesson-55"></a>

### 55. An approved change to a built artefact goes into the build's sources, never into the artefact

**Rule.** When the owner approves a corrected item in a store the build rebuilds every day (a catalogue, an index, a generated page), do not hand-edit the stored item. Add the approved change as a source the build reads, so the next build makes the new item with everything recomputed. Hold the old item in the same build. If the store's ids are hashes of the content, an in-place edit leaves an id that does not match its own content.

**Why.** In one session the owner approved a repaired item. The coordinator asked for it to replace the served one "in place", the way an earlier restore had been described. The publishing session refused, rightly. The item's id is a hash of its content, every stored warning and score belonged to the old content, and the next morning's build would have put the old item back. The earlier restore had in fact written nothing. A small "owner-approved edits" source in the build was the lasting fix.

**How to check.** After the change, rebuild from sources with no hand edits (a dry run). The new item is present, the old one is held, and nothing else changed.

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

**Rule.** Limit every guard in a brief to the one thing the agent acts on: "no run in progress on this branch", never "nothing is running in the repo". Before you send it, answer two questions: how often is this true where the agent will run, and what does it do when it is not? Without an answer the agent waits, silently. Write: "If this has not opened after 10 minutes, stop and report which condition is unmet, what you measured, and what you would have done."

**Why.** A landing agent was told to run `gh pr update-branch` only when nothing was running repo-wide. Several sessions pushed all night, so it waited correctly for an hour and landed nothing. Its status said running, CI was green and nothing was red. The agent knows which sentence stops it but will not raise it, because obeying is its job. A narrower rule is not a weaker one: it protects the same thing. Check first that the queue itself is not the cause (lesson 69).

**How to check.** Ask every agent that has run long with nothing to show: "Are you blocked? Quote the exact sentence from your brief, say what you measured, and what you would do without it." For updating a branch, all of these are about that branch only:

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
