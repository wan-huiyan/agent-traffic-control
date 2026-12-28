---
name: poll-loop-treats-an-unreadable-status-as-finished
listing_tier: name-led
description: |
  Before acting on a watch loop that says a job is done, or when writing one that asks an API or CLI for status.
version: 1.2.0
date: 2026-12-28
author: wan-huiyan
symptom_area: wait
symptom: "A watch loop says a job is done, but the reply was an error line or cut short."
first_step: "Accept only a named final state; treat anything else as unknown."
---
# A Poll Loop Treats an Unreadable Status as Finished

A watch loop asks a remote system "is it done yet?", takes one field out of the reply, and tests that the field is not empty. An error line, an expired login or a cut-off reply is not empty either, so the loop says "finished". That mistake is silent, and it is the reading you act on: you report the work done, cancel a sibling job, delete the inputs or start the next stage. A false "busy" is loud and cheap.

**Before you act on "finished", read each job's state yourself, one at a time.** The loop's line is only a copy. Be most careful when the machine slept, the session was resumed, a login was renewed, the job took far less time than its work needs, or several jobs "finished" in the same moment.

## Read a status

1. **Accept only a named final state.** Never test that a field is not empty.

   ```bash
   case "$state" in
     SUCCEEDED|FAILED|CANCELLED) done=1 ;;
     RUNNING|PENDING|QUEUED)     done=0 ;;
     *)                          done=unknown ;;
   esac
   ```

   `done=1` means that the job has stopped, not that it worked. Delete inputs or start the next stage only on the success state. A completion time counts only if it parses as a date.
2. **Keep UNKNOWN as a third state.** Counted as busy, it hangs the loop for ever; counted as done, it is this mistake. Print the raw reply, count the unknowns in a row, and tell somebody after a few.
3. **Ask for a field by its name:** JSON by key, or one field per call. Positions shift when a field is empty or a column is added. And `cut -d, -f5` hands back the WHOLE line when it holds no comma, whatever field you asked for (`cut -s` prints nothing then, and so does `awk -F, '{print $5}'`).
4. **Look at the client's own exit status first.** If it is not zero, the state is UNKNOWN, whatever was printed: your question failed, not the job. Zero is not enough either, because a client can print an error and exit 0. Some exit statuses fold several results into one, as `gh pr checks` does (`control-tower` [lesson 71](../control-tower/references/ci.md#lesson-71)).
5. **After a gap, throw the first reading away** and read again: after a sleep, a resume, a new login, or a poll that came much later than planned.
6. **Best is a marker that the job itself writes last:** a results file, a row with the run's id. An error line cannot fake one. Pair it with the job's final state: the marker says that there is output, the state says how the run ended.

Time gone by is no evidence: a job that hangs looks like one that works. If the loop watches several jobs, let it report each one on its own line.

**Test the loop with bad replies, not only good ones.** Put the decision into a function that takes the raw text. An error line, an empty reply and a cut-off line give unknown; a running reply gives busy; a final one gives done; a good reply with an empty middle field still gives the right field. Do not edit a loop while it runs: test a copy, and use it at the next start.

One loop took the fifth field for the completion time. The laptop slept, the first reply afterwards was a single word without a comma, and the loop said "finished". The jobs really had finished, so nothing looked wrong, but it would have said the same about a job with hours left.

## Write a waiter that wakes

- **Three ways to wake: success, failure and a time limit.** A waiter that knew only success ran for 11 hours after its work had landed another way.
- **The log can move.** A restarted job often writes to a new file while the watcher goes on reading the old one, and its silence looks like "still running". Log to one fixed file, or re-point the watcher at every restart. Let it match the exit and STOP lines as well as the progress lines.
- **Wait on a process id** (`kill -0 <pid>` in the condition) **or on a marker file** that the job itself writes, never on a search for a name or on a log line that another part of the run may write. Say this in every brief.
- **Try it before you trust it.** Use a harmless stand-in that writes the same lines, or the real runner only when no job or submit is in flight. Restart it, then stop it: the watcher must report both. In `ls -lt <log directory>` the newest file is the one it reads.
- **An agent that only waits for CI or a deploy should not poll.** Brief it to report as soon as its own work is done, and do the wait yourself in one blocking or background command.

## Leftover wait loops

