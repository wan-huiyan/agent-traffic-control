# Fixing, recovering and auditing

Read this when a check found a problem, when the bad merge has already landed, or when you may be the one whose work was lost. The short version is in [../SKILL.md](../SKILL.md).

## Steps 4 to 7

### Step 4 — Fix before merging

- **Deleted files:** restore the paths, not by merging main in (main is usually already an
  ancestor, so that is a no-op):

  ```sh
  # commit your own edits first: this overwrites the files on disk
  git checkout origin/main -- <each deleted path>
  # or: branch from origin/main and re-apply only your own edits
  ```

- **Shared ledger: rebuild, never merge-and-resolve.** Two sides inserting at the head of one array
  give interleaved hunks that are easy to get subtly wrong. Take main's file and replay your own
  edits onto it; this is additive by construction:

  ```sh
  # commit your own edits first: this overwrites the file on disk
  git fetch origin main -q && git checkout origin/main -- docs/site/assets/data.js
  python3 scripts/apply_my_rows.py                  # re-run YOUR splicing script
  node docs/site/tools/validate_data.mjs
  ```

  Script your ledger edits in the first place, so they can be re-run against a newer base. If the
  ledger is hand-formatted, splice the individual object rather than re-serialising: a full
  `json.dumps` round trip is usually not byte-identical and produces hundreds of lines of diff
  that are nobody's change. Prove it with a no-op splice first (render a row, splice it back
  unchanged, assert the file is byte-identical).
- Re-run Steps 1 and 2. The deletion list must be empty and the audit clean; a clean audit is
  valid only for the commit it ran against, so expect a second hit if anything lands meanwhile.
- If a merge you run does conflict, you are in conflict territory: `pr-conflict-from-mid-flight-merges`.

**On the old advice "always `git merge origin/main` before every PR":** worth doing (conflicts
surface on your own time; tests run on the tree that will land), but it does not prevent a revert.
Against a stale tree it is a no-op ("Already up to date", the recorded deletions survive). Against
a branch that is merely behind there was nothing to prevent; merging main only makes a two-dot
diff stop showing phantom deletions. Keep it as hygiene; do not count it as the check.

### Step 5 — If it already merged: recover

`git revert <B-merge>` applies the inverse of B to the current tree. It also removes B's legitimate
changes (the language polish, the minor CSS fix) and can conflict with later edits; it is right
only when every change in that commit should go. Inspect the
offending diff and later edits first, and recover only what is missing into current main:

```sh
git fetch origin main -q
git worktree add --no-track -b fix/recover-A-after-B .claude/worktrees/recover-A-after-B origin/main \
  && cd .claude/worktrees/recover-A-after-B      # stay here: the checkouts below overwrite files
git diff <pre-A-base>..<PR-A-merge-commit> -- path/to/affected.html   # A's intended edits
```

- **Inventory** each lost edit against current main:

  | # | Line | Post-B (regressed) | A's intended | Notes |
  |---|---|---|---|---|
  | 1 | #237 | "based on 448 records" | "+ n=448 + 6,483-record" | lost context |
  | 2 | #354 | `48% vs 5%` | `50% vs 6%` | lost refresh |

- **Partial revert:** targeted edits that swap A's values back **inside B's rewritten text**,
  keeping B's voice and structure verbatim; restore any explanatory sentence A had added. Do not
  `git checkout <A-merge> -- file`, which overwrites B's work.
