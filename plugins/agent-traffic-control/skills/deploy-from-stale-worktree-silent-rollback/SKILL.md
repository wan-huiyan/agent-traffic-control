---
name: deploy-from-stale-worktree-silent-rollback
listing_tier: name-led
description: |
  You deployed and merged fixes are broken again in production, or a merged change is not live, or before deploying from one of several worktrees.
author: Claude Code
version: 1.3.0
date: 2026-12-24
symptom_area: deploy
symptom: "You deployed, and fixes that had already merged are broken again in production."
first_step: "Move traffic back to the last good revision, then deploy from an up-to-date checkout."
---

# Deploy from a stale worktree silently rolls back merged fixes

Also covers: flask-debug-cross-worktree-edit-stale, harness-read-write-base-repo-path-in-worktree-stale-tree, merged-pr-not-deployed-gate-label-missing, multi-worktree-file-url-stale-content.

## Which one is it?

The change is merged or saved, and you still see the old version. Four causes look alike:

| What you see | Cause | Go to |
|---|---|---|
| You deployed, and fixes that had merged are broken again | The build packed an old checkout | this page |
| Merged with green CI, live service unchanged, the deploy run is `skipped` or missing | A label or path filter kept the deploy from running: `gh run list --workflow=<deploy workflow>.yml --branch <merged branch>` | [merged but not deployed](references/merged-but-not-deployed.md) |
| A local dev server or a `file://` page shows the old version | It reads another worktree's files: `git worktree list`, then search both copies for a new string | [old content from another checkout](references/old-content-from-another-checkout.md) |
| Read and grep disagree on line numbers | Your path misses `.claude/worktrees/<name>/` | [the same page](references/old-content-from-another-checkout.md#read-and-grep-disagree-on-line-numbers) |

A docs or config pull request that carries a deploy label nobody added is the opposite trap, also in [merged but not deployed](references/merged-but-not-deployed.md#the-opposite-a-deploy-nobody-wanted).

## When to reach for this

Diagnose "I deployed a new Cloud Run / Docker image but a bunch of recently merged fixes regressed in production." Use when: (1) the deploy script does `gcloud builds submit ... "${SCRIPT_DIR}"` or `docker build <dir>` (build context = local filesystem, NOT a git ref), (2) the user has many git worktrees / multiple checkouts of the same repo, (3) the user reports "redeployed but the fix from PR #X isn't live" or "lots of fixes regressed after my deploy", (4) the deployed revision created at time T was authored by the user themselves (not CI). Root cause: deploy was run from a worktree whose HEAD predates the merged PRs; the build packaged stale local files, silently rolling back N commits worth of merged fixes. Provides the authoritative diagnostic (download Cloud Build source tarball + byte-diff against git history to identify the source commit) and the fix (rebuild from current main checkout, or instant traffic-switch rollback to the last known-good revision). v1.1 adds a pre-deploy preflight (5 lines from the deploy directory: fetch + `git status -sb` first-line interpretation table + ahead/behind count + uncommitted check) that catches the trap BEFORE the build runs, plus an explicit Variant note for when the *main repo root* is parked on a feature branch (operators using .claude/worktrees treat the main dir as scratch space for small commits — the deploy script reads it, ships the feature branch instead of main, silent rollback). Sister skill to `baked-payload-stale-after-merge` (same "fix not visible after redeploy" symptom, but root cause is the separately-deployed baker; this skill is when the SERVING image itself is stale-from-build).

## Problem

The user merged a PR (or many PRs), redeployed the serving service, and
reports the fix isn't live — sometimes "a lot of fixes regressed". The
deployed image is brand new (recent timestamp, latest revision) and the
deploy succeeded green. The diff between code and what's deployed is
*not* a baking issue, *not* a browser cache issue — the **image itself
contains old code**.

This happens when the deploy script's build context is the local
filesystem (`gcloud builds submit ... "${LOCAL_DIR}"`,
`docker build <dir>`, `gcloud run deploy --source <dir>`, `kaniko
--context dir://...`) and the user runs it from a stale checkout. With
many git worktrees, it is easy to be sitting in `worktrees/foo/` 21
commits behind `main` and not notice — the deploy ships whatever is on
disk.

## Trigger conditions

All of these are typical:

1. The repo has a deploy script that uses one of:
   - `gcloud builds submit --tag=... "${SCRIPT_DIR}"` (no commit SHA tag)
   - `docker build -t ... <local-dir>` then push
   - `gcloud run deploy --source <local-dir>`
2. The user has multiple checkouts of the same repo (worktrees,
   sibling clones, IDE-managed copies). `git worktree list` shows
   ≥3 worktrees.
3. The user reports a regression after a self-initiated deploy
   (`serving.knative.dev/creator` on the new revision is the user's
   email, not a CI service account).
4. The "regressed" PRs were all merged BEFORE the deploy timestamp —
   they exist on `origin/main` but not necessarily in the local cwd.
5. There is no commit SHA visible on the deployed image (only `:latest`
   or no tag at all). This is a strong tell that the build context was
   local FS, not a git ref.

## Pre-deploy preflight (catch the trap BEFORE it fires)

Run this preflight from the deploy script's directory before you invoke
the build. It costs ~1s and catches every variant of this trap without
needing to inspect Cloud Build tarballs after the fact.

```sh
# the dir whose path the deploy script feeds to gcloud builds submit
cd "<main-repo-root>" && git fetch origin main && {
  git status -sb                           # FIRST line: if not "## main", see the table below
  git rev-list --count HEAD..origin/main   # must be 0 to deploy
  git status --porcelain                   # must be empty (uncommitted = will deploy)
  git log --oneline -1                     # verify HEAD advanced (don't trust git pull's "Updating X..Y" line)
  grep -F "<sentinel-string-from-latest-commit>" "<expected-file>"   # proof the working tree matches the commit
}
```

No `##` line means the folder or the fetch failed: stop.

The branch line of `git status -sb` (the very first line of output)
is the authoritative tell:

| `git status -sb` first line                                    | What it means                                  | Action                                                                             |
|----------------------------------------------------------------|------------------------------------------------|------------------------------------------------------------------------------------|
| `## main...origin/main`                                        | Same commit as origin/main                     | Proceed if `git status --porcelain` is empty                                       |
| `## main...origin/main [behind N]`                             | On main but stale                              | `git pull --ff-only origin main`                                                   |
| `## main...origin/main [ahead N]` or `[ahead N, behind M]`     | Local main has unmerged commits                | Stop. Rebase or push first, never deploy local-only commits silently               |
| **`## <any-other-branch>`**                                    | **Main repo root parked on a feature branch**  | Leave the branch alone; deploy from a new worktree (see Fix and Notes below)       |
| `## HEAD (no branch)`                                          | The new worktree from Fix below, or a detached checkout | Proceed only if `git rev-list --count HEAD..origin/main` and `git rev-list --count origin/main..HEAD` both print 0 and `git status --porcelain` is empty |

If you don't recognise the first-line format, **stop and read it** —
this is the one sentence whose misread costs you a silent rollback.

### Variant — `git pull` printed "Updating X..Y" but HEAD silently didn't advance (v1.2.0)

`git pull` can print "Updating 9774935..f90b952" and leave HEAD and the
working tree at the old commit. That line says what was *attempted*, not
the result.

**A cause you can check:** a leftover `index.lock` from an interrupted git
command or background hook blocks the index update. Git then prints
`Unable to create '.../index.lock': File exists` beside the "Updating"
line and exits 1. Both are easy to miss when the output is cut short or
the next command runs regardless.

**Symptoms:**

1. `git pull --ff-only origin main` reports `Updating <old>..<new>`.
2. `git log --oneline -1` shows `<old>`, not `<new>`. **This is the canonical tell.**
3. A file you know is in `<new>` is missing from disk or has the pre-`<new>` content.

**Prevention — add two lines to the preflight:**

```sh
# (after `git pull --ff-only origin main`)
git log --oneline -1                                           # must show the SHA you expected
grep -F "<sentinel-from-latest-commit>" <expected-file>        # must succeed (exits 0)
```

For the second check, pick any unique short string from the most
recent merge — a function name, a comment, a hex value. If the
working tree is at the right commit the grep succeeds; if it's
stranded the grep returns non-zero and you stop before the build runs.

**Fix when caught:** act only on the lock of this checkout, the path
`git rev-parse --git-path index.lock` prints. Another session's git may
hold it, so do the checks in
[`index.lock`: File exists](../dispatched-bash-agent-git-checkout-clobbers-uncommitted-edit/references/another-session-switched-the-branch.md#unable-to-create-indexlock-file-exists)
first, remove that one file, then pull again. Never delete the locks of
all worktrees at once.

**Related:** a post-commit hook that works in the background can leave the same lock, or fail loudly
with `fatal: unable to read <sha>`. Here the deploy script signals nothing wrong.

**Worked example (a small web service, 2026-05-27):** PR #84 merged
a favicon at `f90b952`. The deploy worktree (long-lived `main`
checkout used by `gcloud builds submit`) had a stale
`index.lock`. `git pull` printed `Updating 9774935..f90b952` but
`git log --oneline -1` still showed `9774935`. The build tarball
captured the pre-favicon state, deployed at revision `00005-fvw`,
and `/static/favicon.svg` returned 404. After diagnosis: removed
the lock, re-pulled (HEAD actually advanced this time), redeployed
at `00006-pkv`. **Adopted: `grep -F <sentinel> <expected-file>`
sanity check before every subsequent `gcloud builds submit`** —
caught the trap proactively on the next deploy cycle. The `grep`
adds maybe 50ms and saves a ~4-minute Cloud Build cycle plus the
user-facing "the change didn't ship" round-trip.

## Diagnostic — confirm before redeploying

Three steps. Each one rules out alternatives.

### Step 1: identify the deployed image and its build

```sh
# What revision is serving traffic? (after a rollback it is not the latest ready one)
gcloud run services describe <SERVICE> --region=<REGION> --project=<PROJECT> \
  --format="yaml(status.traffic)"

# Recent revisions (look for who deployed and when)
gcloud run revisions list --service=<SERVICE> --region=<REGION> --project=<PROJECT> \
  --limit=5 --format="table(metadata.name,metadata.creationTimestamp,metadata.annotations['serving.knative.dev/creator'],spec.containers[0].image.basename())"

# Recent builds (find the build that produced the deployed digest)
gcloud builds list --project=<PROJECT> --limit=5 \
  --format="table(id,createTime,status,images[0])"
```

If the build was from `gcloud builds submit`, the source tarball is in GCS:

```sh
gcloud builds describe <BUILD_ID> --project=<PROJECT> \
  --format="value(source.storageSource.bucket,source.storageSource.object)"
```

### Step 2: download the build source tarball + inspect

```sh
mktemp -d      # a new empty folder: write its path for <build> below, so no older build is left in it
gcloud storage cp gs://<bucket>/<object> "<build>/source.tgz" --project=<PROJECT> \
  && tar -xzf "<build>/source.tgz" -C "<build>"

# Inspect the file the user reports as broken (e.g. a template, a Python module)
grep -n "<unique-string-from-the-fix>" "<build>/<path/to/file>"
```

If the fix is missing from the tarball, **the image was built from stale
code**. Confirm by comparing against git: find which commit's version
of the file matches the deployed one byte-for-byte:

```sh
git log --all --oneline --format="%H" -- <path/to/file> | while read -r sha; do
  if git show "${sha}:<path/to/file>" 2>/dev/null | diff -q - "<build>/<path/to/file>" >/dev/null 2>&1; then
    echo "MATCH: $sha"
    git log -1 --format="  %cI %s" "$sha"
  fi
done | head -5
```

The matching commit tells you what state the local FS was in when the
deploy ran. Now find the worktree.

### Step 3: identify the stale worktree

```sh
# Find worktrees whose copy of the file matches the deployed (stale) version
# Run it in the repo, and once in each separate clone
git worktree list --porcelain | sed -n 's/^worktree //p' | while IFS= read -r wt; do
  f="$wt/<path/to/file>"
  [[ -f "$f" ]] || continue
  if diff -q "$f" "<build>/<path/to/file>" >/dev/null 2>&1; then
    mtime=$(stat -f "%Sm" "$f")      # macOS; on Linux: stat -c %y "$f"
    echo "MATCH  $mtime  $wt"
  fi
done
```

The worktree with mtime closest to (but before) the build timestamp is
the one the user deployed from. Confirm by checking how far behind it is:

```sh
cd "<suspect-worktree>" && git fetch origin main && {
  git rev-list --count HEAD..origin/main      # commits missing
  git merge-base --is-ancestor <fix-commit> HEAD && echo "fix present" || echo "FIX MISSING"
}
```

## Fix

### Immediate (instant, reversible) — traffic-switch to last known-good revision

```sh
gcloud run services update-traffic <SERVICE> \
  --region=<REGION> --project=<PROJECT> \
  --to-revisions=<KNOWN_GOOD_REVISION>=100
```

This restores prior state in ~30 seconds with no rebuild. Use when the
user wants the regression unwound NOW; defer the proper rebuild. It also
pins traffic: a later deploy serves nobody until you run `--to-latest`.

### Proper — rebuild from current main checkout

```sh
git fetch origin main \
  && git worktree add --detach "<new folder>" origin/main \
  && cd "<new folder>" && git log --oneline -1
```

A new folder is clean, current and disturbs nobody, but it has no ignored
files. Copy in the ones the deploy script reads, such as `.env`. Then:

```sh
cd "<new folder>" && bash "<path-to-deploy-script>"      # the copy in the new folder
```

Verify with the diagnostic (Step 2): the new build's tarball should contain
the fix. After a rollback, send traffic to the new revision:

```sh
gcloud run services update-traffic <SERVICE> \
  --region=<REGION> --project=<PROJECT> --to-latest
```

## Prevention — guard the deploy script

Add this near the top of the (bash) deploy script:

```sh
# Refuse to deploy anything but a clean checkout of the current origin/main.
# SCRIPT_DIR must be the folder the build packs, wherever the script is called from.
SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
PROBLEM=""
if ! git -C "${SCRIPT_DIR}" fetch --quiet origin main; then
  PROBLEM="cannot fetch origin/main"
elif [[ "$(git -C "${SCRIPT_DIR}" rev-parse HEAD)" != "$(git -C "${SCRIPT_DIR}" rev-parse origin/main)" ]]; then
  PROBLEM="HEAD is not origin/main ($(git -C "${SCRIPT_DIR}" status -sb | head -1))"
elif [[ -n "$(git -C "${SCRIPT_DIR}" status --porcelain)" ]]; then
  PROBLEM="uncommitted changes would be deployed"
fi
if [[ -n "${PROBLEM}" ]]; then
  echo "ERROR: ${PROBLEM}. Refusing to deploy from ${SCRIPT_DIR}."
  echo "  Use a clean checkout of origin/main, or pass --i-know-what-im-doing to override."
  [[ "${1:-}" == "--i-know-what-im-doing" ]] || exit 1
fi
```

Equivalent for Dockerfile / Cloud Build YAML projects: bake the
`git rev-parse HEAD` into a build arg + image label, then assert at
deploy time, after a `git fetch`, that the label matches
`git rev-parse origin/main`.

## Verification

After the proper rebuild:

```sh
# 1. New revision exists and serves traffic
gcloud run revisions list --service=<SERVICE> --region=<REGION> \
  --project=<PROJECT> --limit=2

# 2. Pull the new build's source tarball + grep for the fix
gcloud builds list --project=<PROJECT> --limit=3 \
  --format="table(id,createTime,status,images[0])"     # pick yours: another session may have built since
SOURCE=$(gcloud builds describe <NEW_BUILD_ID> --project=<PROJECT> \
  --format="value(source.storageSource.bucket,source.storageSource.object)")
NEW=$(mktemp -d) && gcloud storage cp gs://${SOURCE/$'\t'//} "$NEW/src.tgz" --project=<PROJECT> \
  && tar -xzf "$NEW/src.tgz" -C "$NEW" \
  && grep -n "<fix-marker>" "$NEW/<path/to/file>"      # should now find it
```

## Worked example (a client analytics dashboard, 2026-05-07)

User: "I just deployed a new version of cloud run but a lot of the
fixes got regressed. e.g, Feature Snapshot are still in driver but we
moved it to explore."

PR #317 (commit `c382b28f`) had merged 8 hours earlier removing the
duplicate Feature Snapshot section from `/drivers`. After the user's
deploy, it was back.

**Diagnostic:**

```sh
$ gcloud run services describe the-dashboard-service --region=us-central1 \
    --project=your-project --format="value(status.latestReadyRevisionName)"
the-dashboard-service-00011-w22

$ gcloud builds list --project=your-project --limit=3 \
    --format="table(id,createTime,images[0])"
50826116-...    2026-05-07 10:10 UTC    gcr.io/your-project/the-dashboard-service

$ gcloud builds describe 50826116-... --project=your-project \
    --format="value(source.storageSource.bucket,source.storageSource.object)"
your-project_cloudbuild  source/1778148635.480733-c08dc0a63ec245b98158888fdb0fd39e.tgz

$ gcloud storage cp gs://your-project_cloudbuild/source/1778148635...tgz /tmp/build.tgz
$ tar -xzf /tmp/build.tgz -C /tmp/build
$ grep -n "Feature Snapshot" /tmp/build/templates/drivers.html
92:    Feature Snapshot           # ← THE SECTION HEADER, not a comment
```

The deployed `drivers.html` line 92 was the section header, NOT the
"moved to /library/explorer" Jinja comment that PR #317 had replaced
it with. **The image was built from pre-#317 code.**

Match against git:

```sh
$ git log --all --oneline --format="%H" -- ...drivers.html | while read -r sha; do
    git show "${sha}:<analytics_pkg>/.../drivers.html" 2>/dev/null \
      | diff -q - /tmp/build/templates/drivers.html >/dev/null \
      && echo "MATCH: $sha"
  done | head
MATCH: 53dbf71181...    # PR #303, BEFORE PR #317
```

Worktree search:

```sh
$ for wt in .../.claude/worktrees/*/; do
    [[ -f "$wt/...drivers.html" ]] && \
      diff -q "$wt/...drivers.html" /tmp/build/templates/drivers.html >/dev/null \
      && echo "MATCH $(stat -f %Sm $wt/...drivers.html)  $wt"
  done
MATCH May  7 10:40:47 2026  .../worktrees/monitor_poor/   # ← deploy mtime ~9:40 UTC
```

`monitor_poor/` HEAD = `6149771d` (PR #311 squash, S140b's `/actions`
redesign), **21 commits behind origin/main**, missing PRs #317, #318,
#319, #320 + 17 wave1 fixes (#343–362). The deploy from this worktree
silently rolled back ~21 merged fixes from production.

**Fix applied:** instant traffic switch to `00010-bt2` (S140c's last
good revision), then proper rebuild instructions handed back to user
(harness blocks production deploys; user runs the rebuild themselves).

## Notes

- **The "no commit SHA" tell**: when you see a deployed image tagged
  only `:latest` (or unlabeled) — no `:abc123def` SHA tag — it almost
  always means the deploy script doesn't bake a git ref into the image.
  That's the architectural precondition for this trap. Recommend adding
  `--tag=${IMAGE}:$(git rev-parse --short HEAD)` to the deploy script.
- **Why worktrees worsen this**: a single-clone repo enforces "you are
  on one branch at a time" — `git status` is loud. Worktrees let you
  have 100+ checkouts each on a different (often stale) branch. The
  user's mental model — "I just merged that PR, surely my checkout has
  it" — silently breaks.
- **Variant: main repo root parked on a feature branch** (v1.1, observed
  3× across May 2026). In workflows that use `.claude/worktrees/` (or
  similar isolated-feature-branch tools), the *main* repo dir frequently
  ends up checked out to a feature branch — operators treat it as scratch
  space for the WIP that doesn't merit a fresh worktree (e.g. small
  doc-only commits, exploratory `/monitor` rework). When the deploy
  script targets the main repo dir's path (`SCRIPT_DIR=…/repo`,
  `gcloud builds submit "${SCRIPT_DIR}"`), it ships whatever branch is
  checked out there — NOT origin/main. The trap fires silently because
  the operator's mental model is "the main repo dir is on main." **Fix:**
  always run `git status -sb` from the deploy directory FIRST (see
  Pre-deploy preflight above) — if the first line names
  another branch, the folder is parked on a feature branch. Leave it there,
  because someone may be working in that folder, and deploy from a new
  worktree at `origin/main` (see Fix above). This
  variant is more common than the `.claude/worktrees/<feature>/` case
  because the main repo dir reads as "the canonical one" — operators
  don't think to check its branch.
- **Why `:latest` resolution doesn't save you**: `gcloud run deploy`
  resolves `:latest` to a digest at deploy time. But the IMAGE that
  `:latest` points to was just built from the stale FS by the earlier
  `gcloud builds submit`. The digest is stable, but the bytes are old.
- **Filtering the worktree-search loop**: 100+ worktrees is a lot. If
  performance is an issue, narrow with `find <worktree-root> -name
  drivers.html -newer <known-old-marker> -mtime -1` to scope to recent
  files.
- **For Docker / non-gcloud builds**: the equivalent is to inspect the
  pushed image directly with `crane export <ref> -` (or `docker run
  --entrypoint cat <ref> /path/to/file` if you have docker locally).
  Same diagnostic — read the file FROM the deployed image and byte-diff
  against git history.

## Sister skills

- `gh-pr-merge-worktree-checkout-trap` — different worktree pitfall
  (gh CLI refusing to delete branch checked out in another worktree).
- `pre-dispatch-agent-isolation-parameter-not-prompt` — a subagent in the wrong checkout, not a deploy.

## Changelog

- **v1.3.0 (2026-12-24):** Took in four notes about the same symptom with
  another cause: a deploy that was skipped, a dev server, a `file://`
  page and a Read call that look at another checkout.

- **v1.2.0 (2026-05-27):** Added "silent pull" variant: `git pull
  --ff-only` prints `Updating X..Y` but HEAD does not advance. Two new
  preflight lines: `git log --oneline -1` (verify the SHA actually
  advanced) + `grep -F <sentinel> <expected-file>` (file-level proof
  the working tree matches the commit). Source: a web service's
  PR #84 (favicon deployed at `00005-fvw` shipped without the SVG
  because the deploy worktree was silently stranded at the
  pre-favicon commit).
- **v1.1.0:** Added pre-deploy preflight (`git status -sb` first-line
  interpretation table + ahead/behind count + uncommitted check).
- **v1.0.0:** Initial skill.

## References

- gcloud builds submit:
  https://cloud.google.com/sdk/gcloud/reference/builds/submit
- Cloud Run revision rollback via traffic split:
  https://cloud.google.com/run/docs/managing/revisions#rollback
- git worktree:
  https://git-scm.com/docs/git-worktree
