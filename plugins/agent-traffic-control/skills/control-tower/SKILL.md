---
name: control-tower
listing_tier: short
description: Use when a session is told it is the coordinator of a pull request queue, a shared test machine, a shared laptop and peer agent sessions. Covers batching, duplicate test jobs, the census when a batch is built, turn-taking.
author: Claude Code
version: 1.16.0
date: 2026-12-26
---
# Control tower: running the queue as the coordinator

## When to use

You have been told that you are the coordinator. That usually means you own some or all of:

- the queue of open pull requests, and the order and batches they land in;
- a shared test machine that runs jobs one at a time;
- a laptop that you share with other sessions, possibly from another agent family (for example a Codex coordinator);
- a set of peer sessions that do the hands-on work and report back to you.

Your job is to keep that moving without wasting test time, landing anything unchecked, or leaving the owner guessing. You dispatch the hands-on work; you spend your own effort on the queue.

**Load this skill first, and hand it on.** A handoff to a new coordinator names this skill on its first line, as the first thing to load. If you inherited a handoff that does not name it, add the line now.

Related skills:

- `research-lanes:research-lane-coordinator` (a separate, optional plugin) splits research from the queue.
- `gh-issue-claim-coordination` for claiming work so two peers do not pick up the same thing.
- `pr-conflict-from-mid-flight-merges` for a pull request that went stale while it sat open.
- `stacked-pr-base-branch-deletion-auto-closes-dependent` for reviewing and merging a stack of pull requests.
- `poll-loop-treats-an-unreadable-status-as-finished` for a peer or runner that has gone quiet, and waits that mislead.
- `usage-limit-handoff-one-page-with-paste-in-starters` for handing the whole desk to another account or another agent family.
- `parallel-impl-agent-dies-mid-stream-verify-working-tree` for checking a builder agent's edit to a large shared file.

## The recurring failures: check these every wake-up

There are 81 lessons, too many to reread each time you wake. These are the ones that came back most often in one month of an owner's real corrections to a coordinator (how many times, in brackets). Go through them every time you wake, before anything else. Each names the lesson with the detail.

A second look, at three days with about 25 sessions, found 12 repeated failures. **For 11 of them a rule already existed.** Where a rule has been read and passed over, more words have not helped so far: let a program print the answer or refuse the step.

