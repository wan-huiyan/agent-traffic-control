---
name: usage-limit-handoff-one-page-with-paste-in-starters
listing_tier: short
description: |
  A usage limit is near, or another account or a fresh session must take over several live workstreams: write one handover page with a paste-in starter for each.
version: 1.4.0
date: 2026-12-28
author: wan-huiyan
symptom_area: claim
symptom: "A usage-limit warning while several workstreams are live."
first_step: "Write one handover page now, with a paste-in start prompt for each stream."
---
# Running Out of Usage: Hand Over on One Page, With a Paste-In Line Per Workstream

## When to reach for this

Your account's usage limit is near and another account (or a fresh session) must pick up several live workstreams. Use when a limit warning appears, when the user says usage is low, or when you inherit work from a session that ran out.

## Problem

A coordinator holding many workstreams (a pull request queue, background test runners, peer
sessions, grants on a shared machine) hits its account's usage limit. A different account picks
up. The new account has none of the old conversation, and the user is the only bridge between
them. Handovers went wrong the same few ways, repeatedly:

1. **The handover arrived too late.** Written at the limit, it was cut off mid-list, and the last
   workstreams had no entry at all.
2. **The user became the router.** Each workstream needed the user to explain it again to a new
   session, which is exactly the load the handover was meant to remove.
3. **Live machinery was invisible.** A background loop kept submitting test jobs, a peer still held
   a window on the shared laptop, and a session had uncommitted edits on disk. None was on the
   page, so the new account started a second runner, or a peer's edits were lost.
4. **The page was not where the new account looked.** It sat in a scratch folder the new account
   never opened, and the memory index that loads every session did not point at it.
5. **Something changed under the new account.** After the switch, a tool needed an extra setting
   (an inherited environment variable broke one command). The old account knew; the page did not.

## Context / Trigger Conditions

- A usage warning, the user saying "usage is low", or a weekly reset that is days away.
- More than two workstreams, or anything running unattended (loops, monitors, scheduled checks).
- Peers or shared hosts that the next coordinator must not disturb.

## Solution

1. **Start the handover while about 10 to 15 percent of the budget is left**, not at the limit.
   Write it first, then keep working and update it.
2. **One page, in a durable place outside any worktree or temp folder**, and add one line pointing
   to it in the memory index that loads every session. Name it with the date and "usage limit".
3. **List the workstreams in the order they should start, coordinator first.** For each:
   - what it is, in one plain sentence;
   - where it stands: branch, head commit, pull request and its state, what is running;
   - what waits on the user, and what must never be redone (decisions already made);
   - **a paste-in starter line**: the exact message to start a fresh session on it, naming the
     files to read first. The user pastes it; they do not explain anything.
4. **A "live right now" section**: every background loop (what it runs, its log, how to stop it
   safely), every hold or grant on a shared host and when it ends, every uncommitted edit on disk
   (path and owner), every scheduled check. **Of every session, not only yours:** let the program
   under "The last round" print them, don't recall them.
5. **A "changed under you" section**: tool quirks, credentials or settings that differ for the new
   account, and the one command that proves each works.
6. **Last line: what to do first.** Usually "read this page to the bottom, then check the live
   section before starting anything".

### With helpers still running

- **Tell every helper first**, before you write your own page: turn the pull request back into a draft, then commit the files you name and push to your own branch, even unfinished and marked so; write one short note (goal, what is proved and what is a guess, what is left, tests to run, traps); start nothing new. Your page then links their notes instead of retelling them.
- **Send the package as soon as it is usable**, then add dated sections at the end. A package waiting for its last note is lost if you are cut off.
- **Get a written acceptance, then stop acting.** Messages cross: the successor may accept a plan for a step you have just done. Say which steps are already done ("already marked ready, do not repeat it"), and land, deploy or switch nothing afterwards.
- **Move the timers too.** Scheduled checks and in-session loops end with you. Name each one, say it is now the successor's, and switch yours off. Restart any runner that must survive you as its own detached process, one copy only.
- **Change the owner on every open item.** After one handover that had been accepted in writing, 15 goals still named a session that had stopped, and several drafts belonged to no goal. Read the list back and look for names of anyone who has gone.
- **Carry refusals and open questions as they are.** If a guard refused a step, write "refused, needs the user's yes", not "still to do". Passing it on as an ordinary task routes around the guard.
- **If someone else will check the successor, write them a separate page**: read only, what "finished" means for each item, how to prove each claim, what was not approved. The work handover does not answer those questions.

### The last round, right before the switch

The page is at its oldest when the user says "I'm switching": helpers handed back after you wrote it. Do this round then, even if the page was finished an hour ago.

1. **What still runs, in all sessions.** It reads only and takes a second. If the path below still shows a variable, put this file's folder there:

   ```bash
   python3 "${CLAUDE_SKILL_DIR}/scripts/what_still_runs.py"
   ```

   A session that says "finished" has only finished its turn; its tests, watchers and queue keepers go on. One coordinator had looked at its own programs and at the two sessions the user pointed to. Six more sessions had something running, among them the one that gave out turns on the shared laptop.
   **EARLY means: you have to look.** Whatever began in a session's first 90 seconds is a tool server or work, and the program can't tell them apart. On one computer all seven were work. What looks like a password is printed as `***`; read the lines all the same before they go on a page: the list of programs drops quotes, so a password with a blank in it can stay half visible.
   **It can't see a program that has left its session** (`nohup`, `tmux`, a service): add `--also WORD` with a word from its command.
   **It can't see reminders set inside a session** (scheduled prompts). They end with the session, and nobody misses them until the hour has passed. Have each session list its own with the time and the full text; on that day there were seven, one due within 90 minutes.
