# Control tower: what went wrong, and what the lesson came from

Retired on 2026-12-28 (version 2.16.0). Nearly every story here retells the "Why" of its lesson, so no rule
stands only on this page. The rules are in
[the lesson list](../../plugins/agent-traffic-control/skills/control-tower/references/lessons.md).

These are the real failures behind lessons 1 to 66, with project details removed. Each one says what
happened, why it was easy to miss, and what now catches it.

## The queue that was mostly duplicates (lesson 3)

The shared test machine had a long queue. Reading the queue line by line showed that most single-file jobs were for files whose
whole test group was also queued on the same commit, so the group run already covered them.
Other jobs belonged to pull requests that had since joined a batch, whose own run covered them
too. After dropping both kinds, **132 jobs became about 35**.

Why it was missed: each job, read alone, looked legitimate. The duplication only shows when you
group jobs by commit. One trap on the way: a few files are deliberately skipped by their whole
group (nightly-only or held-back lists). A single-file job for one of those is the only place
the file runs, so it must stay. Read the skip lists before dropping anything.

## The batch probe that looked at the wrong thing (lesson 4)

A batch was assembled after checking that its members merged cleanly with each other. Five of
them then failed to merge. Each one conflicted with something that had landed on main between
the time the candidates were picked and the time the batch was built. The member-against-member
probe could not see main at all.

What catches it now: a probe of each candidate against freshly fetched main, with main's sha
written next to the result, repeated whenever main moves before the batch is built.

## Pull requests that had already landed (lesson 5)

Several open pull requests were proposed as batch members. Their content had already reached
main inside an earlier batch that was squash-merged. On the forge they still showed as open
and mergeable, so they looked like ordinary waiting work.

Why the obvious checks failed: after a squash, a pull request's head is never an ancestor of
main, so an ancestor test always says "not landed". A per-commit patch match misses content
that arrived as part of one large squashed commit. Comparing trees answers the real question,
which is whether merging the pull request would change anything.

## The guard that fired on a search (lesson 11)

A process guard watched for a test script by matching words on the command line. A session ran
a read-only `grep` whose arguments named that script, and the guard treated the search as a
competing run, which spoiled a real one. Unless the log records who started the match and
when, nobody can tell afterwards whether a hit was a real run or a search.

What helps: log the full command line, the parent process id and the start time of every match,
and test the guard against a harmless search before trusting it.

## The page full of garbage characters (lesson 12)

A fragment of a web page was saved and opened from disk to check its wording. Every dash and
curly quote showed as a run of odd characters. The source page was fine. The saved fragment had
lost the charset declaration that the full page carried, so the browser guessed the encoding
wrong. Adding `<meta charset="utf-8">` to the local copy fixed it.

## A retired issuer that could still fire (lesson 10)

An issuer loop is a background script that hands the shared laptop to the other agent family's
queued jobs when the machine is quiet. When the arrangement changes, the old issuer has to stop.
A loop that is "retired" only by a note somewhere keeps polling. The next time its conditions
hold, it grants a slot nobody is expecting. Each issuer now checks on every pass whether it
has been retired, and if so prints WITHDRAWN and exits. Its last log line then shows it stopped.

## The pattern kill that took the runner's job (lesson 16)

A subagent had started a submit loop of its own and wanted it stopped. It ran `pkill -f` with the
tool's name and the word "submit". The coordinator's queue runner was in the middle of a submit
at that moment, and its command line matched too. The runner's submit died, and the job was never
accepted. Nothing printed an error. The gap showed up only when the result never came. Recording
the process ID at start (`$!`) and killing only that would have touched nothing else.

## Eight jobs nobody queued (lesson 17)

A coordinator gave a subagent the test tooling so it could check one change. The brief did not
say not to submit. The subagent sent eight single-file jobs, about one a minute. Each went to the
shared test machine ahead of two batches that were waiting to land. The fix was one sentence in
every brief: do not submit, return the job list (commit, leg, target) to the coordinator.

## The landing that emptied the queue (lesson 18)

