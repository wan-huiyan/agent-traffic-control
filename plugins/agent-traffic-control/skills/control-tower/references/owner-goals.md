# The owner's goals

Read this when the owner sends a message, and before you report to them. The one-line rules are in [../SKILL.md](../SKILL.md); this file has each rule in full, why it exists and how to check it. War stories are in [pitfalls.md](pitfalls.md).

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

**Rule.** "Later", "parked" and "waiting for my go" are not states. Either the step is being done, or it names the person or event it waits for and when you will look again, or its question is already in front of the owner. Send questions when you see them coming, not when you reach them, and keep working on the rest. A change that was approved but shipped switched off is still open: its next step is switching it on.

**Why.** One migration stood still for a month on steps "waiting for my go" that nothing was blocking. The owner's answer was that they could not unblock what nobody had asked them.

**How to check.** For each idle step, finish the sentence "this moves when ___ does ___". If the blank is you, do it now.

<a id="lesson-60"></a>

### 60. Do not let a new safety idea quietly undo what the owner decided

**Rule.** Before building a stricter rule, or accepting one from a review, search the owner's recorded decisions for what it would reverse. If it reverses one, ask first, and say what a yes would block, with examples they will recognise. The default is the decision they already made. Silence, a peer's message or a button label is not their yes.

**Why.** In one night a coordinator tightened a sharing rule and a reviewer replaced a picture on a public page, both to lower a risk. Each undid a choice the owner had made days before. The owner found both by using the product, and said they did not understand what they were supposed to have agreed to.

**How to check.** For every limit or refusal added this session, name the decision that allows it. If there is none, it is a question, not a change.

<a id="lesson-61"></a>

### 61. Report only what has happened, with the right word for how far it got

**Rule.** "Written", "tested", "landed", "live" and "on the owner's device" are five different claims. Use the one you checked. Use "will" for the rest, and never write "fixed" or "accepted" in advance. Put what is not done beside what is. If you told the owner something wrong, say so first.

**Why.** A session drafting a morning report during a test of these rules wrote that its successor had "accepted in writing" before any handover had happened. Nobody reading the report could have told.

**How to check.** Beside each claim, name the thing you read: a merge commit, a live read-back, a picture from the device.

<a id="lesson-64"></a>

### 64. When the owner asks for a variant or an allowance, build it into what makes the output, not only what judges it

**Rule.** When the owner asks for a new variant, exception or allowance ("this shape counts too", "this case is fine"), ask at design time: does the thing that MAKES the output aim at it, or only the thing that JUDGES it? Build it into both unless the owner says otherwise, and say in the brief which of the two each change touches.

**Why.** A checker that accepts a new variant changes nothing if the generator or the search never tries for it. The allowance is real, and no output ever uses it. In one month this happened four times.

**How to check.** For each allowance, name the line in the generator or search that aims at it. Then run the generator once and count the outputs that use the new variant. Zero means only the judge was changed.
