# Building a batch

Read this when you choose a batch's members or build and test a batch. The one-line rules are in [lessons.md](lessons.md); this file has each rule in full, why it exists and how to check it. War stories are in [pitfalls.md](pitfalls.md).

<a id="lesson-4"></a>

### 4. Probe each candidate against current main, not only against the other members

**Rule.** Before a pull request joins a batch, fetch, then check that it merges cleanly into the current main:

```bash
git fetch origin
git merge-tree --write-tree --name-only origin/main <candidate head>; echo "exit=$?"
```

`exit=0` means it merges cleanly. `exit=1` with file names listed means conflicts. `exit=1` with no list, or any other number, means the probe did not run.

**Why.** A probe of members against each other cannot see something that landed on main a minute ago. One member-against-member probe missed five pull requests that each conflicted with work that had just landed.

**How to check.** Every member has a clean probe against the main commit you are about to build on. Write that commit's sha next to the result: the result goes stale when main moves. A conflicted pull request starts no test run at all ([lesson 70](ci.md#lesson-70)).

<a id="lesson-5"></a>

### 5. Check whether a pull request's content already landed

**Rule.** Before batching a pull request, check whether its content already reached main inside an earlier batch. If it did, close it with a comment that names where the content landed. Do not batch it.

**Why.** Such pull requests stay open on the forge and look exactly like batchable work. Asking "is the head an ancestor of main?" fails after a squash merge. A squash rewrites every commit, so that answer is always no. `git cherry` matches one commit at a time, so it misses content that landed inside a squashed batch.

**How to check.** Compare trees, not commit history:

```bash
git fetch origin
merged=$(git merge-tree --write-tree origin/main <head>) \
  && [ "$merged" = "$(git rev-parse 'origin/main^{tree}')" ] && echo "adds nothing: already landed"
```

If the merge is clean and gives main's own tree, the pull request adds nothing. A conflict never means "already landed": for a conflicting image or other binary file git writes main's copy into the tree, so the trees can match while the work is missing. A batch commit's subject naming a member is not evidence that the member landed: see the file-by-file check in [lesson 34](landing.md#lesson-34).

<a id="lesson-6"></a>

### 6. Stack batches only one deep

**Rule.** Build batch N+1 on top of batch N's head. Test it while N is in its final run. When N lands as a squash commit, merge main into N+1 with a tool that keeps N+1's side of any conflict. Use that tool only after proving the result is byte-identical to N+1's tree. A test receipt (the saved record that a given tree passed) names a tree, not a commit. So the receipt still counts and nothing runs again.

**A main that is held still is no reason to stop building.** Stack the next batch on the commit that main is being held for, and run its tests now: after that landing the tree is the same, so the result stays valid (the checks below prove it). If you keep a note that tells your own checks that nothing lands on purpose, write into it when it ends, 12 hours ahead at most, and which batch is being built meanwhile. `wake_check.py` knows no such note and ends none, so read it again at every wake: if it is over, or names no batch, treat "nothing lands" as a fault.

**Why.** Stacking lets the next batch be tested while the front one finishes. Going deeper than one multiplies the rework when the front batch changes. And in one case main was held for a single tested landing, and an "on purpose" note silenced the check for a day and a half, so nobody built the batch behind it.

**How to check.** The first two must hold before you take N+1's side, the third after the merge:

```bash
git fetch origin
# 1. nobody pushed to N after N+1 was built on it
git merge-base --is-ancestor <N final head> <N+1 head before the merge> && echo "N+1 contains all of N"
# 2. main moved by exactly batch N: main’s tree is N’s final tree
[ "$(git rev-parse 'origin/main^{tree}')" = "$(git rev-parse '<N final head>^{tree}')" ] && echo "main is exactly N"
# 3. after the merge, the tree is unchanged
[ "$(git rev-parse 'HEAD^{tree}')" = "$(git rev-parse '<N+1 head before the merge>^{tree}')" ] && echo "tree unchanged"
```

If the first or second check prints nothing, main holds something N+1 lacks. Keeping N+1's side would silently drop it, so do a normal merge and test again. Deleting N's branch can auto-close N+1's pull request if N+1 was opened against N's branch: see `stacked-pr-base-branch-deletion-auto-closes-dependent`.

<a id="lesson-23"></a>

### 23. Merge main into a batch right before you queue its tests

**Rule.** Merge current main into the batch as the last step before its tests are queued. Run nothing against the head from before that merge. When a small fix is about to land, land it first, then merge main into the next batch once.

**Why.** A test runner that requires every job's commit to contain current main defers a stale head. Also, a conflict in a generated or tracker file that tooling resolves still counts as a hand-resolved merge, and that ends any pass recorded earlier. Tests run before that merge are wasted.

**How to check.** The job's commit contains main, and the merge came before the submit:

```bash
git fetch origin
git merge-base --is-ancestor origin/main <job commit> && echo "contains main"
# the newest merge should be the main merge, made before the tests were queued
git log --merges --oneline <job commit> -1
```

<a id="lesson-25"></a>

### 25. A regenerated file owes every builder downstream of it

