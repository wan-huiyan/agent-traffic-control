---
name: owner-judges-two-versions-blind
disable-model-invocation: true
description: |
  Somebody will grade or compare two versions blind while several sessions write to them: size first, rules locked before any result.
version: 1.0.0
date: 2026-12-26
author: wan-huiyan
symptom_area: wf
symptom: "Somebody is about to judge two versions blind, and several sessions already know which is which."
first_step: "Ask how many items they want to judge, then write the rules and the list of what nobody may say."
---
# The Owner Judges Two Versions Blind

## When to reach for this

A person will grade or compare two versions of something (an algorithm, a design, a model's output) and must not know which is which. Several agent sessions work beside them and write to them all day. That is what makes it hard: the page can be perfectly blind while a status message gives it away.

## Problem

In three days of such a comparison:

- **Six messages to the judge said too much.** They stood in status messages and recaps, about half of them written out of merge notes. One set of grades no longer counts as blind.
- **The rules were nearly locked with four faults in them.** An outside reader found them ten minutes before.
- **One rule would have given the answer away.** Items of one side would always have come up in the same position. A second session noticed before the second half was locked.
- **The size was decided without the judge.** After 45 minutes of planning they asked for a much bigger round, and the plan was written again.
- **A cancelled run was read as a finished one**, because its folder was there.

## Solution

### 1. Before anything runs

1. **Ask the judge first**: how many items, over how many days, and what they want to say about each (which is better, a grade, single parts).
2. **Write the pass and fail bars before the first result**, with what counts as a tie and what happens to an item that only one side can make.
3. **Write down these points and check each one**:
   - the unit that is compared (one item, one request, one page);
   - each side's limits (time, memory, tries) against what is really in use, not against an old note;
   - which answer is shown if a side gives several, and how A and B are given out: by chance, separately for each item, by a program;
   - how a run can end: finished, out of time, cancelled, never started. Only the first is a result, and the others are counted by name;
   - what is not measured, in one sentence.
4. **Do a dry run on a copy** with made-up items, up to the page the judge will open.
5. **Let somebody from outside read the rules before they are locked.** The author has stopped seeing the gaps.
6. **Lock**: a checksum of the rules (`shasum -a 256 <file>`), the time from the clock, and the exact version of both sides. A later change is a new lock with its reason, made before anybody has seen a result.

### 2. While it runs

- **One session holds the key.** Everybody else sees labels only. Failures are counted by label; only the session with the key opens one to find out why.
- **Keep one list of what nobody may say**, and give it to every session that writes to the judge. It holds more than "A is the new one": which side is faster, bigger or fails more, a result for one side, a picture that only one side can make, and any other page that shows one side's typical faults.
- **Check each message against that list before it goes out**, by a program where you can. Status messages and recaps are the usual leak.
- **Hold back other questions that would steer the judge** until the last page is locked. Tell them that something is being held back, and until when.

### 3. When something slips

Say so at once, without repeating it. Mark that set as "not blind", keep its grades, and never add them to the blind ones. Do not quietly run the set again: the judge remembers.

### 4. Afterwards

Open the key only when the judge has locked the last page. Report every item: judged, tie, missing on one side, no result. Give the bars that were written beforehand beside the figures. Say what the round cannot show.

## Verification

- The lock is older than the first result; compare both times.
- For each item, a program can say which side was A, and the split between the two positions looks like chance.
- Searching every message sent to the judge since the lock for the words on the list finds nothing.
- The numbers of finished, cancelled, out-of-time and never-started runs add up to the number planned.

## See also

- `control-tower`, lesson 60 (search the owner's earlier decisions) and lesson 61 (say only what you have opened).
- `poll-loop-treats-an-unreadable-status-as-finished`: a run that ended is not a result.
