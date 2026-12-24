---
name: remote-queue-quiet-check-what-you-promised-it
description: |
  A peer you hand work to (a remote test runner, another agent session, a
  service that takes requests on an issue or a mailbox) has gone quiet, and you
  are about to call it stalled, silent or broken, ask the person where else to
  run the work, or route around it. Check what YOU promised it first. A message
  like "run this; if X lands first I will send a corrected version" is a task
  that fires when X lands, and a careful peer will hold its whole queue waiting
  for it. Use when a peer's queue has not moved for hours, when your watcher
  has seen no result posts, when you are drafting "the runner is silent", or
  when a condition you once named to a peer has since come true. Re-read your
  own last messages and every reply, not only the replies your filter matches,
  then send an explicit "go on the original" or the correction.
version: 1.0.0
date: 2026-11-30
author: wan-huiyan
disable-model-invocation: true
symptom_area: wait
symptom: "A peer or remote runner has gone quiet."
first_step: "Reread what you promised to send it before calling it stalled."
---
> **Retired on 2026-12-24 (version 2.0.0):** "reread your own messages" is not a skill of its own. The part worth keeping is in [`poll-loop-treats-an-unreadable-status-as-finished`](../../plugins/agent-traffic-control/skills/poll-loop-treats-an-unreadable-status-as-finished/SKILL.md). The plugin no longer installs this page.

# A Quiet Remote Queue: Check What You Promised It

## Problem

You hand work to a peer that you cannot see directly: a shared test machine
driven by another agent, a runner that takes requests as comments on a GitHub
issue, a session in another account. You expect results to come back. None do.
After a while the natural story is "the peer is stuck", and the natural next
step is to ask the human where else to run the work.

**Often the peer is doing exactly the right thing, and the thing it is waiting
for is you.**

The trap is a conditional promise. When you submit work you add a hedge:

> Run commit A. If batch X or batch Y lands first, I will send a corrected
> commit.

That sentence is a task with a trigger. When X or Y lands, you owe the peer one
of two messages: the corrected commit, or "no correction, go on the original".
If you send neither, a careful peer cannot tell whether commit A is still
wanted. Running it might waste hours on a commit you are about to replace, so it
holds. If it runs one job at a time, it holds its whole queue behind that one
request.

Nothing errors. Your side sees silence and reads it as a stall. The peer's side
sees an open question and reads it as "waiting on the coordinator".

**Measured, 30 November 2026.** A coordinator sent a remote test runner one
request with exactly that hedge. Both named batches landed. The coordinator
sent neither the correction nor a go-ahead. The runner held its
whole queue, three requests, for about **4 hours**. The coordinator then
described the runner as "silent" and asked the human which other machine
should take the tests. The runner had posted a status reply on the request
issue. The coordinator's watcher matched only result posts, so it never showed
that reply.

## Context / Trigger Conditions

Reach for this when any of these hold:

1. a peer's queue has not moved for much longer than one job takes;
2. you are about to write "silent", "stalled", "not responding" or "down" about
   a peer, to the human or in a status tally;
3. you are about to ask the human for another place to run work a peer owns;
4. your own earlier message to that peer contains "if", "once", "unless",
   "I will send", "I will confirm" or "hold until";
5. a batch, a merge or a deploy you named in a message to a peer has since
   happened;
6. your watcher filters the peer's channel by a pattern (result headers, a
   status keyword) rather than showing everything.

## Solution

### Step 1 — Treat a conditional promise as a task the moment you make it

When you write "if X happens I will do Y" to a peer, record it where your own
loop will see it: your task list, your status tally, a line in the queue file.
Name the condition and the message you owe. When the condition fires, sending
that message is the next thing you do, before anything else in the queue.

### Step 2 — Before calling a peer stalled, read the whole conversation

Read your own last messages to the peer, and then every reply after them,
unfiltered:

```bash
# every comment on the request issue since you last posted, whoever wrote it
gh api "repos/<owner>/<repo>/issues/<n>/comments" --paginate \
  --jq '.[] | select(.created_at > "<time of your last message>") | "\(.created_at) \(.user.login): \(.body[0:300])"'

# your own recent messages, to see what you promised
gh api "repos/<owner>/<repo>/issues/<n>/comments" --paginate \
  --jq '.[] | select(.user.login == "<your login>") | "\(.created_at): \(.body[0:500])"' | tail -5
```

Look for three things: a promise of yours with a condition, whether the
condition has happened, and any reply from the peer that is not a result (a
status line, a question, a "holding" note).

### Step 3 — Fix the watcher, not just the answer

A watcher that matches only result posts will never show you a question. Make
it show every post from the peer, or at least everything that is not a result,
under a separate label. The narrow filter is what turned one missing message
into four hours.

### Step 4 — Send the message you owe, explicitly

Send one of these, naming the request:

- **"No correction. Go on the original commit A."** when the condition fired
  but changed nothing the peer needs to test; or
- **"Use commit B instead of A"** with the full commit hash, when it did.

Do not leave it implied. "Batch X landed" is not a go-ahead; the peer cannot
know whether you still mean to send a correction.

### Step 5 — Then, and only then, judge the peer

If the peer is still quiet after an explicit go-ahead, it may really be stuck.
Now it is fair to say so, quoting the time of your go-ahead and the time of its
last post.

## Verification

- Every conditional promise you made to a peer this session is either
  discharged (you sent the message) or its condition has not yet happened.
  List them; the list must be short enough to read.
- The peer's last post is visible to you in full, not through a filter.
- Your report to the human about the peer quotes the peer's last post and its
  time, not your reading of the silence.

## Example

**The held queue.** A coordinator asked a remote test runner to test a commit,
adding "if batch A or batch B lands first, I will send a corrected commit".
Both batches landed, and the coordinator did not message the runner. The runner
posted a status reply and held its queue of three requests, since running a
commit that might be about to be replaced could waste its whole slot. About 4
hours later the coordinator told the human the runner was silent and asked
where else to run the tests. A full, unfiltered read of the issue showed the
runner's reply at once. One message, "no correction, go on the original", would
have started the runner hours earlier.

## Notes

- **Same shape as a too-strict brief.** `orchestrator-rule-too-strict-stalls-agent-silently`
  covers an agent that waits forever because a guard you wrote can never be
  satisfied. Here the guard is a promise you made and did not keep. In both,
  the agent is right to wait, and the fix is on your side.
- **A careful peer holds; a careless one guesses.** The peer that held was
  behaving well. Do not "fix" this by telling peers to run anyway when unsure:
  that trades four quiet hours for a run on a commit nobody wanted.
- **Silence is not a status.** `poll-loop-treats-an-unreadable-status-as-finished`
  covers the other half: a watch loop that reads "no answer" as "done". Keep
  UNKNOWN as its own state in both directions.
- The coordinator's whole routine is in `control-tower`; lesson 27 there is the
  habit of checking for idle capacity each time you wake, which is often when a
  forgotten promise shows up.
