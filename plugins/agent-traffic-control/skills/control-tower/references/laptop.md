# The shared laptop

Read this before you start, stop or watch anything on a shared laptop, and when you wake. The one-line rules are in [lessons.md](lessons.md); this file has each rule in full, why it exists and how to check it. War stories are in [pitfalls.md](pitfalls.md).

<a id="lesson-9"></a>

### 9. Take turns on the laptop, in writing

**Rule.** On a laptop shared with another agent family, keep hold files that say who has the slot now. Keep a written, ordered list of who goes next. When a session finishes, send a "SLOT OPEN" message to the next one on the list. Before starting anything heavy, check free memory and load, both of them. Never kill another session's run to make room.

**Why.** Load can look fine while memory runs out, and a run killed for memory often leaves no error at all (lesson 74). Without a written order, two sessions both believe it is their turn.

**How to check.**

```bash
# load
uptime
# macOS: free memory percentage
memory_pressure | tail -1
# Linux equivalent
free -m
# who holds the slot, and since when
ls -l <hold file directory>
```

When you lend the machine to a peer through a hold file and a text grant, read [rules for briefs and shared windows](agents.md#rules-for-briefs-and-shared-windows).

<a id="lesson-10"></a>

### 10. Issuer loops grant only on stated conditions, and say WITHDRAWN when retired

**Rule.** A background loop that grants the other family's queued jobs a turn should grant only when stated conditions hold: idle seconds, free memory percentage, free disk. Each issuer checks on every pass whether it has been retired. If it has, it prints WITHDRAWN and exits.

**Why.** A retired issuer that keeps running can grant a slot late, to a session that no longer expects one, while someone else is using the machine.

**How to check.** Retire one issuer on purpose and watch its log. It must print WITHDRAWN and stop within one pass. A loop that keeps polling after retirement is a defect. Also check that the conditions are printed with every grant, so a grant can be explained afterwards.

<a id="lesson-11"></a>

### 11. Process guards must not catch read-only commands

**Rule.** A guard that matches words on a process's command line will also catch read-only commands, such as a `grep` that names the watched script, and that spoils a run. Guards should log the command line, the parent process id and the start time of every match.

**Why.** Without those three fields you cannot tell whether a hit was a real run or a search that happened to mention it.

**How to check.** Run a harmless `grep <watched script name> /dev/null` while the guard is active. If the guard fires, it needs a narrower match. Read the guard's log for the parent process id and start time of the hit. See `poll-loop-treats-an-unreadable-status-as-finished` (process search) for the same trap in wait loops.

<a id="lesson-16"></a>

### 16. Never kill processes by a name pattern

**Rule.** On a shared machine, stop only the process IDs you started. Record the ID when you start something (`$!` in a shell, or the ID your tool prints) and kill that. Never run `pkill -f` or `killall` with a name or a phrase from a command line.

**Why.** A name pattern matches every process that looks alike, including other sessions' work. A subagent stopped its own submit loop with a pattern that also matched the queue runner's submit that was in flight. That job was silently never accepted.

**How to check.** Before any kill, list what the pattern would hit, and compare it with the IDs you recorded:

```bash
# every hit that is not in your recorded list is someone else’s
pgrep -fl "<pattern>"
# the system reuses numbers: kill only if that number is still the command you started
ps -ww -o command= -p <pid you recorded> | grep -F '<command you started>' && kill <pid you recorded>
```

<a id="lesson-20"></a>

### 20. A watcher goes quiet when the process it watches restarts

**Rule.** Have a long-running tool log to one fixed file. If it must log to a new file on each start, re-point the watcher on every restart. Make the watcher's filter match the exit and STOP lines as well as the progress lines. Give every waiter three ways to wake: success, failure, and a time limit.

**Why.** A monitor tailed a background runner's output file. Each restart wrote to a new file, so the monitor saw nothing, and silence looked like "still running". Elsewhere, a waiter that only knew success ran for 11 hours after its work had landed another way.

**How to check.** Use a harmless stand-in that writes the same lines, or the real runner only when no job or submit is in flight. Restart it and confirm the watcher still reports. Then stop it and confirm the watcher reports the stop:

```bash
# the newest file should be the one the watcher reads
ls -lt <log directory> | head -3
```

<a id="lesson-12"></a>

### 12. Local copies of web-page fragments need a charset line

**Rule.** When you save a fragment of a web page and open it locally (`file://`), add `<meta charset="utf-8">` near the top of the copy.

**Why.** Without it the browser may guess the wrong encoding. Dashes and curly quotes then show as garbage characters (mojibake), and the reader thinks the page is broken.

**How to check.**

```bash
head -c 1024 <page.html> | grep -i 'charset="\?utf-8'
```

A `file://` link can also show another worktree's copy rather than main's: see [old content from another checkout](../../deploy-from-stale-worktree-silent-rollback/references/old-content-from-another-checkout.md).

<a id="lesson-27"></a>

### 27. Each time you wake, look for idle capacity and fill it

**Rule.** Every time you wake (a notification, a timer, a message), check whether anything that could be running is idle while work waits. If no device or simulator run is going on the laptop, no front-of-queue review is running, and work is queued, start the next piece yourself: a device test slot, a review of the batch at the front, or the build of the next batch. Do not wait to be asked. Fill an idle test machine by building the next batch, or with short single-file checks, never with the whole test groups of single drafts (lesson 3): a busy machine is not a draining queue. If a peer or remote runner you depend on is the idle one, check what you last promised it before you call it stalled.

**Why.** A coordinator that only reacts to events leaves slots empty between them. In one session the owner had to ask "is this laptop running any test?" while work was queued and nothing was running. In the same session a remote runner sat idle for about 4 hours because the coordinator never sent a go-ahead it had promised.

A remote runner that simply never answers is a second case. If it has posted nothing on the front batch's request after about 2 hours, ask for its status and start the cheap cloud runner on the same batch in parallel; whichever passes first counts. Do not let the front batch sit on a quiet queue while you do other work. Re-check the front batch's mergeability (lesson 38) every time anything else lands.

**How to check.** On each wake, answer three questions from the machine and your own task list, not from memory:

- Is a device or simulator run going? `pgrep -fl "<device test runner>"`, reading each hit (lesson 11).
- Is a review or a batch build running? Read your own list of running agents and background tasks.
- Is anything queued? The census (lesson 7) and the test queue file.

If nothing is running and work is waiting, the next action is yours. Name what you started in the turn's status tally (lesson 14).

<a id="lesson-28"></a>

### 28. When an agent finishes, sweep up its wait loops

**Rule.** When a subagent reports that it has finished, check whether any of its background shell loops are still running. A loop still waiting hours after its agent finished is almost always stuck. Before you stop one, confirm that the finished agent started it and that the real job it waits on is gone. Then stop it by process ID (lesson 16). In briefs, tell agents to wait on a process ID (`kill -0 <pid>` in the loop condition) or on a marker file that the job itself writes, never on a name search or on a log line.

**Why.** Two kinds of loop never end. One searches for the job by name with `pgrep -f`, and the name is also in the command line of every such loop. On macOS `pgrep` leaves out the shells it was started from, so a loop finds only the other loops, and two of them keep each other waiting. On Linux it most likely finds itself as well (`poll-loop-treats-an-unreadable-status-as-finished`). In one session nine such loops ran for 20 hours after the real test had finished. The other waits for a line in a log file that the job no longer writes, because the run was later split into several parts with their own logs. Both kinds hold no resources, but they keep the agent shown as "running", and the owner has to ask whether it is stuck.

**How to check.** List long-running shells and read what each one waits for. Then look for the real job, leaving out plain `sh -c` wrappers and the search itself:

```bash
ps -axww -o pid,ppid,etime,command | command grep -E 'sh -[a-z]*c' | command grep -E 'pgrep -f|until|while'
ps -axww -o pid,etime,command | command grep -F '<job script>' | command grep -vE '^ *[0-9]+ +[0-9:-]+ +-?([^ ]*/)?((ba|z|da|k)?sh -[a-z]*c|grep -F)( |$)'
```

The first command shows every session's loops, with parent and age. The second shows the real job, if there is one; a line that is itself a wait loop, such as `bash -o pipefail -c '...'`, is not the job. If the second command prints nothing and no error, and the job is not still queued or running on another machine, the loops that name it are waiting on nothing. An error message is not an empty result: run the command again.

<a id="lesson-29"></a>

### 29. When the owner waives a resource guard, record it, set a substitute floor and tell the other side

**Rule.** If the owner relaxes a condition that guards turns on the shared laptop (for example "the laptop must be on mains power"), write down their exact words and the time. Replace the condition with a stated floor, for example "battery at least 30%, or mains power", rather than dropping it. Tell the other agent family before its next window opens. Its own scripts may still check the old condition. Ask it to rebuild them as fresh successor jobs with the new entry floor and a runtime stop rule, rather than editing jobs it has already prepared.

**Why.** A dropped condition with no floor lets a long native job drain the battery halfway through. Changing only your own admission check is not enough: in one session the other family's three prepared jobs each re-checked mains power inside their own scripts, at entry and every few seconds during the run. They would have refused on battery however the coordinator admitted them.

**How to check.** Your readiness check prints the floor it applied (for example `battery=88%`) when it reports that the laptop is ready. The note to the other family quotes the owner's words, names the entry floor and the runtime stop rule, and lists the jobs they cover. Before you admit each rebuilt job, check its pinned hashes again.

<a id="lesson-35"></a>

### 35. Take the shared slot only when the run is ready to start

**Rule.** When an agent asks for a shared slot (a device simulator, the one test machine, a native window), its build must already be committed and ready to run. If it still has code to write, it asks after that code is done. Say this in every brief that may need a slot, and when an agent says "I'll write the code first, then run", hand the slot to the next job in the queue meanwhile.

**Why.** A slot is held from the moment the lock file is written. In one session an agent took the device slot and then spent 15 minutes writing a late change before its 90-minute run started. Two other jobs waited behind an idle slot.

**How to check.** Before you send "go", ask the agent for the commit its run will build, and confirm that commit exists on its branch.

<a id="lesson-47"></a>

### 47. Check free disk during a long session, not only at the start: the OS can take tens of gigabytes

**Rule.** Read free disk before every heavy local step (an app archive, a simulator run, a large clone), not only once. When it falls fast and none of your folders grew, check the operating system: a prepared OS update and its local snapshot can hold tens of gigabytes. Free only rebuildable caches you can prove are idle, and ask the owner before anything else.

**Why.** In one session free disk on the shared laptop fell from 69 GiB to 3.5 GiB in 25 minutes during a release build, with no session's folders to blame: an OS update was preparing in the background. A full disk had caused two kernel panics days earlier. The owner chose to clear idle build caches; free space then read 177 GiB as the OS released its hold.

**How to check.**

```bash
df -h <data volume>; tmutil listlocalsnapshots /; pgrep -lf softwareupdate
```

<a id="lesson-63"></a>

### 63. At every wake-up, one digest of every job that finished, on every machine

**Rule.** Each time you wake, list every job that finished since your last wake, red or green, on every machine and channel you use: the shared test machine, a cloud runner, CI, another family's machine, the laptop's own runs and agents' hand-backs. Act on each one, red first, and write down the time you looked, so the next wake starts from there. Build this as one digest script that reads every channel, not as one watcher per channel.

**Why.** A watcher per channel covers only the channel it was built for. In one month a finished result sat unnoticed for hours four times, and each fix covered only the one channel that had just been missed. A watcher that has died also looks just like a quiet channel (lesson 20). [`wake_check.py`](../scripts/wake_check.py) reads GitHub Actions only; the other channels are yours to add.

**How to check.** Run the digest and read its header: it names every channel it read and the time of the last wake. A channel it could not read shows as unknown, never as "nothing finished". Plant one finished job on one channel and see it in the next digest. See lessons 20, 27 and 39.

<a id="lesson-74"></a>

### 74. A test run that was killed is not red, and a process count cannot see memory

**Rule.** A run that simply stops (no traceback, no summary, no exit code, perhaps the notice "stopped because the system is running low on memory") reached no verdict. Do not report it red. See what else is running, rerun it when the machine is free, and quote the recorded exit status. "At most two heavy runs" is a rule about processor time. It reads fine while memory runs out. Test for zero runs, not "under N", and read free memory, inside the same command that starts the run.

**Why.** On a 24 GB laptop one session's run was killed twice while a peer ran its own full set, and the count read 1 throughout. The same tests passed one at a time. The count itself is unreliable: one letter of the pattern's case gave 5, 2 or 7 for the same moment, and a test that starts its own runner counts twice. The percentage misleads too: 43% "free" with about 60 MB really free and swap 89% full. A kill is not always memory either: a run ended with `exit=-15` while four sessions shared the processor. The signal number does not settle it (a time limit can send `-9`), only readings taken at the time do.

**How to check.**

```bash
# read the lines: same parent or same test file = one run
ps -axo pid,ppid,etime,command | grep -iE '[p]ython[0-9.]* -m pytest'
# macOS, take several samples
vm_stat | awk -v p="$(pagesize)" '/Pages (free|inactive)/{gsub(/\./,"",$3); print $1,$2,int($3*p/1048576),"MB"}'; sysctl -n vm.swapusage
# guard and start in one command
legs=$(ps -axww -o command | grep -iE '[p]ython[0-9.]* -m pytest' | grep -vcE '^[^ ]*sh -[a-z]*c '); free=$(vm_stat | awk -v p="$(pagesize)" '/Pages free/{gsub(/\./,"",$3); print int($3*p/1048576)}')
# a new log per run, or an old exit=0 speaks for a killed one
log="leg-$(date +%Y%m%d-%H%M%S).log"
if [ "$legs" -eq 0 ] && [ "$free" -ge 200 ]; then { <the test command>; } >"$log" 2>&1; echo "exit=$?" >>"$log"
else echo "not started: $legs runs, $free MB free"; fi
```

Change the pattern and the 200 MB floor to fit your runner and machine. When swap is nearly full, inactive memory is not free memory. In the log, no `exit=` line means killed or still running, `0` green, `1` failures, and `2` from pytest usually means it could not even collect the tests: a real failure. Do not use a search for "N passed" as the test for a kill: it also misses `1 error in 0.08s` and Node's `pass 1`. If you must read a log: `grep -cE "([0-9]+ (passed|failed|error|errors|skipped)|no tests ran|(pass|fail) [0-9]+)" <log>`. If your tooling writes a receipt, read its refusal first. Run short tests in the foreground.

Do not make room with `pkill -f pytest` (lesson 16) or by deleting a peer's test files or simulator. The rule was written down and four sessions still ran one suite at once five days later, so it is also a hook: [`leg-guard`](../../../hooks/leg-guard/README.md) refuses to start a second heavy run. `DR_LEG_FORCE=1` in the command overrides it. It does not judge memory.

<a id="lesson-77"></a>

### 77. Ask what the bottleneck is, from numbers over a few hours, and act on the answer

**Rule.** Every few hours, look at each place where work can wait, over a window and not at one moment:

- each machine's queue: how many jobs wait, how long the middle one has waited, how long the oldest;
- how full each machine was on average, and why its free places were free;
- landing tests that wait behind trial runs, and the time since the last landing;
- open pull requests, questions waiting for the owner, and test hours lost to red runs.

Give each a target. Name the one furthest above its target, with its cause, and do one thing about it. Write down what you did, not that you saw it. When the same name has come up three times, stop mending it by hand: make it a hook, a change in the queue tool or a lesson, and keep the reminder on until you can point at it.

**Why.** An owner asked whether the machines were fully used. They were not. 64 jobs waited in the laptop's queue, half of them for more than 11 hours, while the test machine used 8 of its 12 places. A warning ("7 of 12 slots busy") had fired an hour earlier and nobody acted on it, because it showed one moment and named no cause. The cause took minutes to find once somebody looked: every small job reserved 8 GB, the middle one used 0.6 GB, and the machine refused to start more.

**How to check.** A script prints one bottleneck and appends it to a log, and the coordinator's timer runs it. Four things it must get right:

- **Free places have a cause.** Nothing queued, memory reserved, your own limits, or quiet on purpose: each needs a different fix. Compare what jobs reserve with the most they ever used before you call a machine full.
- **A source it could not read is printed as UNKNOWN,** never left out and never as fine.
- **The log holds an action newer than the measurement.** If not, the check nags.
- **Count before you name a cause.** The same evening a list of failing test names looked like the main reason for lost test time. Counted as whole runs, it was 5 of 41 red ones.

Lesson 27 fills a slot that is idle now. This one asks why the same slot keeps coming up idle.

<a id="lesson-80"></a>

### 80. Your own guards and helpers use memory too

**Rule.** A guard that runs before tool calls reads a bounded part of any file, or reads it line by line and keeps only what it needs. Measure it with the longest chat you have and with many calls at once. Cap the whole machine in two ways: memory for helpers, builds and tests together, and free disk minus what the next build, clone or copy needs. In every helper's brief, set how many calls may run at once. After a crash or a freeze, find out what started the programs before you start the same helper again.

**Why.** A helper sent 62 requests in one minute. Each one started a guard that read the whole chat file of the parent session (355 MB), about 1 GB each time, and a 24 GB laptop froze. The guard was this repository's own `resume-gate`; from version 2.2.1 it reads line by line, and an installed copy has to be replaced by hand. The same helper had very likely crashed the laptop about an hour before, and had been started again before anybody knew why. A helper runs under its parent's chat, so a short brief does not make it cheap.

**How to check.** `ps` hides memory that has been swapped out. On macOS, `top` shows it:

```bash
top -l 1 -o mem -n 8 -stats pid,ppid,mem,command
pgrep -f '<guard file name>' | wc -l
```