- **Complete-file revert** (B's file is the pre-A file): targeted edits cannot work, so restore A's
  file wholesale, then layer B's genuine improvements back on:

  ```bash
  git checkout <PR-A-merge-commit> -- path/to/template.html
  git diff <pre-B-base>..<PR-B-merge> -- path/to/template.html | grep "^+" | head -30
  ```

- **Files and ledgers:** `git checkout <last-good-sha> -- <path>` only when that keeps every wanted
  current edit; otherwise extract the missing hunks. For a hand-edited ledger, splice one object at a
  time from `git show <last-good-sha>:<ledger>`, and diff the field, not just the key.
- **Tests:** run the file's owning tests; if some fail, re-run them on clean `origin/main` to see
  whether they fail there too, and say so in the PR body instead of fixing them in the recovery.
- **Recovery PR:** title like `fix(<area>): restore <PR-A> values reverted by #<PR-B> stale-base
  merge`; body with the inventory table, a paragraph on why (stale base, no conflict), and the
  test evidence.

### Step 6 — Auditing as a possible victim

**Scope the check to what you TOUCHED, not what you MADE.** A check that lists the things you
created misses:

- in-place edits to records you did not create (amending someone's ruling, appending "DONE" to an
  existing task, editing a caveat block): no new id, so an id/status/PR-number sweep passes while
  the prose has reverted. One standing ruling was left publishing a superseded range because the
  sweep looked only at `status` and `prs`;
- a partial rollback inside one record: half an appended edit survived, so the entry said
  "settled" and two sentences later quoted the range the settlement replaced. A half-reverted
  record reads self-consistent, which is worse than a clean revert;
- a moved number, which grep cannot tell from a reverted one (a README count rose from 136 to 140
  as siblings added tests; a needle for 136 reports a false loss). Re-derive computed values; do
  not compare the string.

Write a needle per **claim** and save it as `needle-audit.sh`, because you will run it more than
once:

```sh
REF=${REF:-origin/main}                       # override to check a BRANCH pre-merge
f() { git show "$REF:$2" | grep -qF -- "$3" && echo "OK   $1" || echo "LOST $1"; }
f "ruling: the amendment"    path/to/ledger.js "AMENDED: approved revision"
f "caveat: pinned, not open" path/to/ledger.js "PINNED: reviewed value"
# for anything computed, re-measure instead of grepping (this reads the files on disk, not $REF):
n=$(pytest docs -q --co 2>&1 | tail -1 | awk '{print $1}')
r=$(grep -oE '[0-9]+ collected' README.md | head -1 | cut -d' ' -f1)
[ -n "$n" ] && [ "$n" = "$r" ] && echo "OK   count $n" || echo "LOST count: README '$r', measured '$n'"
```

**Take every needle out of the merged artifact, never out of recall,** and paste the source line
beside the check:

```sh
git show <squash-sha> -- path/to/file.py | grep '^+' | grep -i batch
# → +    batch_size = ...           ← THIS line is the needle
```

A recalled `selected_batch_size` against committed `batch_size` finds nothing and reports a phantom
deletion. The failure is two-sided:

| A guessed needle that… | …manufactures |
|---|---|
| MISSES | a phantom deletion — alarming, but someone goes and looks |
| happens to MATCH | a **false all-clear** — nobody re-checks a clean audit |

**Check the state AT the suspect commit, not only at `origin/main`.** Current state cannot tell
"never hit" from "hit and restored by someone else's recovery PR":

```sh
git fetch origin main -q
REF=<suspect-squash-sha> sh needle-audit.sh   # did THAT merge drop it?
REF=origin/main          sh needle-audit.sh   # is it there right now?
```

Then tell the other sessions: losses are per-session and nobody else can see yours; a broadcast
with a copy-pasteable `git cat-file -e origin/main:<path>` loop finds the ones whose owners have
wrapped. After your own merge, verify on main too:

```sh
git fetch origin main -q
for f in <your files>; do
  git cat-file -e origin/main:"$f" 2>/dev/null && echo "OK   $f" || echo "GONE $f"
done
```

and re-run the ledger parser against `origin/main`, asserting each of your rows is present **and
current** (status flipped, PR chip filled, text not the pre-session wording).

### Step 7 — Prevention

- A pre-merge gate on deletions and ledger rows against current `origin/main` (Steps 1-2), run
  immediately before merging, not at wrap-up.
- A CI content audit that greps anchor strings from recently merged PRs on a sample of templates;
  value anchors in markup (`data-rate-a2="50"`) unit-tested against backend constants; snapshot and
  lockstep tests on rendered templates (one such test existed during the #759 incident below but sat
  on the known-failures list).
- A PR-template question "rebased against latest main before pushing?" for copy and template PRs.
- One file per ledger entry (`entries/<id>.json`, assembled at build time) makes the ledger variant
  impossible: a stale branch simply lacks sibling files instead of overwriting a shared array.

## Examples

- **Stale tree under a current parent (synthetic).** An agent with an old index ran
  `git reset --soft origin/main` and committed. The commit's parent was current main, so ancestor
  checks passed, but it recorded removal of files and ledger edits absent from the old index. A
  pre-merge deletion review catches it; after merge, recovery must check edited fields as well as
  files, and every affected owner.
- **Values reverted (#751 then #759).** #751 refreshed A2 (`48% → 50%`, `5% → 6%`) and A3
  (`4.9% → 6.0%`, `48.3% → 50.5%`, `n=408 → n=117`) in a template, `app.py`, a JS module and a
  second template. #759 ("simplify copy for stakeholder readability"), built from pre-#751 content
  and saying "All numbers preserved", merged four minutes later. An anchored grep for
  `6\.0%|n=117|8× the rate|6,483-record` on main returned nothing (three lines on the pre-#759
  tree). Eight lines in the template regressed; the other three files kept #751's values. Recovery
  PR #760: eight targeted edits keeping #759's plain-English voice, merged about seven minutes after
  detection.
- **Whole design reverted (#848 then #850).** #848 rewrote `templates/library_roadmap.html`
  (+1155/-258: new hero, theme cards, timeline). #850, an "impeccable polish pass" whose description
  mentioned the roadmap only as a CSS grid fix, carried the pre-#848 file and merged 32 minutes
  later. The user saw none of #848's design; the serving revision was confirmed as #850's image, and
  `git diff 09ea9b7d..bf5fb3e6 -- templates/library_roadmap.html` removed about 911 lines. Recovery:
  `git checkout 09ea9b7d -- templates/library_roadmap.html`, then re-apply #850's grid fix.
- **Ledger near-miss (#848 in another repo, after #853).** #853 had just reverted 59 files and
  5,081 deletions of merged work from at least four sessions, while green and validated. An open
  branch, rebased, green, validated and through 41 review agents, was clean against its own base.
  Against current `origin/main` eight commits later (including the two restore PRs) it would have
  removed 3 tasks, 2 decisions, 2 session cards and 8 artifacts, and rolled back the text of 9 rows
  whose ids survived. `--diff-filter=D` was empty; the stat read `data.js | 800 +++---`; the
  validator passed. Fixed by taking main's `data.js` and re-running the branch's splicing scripts;
  the re-audit then caught a second instance mid-run (another session added PR chips meanwhile).
  #853's own restore needed a follow-up (#872, three in-place edits an id check could not see).
- **False alarm.** One commit touching 6 files; `git diff main...HEAD --stat` showed 92 files and
  8,381 insertions. `git show --stat HEAD` gave 6; after fetching, `HEAD..origin/main` was 1 and
  `origin/main..HEAD` was 1; `gh pr view 1019 --json files` listed the same 6 and `CLEAN`. The local
  `main` was parked far behind in the primary worktree. Merged without rebase.

## Notes

- The tell for a real undo is deletions or reverted content under a **three-dot** diff against
  fetched `origin/main`, or a ledger audit hit, never a conflict marker.
- A PR body saying "X preserved" is true against its base, not necessarily against current main.
- This is the per-branch, at-merge check; the audit across many branches, before a plan is fixed, is in
  [big-redesign-beside-other-branches.md](big-redesign-beside-other-branches.md).
- `gh pr merge --delete-branch` from a worktree may fail with "main is already used by worktree
  at ..."; the merge has usually succeeded. Confirm that
  `gh api repos/<owner>/<repo>/pulls/<n> --jq .merged` prints `true` before you delete the remote
  ref: see `gh-pr-merge-worktree-checkout-trap`.
- A build that packages files from a stale local checkout is a different problem:
  `deploy-from-stale-worktree-silent-rollback`.

## See also

- [checks.md](checks.md): two dots against three. Fetch, then name `origin/main`, three dots.
- `pr-conflict-from-mid-flight-merges`: when git does conflict.
- [big-redesign-beside-other-branches.md](big-redesign-beside-other-branches.md): duplication rather than reversion, and structuring parallel work on one hot file.
- `synthetic-id-collision-rebase`: two entries claiming one id during a rebase.
- `pre-dispatch-agent-isolation-parameter-not-prompt`: stale local state read through `ls`.
- `gh-pr-merge-worktree-checkout-trap`: why checkout of `main` and `--delete-branch` fail from a worktree.