**Rule.** When a change regenerates a derived file, run every builder that reads that file too. Then run each builder's `--check` mode (or its equivalent).

**Why.** A file that records a hash of the regenerated file goes stale without anyone touching it. It then fails its own test that says the committed file equals the builder's output.

**How to check.** Find what derives from the regenerated file, then check each one:

```bash
# candidates that read or hash it
grep -rln "<regenerated file name>" . --exclude-dir=.git
# one run per builder found, each must exit 0
<builder> --check
```

<a id="lesson-26"></a>

### 26. Before a long run, run the tests that watch the repository itself

**Rule.** The tests beside the changed files are not enough. On the exact version you want to test, first run:

- the tests that hold a list or a count of files, names or registered things ("every instance is loaded or explicitly excused");
- the tests that read a changed file as text, documentation tests included;
- the tests that call a changed function.

A new instance of a registered kind (a data round, a template, a fixture family) always owes the first group. Make it one command, and let the queue tool refuse a long run without that command's green line.

**Why.** One batch landed two new data rounds and ran only the tests beside them. Main then went red on a guard elsewhere that requires every round to be read or excused. A month later about 16 such reds came up in three days, most of them at the end of a long run. Little test time was lost, but two landings slipped by about two hours each, and four sessions learned the same thing separately.

**How to check.** Run every hit that counts, reads or calls. The first command finds tests that name a changed file, the second (for Python) tests that name a changed function, the third the tests that count:

```bash
git -c core.quotePath=false diff --name-only origin/main... | while read -r f; do grep -rlF --include='*test*' -- "$(basename "$f")" .; done | sort -u
git diff -U0 origin/main... -- '*.py' | sed -nE 's/^(@@.*@@|[-+]).*def ([A-Za-z_][A-Za-z0-9_]*).*/\2/p' | sort -u | while read -r n; do grep -rlw --include='*test*' -- "$n" .; done | sort -u
grep -rln "<registry name or folder name>" --include="*test*" .
```

<a id="45-fold-a-pull-request-whose-pass-a-merge-would-end-into-a-batch-already-being-tested"></a>
<a id="lesson-45"></a>

### 45. Fold a pull request whose pass a merge would end into a batch about to be tested

**Rule.** When a pull request has a test pass but conflicts with main, and settling the conflict by hand would end that pass, do not re-test it alone. Add it to a batch of the same kind that is about to be tested (or being built), so the batch's single run covers it.

**Why.** In one session a small server pull request finished its own remote legs and published its pass, but main had moved and the merge conflicted in a shared tracker file. Settling that by hand ends the pass, so landing it alone would have cost a second full set of legs. Folding it into the route batch being built cost nothing extra.

**How to check.** `git merge-tree --write-tree origin/main <head>`: exit 1 with a conflict means the pass will not survive; look for an open batch of the same kind before queuing new legs.

<a id="lesson-46"></a>

### 46. A version is a candidate until its members are closed, a reader has said go and the quick checks are green

**Rule.** Work in this order, and call the version a candidate until step 5:

1. Close the member list.
2. Let an independent reader read the version.
3. Mend what they find, then merge current main in as the last change (lesson 23).
4. Run the quick checks on exactly that version (lesson 26).
5. Freeze it: a tool writes `FROZEN <sha>`, not a person.
6. Start the long tests.

After the freeze a new member goes into the next batch, unless it mends a failure or a harm to people. Collect changes to a member and push them once. Then tell the batch builder that its head is final, with the head and the words "no more changes are coming". If it must move again, say which head replaces which.

**Why.** In one session the coordinator pushed three heads to one member while the builder was merging it. Later, in three days, eight landings each went through 5 to 13 versions. One had nine, and FINAL was written twice before it was true. About 18 green jobs ran again on a newer version, and every reader read each one again. Looked at afterwards, refusing late members would have stopped only one of the nine later versions of one batch, so the order matters more: reader and quick checks before the word "final".

**How to check.** The queue holds no long job for a version without its `FROZEN` line. Before you message the builder, `git ls-remote origin <member branch>` shows the head you name.

<a id="lesson-67"></a>

### 67. Check that nothing the batch cites lives only outside the batch

**Rule.** Overlap asks whether two members edit the same file. Ask a second question: does a line a member adds name a path that only a pull request outside the batch adds? Compilers, tests and most link checkers never read a path in a comment, a docstring or a data file, so the batch lands green and main points at a file it does not have. For each one: pull the other pull request in, or reword the citation so it stands alone, or keep it with a dated task that has an owner and lists every place. Sweep for the claim, not the phrase, because the wordings differ.

The mirror: a rule, ruling or tally that everyone must follow is in force only when the default reader can reach it. On an unlanded branch it is not. Say so inside the file ("until this lands, tell the coordinator"), and treat the pull request that carries it as urgent even though it changes no code. Before building something the owner may already have ruled on, read the rulings on main and on unlanded branches.

**Why.** One batch landed with six comments naming an audit that sat in a fourth, unlanded pull request. Two more mentions in a tracker used other wording and a phrase search missed them. In one day three rules sat where nobody working from main could see them. A session built what an hour-old ruling had declined, and the owner answered one question twice.

