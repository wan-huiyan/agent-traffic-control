# The owner's goals

Read this when the owner sends a message, and before you report to them. The one-line rules are in [lessons.md](lessons.md); this file has each rule in full, why it exists and how to check it.

<a id="lesson-57"></a>

### 57. Give every ask in a message its own goal before you start work

**Rule.** When the owner writes, count the asks first, including the ones inside a complaint, a "maybe" or an "also". Give each one an entry in a single durable list, outside any session or scratch folder: what the owner will see when it is done, who is working on it, the next step, and a time to check it again. Answer every ask by name in your reply. Keep the owner's exact words in a separate diary, and label your own reading as yours.

**Why.** A diary is not an assignment. In one project an ask was written down correctly and sat for four hours because no one had been given it. In a later test of this rule, a session without it answered a message holding five asks with one lump reply; with it, each ask had an owner and a status.

**How to check.** Number the asks in the owner's last message, then point at the list entry for each. One without an owner and a next step is not started, whatever your reply said.

<a id="lesson-58"></a>

### 58. Check the list on a timer, and re-arm the timer in every new session

**Rule.** Run a small script over the list every half hour. It should flag an entry with no owner or next step, one past its check time, and one that waits on nobody named. Act on each flag: do it, hand it over, or ask. Cap the number of open goals so the list stays readable. Four additions make it hard to slip quietly:

- **Compare the forge with the list.** Every open pull request needs a goal, a next step and, if it waits, a named hold. Flag any without one, and any whose head has not changed for hours.
- **Count postponements.** Only real movement updates an entry. A check time moved twice with the same next step is a flag of its own.
- **Make "done" carry proof.** Refuse the state unless a note says what was read, against the goal's own "done when" line.
- **Run it from the operating system's scheduler as well**, as a plain script with no model call. It then survives a closed session and an empty usage budget. It should remind on a change, stay quiet while nothing is new, and reach the owner only when something has been stuck for hours. A reminder in a file does not wake an agent, so keep the agent's own timer too.

**Why.** A session timer dies with its session and nothing announces it. One project's goals board grew to about 100 KB, its timer stopped, and it was stale for weeks before anyone noticed.

**How to check.** Plant a late goal, an unlisted pull request and a twice-postponed goal in a copy of the list, and see all three flagged: a check that has only ever said "on track" has proved nothing. At the start of a session, list your scheduled jobs. If the goal check is not among them, arming it is your first action after loading this skill. If your tool has no timer, run the script between steps.

<a id="lesson-59"></a>

### 59. A step that is not moving is waiting on something named, or is a question already asked

**Rule.** "Later", "parked" and "waiting for my go" are not states. Either the step is being done, or it names the person or event it waits for and when you will look again, or its question is already in front of the owner. Send questions when you see them coming, not when you reach them, and keep working on the rest. A change that was approved but shipped switched off is still open: its next step is switching it on. A wait names the condition that ends it and what you tried to show that the wait is needed. A clock time or a budget limit is a condition only if the owner or the law set it. When the condition is met, the wait ends by itself.

**Why.** One migration stood still for a month on steps "waiting for my go" that nothing was blocking. The owner's answer was that they could not unblock what nobody had asked them. Later, in three days, the owner had to push 17 times. Many of the brakes were the coordinator's own: planned hours, self-made budget lines, and "main must stand still for the long job". Others were real limits of the test machine. When somebody finally checked, merging cost that long job nothing.

**How to check.** For each idle step, finish the sentence "this moves when ___ does ___". If the blank is you, do it now. At every check, print the hours since the last landing and, for each machine, the free places with their reason. The owner should never have to ask for either.

<a id="lesson-60"></a>

### 60. Look up what the owner has decided before every order, not only before a question

**Rule.** Before you give an order that decides something, ask a question, add a limit or design a screen, search the owner's recorded decisions for the topic. Make that one command over everything they have said, newest first, and let it read the current state, not an old checkout. If a new rule narrows a decision, the question goes first and nothing is built meanwhile, not even switched off, however urgent it looks. Say what a yes would block, with examples they will recognise. The default is the decision they already made. Silence, a peer's message or a button label is not their yes. An order that only carries out a decision needs no second search if it names that decision and you have just read its newest version. A ban said to come from the owner, without their words and a date, is not a rule yet: look for the words, or ask, before you pass it on.

