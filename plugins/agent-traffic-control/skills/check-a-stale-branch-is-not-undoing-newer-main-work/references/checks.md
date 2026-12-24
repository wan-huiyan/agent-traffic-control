# The checks in full

Read this before you trust a diff, a ledger or a shared file: the commands, the ledger script and how to see it fail. The short version is in [../SKILL.md](../SKILL.md).

## Steps 1 to 3

### Step 1 — Measure against fetched `origin/main`, with three dots

```sh
git fetch origin main -q
git diff --stat origin/main...HEAD                         # only files you meant to touch
git diff --no-renames --diff-filter=D --name-only origin/main...HEAD   # only files you meant to delete or rename
```

Falsify a big number before acting on it:

```sh
git show --stat HEAD                          # what your commit really changed
gh pr view <N> --json files -q '.files[].path'   # what GitHub will merge
gh pr diff <N> --name-only                    # same, authoritative
gh pr diff <N> | grep -E '^\+def |^\+class '  # the ADDED hunks, not file context
git log origin/main..<branch> --oneline       # how many commits the PR really has
git rev-list --count HEAD..origin/main        # commits main has that you lack
git rev-list --count origin/main..HEAD        # your commits
gh pr view <N> --json mergeable,mergeStateStatus
```

If `git show --stat HEAD` matches `gh pr view --json files`, the PR is `MERGEABLE / CLEAN`, and the
deletion list is empty, the big number was an artifact: **proceed**, do not rebase, do not block. A
reviewer's findings on your real hunks still stand; only its scope claim was wrong. Do not try to
fix the local `main` ref from inside a worktree (`git checkout main` fails: "main is already used by
worktree at <primary>"); just name `origin/main`.

`git merge-base --is-ancestor <base-sha> origin/main` is useful but **necessary, not sufficient**:
the stale-tree variant satisfies it exactly. Only the deletion and content checks close the gap.

### Step 2 — Check content, not only files

**Shared ledger: parse both sides and compare ids AND bodies** against current `origin/main`,
immediately before merging:

```python
#!/usr/bin/env python3
"""Does this branch REMOVE or ROLL BACK any ledger row that main has?"""
import json, re, subprocess, sys

BASE = sys.argv[1] if len(sys.argv) > 1 else "origin/main"
MINE = sys.argv[2] if len(sys.argv) > 2 else "HEAD"
LEDGER = "docs/site/assets/data.js"        # <-- your ledger path
# ids this session legitimately added or edited; everything else must match main
MINE_IDS = {"s-2026-08-07-my-session", "d-my-ruling", "t-my-task"}
COLLECTIONS = ("tasks", "decisions", "sessions", "artifacts")

def load(ref):
    src = subprocess.run(["git", "show", f"{ref}:{LEDGER}"],
                         capture_output=True, text=True, check=True).stdout
    # a bare .json file needs no regex — this unwraps `window.DR = {...};`
    return json.loads(re.search(r"window\.DR\s*=\s*(\{[\s\S]*\})\s*;\s*$", src).group(1))

base, mine, bad = load(BASE), load(MINE), False
for coll in COLLECTIONS:
    b = {r["id"]: r for r in base[coll]}
    m = {r["id"]: r for r in mine[coll]}
    if gone := sorted(set(b) - set(m)):
        print(f"*** {coll}: REMOVED {gone}"); bad = True
    # the half an id check cannot see
    if rolled := [i for i in set(b) & set(m)
                  if b[i] != m[i] and i not in MINE_IDS]:
        print(f"*** {coll}: CHANGED BUT NOT MINE {rolled}"); bad = True
    print(f"{coll:12s} main {len(b):3d} -> mine {len(m):3d}")
sys.exit(1 if bad else 0)
```

`REMOVED` rows die on merge. `CHANGED BUT NOT MINE` rows differ in body: diff the fields; if main's
is newer prose and yours the older copy, you are about to revert someone's edit. It costs one
`git show` per side, well under a second on a 15,000-line ledger, so run it unconditionally.

**Values inside a shared file: grep anchored needles on both trees.**

```bash
git show origin/main:path/to/affected.html | grep -nE 'newVal1|newVal2|newVal3'
git show <PR-A-merge-commit>:path/to/affected.html | grep -nE 'newVal1|newVal2|newVal3'
git diff <PR-A-merge-commit>..origin/main -- path/to/other-file.py   # empty = survived (a mistyped path is empty too)
```

N matches on A's merge commit and M < N on main means the regression is real. **Anchor every
needle to a value that exists only after the fix**, and check the grep returns the expected count
on the known-good tree first. A bare `50%` matched `Target: >50%` in unrelated copy on both trees,
so it returned output whatever tree it ran on and "returned nothing" could never be true: a needle
that matches something you were not asking about turns a real regression into a clean result. If B
legitimately changed some values too, audit field by field rather than per file.
`gh pr view --json files` will not surface this: both PRs declared the same file changed.

For a complete-file revert, `git diff <A-merge>..HEAD -- <file>` before shipping; a `1155
+++++----` stat on a file that just got a 1155-line rewrite in the prior PR is the tell.

### Step 3 — Confirm a stale tree before changing anything

Every behindness check passes, so use arithmetic: if your branch differs from an OLD commit by
fewer files than from its own parent, the tree predates the parent.

```sh
for base in <parent> <a few older main shas>; do
  printf "%s  %s files\n" "$base" "$(git diff --name-only $base HEAD | wc -l)"
done
```

## Two dots, three dots

`git diff origin/main..branch` compares the two tips, so everything main gained after you branched looks like your deletion. `origin/main...branch` starts at the merge base and shows what the branch itself changed, which is what a merge applies. Use two dots only when you want every difference between two trees right now.

- Three dots against an old ref is still wrong. Fetch, and name `origin/main`, not `main`: one commit that touched 6 files showed as 92 files that way.
- A renamed file counts as a rename, not a deletion, so `--diff-filter=D` alone misses it. `--no-renames` lists the old path.
- `mergeable: MERGEABLE` with `mergeStateStatus: CLEAN` means there is no conflict. It does not mean nothing is lost.

## Is this local commit already on main?

`git status` says "Your branch and 'origin/main' have diverged", or a commit sits in `git log origin/main..<branch>` that you expected on main. A squash merge or rebase gives the same content a new sha, so ask about content before any `git reset --hard`:

```sh
git switch --no-track -c probe/empty-pick origin/main && git cherry-pick <sha>
```

| After it | Meaning |
|---|---|
| a new commit with the expected diff | missing from main: open a pull request for it |
| `nothing to commit, working tree clean`, with "all conflicts fixed: run "git cherry-pick --continue"" | an empty pick: the content is already on main. `git cherry-pick --abort`, then the local commit can go |
| a real conflict | partly there: read it and settle it by hand |

Confirm on the files themselves (`git show <sha> --stat`, then search main for a distinctive line). Remove the probe with `git switch - && git branch -D probe/empty-pick` (after a conflict, run `git cherry-pick --abort` first; if you started on a detached HEAD, use `git switch --detach -`). If the leftover is your local `main`, `git branch -f main origin/main` puts it right, but it drops every commit that `git log origin/main..main` lists, so check each of them first. It works only when no worktree has `main` checked out (`git worktree list | grep '\[main\]'`).

## Verification

- For a stacked or sibling pull request, compare where B was cut with where A landed: `gh pr view <B> --json baseRefOid` against `gh pr view <A> --json mergeCommit`. If B's base is older than A's merge, B was cut before A landed and must be checked.
- `git diff --no-renames --diff-filter=D --name-only origin/main...HEAD` is empty or lists only intended
  deletions; `git diff --stat origin/main...HEAD` lists only intended files; GitHub's "files changed"
  matches (it is computed the same way).
- The ledger audit exits 0 against current `origin/main`. **Watch it fail once**: run
  `python3 <script> origin/main <older commit>`, with a commit from before a row was added to main's
  ledger, and confirm it exits 1 and names that row. The script reads commits, not the file on disk,
  so commit your own ledger edits before you audit them. An audit that has only ever printed "clean"
  is indistinguishable from one that does not run.
- Anchored needles return A's count on main
  (`git show origin/main:<file> | grep -cE 'newVal1|newVal2'` equals the count at A's merge), and
  each backend constant and its displayed value agree.
- For a false alarm: `git show --stat HEAD` count equals `gh pr view <N> --json files` count,
  and `mergeStateStatus` is `CLEAN`.
