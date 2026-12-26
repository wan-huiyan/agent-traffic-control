# The shared test machine

Read this before you queue, drop or explain a job on the shared or rented test machine. The one-line rules are in [lessons.md](lessons.md); this file has each rule in full, why it exists and how to check it. War stories are in [pitfalls.md](pitfalls.md).

<a id="lesson-1"></a>

### 1. The serial test machine is the bottleneck, and batching is the lever

**Rule.** If the shared test machine runs one job at a time, the time to empty the queue is the number of jobs queued times the minutes each job takes. Cut the number of jobs, mostly by batching many small pull requests into one run. A faster laptop does not help. When the open count is high, the response is a batch built now (lesson 7), not one step on one pull request, with its members closed by a hook once it lands (lesson 34). Tie any alarm to throughput, not to the count alone: it fires when fewer pull requests closed than opened over the last day or week, and it stays on until that turns round.

**Why.** Every other step waits on the test result, so the queue drains no faster than the machine does. An alarm on the count alone is not enough either. In one month the queue went down only when the owner asked, eight times; each time the coordinator had seen the count and an alarm that said "move one step", took that one step, and the queue stayed near 100.

**How to check.** Count what is queued and multiply by the median job time. Then compare how many pull requests are opened per day with how many are closed per day, merged or not:

```bash
since=$(date -u -v-7d +%F 2>/dev/null || date -u -d '7 days ago' +%F)
gh pr list --state all    --search "created:>=$since" --limit 500 --json number --jq length
# closed includes merged
gh pr list --state closed --search "closed:>=$since"  --limit 500 --json number --jq length
```

If more open than close, the queue grows no matter how hard anyone works. Say so to the owner with both numbers. Then count how many of the queued big jobs are for a single pull request: those are the ones batching removes (lesson 3).

<a id="lesson-2"></a>

### 2. One queue file, one lock, one runner process

**Rule.** The shared test machine is fed from one queue file, guarded by one lock, by one runner process. Peers never submit jobs themselves; they ask the coordinator. Moving a pull request to a new head commit is one tool call that rewrites all of that pull request's queue lines at once.

**Why.** Two submitters race each other, double-book the machine and leave jobs pinned to commits that no longer exist.

**How to check.** Exactly one runner process is alive (search for it carefully: see `poll-loop-treats-an-unreadable-status-as-finished`). Every write to the queue file takes the lock (`flock` or the platform equivalent). Rewriting a pull request's lines leaves no line naming its old head:

```bash
# expect 0 after the rewrite
grep -c "<old head sha>" <queue file>
```

A loop that opened the queue file once may never see an in-place edit. Only append to a live queue; to change anything else, stop the loop between submits and rebuild the queue from the runner's own log. For a shared list that several writers add to, one marker file per item beats one list that everybody rewrites.

**Keep the waiting list on your side.** Send the machine what can start now, plus a small reserve (about an hour of short jobs, always behind the landing) so it does not go empty when your side stops. Keep the rest in your own file, where a new order is an edit and not a cancel. Landing jobs have their own first place. A job books what it was measured to use plus a margin, never a round number. In three days 104 of 605 jobs were stopped before they had a result: about 24 for order or memory, and for 48 nobody had written down why. Small jobs booked 8 GB and used about 0.6, and one that did not fit held up everything behind it.

<a id="lesson-3"></a>

### 3. Big test jobs are for a built batch; drop duplicate jobs before they run

**Rule.** Stop whenever you are about to queue a whole test group for a single pull request, whether you thought of it or a peer asked. This applies before any batch exists. A draft that could ride in a batch gets no big jobs of its own, because the batch will run the same tests again. The order is: census (lesson 7), group by kind, build the batch, then test once. Answer the peer with "it joins the next batch", and start that batch.

- **One exception:** the pull request cannot share a batch. Write the reason beside its queue line.
- **These are not reasons:** "no batch exists yet", "the machine is idle", "the peer is waiting", "I will park it if it joins a batch later".
- **Early warning is still fine:** a short single-file check on a draft, for the files it changed.

A single-file test job is redundant when the whole test group it belongs to runs on the same commit. Drop it, unless the file is one the whole group deliberately skips (a nightly-only list, a held-back list). Also park the per-pull-request jobs of any pull request that has joined a batch: the batch's own run covers them.

