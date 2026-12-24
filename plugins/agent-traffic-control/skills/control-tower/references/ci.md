# CI runs and checks

Read this when nothing in the queue lands, when a pull request's checks do not add up, or when somebody quotes a CI saving. The one-line rules are in [../SKILL.md](../SKILL.md); this file has each rule in full, why it exists and how to check it.

<a id="lesson-69"></a>

### 69. Nothing lands and nothing is red: stop the inflow, and open pull requests as drafts

**Rule.** When several pull requests sit at `mergeStateStatus: BEHIND` with auto-merge on and none merges, main is moving faster than the slowest required check. Every branch is stale before its own run ends, and auto-merge waits for a state no branch is ever in.

1. Stop merging anything else, including the small safe one. The cause is usually your own landings.
2. Land one, the one whose run finished most recently. Then start the next. Do not update all the branches at once: that buys as many runs as there are branches, all stale.
3. Never run `gh pr update-branch` on a branch whose own run is in progress (lesson 73 has the exact test).
4. From then on, open every pull request as a draft and mark it ready only when it is next to land. Put `--draft` in every brief.

```bash
gh pr create --draft --title "..." --body "..."
gh pr ready <n>                        # only when it is next
gh pr merge <n> --squash --auto        # only where a check is required: without one it merges at once (lesson 21)
```

Drafts save nothing unless the expensive job skips them. The run at the flip also needs `ready_for_review` in the trigger, because it is not one of the default types:

```yaml
on:
  pull_request:
    types: [opened, synchronize, reopened, ready_for_review]
jobs:
  expensive-suite:
    if: github.event.pull_request.draft == false
```

**Why.** In one session six green pull requests sat `BEHIND` all night because the coordinator itself kept landing work. On that repo a draft's run took about 46 seconds and a full run about 16 minutes. Over 8 days, drafts by default would have saved 23 to 48% of CI minutes, because 36% of pull request runs were merges of main with no new code. Those are one repo's figures: measure your own share of runs that carry no new code. If you drain the queue by hand more than once, the draft habit did not stick.

**How to check.**

```bash
gh pr list --limit 500 --json mergeStateStatus --jq 'group_by(.mergeStateStatus)[] | {state: .[0].mergeStateStatus, n: length}'
gh pr list --state merged --limit 5 --json number,mergedAt     # something is landing
gh pr list --limit 500 --json number,isDraft                   # drafts are the normal case
```

`BEHIND` in bulk is this lesson. `DIRTY` is a real conflict: `pr-conflict-from-mid-flight-merges`. Two other causes look the same. A required check whose workflow has a path filter and never started stays pending for ever (`gh pr checks <n>` names it). A stacked pull request is behind its own base, not main. If a draft's run still takes the full time, the condition is not on the job that costs the money.

Once drafts are ready, batch them and test the batch head once (lessons 3 and 7). A member's own pass never counts for the batch, because the batch is a different tree. Push the last edit before the tests run: even a one-line docs fix afterwards ends the pass. Start by asking which open pull requests already have a recorded pass for their exact tree: those can land today.

<a id="lesson-70"></a>

### 70. A conflicted pull request starts no new CI run: push the resolution first

**Rule.** While a pull request conflicts with its base, no new `pull_request` run is created. Waiting, an empty commit and `gh pr update-branch` all do nothing. Ask git whether it conflicts, resolve it, and push the resolution before your local test runs finish. The push is what lets any run start.

**Why.** The run tests an automatic merge of head and base, and that merge cannot be built. The status line then misleads. In `#1234 DRAFT UNKNOWN (git: CONFLICTED vs origin/main abc1234de) gates=failure auto-merge=NOT armed`, only the words from git are a fact. `UNKNOWN` means "not worked out since the base moved", never "no conflict". The red check can be a draft's deliberate red, or a run from before the conflict. So the run list is usually not empty: read the newest run's age, not the count. In one case the only run on the head was a day old. In one case, pushing first gave a finished whole-diff check 14 minutes before the full run could even be started. `mergeStateStatus: BLOCKED` is normal while a run is going.