0. **Is the copy of this skill you loaded the latest?** Once per machine, and after any long gap: the installed version equals the repo's version ([lesson 62](references/installed-copy.md#lesson-62)).
1. **The open pull request queue drains only when the owner nudges (8).** Count open pull requests now (`gh pr list --state open --limit 500 --json number --jq length`). If the count is high, the answer is a batch built now, not one step on one pull request. Compare pull requests closed per day with pull requests opened per day; if fewer close, say both numbers ([lesson 1](references/test-machine.md#lesson-1), [lesson 7](references/landing.md#lesson-7) and [lesson 34](references/landing.md#lesson-34)).
2. **A finished result, red or green, is noticed hours late (4).** List every job that finished since your last wake, on every machine and channel, in one digest, and act on each one, red first ([lesson 63](references/laptop.md#lesson-63)).
3. **Work parked with no named blocker (5).** For each step that is not moving, finish the sentence "this moves when ___ does ___". If the blank is you, do it now. If it is a clock time or a budget line of your own, it is no reason ([lesson 59](references/owner-goals.md#lesson-59)).
4. **A change built only for the thing that judges the output (4).** For each new variant or allowance the owner asked for: does the thing that makes the output aim at it, as well as the thing that checks it ([lesson 64](references/owner-goals.md#lesson-64))?
5. **An answer page with no way to copy the answer out (3).** Does every page you published that asks the owner something carry the shared copy control ([lesson 56](references/agents.md#lesson-56))?
6. **Merged is not live (3).** After every landing: does production run main's head? The landing is done only when it does ([lesson 65](references/landing.md#lesson-65)).
7. **Asking or ordering against what the owner already decided (3, later about 30 in three days).** Before any question or order, search the record of their answers for it ([lesson 52](references/agents.md#lesson-52), [lesson 56](references/agents.md#lesson-56) and [lesson 60](references/owner-goals.md#lesson-60)).
8. **A brief that carries the coordinator's own wrong claim (3).** Did you re-measure the brief's central claim yourself before sending it ([lesson 15](references/agents.md#lesson-15))?
9. **A peer gets past a rule its brief stated (three ways).** Read each guard's bypass log: every bypass names a yes for that one use, and none cites the brief ([lesson 66](references/agents.md#lesson-66)).
10. **The owner is told something that is then taken back (44 in three days).** Does each sentence with a cause or a number name what you opened? If nothing was opened, it says "not checked yet" ([lesson 61](references/owner-goals.md#lesson-61)).

Also on every wake, fill any idle slot ([lesson 27](references/laptop.md#lesson-27)). Every few hours, name the bottleneck from numbers and act on it ([lesson 77](references/laptop.md#lesson-77)).

## The lessons

One entry per lesson: the rule and its check. Numbers never change, so "`control-tower` lesson 24" always means entry 24. Follow the link for the reason, the full check and its commands before you act on a lesson; the war stories are in [references/pitfalls.md](references/pitfalls.md).

### Check that the installed copy is the latest

- **[Lesson 62](references/installed-copy.md#lesson-62).** A lesson in the repo is not a lesson loaded. Compare the installed plugin's version with the repo's `plugin.json`, refresh and switch on auto-update on every coordinator machine, and name the loaded version in your first status tally. Check: the loaded version equals the repo's `plugin.json` version.

### The shared test machine

- **[Lesson 1](references/test-machine.md#lesson-1).** On a one-job-at-a-time machine, drain time is jobs times minutes per job: cut jobs by batching, and answer a high open count with a batch built now. Check: opened against merged and closed per day; if fewer close, tell the owner both numbers.
- **[Lesson 2](references/test-machine.md#lesson-2).** One queue file, one lock, one runner process. Peers ask you and never submit; moving a pull request to a new head rewrites all its lines in one call. Keep the waiting list on your side and send what can start now. Check: no queue line names the old head.
- **[Lesson 3](references/test-machine.md#lesson-3).** No whole test group for a single pull request: census, group, build the batch, test once. A draft that cannot share one needs its reason beside the queue line; drop duplicate single-file jobs. Enforce it in the queue tool. Check: each big job's commit is a built batch, or its line has a reason.
- **[Lesson 19](references/test-machine.md#lesson-19).** Sent is not stored, and ended is not a result: read it back and print `asked N, stored N`. Cancelled, never started and unreadable are states of their own. Check: the ID appears in the machine's own list.
- **[Lesson 30](references/test-machine.md#lesson-30).** A gate that runs before paid or shared work must not need to open a file a cloud-sync service may have evicted: decide from `stat` metadata where you can. A timeout means unknown, never absent. Check: count from metadata alone how many files still need a read.
- **[Lesson 32](references/test-machine.md#lesson-32).** Before relaying another agent family's extra test request, read its branch, commit, tree and file hash back yourself. Label it supplementary, not a pass, and do not reorder promised jobs. Check: branch, commit, tree and file hash match what the peer stated.
- **[Lesson 41](references/test-machine.md#lesson-41).** A self-deleting rented machine keeps nothing: copy each result off on a schedule run by a machine you keep. Check: open the first copied file before you trust the schedule.
- **[Lesson 43](references/test-machine.md#lesson-43).** Before posting a change request for a shared machine, check that somebody reads and acts on it. If nobody else operates the machine, you do: make the change and record it. Check: has anyone else acted on a request there lately?
- **[Lesson 44](references/test-machine.md#lesson-44).** Read a failed remote job's log before calling it a test red or infrastructure. Check: a job that never reached a test line is infrastructure; count the two kinds separately.

### Building a batch

- **[Lesson 4](references/batches.md#lesson-4).** Probe every candidate against freshly fetched main: `git merge-tree --write-tree --name-only origin/main <head>` (exit 1 means conflicts). Write main's sha beside the result. Check: every member has a clean probe against the sha you build on.
- **[Lesson 5](references/batches.md#lesson-5).** Do not batch work that already landed. Check: if merging the pull request into main is clean and gives main's own tree, close it and name where it landed. Ancestry tests miss squash merges.
- **[Lesson 6](references/batches.md#lesson-6).** Stack batches only one deep. Keep the next batch's side of a conflict only when main moved by exactly the front batch; otherwise merge normally and test again. Check: the front batch's final head is inside yours, main's tree is its final tree, and yours is unchanged after the merge.
- **[Lesson 23](references/batches.md#lesson-23).** Merge current main into the batch as the last step before queueing its tests, and run nothing against the older head. Check: `git merge-base --is-ancestor origin/main <job commit>`.
- **[Lesson 25](references/batches.md#lesson-25).** A regenerated file owes every builder that reads it: run each one and its `--check` mode. Check: grep for the file's name to find its readers.
- **[Lesson 26](references/batches.md#lesson-26).** Before a long run, run the tests that hold lists or counts, that read a changed file as text, or that call a changed function. Check: search the tests for each changed file and registry name.
- **[Lesson 45](references/batches.md#lesson-45).** A pull request whose pass a hand-settled conflict would end goes into a batch of the same kind that is about to be tested, not into a run of its own. Check: `git merge-tree` against main reports a conflict.
- **[Lesson 46](references/batches.md#lesson-46).** A version is a candidate until members are closed, a reader has said go and the quick checks are green; then freeze it and start the long tests. Check: no long job without its `FROZEN` line.
- **[Lesson 67](references/batches.md#lesson-67).** Look for paths a member cites that only a pull request outside the batch adds. A rule on an unlanded branch is not in force. Check: cited paths minus the paths main will have.
- **[Lesson 68](references/batches.md#lesson-68).** Rebuild a batch that conflicts with main in dozens of files from its members. Check: `grep -rn PENDING-RECOUNT .` is empty.

### Landing

- **[Lesson 7](references/landing.md#lesson-7).** Take the census while choosing members: every open pull request is "member" or "out" with a person, place and time. A conflict or the batch's own test pass is not a reason. Refresh it at the flip. Check: census lines equal the open pull request count.
- **[Lesson 8](references/landing.md#lesson-8).** Have a fresh agent review the merged tree that would land, without the author's conclusions. Check: its report names that sha.
- **[Lesson 18](references/landing.md#lesson-18).** Straight after each landing: merge main into the next batch, re-point its queue lines, restart the runner, decide which deferred pull requests to refresh. Check: no queue line lacks main.
- **[Lesson 21](references/landing.md#lesson-21).** With no required checks, auto-merge lands at once. Check: `gh pr checks <n>` shows at least one row, none pending or failing, before you merge, or a check is required.
- **[Lesson 24](references/landing.md#lesson-24).** Rebuild a stacked follow-up on main as soon as its base lands, before any test time: keep a backup branch, then `git rebase --onto origin/main <old base head> <follow-up branch>`. Check: trial-merge it with main before queueing.
- **[Lesson 34](references/landing.md#lesson-34).** After a batch lands, close each member whose head is inside the batch, if the batch tree is what landed and nobody pushed since. Being named in the batch's subject proves nothing. Delete only your own family's branches, and none that an open pull request is based on. Run it from a hook that fails closed. Check: each closed member passed `git merge-base --is-ancestor <member head> <batch head>`.
- **[Lesson 38](references/landing.md#lesson-38).** While a batch's test run is in flight, land nothing that touches its files, and hold other auto-merges as drafts (lesson 75). Check: `comm -12` of the two changed-file lists prints nothing.
- **[Lesson 39](references/landing.md#lesson-39).** A red run on an auto-merge pull request pings nobody: watch for red as well as merge. Turn it back into a draft (`gh pr ready <n> --undo`) before pushing a fix. Check: read `gh pr checks <n>` on every armed pull request each look.
- **[Lesson 40](references/landing.md#lesson-40).** When the batch is built, and after every new head, put every check the ready flip will demand into the first test request for that commit. Check: read the request body back.
- **[Lesson 42](references/landing.md#lesson-42).** Before a paid full run, land the fixes for main's known reds and run every leg that run will run on the free machine. Flip only when all are green. Check: `gh run list --branch main` shows no red the run will meet.
- **[Lesson 49](references/landing.md#lesson-49).** Run text rules, a compile check and a pinned linter as one fast local checker before every push and early in CI. A checker that could not run or scanned nothing says SKIPPED and exits non-zero, never clean. Check: the last line counts rules and files; a planted break shows.
- **[Lesson 65](references/landing.md#lesson-65).** Merged is not live. A landing is done only when production's reported commit contains it; a skipped or refused deploy is the next step, now. Check: compare main's head with production's reported commit.
- **[Lesson 75](references/landing.md#lesson-75).** Hold a pull request by making it a draft. A disarm fails while its agent lives. Check: `isDraft` is true.
- **[Lesson 76](references/landing.md#lesson-76).** Main moved after a pass: a clean merge usually keeps it, a conflict usually ends it. Check: `git merge-tree` before queueing a run.
- **[Lesson 79](references/landing.md#lesson-79).** Before a build goes to a person: every main screen, in the release build, with the device's limits, old and large data, and a slow connection. Check: a table with no empty box.

### CI runs and checks

- **[Lesson 69](references/ci.md#lesson-69).** Pull requests `BEHIND`, none landing: stop merging, land one at a time, open new ones as drafts. Check: the `BEHIND` count falls.
- **[Lesson 70](references/ci.md#lesson-70).** A conflicted pull request starts no new run: push the resolution first. Check: the newest run is younger than your push.
- **[Lesson 71](references/ci.md#lesson-71).** `gh pr checks` exits non-zero for a red that is by design. Check: read the named row.
- **[Lesson 72](references/ci.md#lesson-72).** Skipping a job on pull requests usually moves its minutes. Check: which other triggers run it?

### The shared laptop

- **[Lesson 9](references/laptop.md#lesson-9).** Take turns in writing: hold files and an ordered list, then "SLOT OPEN" to the next. Never kill another session's run to make room. Check: free memory, load and who holds the slot, before anything heavy.
- **[Lesson 10](references/laptop.md#lesson-10).** A background loop that grants turns does so only on stated conditions, and prints WITHDRAWN and exits once retired. Check: retire one and watch it stop.
- **[Lesson 11](references/laptop.md#lesson-11).** A process guard must not fire on read-only commands, and logs the command line, parent process id and start time of every match. Check: `grep` for the watched name.
- **[Lesson 16](references/laptop.md#lesson-16).** Stop only process IDs you recorded at start. Never `pkill -f` or `killall` by a name or phrase. Check: `pgrep -fl` first; an unrecorded hit is someone else's.
- **[Lesson 20](references/laptop.md#lesson-20).** A restarted process can leave its watcher silent: log to one fixed file or re-point the watcher. Every waiter wakes on success, failure and a time limit. Check: restart a harmless stand-in, then stop it; the watcher reports both.
- **[Lesson 12](references/laptop.md#lesson-12).** A saved web-page fragment opened from disk needs `<meta charset="utf-8">`, or punctuation turns to garbage. Check: `head -c 1024 <page> | grep -i charset`.
- **[Lesson 27](references/laptop.md#lesson-27).** On every wake, if a slot is idle while work waits, start the next piece yourself; fill the test machine with a built batch, not single drafts. A runner silent for about 2 hours gets asked, and a second runner started. Check: read device runs, reviews and the queue from the machine, not memory.
- **[Lesson 28](references/laptop.md#lesson-28).** When an agent finishes, stop its leftover wait loops by process ID, after checking the real job is gone. Briefs say: wait on a process ID or a marker file, not a name or log line. Check: list long-running shells and what each waits for.
- **[Lesson 29](references/laptop.md#lesson-29).** When the owner waives a resource guard, record their words and the time, set a substitute floor, and tell the other agent family before its next window. Check: your readiness note prints the floor it applied.
- **[Lesson 35](references/laptop.md#lesson-35).** Grant a shared slot only when the commit the run will build exists. Check: that commit exists on its branch before you say go.
- **[Lesson 47](references/laptop.md#lesson-47).** Read free disk before every heavy step; an OS update can take tens of gigabytes. Free only rebuildable caches proven idle, and ask the owner before anything else. Check: `df -h`, local snapshots and pending OS updates.
- **[Lesson 63](references/laptop.md#lesson-63).** At every wake, one digest of every job finished on every machine and channel, red first. A channel it cannot read shows as unknown, never as "nothing finished". Check: the digest names every channel read and the last wake time.
- **[Lesson 74](references/laptop.md#lesson-74).** A run that was killed is not red, and a process count cannot see memory. Check: a recorded exit status.
- **[Lesson 77](references/laptop.md#lesson-77).** Every few hours, name one bottleneck from a window of numbers, with its cause, and act on it. The third time the same one comes up, make it a hook, a queue-tool change or a lesson. Check: the log holds an action newer than the last measurement.
- **[Lesson 80](references/laptop.md#lesson-80).** Your own guards and helpers use memory too: bound what a guard reads, cap parallel calls, and find the cause of a crash before starting the same helper again. Check: `top`, not `ps`.

### The owner's goals

- **[Lesson 57](references/owner-goals.md#lesson-57).** Give every ask in a message its own entry in one durable list (what they will see when done, who, next step, check time), and answer each by name in your reply. Check: number the asks and point at the entry for each.
- **[Lesson 58](references/owner-goals.md#lesson-58).** Check that list every half hour with a script, and re-arm the timer in every new session. Check: plant a late goal, an unlisted pull request and a twice-postponed one; all three are flagged.
- **[Lesson 59](references/owner-goals.md#lesson-59).** A step is being done, waits on a named person or event with a time to look, or is a question already asked. Your own clock time or budget line is not a reason to wait. Check: "this moves when ___ does ___".
- **[Lesson 60](references/owner-goals.md#lesson-60).** Search the owner's decisions before every order, question, limit or screen. If a new rule narrows one, ask first and build nothing meanwhile. Check: every order names the decision it rests on, or "none found".
- **[Lesson 61](references/owner-goals.md#lesson-61).** Written, tested, landed, live and on the owner's device are five claims: use the one you checked. A cause or a number names what you opened. Check: beside each claim, name the thing you read.
- **[Lesson 64](references/owner-goals.md#lesson-64).** Build a new variant or allowance into what makes the output, not only what judges it. Check: run the generator once and count outputs using it.
- **[Lesson 78](references/owner-goals.md#lesson-78).** A decision is done when it is live, not when it is written down: one row each, with a name and a state. Check: find five of last month's in the product.
- **[Lesson 81](references/owner-goals.md#lesson-81).** One true place for each kind of fact; print every other list from it. Check: search for one fact and count the places kept by hand.

### Agents and their reports

- **[Lesson 13](references/agents.md#lesson-13).** Before a fan-out, say model tier, effort, agent count and purpose, and set `model:` on every agent call. Check: every call has `model:`, and the count matches.
- **[Lesson 14](references/agents.md#lesson-14).** The coordinator ends every turn with one line per workstream and a "Waiting on you" list, taken from the goal list. In other sessions a turn a peer or a timer started ends with one line. Check: every workstream started this session has a line.
- **[Lesson 15](references/agents.md#lesson-15).** A peer's report is a claim: check the diff, merge state or queue result yourself, and ask for the tool's own output. Re-measure your own brief's central claim before sending it. Check: each "done" was read from main, the queue or pasted output.
- **[Lesson 17](references/agents.md#lesson-17).** Every brief that involves tests says: do not submit to the shared machine; return the job list (commit, leg, target). Check: compare the machine's job list with the jobs you queued.
- **[Lesson 22](references/agents.md#lesson-22).** A fix agent sorts every failing test first (intended move, missing date pin, interaction, real parity bug), then fixes. Check: the diff touches no production switch.
- **[Lesson 31](references/agents.md#lesson-31).** Every agent writes scratch files under its own name. Check: read any forge edit made from a file back.
- **[Lesson 33](references/agents.md#lesson-33).** When the runner refuses an agent's job, let that agent re-queue it; look at its background tasks before starting anything for it. Check: is one of its tasks already waiting for that slot?
- **[Lesson 36](references/agents.md#lesson-36).** Check every screen-size photo against the owner's exact pick, as a yes or no sentence, before showing it. Check: name the photo and the spot for every no.
- **[Lesson 37](references/agents.md#lesson-37).** Before a scope cut, list every control on the screens being hidden and where each stays reachable. Check: each hidden control is reachable elsewhere or confirmed unneeded.
- **[Lesson 48](references/agents.md#lesson-48).** Before taking over an agent's remaining steps, confirm it has stopped. Never run side-effecting steps in parallel with it. Check: is its task still running or waiting?
- **[Lesson 50](references/agents.md#lesson-50).** Hand a long run's first failures to a fix session while it is still running. Check: a session is reading the log and knows who merges.
- **[Lesson 51](references/agents.md#lesson-51).** When the owner refines an answer, resend the newest to everyone who got the old one and say what it replaces. Check: each peer's latest reply mentions the newest answer.
- **[Lesson 52](references/agents.md#lesson-52).** Before asking the owner to send a file again, search for the original. Check: say what a search of the usual folders found.
- **[Lesson 53](references/agents.md#lesson-53).** To ask whether a change is in a build, check the build's own ref; a missing ref is not "not there". Check: the output names the ref and shows a commit or file line.
- **[Lesson 54](references/agents.md#lesson-54).** Quote only what the owner typed or tapped, never the wording of your question or option. Check: each quote is in their typed text or tapped answer.
- **[Lesson 55](references/agents.md#lesson-55).** An approved change to a built artefact goes into the build's sources, never a hand edit of the artefact. Check: rebuild with no hand edits.
- **[Lesson 56](references/agents.md#lesson-56).** Asking is one step: the question goes on a page or card with a way to copy the answer out, on the owner's list and on the device they use, never only in chat. Read the clock before writing a time, and show when an answer has arrived. Check: open it where they would, and copy an answer.
- **[Lesson 66](references/agents.md#lesson-66).** A rule in a brief is not enforced, and "the brief says I may" is not a waiver: every guard bypass needs a named yes for that one use, and the guard logs it. Check: every bypass log line names a yes, none names the brief.
- **[Lesson 73](references/agents.md#lesson-73).** An agent runs long with no result and no error: ask which sentence of your brief stops it. Scope guards to one branch or file. Check: can the condition ever be true?

Also covers: auto-merge-rearms-while-agent-live-kill-then-disarm-verify, batch-member-cites-a-path-only-a-non-member-adds, batch-merge-subject-is-not-evidence-a-member-landed, ci-leg-skipping-moves-minutes-it-does-not-remove-them, conflicted-pr-starts-no-ci-run-push-resolution-first, fan-out-cost-control, gh-pr-checks-exit-code-folds-a-by-design-red-wait-on-the-row, merge-queue-thrash-stop-inflow-and-open-prs-as-drafts, orchestrator-rule-too-strict-stalls-agent-silently, parallel-gate-legs-killed-for-memory-count-cannot-see-ram, stale-batch-rebuild-from-members-not-merge-main, test-pass-tied-to-a-tree-survives-a-clean-main-merge.