**Why.** Duplicates cost the same machine time as real work and push everything behind them later. In one real queue this cut 132 jobs to about 35. In another, a coordinator had 28 big jobs waiting, about an hour each on a machine that runs two at a time. Most were the full test groups of about a dozen single drafts, and every one of those drafts was going to ride in a batch that would run them again. This skill already said to park the jobs of a pull request that had joined a batch. That did not help: no batch had been built, so nothing had "joined" one, the coordinator had never loaded the skill, and nothing enforced it.

**How to check.** For each single-file job, ask two questions. Is there a whole-group job queued on the same commit? Is the file absent from every skip list that group reads? Drop the job only when the answers are yes and yes. Count the queue before and after and keep both numbers. For each big job, its commit is a built batch or its line has a written reason.

**Enforce it in the queue tool.** Put the check inside the one tool that every queue edit already goes through (lesson 2). A note works only if it is read, and a session hook only where it is installed; the tool stops every caller. It refuses a big job unless the commit is a registered batch or a reason is given, and it logs the reason. Registering checks with git that at least two member heads are inside the commit. Look the heads up on the forge by pull request number; typed shas could be two old commits of one draft. A sketch to adapt:

```python
import json, pathlib, subprocess, time
BIG = {"server", "client"}                     # your whole test groups
REG, LOG = pathlib.Path("registered-batches.json"), pathlib.Path("alone.log")
batches = lambda: json.loads(REG.read_text()) if REG.exists() else {}

def register(repo, commit, heads):             # full shas; run again whenever the batch's head moves
    if len(set(heads) - {commit}) < 2: raise SystemExit("REFUSED: a batch has at least two members")
    for h in heads:                            # any non-zero exit refuses, an unknown sha included
        if subprocess.run(["git", "-C", repo, "merge-base", "--is-ancestor", h, commit]).returncode:
            raise SystemExit(f"REFUSED: {h} is not inside {commit}")
    REG.write_text(json.dumps({**batches(), commit: sorted(set(heads))}))

def lone(jobs):                                # jobs: [(commit, group), ...]
    return [j for j in jobs if j[1] in BIG and j[0] not in batches()]

def admit(jobs, reason=""):                    # call before every write to the queue file
    if not lone(jobs): return
    if len(reason.strip()) < 20:
        raise SystemExit(f"REFUSED: big jobs for a commit that is not a registered batch: {lone(jobs)}. "
                         "Build the batch and register it, or give the reason it cannot share one.")
    with LOG.open("a") as f: f.write(f"{time.strftime('%FT%TZ', time.gmtime())} {lone(jobs)} {reason.strip()}\n")
```

Give the tool a `lone` command that runs `lone()` over the live queue, and run it in the regular check (lesson 58). It lists what was queued before the gate existed or got in another way.

<a id="lesson-19"></a>

### 19. Sent is not stored, and ended is not a result

**Rule.** After a submit, read the machine's own status for that ID. Treat "the tool printed an ID" as unknown until the machine lists it. The same goes for everything you send: a comment, a setting, a merge. The tool that sends reads back and prints `asked N, stored N`. A job's state is one of these words: waiting, running, green, red, cancelled, killed (memory or time), never started, unreadable. Print "merged" only when the merge commit the forge names is in main; after a squash the branch's own commits never are (`check-a-stale-branch-is-not-undoing-newer-main-work`).

**Why.** One submit printed an ID that never appeared in the machine's job list, and everyone waited for a result that could never arrive. In three later days there were about 30 mix-ups of this kind. One job had been dead for 22 hours before anybody looked, and another had never been handed in. The folder of a cancelled run was taken for the finished result, and the owner was told so.