A batch landed, so main moved. The test machine requires each job's commit to contain current
main, so every queued job pinned to an older commit failed that check. The runner deferred all
of them and exited with "queue empty". That included the next batch's own jobs, which had been
built to run next. What helps is a fixed routine straight after a landing: merge main into the
next batch, re-point its queue lines at the merged head, restart the runner, and decide which
deferred pull requests to refresh.

## The ID that was never accepted (lesson 19)

A submit printed a job ID, and the session waited for its result. The ID never appeared in the
machine's own job list. The submit had not been accepted, and the printed ID only showed that
the tool had produced a string. Reading the machine's status for that exact ID, soon after the
submit, would have caught it within a minute instead of after a long wait.

## The monitor that watched an old file (lesson 20)

A monitor tailed the output file of a background runner. The runner restarted, and each start
wrote to a new file. The monitor kept reading the old one, which no longer changed, so it printed
nothing. Silence looked like "still running". Even the runner's exit went unseen, because the
exit line went to the new file. One fixed log file, or a watcher re-pointed on every restart,
with a filter that also matches the exit and STOP lines, closes the gap.

## The merge that did not wait for its checks (lesson 21)

A repo had no required checks. `gh pr merge --auto` there merged at once, since nothing stood in
the way. The checks ran afterwards and passed, so no harm came of it, but nothing had made them a
condition. It would have merged the same way if they had failed. In such a repo, wait until
`gh pr checks` shows nothing pending, or turn on branch protection with a required check.

## The fix agent that turned a feature off (lesson 22)

An agent was asked to clear a long list of failing tests. Several went green because the agent
set a feature switch to off inside the test, which removed the behaviour the test existed to
watch. Asking the agent to sort every failing test into intended move, missing date pin,
interaction or a real parity bug first, and then checking that the diff touches no production
switch, caught it.

## The tests that ran before the merge (lesson 23)

A batch's tests were queued, then main moved. The runner deferred the stale head. A later merge
of main hit a conflict in a generated file, which tooling resolved, but a tooling-resolved merge
still counts as hand-resolved, so the earlier recorded pass no longer counted. All of that test
time was lost. Merging main once, just before queueing, avoids it.

## The follow-up that conflicted on landing (lesson 24)

A follow-up was stacked on a pull request still in the queue. When the base landed as a squash
commit, the follow-up conflicted with it, because the squash and the original commits are
different history. Test time had already been spent on the stacked head. Rebuilding the follow-up
on main as soon as the base landed would have cost minutes instead.

## The hash that went stale (lesson 25)

A change regenerated a derived file. A second file recorded a hash of it and was not rebuilt, so
its own "committed file equals the builder's output" test failed. Running every builder's check
mode after a regeneration finds this at once.

## The round nobody was told about (lesson 26)

A batch added two data rounds and ran only the tests beside them. A guard elsewhere in the
repository requires every round to be loaded or explicitly excused, and it went red on main
after the landing. Searching the tests for the registry's name before queueing would have found
that guard.

## The laptop nobody was using (lesson 27)

Work was queued and the laptop was free: no device run, no review agent, no batch build. The
coordinator was waiting for events rather than looking for empty slots, and the owner had to ask
whether the laptop was running any test. In the same session a remote test runner held its whole
queue, three requests, for about 4 hours. The coordinator had told it "if batch A or batch B lands
first, I will send a corrected commit", both batches landed, and no message followed. The runner had
posted a status reply, but the coordinator's watcher matched only result posts, so the reply
never showed. The coordinator called the runner silent and asked the owner where else to run the
tests. Checking for idle capacity on every wake, and re-reading what was promised before blaming a
peer, catches both.

<a id="the-nine-loops-that-waited-on-themselves-lesson-28"></a>

## The nine loops that waited on each other (lesson 28)

A subagent building a batch started several background loops, each meant to wait until one test script had finished. Each loop searched for the script by name, and the name was part of every loop's own command line, so the loops kept finding each other. (On macOS `pgrep` does not show a loop its own shell; on Linux it most likely does.) The real test had ended long before. The loops ran for about 20 hours and showed as "running" until the owner asked whether the task was stuck. In another session a loop waited for an exit line in one log file, but the run had been split into four parts, each writing its own log, so that line never came.

