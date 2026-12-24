# Building a batch

Read this when you choose a batch's members or build and test a batch. The one-line rules are in [../SKILL.md](../SKILL.md); this file has each rule in full, why it exists and how to check it. War stories are in [pitfalls.md](pitfalls.md).

<a id="lesson-4"></a>

### 4. Probe each candidate against current main, not only against the other members

**Rule.** Before a pull request joins a batch, fetch, then check that it merges cleanly into the current main:

```bash
git fetch origin
git merge-tree --write-tree --name-only origin/main <candidate head>
echo "exit=$?"   # 0 = merges cleanly; 1 = conflicts, and the file names are listed
```

**Why.** A probe of members against each other cannot see something that landed on main a minute ago. One member-against-member probe missed five pull requests that each conflicted with work that had just landed.

**How to check.** Every member has a clean probe against the main commit you are about to build on. Write that commit's sha next to the result: the result goes stale when main moves. A conflicted pull request starts no test run at all (`conflicted-pr-starts-no-ci-run-push-resolution-first`).

<a id="lesson-5"></a>

### 5. Check whether a pull request's content already landed

**Rule.** Before batching a pull request, check whether its content already reached main inside an earlier batch. If it did, close it with a comment that names where the content landed. Do not batch it.

**Why.** Such pull requests stay open on the forge and look exactly like batchable work. Asking "is the head an ancestor of main?" fails after a squash merge. A squash rewrites every commit, so that answer is always no. `git cherry` matches one commit at a time, so it misses content that landed inside a squashed batch.

**How to check.** Compare trees, not commit history:

```bash
merged=$(git merge-tree --write-tree origin/main <head> | head -1)
[ "$merged" = "$(git rev-parse 'origin/main^{tree}')" ] && echo "adds nothing: already landed"
```

If merging the pull request into main gives main's own tree, it adds nothing. A batch commit's subject naming a member is not evidence that the member landed (`batch-merge-subject-is-not-evidence-a-member-landed`).

<a id="lesson-6"></a>

### 6. Stack batches only one deep

**Rule.** Build batch N+1 on top of batch N's head. Test it while N is in its final run. When N lands as a squash commit, merge main into N+1 with a tool that keeps N+1's side of any conflict. Use that tool only after proving the result is byte-identical to N+1's tree. A test receipt (the saved record that a given tree passed) names a tree, not a commit. So the receipt still counts and nothing runs again.

**Why.** Stacking lets the next batch be tested while the front one finishes. Going deeper than one multiplies the rework when the front batch changes.

**How to check.** Both of these must hold before you take N+1's side:

```bash
# 1. main moved by exactly batch N: main's tree is N's final tree
[ "$(git rev-parse 'origin/main^{tree}')" = "$(git rev-parse '<N final head>^{tree}')" ] && echo "main is exactly N"
# 2. after the merge, the tree is unchanged
[ "$(git rev-parse 'HEAD^{tree}')" = "$(git rev-parse '<N+1 head before the merge>^{tree}')" ] && echo "tree unchanged"
```

If the first check fails, something else landed too. Keeping N+1's side could silently drop it, so do a normal merge and test again. Deleting N's branch can auto-close N+1's pull request if N+1 was opened against N's branch: see `stacked-pr-base-branch-deletion-auto-closes-dependent`.

<a id="lesson-23"></a>

### 23. Merge main into a batch right before you queue its tests

**Rule.** Merge current main into the batch as the last step before its tests are queued. Run nothing against the head from before that merge. When a small fix is about to land, land it first, then merge main into the next batch once.

**Why.** A test runner that requires every job's commit to contain current main defers a stale head. Also, a conflict in a generated or tracker file that tooling resolves still counts as a hand-resolved merge, and that ends any pass recorded earlier. Tests run before that merge are wasted.

**How to check.** The job's commit contains main, and the merge came before the submit:

```bash
git fetch origin
git merge-base --is-ancestor origin/main <job commit> && echo "contains main"
git log --merges --oneline <job commit> -1   # the newest merge should be the main merge, made before the tests were queued
```

<a id="lesson-25"></a>

### 25. A regenerated file owes every builder downstream of it

**Rule.** When a change regenerates a derived file, run every builder that reads that file too. Then run each builder's `--check` mode (or its equivalent).

**Why.** A file that records a hash of the regenerated file goes stale without anyone touching it. It then fails its own test that says the committed file equals the builder's output.

**How to check.** Find what derives from the regenerated file, then check each one:

```bash
grep -rln "<regenerated file name>" . --exclude-dir=.git   # candidates that read or hash it
<builder> --check   # one run per builder found; each must exit 0
```

<a id="lesson-26"></a>

### 26. A new instance of a registered kind owes the repo-wide guards

**Rule.** When a change adds a new instance of a registered kind (a data round, a template, a fixture family), its owed tests include the repo-wide guards that say "every instance is loaded or explicitly excused". The tests next to the changed files are not enough.

**Why.** One batch landed two new data rounds and ran only the tests beside them. Main then went red on a guard elsewhere that requires every round to be read or excused.

**How to check.** Search the tests for the registry's or the folder's name, and run each hit that counts instances:

```bash
grep -rln "<registry name or folder name>" --include="*test*" .
```

<a id="lesson-45"></a>

### 45. Fold a pull request whose pass a merge would end into a batch already being tested

**Rule.** When a pull request has a test pass but conflicts with main, and settling the conflict by hand would end that pass, do not re-test it alone. Add it to a batch of the same kind that is about to be tested (or being built), so the batch's single run covers it.

**Why.** In one session a small server pull request finished its own remote legs and published its pass, but main had moved and the merge conflicted in a shared tracker file. Settling that by hand ends the pass, so landing it alone would have cost a second full set of legs. Folding it into the route batch being built cost nothing extra.

**How to check.** `git merge-tree --write-tree origin/main <head>`: exit 1 with a conflict means the pass will not survive; look for an open batch of the same kind before queuing new legs.

<a id="lesson-46"></a>

### 46. Tell a batch builder when a member's head is final

**Rule.** When a member of a batch under construction is still changing (a wording fix, a fact-check record), batch your changes to it, push once, and send the builder one message with the final head and the words "no more changes are coming". If you must move it again, say which head supersedes which.

**Why.** In one session the coordinator pushed three successive heads to one member (new code, then the owner's wording change, then a fact-check record) while the builder was merging it, sending three separate "merge this head" messages. Each could have restarted the builder's merges or its remote tests on a stale head.

**How to check.** Before messaging the builder: `git ls-remote origin <member branch>` matches the head you name, and nothing else is queued for that member.