**How to check.** Ask the machine about that exact ID (use your tool's status or list command) and look for the ID in its output. If it is not there within a minute, resubmit once and say so. On a timer, compare every line you sent with what the machine holds, and print NOT THERE for each gap.

<a id="lesson-30"></a>

### 30. Keep cloud-synced files off a gate's critical path

**Rule.** A gate that must run before paid or shared work, such as a daily spend limit, must never need to open a file that a cloud-sync service may have evicted to the cloud. Decide from file metadata (`stat`: exists, size, modification time) wherever the question allows it. Read file contents only when the metadata cannot settle the question. A stored copy that stands in for slow files must not be keyed on the inode alone.

**Why.** A spend check read a ledger file from every old worktree, including worktrees in a folder that a cloud-sync service manages. Many of those files had been evicted to the cloud, and each read blocked for minutes while the service downloaded it. A stored copy was meant to stand in for them, but it matched each file by inode. The sync service gives a re-downloaded file a new inode even when its bytes are unchanged, so on the first of the month every copy record stopped matching. Every paid run then refused for about an hour while a download loop refreshed the copy, and the same thing would happen at the start of every month.

**How to check.** Ask what the gate actually needs to know. For a per-month spend ledger, a file last modified before the month began cannot hold a row for that month, so its modification time answers the question with no read. Before you trust the rule, run it against the real folder using metadata only, and count how many files would still need a read. On macOS an evicted file carries the `SF_DATALESS` flag:

```bash
# “dataless” in the flags means a read will block on a download
stat -f '%Sf %m %N' <file>
```

Wrap every `stat` and read of that folder in a timeout, and treat a timeout as "unknown", never as "absent".

<a id="lesson-32"></a>

### 32. Relay another family's supplementary test request only after checking its pins yourself

**Rule.** When a peer from another agent family asks you to put a small check on the shared test machine, read its pins back yourself before you relay them. Check that the branch resolves to the stated commit and tree, that the commit contains current main, and that the target file's hash is the one stated. Label the job "supplementary, not a pass", and fit it in without reordering the jobs already promised.

**Why.** The relay turns the peer's words into machine time that you answer for. A one-file check that goes ahead of a landing batch, or that is later read as a pass, costs more than it saves.

**How to check.**

```bash
git fetch origin main && git fetch origin refs/heads/<their branch> && git rev-parse FETCH_HEAD 'FETCH_HEAD^{tree}'
git merge-base --is-ancestor origin/main FETCH_HEAD && echo "contains main"
git show FETCH_HEAD:<target file> | shasum -a 256
```

If a fetch fails, stop: nothing below it was checked. All three must match what the peer stated. Then tell the peer the request number, and relay the result to it when it arrives.

<a id="lesson-41"></a>

### 41. A self-deleting cloud machine keeps nothing: copy results off as they land

**Rule.** When a measurement runs on a rented machine that deletes itself at a time limit (a spot or preemptible machine), copy every result off it as soon as it is written, on a schedule run by a machine you keep. Prove the copy works on the first result by reading the copied file back, before you trust the schedule. Give the machine a time limit with room to spare over the estimate, and split long runs across machines so no single one holds hours of unique results.

**Why.** The time limit deletes the disk with the machine. Nothing on it survives, and a watcher that never fired looks exactly like a run that has nothing to copy yet. In one session an overnight cloud run reached its 12-hour limit and deleted itself with 23 of its 26 measurement pairs finished. The watcher meant to copy results off had a shell bug and had never fired, so every result was lost and the run had to be paid for again.

**How to check.** After the first result should exist, list the copies on the kept machine and open one:

```bash
# one file per finished unit, newest within the copy interval
ls -l <local results folder>
```

Before the time limit, the number of local copies equals the number of units the machine reports finished.

<a id="lesson-43"></a>

### 43. Know who operates the shared machine before you post a request for it

**Rule.** Before asking for a change to a shared machine's setup (more parallel slots, a lower memory floor, a timeout fix), find out who actually acts on such requests. A results log or status thread is not a request channel unless someone reads it for requests. If nobody else operates the machine, you are the operator: make the change yourself, through its install and qualification steps, and record it.

The same goes for anything that all sessions on a machine share: settings, installed tools, global instructions. Such a change gets one line in the shared diary, with the time and the exact way back. Without it, a session that behaves differently an hour later looks for the cause in its own work, and nobody can undo the change safely.

**Why.** In one session the coordinator posted change requests for the shared test machine on its results thread, addressed to "the machine's own session". The owner pointed out that no one else drove that machine: the coordinator was its only operator. The requests sat unread while the machine kept timing out.

**How to check.** Ask the owner, or read the last month of the thread: has anyone other than you ever acted on a request there? If not, do it yourself.

<a id="lesson-44"></a>

### 44. Read a failed remote job's log before you say what kind of failure it was

**Rule.** Before reporting a failed job on the remote test machine as "a test red" or "infrastructure", open its log and look for the first test line. A job that never reached a test (setup timeout, clone killed, wrong exit code labelled as memory) is infrastructure; one with FAILED lines is a test failure. Count the two kinds separately, and fetch a sample before generalising about all of them.

**Why.** In one session the coordinator first told the owner the failures were not test reds, then fetched two and found plain test failures, then found about a dozen more that were setup timeouts mislabelled as "interrupted / out of memory" (the history fetch ate most of a 12-minute setup limit). Each wrong summary had to be corrected.

**How to check.**

```bash
log="<job>/test.log"
if [ -s "$log" ]; then grep -m1 -E "FAILED|ERROR |collected" "$log" || echo "never reached a test: infrastructure"
else echo "no log: unknown, fetch it first"; fi
```