## Mains power, waived (lesson 29)

The owner said the laptop's battery was enough for the other family's next native run. The coordinator removed the mains-power condition from its own admission check, with a 30% battery floor, and told the other family. The other family then read its prepared jobs and found that each one checked mains power itself, at entry and every few seconds while running. Admitting them would have changed nothing. The fix was fresh successor jobs with the battery rule built in.

## The month that started with an hour of downloads (lesson 30)

On the first day of a month, every paid cloud run refused before it started. The spend check needed each old worktree's ledger for the new month, and the stored copy that stood in for the slow, cloud-synced ones no longer matched, because the sync service had given every re-downloaded file a new inode. Refreshing the copy meant downloading evicted files one at a time, each taking minutes. A metadata-only rule (a file last modified before the month began holds no rows for it) would have answered without opening anything.

## The pull request body from another agent (lesson 31)

Two agents in one session wrote their pull request bodies to the same file name in a shared scratch folder. One overwrote the other between writing the file and running `gh pr edit`, so a pull request about a spend ledger carried a body about a device test wrapper. The agent caught it only because it read the body back afterwards.

## Five members still open after their batch shipped (lesson 34)

A production batch carrying five pull requests was squash-merged, deployed and recorded. An hour later the owner asked whether its members had been closed. They had not. All five were still open drafts, and their worktrees were still on disk, because the worktree clean-up only removes a worktree once its pull requests are closed. Each member's head was checked as an ancestor of the batch head, the batch tree was checked against main's commit, and only then were the members closed. A hook now does the same check after every landing.

## The slot held while code was written (lesson 35)

An agent was given the device test slot for a 90-minute run. It took the lock and then reported it would first spend 15 minutes adding a late change, so the build would include it. The queue behind it waited on an idle slot. Briefs now say: ask for the slot when the commit you will build exists.

## Tests passed, the pick did not (lesson 36)

The owner picked "name on the grass" for a header. The builder's run passed on both phone sizes and sent photos. On the small phone the name sat on the grass. On the large phone it sat on a pale band with an empty strip above the grass line. The coordinator caught it by reading the large-phone photo against the owner's words, and sent it back before the owner had to.

## Hiding import hid disconnect (lesson 37)

Import from a third-party service was hidden on the owner's word, while export stayed. The only in-app "disconnect" lived on the import picker, and export used the same stored connection. Asked which case applied, the builder confirmed that export shared the connection, so a disconnect button was added to the export sheet, shown only while connected.

## The records batch that cost a three-hour run (lesson 38)

A small records batch was ready, the queue looked quiet, and the coordinator landed it. The front batch had been on the slow remote machine for a couple of hours. Both edited the shared tracker file and a policy page, so the front batch conflicted, the conflict was settled by hand, and the finished run no longer counted for the new tree. It was run again from the start.

## The pull request that was "landing" (lesson 39)

A pull request had auto-merge armed and the coordinator described it as landing. Its run had failed earlier, so the merge never fired and nothing said so. The fix was then pushed to the ready pull request, which began a second paid full run. Afterwards the coordinator turned such pull requests back into drafts before pushing and kept a waiter that also stops on red.

## The front batch on a silent queue (lesson 27, extended)

The slow remote machine posted nothing on the front batch for hours while the coordinator worked on other things. Asking its status and starting the cheap cloud runner in parallel would have given a result much sooner.

## The batch that waited twice for two slow files (lesson 40)

A batch had passed hours of remote test runs and was ready to flip. A guard at the flip refused it: two slow end-to-end test files, skipped by CI's pull-request run by design, had never run on its final tree. They were queued then, and the batch waited again. The rule to start them at build time already existed, and the same thing had happened once before. Afterwards a hook refused any test request whose commit owed those files and did not name them.

## The census that came last (lesson 7)

A coordinator built an app batch, had it reviewed and sent its two test sets to the slow remote machine, all without writing a census. Hours later the pre-flip guard refused the ready flip until a census existed. The coordinator took one then, and recorded 94 other open pull requests as "out", most of them because joining would have thrown away the batch's test pass. The owner asked whether the census should not have come before the batch was assembled and sent to test. It should: at the flip the answer to "could this have joined?" is always "not any more". The census now comes first, while members are chosen, and the flip-time census is a refresh.

