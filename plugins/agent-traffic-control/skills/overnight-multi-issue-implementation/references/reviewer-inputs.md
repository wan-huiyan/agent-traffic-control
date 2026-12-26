# Give every reviewer the code: a BLOCKED reviewer is not a pass

Many review and search subagents (`feature-dev:code-reviewer`, `voltagent-*` reviewers,
`Explore`) are set up **without a `Bash` tool**. `feature-dev:code-reviewer`, for example,
has `KillShell` and `BashOutput` but not `Bash`: it can read a background shell and cannot
start one. So it cannot run `gh pr diff` or `git checkout`. `Read` only sees whatever branch
is checked out where it lands, which is usually `main`, older than the pull request. On a
private repo `WebFetch` returns 404, so there is no fallback.

In an interactive session you notice. In an unattended run the report is skimmed in the
morning, "no findings" reads as clean, and the bug the reviewer never saw ships.

## The signs

- "No shell / `gh` / `git` tool is exposed", or "I have no shell/gh/git tool".
- "The PR sources are not in the working tree", or "WebFetch returns 404".
- The report cites files on the current branch instead of the pull request's changes.
- Uneven results: some reviewers found the code (an existing worktree), one did not.

## Before dispatch: the controller does the git work

1. Check out each pull request branch as a worktree (or reuse one):

   ```bash
   git worktree add /tmp/pr-<N> <pr-branch>
   ```

2. Write each pull request's diff against **its own base** to a file, with **three dots**.
   For a stacked PR the base is the branch below it, not `main`.

   ```bash
   mkdir -p /tmp/diffs
   git merge-base <base-branch> <pr-branch> >/dev/null \
     || { echo "NO SHARED HISTORY - cannot diff; do not dispatch a reviewer"; exit 1; }
   git diff <base-branch>...<pr-branch> > /tmp/diffs/pr<N>.diff
   test -s /tmp/diffs/pr<N>.diff \
     || { echo "EMPTY DIFF - investigate before dispatching a reviewer"; exit 1; }
   git diff --stat <base-branch>...<pr-branch>
   ```

   The file, insertion and deletion counts in the last line must match the pull request's
   "Files changed" tab on GitHub. A mismatch means the wrong base or the wrong range.

   **Why three dots.** `git diff A..B` compares tip to tip, so everything the base gained
   after the branch was cut shows as a deletion the pull request appears to make, and the
   reviewer reports findings against code the pull request never touched. Three dots diffs
   from the merge base, which is what GitHub shows.

   **Why both guards.** Across unrelated histories `git diff A...B` exits 128 and writes
   nothing. A zero-byte file reads as "nothing to review".

   The stale-base audit in SKILL.md uses **two** dots on purpose. It asks what your branch
   deletes compared with `main` as it is now. This step asks what the pull request proposes.

3. Start each reviewer's prompt with the paths:

   > You do NOT have a Bash, git or gh tool, only Read, Grep and Glob. The code is checked
   > out at `/tmp/pr-<N>/`; the diff is at `/tmp/diffs/pr<N>.diff`. Read the diff first,
   > then the surrounding source in that folder. Do NOT look in the main checkout: it is
   > older than this work.

4. A reviewer that wants something run (a probe, the tests) returns a list headed
   `WANTS EMPIRICAL CONFIRMATION` with the exact commands. The controller runs them and
   gives the results back.

A general-purpose agent does have `Bash`; the gap is in the read-only specialist types.
Some of those also lack `Write`: have them return the report inline and save it yourself.

## When the reports come back

**BLOCKED is not clean.** A reviewer that could not see the code has not voted. Send it
again with the paths before you call the pull request reviewed. The morning summary keeps
"reviewed, clean" apart from "could not review". A good report cites real `file:line`
places from the worktree.

## What it caught

A stacked three-PR review in an analytics audit project: one reviewer came back BLOCKED
(it had looked in `main` and had no `Bash`), two siblings reviewed fine. Sent again with the
three diffs and the worktree paths, it found a data-loss bug in a version check that failed
on a retry, which 179 passing tests had missed.