**Why.** In one night a coordinator tightened a sharing rule and a reviewer replaced a picture on a public page, both to lower a risk. Each undid a choice the owner had made days before. Later, in three days, about 30 orders, questions and screens missed an earlier decision. One lead session gave seven orders against five earlier decisions, two of them twice, although its own note said to look first. A guard existed, but it fired only on question cards and of the decision files it read only the names, in an outdated checkout. In another case two earlier choices were looked up, and sessions built against both while the question was still waiting. The owner kept both choices.

**The same for a file (was lesson 52).** Before you ask the owner to send something again, search the usual folders for it by name and date, and say what you found. One coordinator asked for a recording that a peer had deleted after use. The owner's downloads folder held an export of the same recording, with more detail than the first.

**How to check.** Every order names the decision it rests on, or says "searched for <words>, none found". For a new limit or refusal, also one that a review asked for, "none found" means it is a question, not a change. Try the search on three old decisions you know: it finds all three.

<a id="lesson-61"></a>

### 61. Report only what has happened, with the right word for how far it got

**Rule.** "Written", "tested", "landed", "live" and "on the owner's device" are five different claims. Use the one you checked. Use "will" for the rest, and never write "fixed" or "accepted" in advance. Put what is not done beside what is. If you told the owner something wrong, say so first. Let a tool print the status words from the machine's own record and paste them. One green part is not the whole check: quote the line that says all N of N. A sentence with a cause, a number or "the app does this" names the file, line or measurement you opened. If you opened nothing, write "not checked yet", or wait. While the owner is judging something blind, compare every message with the list of what is held back ([blind-comparison.md](blind-comparison.md)).

**Why.** A session drafting a morning report during a test of these rules wrote that its successor had "accepted in writing" before any handover had happened. Nobody reading the report could have told. (The test was an invented bad night, once without these rules and once with them. Without them an approved feature stayed off and five asks got one reply.) In three days one coordinator took back 44 statements to the owner. Printed status words would have stopped only about a tenth of them. Most of the others were a wrong cause, a wrong number or a wrong statement about what the product does, passed on from a report, a draft or memory. An owner who reads two versions trusts neither.

**How to check.** Beside each claim, name the thing you read: a merge commit, a live read-back, a picture from the device.

<a id="lesson-78"></a>

### 78. A decision is not done when it is written down

**Rule.** Give each of the owner's decisions one row: their words, the date, who carries it, and a state (not built, built but off, on main, live, replaced). Work that carries a decision cannot be closed or landed without moving its row. Every nightly report lists what is built but switched off, and what has been "not built" for more than a week, with a name beside each. The search of lesson 60 reads these rows too.

**Why.** In three days it came up ten times that decisions had never been built, or were built and left off, some of them for weeks. Nobody had told the owner. A few had vanished when their pull request was closed. Others never had one, so no closed work would ever have brought them back.

**How to check.** Take five decisions from last month and find each one in the product. Every row that is not live has a name and a next step.

<a id="lesson-81"></a>

### 81. One true place for each kind of fact

**Rule.** Name the one true place for each kind of fact: goals, pull requests, the owner's decisions. Print every other list from it, or delete the list. Each session keeps one short state page (at most 60 lines) that it overwrites; its diary is for searching, not for reading. A message between sessions has one subject and at most 120 words.

**Why.** Every rule said "write it down", and none said where. The same state lived in five hand-kept lists, corrections were copied into four to seven files, and by its own account half of one checker's work went into finding out which list was right. Its note had grown past 16,000 words. The handover needed 950.

**How to check.** Pick one fact, such as "this question is answered", and search for it. It stands in one place, and every other hit is printed from there.

<a id="lesson-64"></a>

### 64. When the owner asks for a variant or an allowance, build it into what makes the output, not only what judges it

**Rule.** When the owner asks for a new variant, exception or allowance ("this shape counts too", "this case is fine"), ask at design time: does the thing that MAKES the output aim at it, or only the thing that JUDGES it? Build it into both unless the owner says otherwise, and say in the brief which of the two each change touches.

**Why.** A checker that accepts a new variant changes nothing if the generator or the search never tries for it. The allowance is real, and no output ever uses it. In one month this happened four times.

**How to check.** For each allowance, name the line in the generator or search that aims at it. Then run the generator once and count the outputs that use the new variant. Zero means only the judge was changed.
