# The lesson list: one line each

The rule and its check, one entry per lesson. Numbers never change, so "`control-tower` lesson 24" always means entry 24. Follow the link for the reason, the full check and its commands before you act on a lesson. "Now in" names the place that holds a merged lesson's full text.

## Check that the installed copy is the latest

- **[Lesson 62](installed-copy.md#lesson-62).** A lesson in the repo is not a lesson loaded. Compare the installed plugin's version with the repo's `plugin.json`, refresh and switch on auto-update on every coordinator machine, and name the loaded version in your first status tally. Check: the loaded version equals the repo's `plugin.json` version.

## The shared test machine

- **[Lesson 1](test-machine.md#lesson-1).** On a one-job-at-a-time machine, drain time is jobs times minutes per job: cut jobs by batching, and answer a high open count with a batch built now. Check: opened against closed per day, merged ones included; if fewer close, tell the owner both numbers.
- **[Lesson 2](test-machine.md#lesson-2).** One queue file, one lock, one runner process. Peers ask you and never submit, and every brief says so; moving a pull request to a new head rewrites all its lines in one call. Keep the waiting list on your side and send what can start now. Read another family's request back yourself before you pass it on. Check: no queue line names the old head, and the machine lists no job that you did not queue.
- **[Lesson 3](test-machine.md#lesson-3).** No whole test group for a single pull request: census, group, build the batch, test once. A draft that cannot share one needs its reason beside the queue line; drop duplicate single-file jobs. Enforce it in the queue tool. Check: each big job's commit is a built batch, or its line has a reason.
- **[Lesson 19](test-machine.md#lesson-19).** Sent is not stored, and ended is not a result: read it back and print `asked N, stored N`. Cancelled, never started and unreadable are states of their own. Check: the ID appears in the machine's own list.
- **[Lesson 30](test-machine.md#lesson-30).** A gate that runs before paid or shared work must not need to open a file a cloud-sync service may have evicted: decide from `stat` metadata where you can. A timeout means unknown, never absent. Check: count from metadata alone how many files still need a read.
- **[Lesson 32](test-machine.md#lesson-32).** Another agent family's test request: now in [lesson 2](test-machine.md#lesson-2). Check: branch, commit, tree and file hash match what the peer stated.
- **[Lesson 41](test-machine.md#lesson-41).** A self-deleting rented machine keeps nothing: copy each result off on a schedule run by a machine you keep. Check: open the first copied file before you trust the schedule.
- **[Lesson 43](test-machine.md#lesson-43).** Before posting a change request for a shared machine, check that somebody reads and acts on it. If nobody else operates the machine, you do: make the change and record it. Check: has anyone else acted on a request there lately?
- **[Lesson 44](test-machine.md#lesson-44).** A failed job on another machine: now in [lesson 74](laptop.md#lesson-74). Check: a job that never reached a test line says nothing about the code.

## Building a batch

- **[Lesson 4](batches.md#lesson-4).** Probe every candidate against freshly fetched main: `git merge-tree --write-tree --name-only origin/main <head>` (exit 1 means conflicts). Write main's sha beside the result. Check: every member has a clean probe against the sha you build on.
- **[Lesson 5](batches.md#lesson-5).** Do not batch work that already landed. Check: if merging the pull request into main is clean and gives main's own tree, close it and name where it landed. Ancestry tests miss squash merges.
- **[Lesson 6](batches.md#lesson-6).** Stack batches only one deep, and do stack one while main is held still: give an "on purpose" note an end, 12 hours ahead at most, and the name of the batch being built; no program ends it for you. Keep the next batch's side of a conflict only when main moved by exactly the front batch; otherwise merge normally and test again. Check: the front batch's final head is inside yours, main's tree is its final tree, and yours is unchanged after the merge.
- **[Lesson 23](batches.md#lesson-23).** Merge main in last, before the tests: now step 3 of [lesson 46](batches.md#lesson-46). Check: `git merge-base --is-ancestor origin/main <job commit>`.
- **[Lesson 25](batches.md#lesson-25).** Builders that read a regenerated file: now in [lesson 26](batches.md#lesson-26). Check: grep for the file's name to find them.
- **[Lesson 26](batches.md#lesson-26).** Before a long run, run the tests that hold lists or counts, that read a changed file as text, or that call a changed function, and every builder that reads a regenerated file. Check: search the tests for each changed file and registry name.
- **[Lesson 45](batches.md#lesson-45).** A pull request whose pass a conflict would end: now in [lesson 76](landing.md#lesson-76). Check: `git merge-tree` against main reports a conflict.
- **[Lesson 46](batches.md#lesson-46).** A version is a candidate until members are closed, a reader has said go, main is merged in last and the quick checks are green; then freeze it and start the long tests, with everything the ready flip will demand in the first request. Check: no long job without its `FROZEN` line.
- **[Lesson 67](batches.md#lesson-67).** Look for paths a member cites that only a pull request outside the batch adds. A rule on an unlanded branch is not in force. Check: cited paths minus the paths main will have.
- **[Lesson 68](batches.md#lesson-68).** Rebuild a batch that conflicts with main in dozens of files from its members. Check: `grep -rn PENDING-RECOUNT .` is empty.

## Landing

- **[Lesson 7](landing.md#lesson-7).** Take the census while choosing members: every open pull request is "member" or "out" with a person, place and time. A conflict or the batch's own test pass is not a reason. Refresh it at the flip. Check: census lines equal the open pull request count.
- **[Lesson 8](landing.md#lesson-8).** Have a fresh agent review the merged tree that would land, without the author's conclusions. Check: its report names that sha.
- **[Lesson 18](landing.md#lesson-18).** Straight after each landing: merge main into the next batch, re-point its queue lines, restart the runner, decide which deferred pull requests to refresh. Check: no queue line lacks main.
- **[Lesson 21](landing.md#lesson-21).** With no required checks, auto-merge lands at once. An error when you ask what is required means unknown, not nothing. Check: `gh pr checks <n>` shows at least one row, none pending or failing, before you merge, or a check is required.
- **[Lesson 24](landing.md#lesson-24).** Rebuild a stacked follow-up on main as soon as its base lands, before any test time: keep a backup branch, then `git rebase --onto origin/main <old base head> <follow-up branch>`. Check: trial-merge it with main before queueing.
- **[Lesson 34](landing.md#lesson-34).** After a batch lands, close each member whose head is inside the batch, if the batch tree is what landed, nobody pushed since, and main still holds the work: a landing can have been reverted. Being named in the batch's subject proves nothing. Delete only your own family's branches, and none that an open pull request is based on. Run it from a hook that fails closed. Check: each closed member passed `git merge-base --is-ancestor <member head> <batch head>`.
- **[Lesson 38](landing.md#lesson-38).** While a batch's test run is in flight, land nothing that would conflict with it, and hold other auto-merges as drafts (lesson 75). A shared file alone is no reason to wait. Check: a trial merge of the batch onto main with the candidate landed exits 0.
- **[Lesson 39](landing.md#lesson-39).** A red run on an auto-merge pull request pings nobody: watch for red as well as merge. Turn it back into a draft (`gh pr ready <n> --undo`) before pushing a fix. Check: read `gh pr checks <n>` on every armed pull request each look.
- **[Lesson 40](landing.md#lesson-40).** Checks that the ready flip will demand: now step 6 of [lesson 46](batches.md#lesson-46). Check: read the request body back.
- **[Lesson 42](landing.md#lesson-42).** Before a paid full run, land the fixes for main's known reds and run every leg that run will run on the free machine. Flip only when all are green. Check: `gh run list --branch main` shows no red the run will meet.
- **[Lesson 49](landing.md#lesson-49).** Run text rules, a compile check and a pinned linter as one fast local checker before every push and early in CI. A checker that could not run or scanned nothing says SKIPPED and exits non-zero, never clean. Check: the last line counts rules and files; a planted break shows.
- **[Lesson 65](landing.md#lesson-65).** Merged is not live. A landing is done only when production's reported commit contains it; a skipped or refused deploy is the next step, now. Check: compare main's head with production's reported commit.
- **[Lesson 75](landing.md#lesson-75).** Hold a pull request by making it a draft. A disarm fails while its agent lives. Check: `isDraft` is true.
- **[Lesson 76](landing.md#lesson-76).** Main moved after a pass: a clean merge usually keeps it, a conflict usually ends it. A pull request that conflicts joins a batch still being built, not a run of its own. Check: `git merge-tree` before queueing a run.
- **[Lesson 79](landing.md#lesson-79).** Before a build goes to a person: every main screen, in the release build, with the device's limits, old and large data, and a slow connection, and each photo held against the owner's pick. Check: a table with no empty box.

## CI runs and checks

- **[Lesson 69](ci.md#lesson-69).** Pull requests `BEHIND`, none landing: stop merging, land one at a time, open new ones as drafts. Check: the `BEHIND` count falls.
- **[Lesson 70](ci.md#lesson-70).** A conflicted pull request starts no new run: push the resolution first. Check: the newest run is younger than your push.
- **[Lesson 71](ci.md#lesson-71).** `gh pr checks` exits non-zero for a red that is by design. Check: read the named row.
- **[Lesson 72](ci.md#lesson-72).** Skipping a job on pull requests usually moves its minutes. Check: which other triggers run it?

## The shared laptop

- **[Lesson 9](laptop.md#lesson-9).** Take turns in writing: hold files and an ordered list, then "SLOT OPEN" to the next, and only to a run whose commit exists. A condition that the owner waives gets a stated floor. Never kill another session's run to make room. Check: free memory, load and who holds the slot, before anything heavy.
- **[Lesson 10](laptop.md#lesson-10).** Loops that grant turns: now in [lesson 9](laptop.md#lesson-9). Check: retire one and watch it print WITHDRAWN and stop.
- **[Lesson 11](laptop.md#lesson-11).** Process guards that fire on a search: now in [the poll-loop page](../../poll-loop-treats-an-unreadable-status-as-finished/SKILL.md#a-guard-that-matches-command-lines). Check: `grep` for the watched name.
- **[Lesson 16](laptop.md#lesson-16).** Stop only process IDs you recorded at start. Never `pkill -f` or `killall` by a name or phrase. Check: `pgrep -fl` first; an unrecorded hit is someone else's.
- **[Lesson 20](laptop.md#lesson-20).** Watchers that go silent after a restart: now in [the poll-loop page](../../poll-loop-treats-an-unreadable-status-as-finished/SKILL.md#write-a-waiter-that-wakes). Check: restart a harmless stand-in, then stop it; the watcher reports both.
- **[Lesson 12](laptop.md#lesson-12).** Retired: a saved web-page fragment needs `<meta charset="utf-8">`. Check: `head -c 1024 <page> | grep -i charset`.
- **[Lesson 27](laptop.md#lesson-27).** On every wake, if a slot is idle while work waits, start the next piece yourself; fill the test machine with a built batch, not single drafts. A runner silent for about 2 hours gets asked, and a second runner started. Check: read device runs, reviews and the queue from the machine, not memory.
- **[Lesson 28](laptop.md#lesson-28).** Wait loops left by a finished agent: now in [the poll-loop page](../../poll-loop-treats-an-unreadable-status-as-finished/SKILL.md#leftover-wait-loops). Check: list long-running shells and what each waits for.
- **[Lesson 29](laptop.md#lesson-29).** A resource guard that the owner waived: now in [lesson 9](laptop.md#lesson-9). Check: your readiness note prints the floor it applied.
- **[Lesson 35](laptop.md#lesson-35).** No slot before the commit exists: now in [lesson 9](laptop.md#lesson-9). Check: that commit is on its branch before you say go.
- **[Lesson 47](laptop.md#lesson-47).** Read free disk before every heavy step; an OS update can take tens of gigabytes. Free only rebuildable caches proven idle, and ask the owner before anything else. Check: `df -h`, local snapshots and pending OS updates.
- **[Lesson 63](laptop.md#lesson-63).** At every wake, one digest of every job finished on every machine and channel, red first. A channel it cannot read shows as unknown, never as "nothing finished". Check: the digest names every channel read and the last wake time.
- **[Lesson 74](laptop.md#lesson-74).** A run that was killed is not red, a failed job that never reached a test says nothing about the code, and a process count cannot see memory. Check: a recorded exit status, and the job's own log.
- **[Lesson 77](laptop.md#lesson-77).** Every few hours, name one bottleneck from a window of numbers, with its cause, and act on it. The third time the same one comes up, make it a hook, a queue-tool change or a lesson. Check: the log holds an action newer than the last measurement.
- **[Lesson 80](laptop.md#lesson-80).** Your own guards and helpers use memory too: bound what a guard reads, cap parallel calls, and find the cause of a crash before starting the same helper again. Check: `top`, not `ps`.

## The owner's goals

- **[Lesson 57](owner-goals.md#lesson-57).** Give every ask in a message its own entry in one durable list (what they will see when done, who, next step, check time), and answer each by name in your reply. Check: number the asks and point at the entry for each.
- **[Lesson 58](owner-goals.md#lesson-58).** Check that list every half hour with a script, and re-arm the timer in every new session. Check: plant a late goal, an unlisted pull request and a twice-postponed one; all three are flagged.
- **[Lesson 59](owner-goals.md#lesson-59).** A step is being done, waits on a named person or event with a time to look, or is a question already asked. Your own clock time or budget line is not a reason to wait. Check: "this moves when ___ does ___".
- **[Lesson 60](owner-goals.md#lesson-60).** Search the owner's decisions before every order, question, limit or screen, and the usual folders before you ask for a file again. If a new rule narrows a decision, ask first and build nothing meanwhile. Check: every order names the decision it rests on, or "none found".
- **[Lesson 61](owner-goals.md#lesson-61).** Written, tested, landed, live and on the owner's device are five claims: use the one you checked. A cause or a number names what you opened. Check: beside each claim, name the thing you read.
- **[Lesson 64](owner-goals.md#lesson-64).** Build a new variant or allowance into what makes the output, not only what judges it. Check: run the generator once and count outputs using it.
- **[Lesson 78](owner-goals.md#lesson-78).** A decision is done when it is live, not when it is written down: one row each, with a name and a state. Check: find five of last month's in the product.
- **[Lesson 81](owner-goals.md#lesson-81).** One true place for each kind of fact; print every other list from it. Check: search for one fact and count the places kept by hand.

## Agents and their reports

- **[Lesson 13](agents.md#lesson-13).** Before a fan-out, say model tier, effort, agent count and purpose, and set `model:` on every agent call. Check: every call has `model:`, and the count matches.
- **[Lesson 14](agents.md#lesson-14).** The coordinator ends every turn with one line per workstream and a "Waiting on you" list, taken from the goal list. In other sessions a turn a peer or a timer started ends with one line. Check: every workstream started this session has a line.
- **[Lesson 15](agents.md#lesson-15).** A peer's report is a claim: check the diff, merge state or queue result yourself, and ask for the tool's own output. A missing ref is not "not there": read the build's own. Re-measure your own brief's central claim before sending it. Check: each "done" was read from main, the queue or pasted output.
- **[Lesson 17](agents.md#lesson-17).** Briefs forbid submitting to the shared machine: now in [lesson 2](test-machine.md#lesson-2). Check: compare the machine's job list with the jobs you queued.
- **[Lesson 22](agents.md#lesson-22).** A fix agent sorts every failing test first (intended move, missing date pin, interaction, real parity bug), then fixes. Check: the diff touches no production switch.
- **[Lesson 31](agents.md#lesson-31).** Scratch files under a name of one's own: now in [the rules for briefs](agents.md#rules-for-briefs-and-shared-windows). Check: read any forge edit made from a file back.
- **[Lesson 33](agents.md#lesson-33).** An agent's run that was refused: now in [lesson 48](agents.md#lesson-48). Check: is one of its tasks already waiting for that slot?
- **[Lesson 36](agents.md#lesson-36).** Photos against the owner's pick: now in [lesson 79](landing.md#lesson-79). Check: name the photo and the spot for every no.
- **[Lesson 37](agents.md#lesson-37).** Before a scope cut, list every control on the screens being hidden and where each stays reachable. Check: each hidden control is reachable elsewhere or confirmed unneeded.
- **[Lesson 48](agents.md#lesson-48).** Before taking over an agent's remaining steps or its refused run, confirm it has stopped. Never run side-effecting steps in parallel with it. Check: is its task still running or waiting?
- **[Lesson 50](agents.md#lesson-50).** Hand a long run's first failures to a fix session while it is still running. Check: a session is reading the log and knows who merges.
- **[Lesson 51](agents.md#lesson-51).** When the owner refines an answer, resend the newest to everyone who got the old one and say what it replaces. Check: each peer's latest reply mentions the newest answer.
- **[Lesson 52](agents.md#lesson-52).** Asking the owner for a file again: now in [lesson 60](owner-goals.md#lesson-60). Check: say what a search of the usual folders found.
- **[Lesson 53](agents.md#lesson-53).** Is a change in a build: now in [lesson 15](agents.md#lesson-15). Check: the output names the ref and shows a commit or file line.
- **[Lesson 54](agents.md#lesson-54).** Quote only what the owner typed or tapped, never the wording of your question or option. Check: each quote is in their typed text or tapped answer.
- **[Lesson 55](agents.md#lesson-55).** An approved change to a built artefact goes into the build's sources, never a hand edit of the artefact. Check: rebuild with no hand edits.
- **[Lesson 56](agents.md#lesson-56).** Asking is one step: the question goes on a page or card with a way to copy the answer out, on the owner's list and on the device they use, never only in chat. Read the clock before writing a time, and show when an answer has arrived. Check: open it where they would, and copy an answer.
- **[Lesson 66](agents.md#lesson-66).** A rule in a brief is not enforced, and "the brief says I may" is not a waiver: every guard bypass needs a named yes for that one use, and the guard logs it. Check: every bypass log line names a yes, none names the brief.
- **[Lesson 73](agents.md#lesson-73).** An agent runs long with no result and no error: ask which sentence of your brief stops it. Scope guards to one branch or file. Check: can the condition ever be true?

Also covers: auto-merge-rearms-while-agent-live-kill-then-disarm-verify, batch-member-cites-a-path-only-a-non-member-adds, batch-merge-subject-is-not-evidence-a-member-landed, ci-leg-skipping-moves-minutes-it-does-not-remove-them, conflicted-pr-starts-no-ci-run-push-resolution-first, fan-out-cost-control, gh-pr-checks-exit-code-folds-a-by-design-red-wait-on-the-row, merge-queue-thrash-stop-inflow-and-open-prs-as-drafts, orchestrator-rule-too-strict-stalls-agent-silently, parallel-gate-legs-killed-for-memory-count-cannot-see-ram, stale-batch-rebuild-from-members-not-merge-main, test-pass-tied-to-a-tree-survives-a-clean-main-merge.