**How to check.**

```bash
git fetch origin main --quiet
git merge-tree --write-tree origin/main HEAD >/dev/null; echo "exit=$?"    # 0 clean, 1 conflict; an error line or anything else: it did not run
gh api "repos/<owner>/<repo>/actions/runs?head_sha=<full 40-character sha>" --jq '.total_count, .workflow_runs[0].created_at'
git log -1 --format=%cI origin/main     # a newest run older than this is from before main moved
```

A short sha returns 0 runs whatever the truth is. A run can also just be slow to appear (6 minutes 23 seconds once), and an empty commit pushed as a "retrigger" cancelled the real one. So ask again after ten minutes before you conclude anything. When you resolve a shared list file, count its rows on both sides and in the result: it must equal the base plus your own additions. Merge main in rather than rebase when others are already quoting your shas. Afterwards the newest run's `created_at` is later than your push. Send the new head sha to whoever runs the queue, with the checks you have and have not run: they wait for the push, not for your tests.

<a id="lesson-71"></a>

### 71. `gh pr checks` has one exit code for everything: wait on the row you need

**Rule.** A wait loop reads the named check's own row and sets its own exit code. It never trusts the exit code of `gh pr checks`, which is non-zero when any check is red, including one your repo keeps red on purpose (a required summary check that is red on drafts, a placeholder, a job allowed to fail). `0` means every check passed, `8` that some are pending, `1` that something is not passing (`gh pr checks --help`).

**Why.** A background poll came back "failed with exit code 1" on a draft where every job that ran had passed. The one red row was the summary check, red on drafts by design. The next step would have been to hunt a defect that did not exist. `until gh pr checks <n>; do sleep 30; done` waits for ever on such a pull request, and `--watch --fail-fast` stops at once.

**How to check.**

```bash
# rows are tab-separated: name, state, elapsed, link
state() { gh pr checks "$1" 2>/dev/null | awk -F'\t' -v n="$2" '$1==n{print $2}'; }
for _ in $(seq 1 40); do
  s=$(state "$PR" "$CHECK"); [ -n "$s" ] && [ "$s" != "pending" ] && break; sleep 30
done
echo "${s:-no such row}"; [ "$s" = "pass" ]
gh run view <run id> --job <job id> --log | grep -i draft     # is this red the deliberate one? no match: a real failure
```

Keep the list of deliberately red checks beside the waiter and treat every other red as real. Run the waiter on a healthy draft and see it exit 0. `--required` narrows the rows to required checks, and `--json name,state,bucket` gives them as data. Do not make the deliberate red green: a required check that is green when no test ran is how an untested change merges.

<a id="lesson-72"></a>

### 72. Skipping a CI job on pull requests usually moves its minutes

**Rule.** Before you price or approve a path filter, safe list or changed-files gate, find every trigger that still runs the job: merge, push, merge queue, nightly, manual. If the merge run executes what the pull request run skipped, the saving per branch is `(ready runs − 1) × the skipped jobs' minutes`, which is zero for a branch that lands on its first ready run. Ask: does this remove runs, or only move jobs? Batching, staying in draft and cancelling superseded runs remove runs.

**Why.** Priced over six real branches, one filter saved 16 of 270 billed minutes (about 6%). Three of the six saved exactly nothing, and wall-clock time did not change, because the removed jobs ran beside a slower one. In the same repo a change took 3.7 runs on average to land, and one batch of four pull requests saved about 90 billed minutes.

**How to check.**

```bash
grep -n "^on:" -A 20 .github/workflows/<workflow>.yml
grep -rnE "complement|exempt|backstop|schedule:" .github/
```

The proposal names its sample, says "billed minutes" or "wall clock" beside every figure, counts ready runs from the API, and says how many branches save nothing. GitHub rounds each job up to a whole minute, so joining two tiny jobs is one of the few job-level savings that is real. If a filter leaves the merge or nightly run as a job's only home, losing that run stops the job everywhere, silently. A filter can still be worth it for queue pressure or faster feedback: book it as that, not as money.