2. **One row for each line it prints:** what it is, what is saved so far, what is lost if it stops, the command that starts it again. Sort by what must start first; whatever hands out turns or places comes before the jobs that wait for it.
3. **Finish or stop, said for each.** Let short jobs end and put their results on the page. A long one whose results are saved as they come needn't hold up the switch. The user sees a list of sessions with marks: go through that list with them.
4. **Notes older than the work.** Compare the time of each stream's note with its last turn, and ask only the older ones to renew it.
5. **What is only on this computer:** commits that are on no remote, in every worktree used since the last switch. Name folder and commit, and mark the private ones "never push".
6. **A landing in the middle gets its own page,** every command with its real numbers, and which open drafts it already contains.
7. **Answers half given** on pages stored under the old account: read whether one was begun.
8. **Then say what you looked at,** not "all clear", and what you couldn't see.

Try each check on a case you know before you believe it. One reported every helper as broken off, because the record of a finished helper ends with its receipt and not with its answer.

### Rehearse it before you call it ready

Give a fresh helper only the text the user will paste. Ask it to work out, without starting or changing anything, what it would do first, and what would go wrong. One rehearsal took about 17 minutes and found ten faults in a page its author had called ready. Look for these yourself first:

- **Finished work is ordered again.** The task list on the page is older than the workstreams' own notes. Write above it: "the top lines of each note win".
- **Old commits.** A plan further down still names a version that has been replaced.
- **Programs that end with the old account.** The new session finds them running, starts none, and they stop at the logout. Name the parent process, and say: "leave it, look again every five minutes, start yours the moment it is gone".
- **A shared "last seen" file.** What the old watcher has already shown, the new one never shows. Read that channel once by hand.
- **Used-up approvals.** A yes for "tonight" reads like an order the next day. Replace the finished ones with one line: "done, do not do these again".
- **Bans without a source.** For every "the user forbids" without quoted words and a date, look for the words. If there are none, ask the user, and until then write "no source found" beside it. One such ban, on a tool the user liked, was passed on through several handovers.
- **Commands tied to the old session.** A lock that names the old session's id needs a command with a gap for the new id.
- **Pages the new account cannot open.** Anything stored under the old account needs an offline copy that has been opened with the network off.
- **Answered questions.** Point to the one list of open questions instead of copying it: the user may still be answering while you write.
- **A saved schedule** that still carries the old instructions.

Do not go on working in an old, very long chat after the switch, not even for one small step: open a new session there. Programs that run beside each step may read the whole old chat every time (`control-tower`, lesson 80).

When you are the one inheriting: read the whole page, re-measure the "live right now" section
(processes, hold files, branch heads) before acting on it, and correct the page where it is wrong.

## Verification

- A fresh session given only the page and one starter line can say what to do next without asking. You tried it, and what it found is mended.
- Every process in `ps` that belongs to the old work appears on the page.
- The memory index has the one pointer line, and the page path in it exists.
- The successor has accepted in writing, and every scheduled check has a new owner.

## Notes

- The page is a copy the moment it is written. Put a timestamp beside each claim, so the reader
  knows what to re-check.
- Keep the user's decisions out of the page's paraphrase: link where their words are recorded.

## Before the handoff names a saved script or a new branch

- A script copied out of the scratch folder may still import from it. Run the copy from its new place
  (`grep -nE '/tmp/|scratchpad|sys\.path' <copy>` finds the usual ties) before you call it saved.
- An earlier run may already have made the handoff branch or pull request. Run `git fetch`, then check
  `git branch -a --list '*<branch>'` and `gh pr list --state all --head <branch>` before you make a second one.

## See also

- `parallel-impl-agent-dies-mid-stream-verify-working-tree`: stalled agents reviving beside their
  replacements.

## Also covers

Also covers: session-context-runs-out-mid-brief-measure-first-hand-back-early.

### One session will run out before it finishes its brief

A dispatched session will run out of context before it finishes its brief. What survives is what it
measured and wrote down somewhere else. What it read and understood is lost.

1. **First answer the questions the brief calls unknown or "not measured".** They are usually cheap: one
   search, one read-only query. This is not the best order for the work. It is the safe one.
2. **Send each answer at once**, to the coordinator, an issue or a committed file, with how and when it
   was measured: "the service may already read that API: role X covers it. Read-only check, <time>. No
   new permission needed." "It seems fine" is not an answer.
3. **Do not start the code to have something to show.** Half a change without its author is worth less
   than two checked facts.
4. **When the rest will not fit, stop and say so in three lists:** measured, not measured, not done. Say
   what is in your worktree, or remove it (plain `git worktree remove`, never `--force`) if every commit is
   pushed and `git status --porcelain --ignored` is empty: ignored files are deleted without a warning.
5. **Decline new work before you read it or claim anything.** "I cannot take this, I am out of budget, I
   have touched nothing" is reassigned in minutes. A claimed and abandoned task leaves a worktree, a claim
   and a branch for someone to check. The same answer holds for every later offer, however small.

This is for a hard limit you can see coming. If you are only slow, carry on; if you are blocked, say so
and wait.

Example: a session read code until its budget was gone. With the little that was left it answered the
two open questions in its brief. One answer corrected the brief, the other showed that no new permission
was needed. That was all the next session could use; the hours of reading were lost.
