# Landing

Read this before you merge anything, and straight after each landing. The one-line rules are in [lessons.md](lessons.md); this file has each rule in full, why it exists and how to check it.

**Just before you mark a pull request ready or merge it,** run [landing_check.py](../../check-a-stale-branch-is-not-undoing-newer-main-work/SKILL.md#before-a-branch-merges) on it: it names landed work that this one would undo. Read every warning, and do not land on exit status 1 or 4.

<a id="lesson-7"></a>

### 7. Take the census when you build a batch, and refresh it at the flip

**Rule.** List every open pull request while you are choosing a batch's members, before its review and before its first test request. Record each one as "member" or "out: <reason>". "It conflicts" is not a reason. Name who resolves the conflict, where, and by when. Then review and test. At the ready flip, take the census again: it is a refresh, and it should find nothing new.

**Why.** Without a written census, pull requests quietly fall out of every batch and sit for days. A reason with no owner is a reason nobody acts on. A census taken only at the flip comes too late to change anything: by then the batch has its review and a multi-hour test pass, so "joining would throw that pass away" becomes the reason for leaving every other pull request out. That reason is circular. In one session a batch was built, reviewed and tested with no census on record. The guard at the flip forced one, and 94 pull requests were left out, some of them finished work that could have ridden along. The owner asked why the census had not come first.

**How to check.** Before the first test request for a new batch, a census file for that batch exists and is younger than the batch's head. The census has one line per open pull request:

```bash
# must equal the census line count
gh pr list --state open --limit 500 --json number --jq length
```

Every "out" line names a person or session, a place (branch or worktree) and a time. No "out" line gives the batch's own test pass as its reason. Step 6 of lesson 46 is the same idea for the checks the flip will demand.

<a id="lesson-8"></a>

### 8. A front-of-queue review by a fresh agent, on the tree that would land

**Rule.** Once a pull request or batch is next to land, send a fresh agent to review it on the merged tree that would actually land. Give it the diff and the brief, not the author's conclusions.

**Why.** An agent given the author's conclusions tends to agree with them. A review of an earlier tree does not cover what main has added since.

**How to check.** Give the reviewer the merged commit's sha and confirm its report names that sha. Ask it to check whether the change ships a fresh instance of the defect it repairs. If its fixes touch only the pull request body, the tree is unchanged and so is the receipt. Confirm it:

```bash
# same value before and after the review’s fixes
git rev-parse 'HEAD^{tree}'
```

<a id="lesson-18"></a>

### 18. Landing a batch moves main, and that can empty the queue

**Rule.** Straight after each landing, do four things for the next batch. Merge main into it with the tree-preserving merge from lesson 6. Re-point its queue lines at the merged head. Restart the queue runner. Then decide which deferred pull requests to refresh. A batch further back that is already frozen gets main once, when it is next to land (lesson 76). Until then take its waiting jobs out of the queue: the machine would refuse them.

**Why.** The test machine requires every job's commit to contain current main. After a landing, each queued job pinned to an older commit fails that check. The runner defers them all and exits with "queue empty", and that includes the next batch's own jobs.

**How to check.** After the landing, read the runner's last lines. If it says "queue empty", count the deferred jobs. Then confirm no queue line still names a commit that lacks main:

```bash
# with an old origin/main every job looks current. If this fails, stop
git fetch origin main
git merge-base --is-ancestor origin/main <job commit> || echo "stale: <job commit>"
```

<a id="lesson-21"></a>

### 21. A repo with no required checks merges before its checks finish

**Rule.** In a repo with no required checks, `gh pr merge --auto` merges at once, because nothing is required. So wait until `gh pr checks <n>` lists the checks and none is pending or failing. Or turn on branch protection with a required check, so the wait is enforced ([how](../../solo-repo-branch-protection-stable-gate-and-self-merge/SKILL.md)).

**How to check.**

```bash
# at least one line, none pending, none fail. No lines means no check has started
gh pr checks <n>
# required by branch protection, readable without admin rights
gh api repos/<owner>/<repo>/branches/main --jq '.protection.required_status_checks.contexts'
# required by a ruleset
gh api repos/<owner>/<repo>/rules/branches/main --jq '.[] | select(.type=="required_status_checks") | .parameters.required_status_checks[].context'
```

Nothing is required only when both commands succeed and neither names a check. An error means unknown: `branches/main/protection` answers 404 to anyone without admin rights, even when `main` is protected.

A check your repo keeps red on drafts is no exception: while it is red, no test suite has run on this code. Do not merge past it.

<a id="lesson-24"></a>

### 24. Rebuild a stacked follow-up on main as soon as its base lands

**Rule.** A follow-up stacked on a pull request conflicts the moment that base is squash-merged: the squash and the base's own commits are different history, so git sees the same lines changed twice. Rebuild the follow-up on main straight after the base lands, before any test time goes into it.

**How to check.** Probe the follow-up against current main before you queue anything. If it conflicts, re-apply only its own commits onto main. The rebase rewrites the branch, so run it in that branch's own worktree and only if the branch is yours:

```bash
git fetch origin
git merge-tree --write-tree --name-only origin/main <follow-up head>; echo "exit=$?"
# only on exit=1. It stops if another branch is checked out, the tree is dirty, your copy differs from the forge’s, or the old base head is not in the branch
b=<follow-up branch>; old=<old base head>; bk="backup/$b-$(date +%Y%m%d-%H%M%S)"
# the rebase carries over only the follow-up’s own commits
[ "$(git branch --show-current)" = "$b" ] && [ -z "$(git status --porcelain)" ] && [ "$(git rev-parse "$b")" = "$(git rev-parse "origin/$b")" ] \
  && git merge-base --is-ancestor "$old" "$b" && git branch "$bk" "$b" && echo "backup: $bk" \
  && git rebase --onto origin/main "$old" "$b" \
  && git range-diff "$old..$bk" "origin/main..$b"
```

If the rebase stops on a conflict, settle it, run `git rebase --continue`, and then the `git range-diff` line with the backup name it printed. Read its output: no commit may be missing. Only then push, which is refused if anyone pushed since the backup:

```bash
b=<follow-up branch>; bk=<backup name printed above>; git push --force-with-lease="${b}:$bk" origin "$b"
```

See `stacked-pr-base-branch-deletion-auto-closes-dependent` for reviewing the stack while it is still stacked, and `pr-conflict-from-mid-flight-merges` for working out which commits are already on main under a different sha.

<a id="lesson-34"></a>

### 34. After a batch lands, close its members, and let a hook do it

**Rule.** When a batch pull request is squash-merged, close every member pull request it carried, in the same sitting. Close a member only after checking that its current head is inside the batch's final head, that the batch's tree is exactly the commit that landed on main, that nobody pushed to the member after the batch merged, and that main still holds the work: a landing can be reverted, or a later commit in the batch can have dropped it. Delete the member's branch only if your own agent family owns it and `gh pr list --base <branch>` shows no open pull request based on it. Because people forget this step, run it from a hook: after any merge or landing command, and at session start, sweep recently merged batches and close the members that pass all four checks. The hook never blocks, fails closed, and logs one line per decision.

**Why.** A squash merge puts the batch's content on main, but none of the members' own commits reach main, so the forge leaves every member open (often as a draft). The queue then shows pull requests that are already live in production. A worktree clean-up that removes worktrees only once all their pull requests are merged or closed never removes the members' worktrees either. In one session five members of a production batch sat open after its deploy until the owner asked whether they had been cleaned up.

**How to check.** For each member:

```bash
# objects only. The head itself is read from the forge
git fetch origin && git fetch origin refs/pull/<member>/head
# its head now, so a push after the merge counts
head=$(gh pr view <member> --json headRefOid --jq .headRefOid)
git merge-base --is-ancestor "$head" <batch head> \
  && git diff --quiet '<batch head>^{tree}' '<squash commit>^{tree}' \
  && git merge-base --is-ancestor <squash commit> origin/main \
  && [ "$(git merge-tree --write-tree origin/main "$head")" = "$(git rev-parse 'origin/main^{tree}')" ] \
  && gh pr close <member> --comment "Landed inside batch #<batch>, squash commit <sha> on main." \
  || echo "left open: #<member>"
```

If it says "left open", find out which check failed and say why: that work may not have landed. The last check merges the member into main on trial, and after a squash merge the result must be main itself. It also fails when main has changed the same lines since, or lines next to them, so right after the landing it says most. Later, compare the files as below.

**When the batch branch is gone, or somebody else built it,** compare content. The batch's subject lists what was put in when it was built, and a member that kept committing afterwards is still named. "All its commits are older than the merge" proves nothing, and after a squash neither does a failed ancestry test. In one case a named member still had 261 added and 257 removed lines that never landed.

```bash
m=<member head>; git fetch origin; B=$(git merge-base origin/main "$m") || echo "COULD NOT CHECK $m"
git diff --no-renames --name-only -z "$B" "$m" | while IFS= read -r -d '' f; do
  [ "$(git rev-parse -q --verify "${m}:$f")" = "$(git rev-parse -q --verify "origin/main:$f")" ] && echo "SAME      $f" || echo "DIFFERENT $f"
done
git show origin/main:<shared list file> | grep -c '<the member's own row id>'
```

No lines at all means the check did not run. One difference is expected: the file every member appends to (tracker, changelog, index). Look for the member's own rows there instead. Work out which file that is from this batch, not from memory. Any other `DIFFERENT` file: read its diff before you close anything, because later work on main can also explain it. If work is stranded, rebase the member on main and land it alone. Run the check once on a member you know landed, so you have seen it say yes. To prevent it, freeze members before the batch is built, or write each member's head sha in the batch's description.

<a id="38-land-nothing-while-another-batchs-test-run-is-in-flight"></a>
<a id="lesson-38"></a>

### 38. Land nothing that conflicts with a batch whose test run is in flight

**Rule.** While any batch has a test run in flight on the shared machine, land nothing that would give that batch a merge conflict. A shared file alone is no reason to wait: when two branches change different parts of it, git merges them cleanly and the pass usually survives (lesson 76). A file where every batch adds lines at the same place (a tracker, a changelog) usually does conflict. Work that conflicts either waits its turn or is folded into the batch before its run starts. Before each landing, trial-merge the candidate against main, and then every in-flight batch against the result. An armed auto-merge on another pull request is also a landing: hold it while a front batch runs, as a draft (lesson 75). Enforce the rule with a pre-tool hook that keeps a registry of in-flight runs (a run is registered automatically when it is requested, and removed when its result is read) and blocks merge commands that would conflict with one. The hook's only way past is a skip that needs a written reason.

**Why.** A pass recorded for one tree carries across a clean merge of main, but a conflict settled by hand ends that chain, and the pass no longer counts. In one session the coordinator landed a small records batch while the front batch had a 2-3 hour run on the slow remote machine. Both touched the same shared tracker file and a policy page, so the front batch hit merge conflicts, had them settled by hand, and its run was wasted and had to be redone.

**How to check.** For each candidate, before you merge:

```bash
git fetch origin
for h in <candidate head> <in-flight batch head>; do git cat-file -e "$h^{commit}" || echo "COULD NOT CHECK: no commit $h"; done
git merge-tree --write-tree --name-only origin/main <candidate head>; echo "exit=$?"
# main as it would be with the candidate landed, then the batch merged onto that
t=$(git merge-tree --write-tree origin/main <candidate head>) && c=$(git commit-tree "$t" -p origin/main -m probe) \
  && git merge-tree --write-tree --name-only "$c" <in-flight batch head>; echo "batch exit=$?"
# armed auto-merges to hold
gh pr list --state open --limit 500 --json number,autoMergeRequest --jq '.[] | select(.autoMergeRequest != null) | .number'
```

The candidate waits unless both exits are 0; so it does on "COULD NOT CHECK". Lesson 76 says when a pass survives a merge of main.

<a id="lesson-39"></a>

### 39. A failed run on a pull request with auto-merge armed goes unnoticed

**Rule.** After arming auto-merge, keep a waiter that stops and reports on a red check as well as on a merge, or read the run's conclusion every time you look at the queue. Before you push a fix to a ready pull request, turn it back into a draft, so the fix does not start another paid full run. Check the fix on the free machine first, then mark it ready once.

**Why.** Auto-merge only fires on green. When a run fails, it never fires, nothing pings anyone, and the pull request just sits there. In one session the coordinator believed a pull request was "landing" while its run had failed long before. A push to a ready pull request also starts a new full run, so each fix pushed straight to it was paid for.

**How to check.**

```bash
# a red or cancelled line on an auto-merge-armed pull request needs action now
gh pr checks <n>
gh pr view <n> --json isDraft,autoMergeRequest,statusCheckRollup --jq '{isDraft,armed:(.autoMergeRequest!=null),conclusions:[.statusCheckRollup[].conclusion]}'
# before pushing the fix
gh pr ready <n> --undo
```

<a id="lesson-40"></a>

### 40. Schedule the flip-time checks when the batch is built, not at the flip

Now step 6 of [lesson 46](batches.md#lesson-46): the first test request for a commit names every check that the ready flip will demand.

<a id="lesson-42"></a>

### 42. Before a paid full run, clear main's known reds and run every leg on the free machine

**Rule.** Some changes, such as one to the gating machinery, take CI's paid full run, which runs every test leg. Do two things before the flip that starts it. First, look for reds on main that this run will meet: from a batch that just landed, or from the latest scheduled run. Land their fix first, then merge main into yours. Second, run every leg that the paid run will run, not only the legs your change normally owes, on the free test machine, on the exact head. Flip only when all of them are green. The paid run then only confirms.

**Why.** One batch paid for two full runs. The first failed on a rule the batch itself broke, which a free run of that leg would have shown. The second failed on four breaks that main already had, and their fix was waiting in another batch.

**How to check.** Before the flip:

```bash
# any red on main the full run will meet?
gh run list --workflow <ci workflow> --branch main --limit 3 --json conclusion,event,createdAt
```

<a id="lesson-49"></a>

### 49. Catch rule breaks with a fast local lint before any test run, and never let a lint that did not run say "clean"

**Rule.** Many tests only read files as text and assert a phrase, a list, a pin or a count. Run those rules, a compile check and a pinned linter for misspelt names as one fast checker before every push, and as an early step in CI so they still block. It ends with one of three lines: clean, with how many rules and files it scanned, at least one file for each rule; N findings; or SKIPPED, with the reason and a non-zero exit. A missing tool, a wrong interpreter, a placeholder base revision or zero files scanned is SKIPPED, never clean. Docs call the script and never copy its logic. Move a test into the checker only after you planted its defect and watched the new rule go red.

**Why.** In one busy month 30 of 56 failed CI runs failed only on text rules or a misspelt name, each to be found in seconds. And one checker had scanned zero files on every install for weeks, and said "clean" every time.

**How to check.** Read its last line: it names the rules and the files. Then break one rule on purpose in a scratch copy, and the line turns to a finding.

<a id="lesson-65"></a>

### 65. Merged is not live: a landing is done when production runs it

**Rule.** After every landing, compare main's head with what production actually runs, and call the landing done only when they match (lesson 61: "landed" and "live" are different claims). A deploy that did not start, or started and refused itself, is the next step, now.

**Why.** Three times in one month a change was reported as shipped when it had only merged. Once the deploy refused itself over a setting that was missing, and the change sat merged and not live.

**How to check.**

```bash
git fetch origin && git rev-parse origin/main
# then read the commit production reports: a version endpoint, or the deploy tool’s current revision
```

Production's commit must be main's head or contain the change. A deploy log that says "skipped" or "refused" is a failure, not a success. If the deploy run was `skipped`, a label or path filter stopped it: see [merged but not deployed](../../deploy-from-stale-worktree-silent-rollback/references/merged-but-not-deployed.md). Before you deploy, let [its guard](../../deploy-from-stale-worktree-silent-rollback/SKILL.md) compare the folder with main and with what is live.

<a id="lesson-75"></a>

### 75. To hold a pull request, make it a draft

**Rule.** Switching auto-merge off does not hold a pull request while the agent that opened it is alive. Arming is a step in that agent's brief, so it arms it again within minutes. Convert it to a draft: GitHub refuses to merge a draft (`Pull Request is still a draft`), whichever agent you missed. If it must stay ready for review, the order is: stop the agent and confirm it stopped, disarm, read the state back, then read it again at least five minutes later. The same goes for any state an agent sets (a label, an assignee): stop the setter first.

**Why.** One pull request was disarmed twice in one run and merged both times. The second try failed like the first, because timing was never the cause. A draft is not proof against an agent told to mark pull requests ready, so stop that agent too.

**How to check.**

```bash
# the hold
gh pr ready <n> --undo
# isDraft true
gh pr view <n> --json state,isDraft,autoMergeRequest,mergedAt
# the weaker form, after the agent has stopped. autoMergeRequest must then read null
gh pr merge <n> --disable-auto
gh pr list --limit 500 --json number,isDraft,autoMergeRequest --jq '.[] | select(.autoMergeRequest != null and .isDraft == false) | .number'
```

A held list says what enforces each line: "draft", "disarmed, agent stopped 14:02, read again 14:11", or "announced only: anything may merge this". Do not hold by deleting the branch: that closes the pull request. If it happened, restore the branch from the forge's own copy (`git fetch origin refs/pull/<n>/head && git push origin FETCH_HEAD:refs/heads/<branch name>`) and reopen it. A clean-up that deletes branches must first see that the pull request merged, or it closes your held drafts.

<a id="lesson-76"></a>

### 76. Main moved after a pass: probe the merge before you queue another run

**Rule.** Where a recorded pass (a receipt) can stand in for a run, a merge of main that git made by itself usually keeps the pass, and a merge with a conflict ends it, even when a tool resolved the conflict correctly: the check sees only that git did not. The one exception is lesson 6: the merged tree is byte-identical to the tree that passed. Probe first and queue a new run only on a conflict, once, after main has stopped moving for this batch. When several batches wait, land the one with the longest test run first, keep shared tracker and generated files out of the later ones, and probe every waiting batch after each landing.

**A pull request on its own that conflicts is not tested again alone (was lesson 45).** Put it into a batch of the same kind whose member list is still open (lesson 46), so that the batch's one run covers it.

**How to check.**

```bash
git fetch origin
# 0 clean. 1 conflicts, files listed
git merge-tree --write-tree --name-only origin/main <branch>; echo "exit=$?"
# only on exit=0, in the branch’s own worktree with nothing uncommitted
b=<branch>; expected=$(git merge-tree --write-tree origin/main "$b") \
  && [ "$(git branch --show-current)" = "$b" ] && [ -z "$(git status --porcelain)" ] \
  && git merge --no-edit origin/main && [ "$(git rev-parse 'HEAD^{tree}')" = "$expected" ] && echo "git's own merge"
```

Do not edit, amend or squash that merge commit. Then read what your CI's own receipt check says: it decides, not this note. If a run is needed, write the conflicting file names in the pull request. Lesson 6 covers the stacked batch, and lesson 46 the merge before queueing.

<a id="lesson-79"></a>

### 79. Test a build the way the person's device runs it, on every main screen

**Rule.** Before a build goes to a person, fill in a table: the main screens down the side, the conditions across the top. The conditions are the release build, the device's own memory limits, old and large made-up data, a slow connection, and the last faults that person reported. An empty box stops the build.

**Hold each picture against what the owner picked (was lesson 36).** Write their choice as one sentence ("the name sits on the grass"). Before you pass photos on, answer yes or no to it for each one, on every screen size. For a no, name the photo and the spot, and send it back. Green tests do not show this: they check that things render and fit. Once the name sat on the grass on the small phone, and on a pale band above it on the large one.

**Why.** A simulator is not the device: on an iPhone the main thread gets about 1 MB of stack, in the simulator 8 MB. One build had passed its release and memory tests, for the start and one other screen. Nobody had opened a third screen that way with one long recorded item in it. It crashed on the owner's phone, and the repair took about four hours. One screen that passed says nothing about the next.

**How to check.** The release note links the table, and each box names a run on exactly that build.