When a helper reports that it has finished, look for loops it left behind. Two kinds never end. One searches for the job by name, and that name stands in the command line of every such loop, so two of them keep each other waiting (on Linux most likely one alone does). The other waits for a line in a log that the job no longer writes. Once nine such loops ran for 20 hours after the test had ended. They cost little, but the helper is shown as "running" all that time.

```bash
# the wait loops of all sessions, with parent and age
ps -axww -o pid,ppid,etime,command | command grep -E 'sh -[a-z]*c' | command grep -E 'pgrep -f|until|while'
# the real job, without wrapper shells and this search
ps -axww -o pid,etime,command | command grep -F '<job script>' | command grep -vE '^ *[0-9]+ +[0-9:-]+ +-?([^ ]*/)?((ba|z|da|k)?sh -[a-z]*c|grep -F)( |$)'
```

A line of the second search that is itself a wait loop, such as `bash -o pipefail -c '...'`, is not the job. If that search prints nothing and no error, and the job is not queued or running on another machine, the loops wait for nothing. An error message is not an empty result: run it again.

Before you stop a loop, be sure of two things: the finished helper started it, and the real job is gone. Then stop it by its process id, never by a name.

## A guard that matches command lines

A guard that looks for words in command lines also fires on a `grep` that names the script, and that has spoiled a real run. Let it log the command line, the parent process id and the start time of every match, or nobody can tell afterwards what it saw. To test it, run `grep <watched name> /dev/null` while it is active. If it fires, narrow the match.

## Three more waits that mislead

- **A job listed as succeeded can have produced nothing.** The out-of-memory killer can take a forked
  worker while the parent records the failure and exits 0, and the platform logs no memory message.
  Read the job's own output. To count the kill, read `oom_kill` in the cgroup `memory.events`
  (v1: `memory.oom_control`) at the start and end of the run.
- **A runner that has gone quiet may be waiting for you.** Before you call it stalled, reread your
  own messages for a promise with a condition ("if X lands, I will send a new commit"), then send
  the correction or "go on the original".
- **A `sed -i` edit does not reach a loop that already holds the queue file open.** Only appending
  does. To reorder, stop the loop and rebuild from the runner's own "submitted" log line, never from
  a line count.

## Also covers

Also covers: scheduled-fallback-check-cites-stale-task-id, waiter-pgrep-matches-its-own-command-line.

### A scheduled check or a peer names a background task from an earlier run

The message was true when it was written. Since then the work may have been fixed and started again
under a new id. The old id can still say "exit 0", about an older version of the code.

1. If your own conversation already shows that id as finished, it is finished. Do not read it again.
2. Find what is running now and whose it is (next section), and which commit it runs on:
   `git -C "<its folder>" rev-parse HEAD`.
3. Answer about what you found: "still running as <new id>; the <old id> you named finished on an
   older commit". If nothing is running, say that. It proves neither "finished" nor "never started".
4. Publish, merge, deploy or delete only on a run of the commit you are about to act on.

An output path that is named after the branch stays the same from run to run, so it proves nothing.

### A process search says "busy" when nothing is running

A wait loop never ends, or a process search says busy when nothing is running. On a shared machine
every shell command of every session runs inside a wrapper shell that carries the whole command text,
so another session that only mentions your words is a match. Print the matches; never trust a count.

```bash
# Linux: pgrep -fa. A line with “/bin/zsh -c” or “/bin/bash -c” is a wrapper
pgrep -fl "<pattern>"
# the folder it runs in tells you whose it is
lsof -a -p <pid> -d cwd -Fn
# when it started. Ids are reused
ps -o lstart=,etime=,command= -p <pid>
```

- Better: note the process id when you start the job (`$!`), and ask about that id and its start time.
- Best: let the job write a last line to a file, and watch the file. It tells "finished" from "died".
- Stop a job by its id, once you have traced it to your own start. Never `pkill -f` on a shared machine.
- On macOS `pgrep` leaves out the shells it was started from, so a loop does not find itself (tested
  on macOS 27.2). `ps | grep`, `pgrep -a`, and most likely `pgrep` on Linux, do find it.
- Run the wait condition once while the job is certainly running. If it does not say "busy", fix it.

More traps: [references/process-search.md](references/process-search.md).