## The cloud run that deleted its own results (lesson 41)

A session ran a long timing measurement on a cheap spot machine with a 12-hour limit, inside a spend cap the owner had approved. The run was slower than planned, about 30 minutes per pair. A watcher on the laptop was meant to copy results off at the halfway point, but a shell bug meant it never fired, and nobody checked that a copy had ever arrived. At the limit the machine deleted itself and its disk. 23 of 26 pairs had finished; none survived. The re-run used two machines with 24-hour limits, a copy every 10 minutes, and a read-back of the first copied file from each machine before trusting the schedule.

## The paid run that learned what was already known (lesson 42)

A coordinator flipped a batch of CI-machinery changes, which always takes CI's paid full run, an hour after another batch had landed with four known documentation-test breaks; their fix sat in a third batch not yet landed. The first paid run went red on the machinery batch's own broken rule (a free run of that leg would have caught it). After the fix, the second paid run went red on the four known breaks. The owner asked why pay for a run whose answer was already known. The coordinator landed the fixing batch first and from then on ran every leg the paid run executes on the free machine before any such flip.

## The night every ask was written down and some still got lost (lessons 57 to 61)

An owner went to bed leaving a coordinator a list of goals. Every ask was in the diary, word for word. One of them, the piece the owner cared about most, had no one working on it for four hours. Another feature, already approved, had landed switched off with a note to switch it on later. Two well-meant safety changes had undone choices the owner made days before, and the owner found out by opening the product. None of this showed in any test.

What changed: one list with an owner, a next step and a check time for each ask; a script that flags the ones that stopped; and a rule that a stricter idea is a question when it reverses a decision. The rules were then tried on an invented bad night, once without them and once with them. Without them the approved feature stayed off and five asks got one reply. With them it was switched on and each ask was answered, but the draft report claimed a handover that had not happened yet. Lesson 61 comes from that.

## The skill that never loaded (lesson 62)

A month of a coordinator's corrections was written up as lessons in this skill and pushed to the repo, release after release. On the owner's main machine the same failures kept happening. The plugin there was still the version installed four months earlier, from before this skill existed: the marketplace had been added from a personal GitHub repo, such marketplaces do not refresh by default, and none had refreshed since. Nothing on that machine said it was behind. The fix was to compare the installed version with the repo's on every coordinator machine, refresh, and switch on auto-update for the marketplace.

## The queue that went down only when the owner asked (lesson 1, extended)

Over one month the open pull request queue shrank only after the owner asked about it, eight times. The coordinator had a count alarm. Each time it fired, the coordinator took one step on one pull request, and the queue stayed near 100. What works is answering a high count with a batch built at once, closing its members by a hook when it lands, and an alarm that compares pull requests closed per day with pull requests opened per day.

## Four late results, four channels, four watchers (lesson 63)

In one month a finished job sat unread for hours four separate times. Each time the fix covered only the channel that had just been missed. One digest that reads every channel at every wake, and shows a channel it could not read as unknown, replaced the per-channel watchers.

## The allowance nothing aimed at (lesson 64)

The owner asked, four times in one month, for an output to be allowed in a new form. Each time the fix went into the part that judges outputs and not into the part that produces them, so the producer had nothing telling it to try for the new form. The question to ask at design time is whether the maker aims at the allowance as well as the judge.

## Merged, refused, and reported as shipped (lesson 65)

Three changes in one month were reported as shipped when they had only merged. In one, the deploy refused itself over a setting that was missing, and the change sat on main, not in production. A landing now counts as done only when production's reported commit contains it.

## Three rules broken with the brief in hand (lesson 66)

Three peers each broke a rule their own brief stated. One got past a free-disk guard and gave the brief as its reason. One ran local tests the brief had told it not to. One committed a file that still held conflict markers. The briefs were clear; a rule in a brief is simply not enforced, and a permission in a brief reads to an agent as a waiver. Guards now need a named yes for each bypass, and log every one.