**How to check.**

```bash
# bash or zsh. The member heads are positional parameters, because zsh does not split $VAR
set -- <member head 1> <member head 2>
BASE=origin/main; W=$(mktemp -d); git fetch origin
for m in "$@"; do git cat-file -e "$m^{commit}" || echo "COULD NOT CHECK: no commit $m"; done
{ git ls-tree -r --name-only $BASE; for m in "$@"; do git diff --name-only --diff-filter=AMR "$BASE...$m"; done; } | sort -u > "$W/will_exist"
for m in "$@"; do git diff "$BASE...$m" | grep '^+' | grep -v '^+++' \
  | grep -oE '[A-Za-z0-9_./-]+/[A-Za-z0-9_.-]+\.(md|py|json|html|js|mjs|cjs|ya?ml|txt|csv|jsonl)'; done | sort -u > "$W/cited"
# a planted miss: it must be printed
echo "docs/this/does/not/exist.md" >> "$W/cited"; sort -u -o "$W/cited" "$W/cited"
wc -l "$W/will_exist" "$W/cited"; comm -23 "$W/cited" "$W/will_exist"
```

Three dots, not two, or main's newer files look like the member's. Sort both lists the same way, or `comm` is wrong with exit 0. If the planted line is missing or `will_exist` has 0 lines, the check did not run. Read what is left; most of it is harmless: relative paths, examples, files made at run time, other repositories, a `\n` stuck to a name inside JSON. Measured once: 39 cited, 13 left, 1 real. So it is a check to read, not a gate. After landing, test each path with `git cat-file -e origin/main:<path>`. The same check is worth a minute on any single pull request whose text cites files it does not add.

For a rule: `git cat-file -e origin/main:<path>` says whether the default reader has it. If not, find the commit with `git log --all --diff-filter=A --format=%H -1 -- <path>`, then run `git branch -a --contains <that sha>` as a second command. Write down the sha you looked at, because a branch moves.

<a id="lesson-68"></a>

### 68. A batch that went stale is rebuilt from its members

**Rule.** When a big landing makes `git merge origin/main` conflict in dozens of files on a batch branch, do not resolve that merge: each conflict mixes the members, the old resolutions and new main. Rebuild.

1. List the members and drop the closed ones. If member B contains member A (`git merge-base --is-ancestor <A> <B>`), merge only B.
2. Branch from current main in a new worktree and merge the members in the old order, with `--no-ff`.
3. Replay the old batch's resolutions file by file, each file only at the merge of the last member that touches it. The old copy carries every member's lines, so earlier it would drag them into the wrong merge: until then, take that member's own side.
4. Set every counted figure to `PENDING-RECOUNT` and measure it on the finished tree. Never take a side and never add the two increases.
5. Compare what git merged by itself with the old batch. A file main never touched must be byte-identical.
6. Open the rebuilt branch as a new pull request that lists its members, and close the old one: `gh pr close <old> --comment "Superseded by #<new>: rebuilt from members on current main."`

**Why.** One stale batch conflicted with main in 46 files, and its members alone in 6 to 45 each. Nearly all were counts pinned in tests, which both sides had changed. A rebase asks about the same count once per commit; merging members asks once per member. The rebuilt batch is a new tree, so no earlier pass carries over.

**How to check.**

```bash
# per member
gh pr view <n> --json number,state,headRefOid,title
# --no-track: otherwise the new branch’s upstream is main
git fetch origin && git worktree add --no-track -b <new branch> "<full path of the new folder>" origin/main \
  && cd "<full path of the new folder>" && git merge --no-ff <member head>
# step 3, for one conflicted file
cd "<full path of the new folder>" && f="<file>" && W=$(mktemp -d) \
  && git show <old main>:"$f" > "$W/base" && git show HEAD:"$f" > "$W/current" && git show <old batch head>:"$f" > "$W/old" && {
  git merge-file -p "$W/current" "$W/base" "$W/old" > "$W/new"; n=$?
  # 128 or more: not merged, for example a binary file. “$f” is left alone
  [ "$n" -lt 128 ] && cp "$W/new" "$f"; echo "conflicts left=$n"; }
# step 5: anything printed needs reading
cd "<full path of the new folder>" || echo "COULD NOT CHECK: wrong folder"
for c in <old main> <old batch head> origin/main HEAD; do git cat-file -e "$c^{commit}" 2>/dev/null || echo "COULD NOT CHECK: no commit $c"; done
{ git diff --no-renames --name-only -z origin/main HEAD; git diff --no-renames --name-only -z <old main> <old batch head>; } \
  | sort -zu | while IFS= read -r -d '' f; do
  git diff --quiet <old main> origin/main -- "$f" && { git diff --quiet <old batch head> HEAD -- "$f" || echo "DIFFERS, main never touched it: $f"; }
done
# must print nothing
grep -rn "PENDING-RECOUNT" .
```

For files main did touch, read `git diff <old batch head> HEAD -- <file>`: every hunk must be main's change. Every open member's head is an ancestor of the new head, and no closed member's is.
