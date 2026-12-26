# A big redesign beside other open branches

## Before the plan: which open branches touch these files?

Checking `main` is not enough. A long-running branch (a client version, a release, staging) can hold fixes to a
file that you are about to replace. Your pull requests will merge cleanly, and afterwards those fixes, often for
accessibility or safety, cannot be brought over: they conflict with every line of the new file. In one redesign
ten commits on a release branch were missed, and four of them touched replaced files.

```bash
git fetch origin
set -- <planned file 1> <planned file 2>
# run this from the top folder. A mistyped path would count as 0
for p in "$@"; do git cat-file -e "origin/main:$p" 2>/dev/null || echo "NOT ON MAIN: $p"; done
git branch -r --no-merged origin/main --format='%(refname:short)' | while read -r b; do
  n=$(git rev-list --count "origin/main..$b" -- "$@") || { echo "COULD NOT READ $b"; continue; }
  [ "$n" -gt 0 ] && echo "$n commits touch planned files: $b (last: $(git log -1 --format=%ar "$b"))"
done
```

A squash-merged branch still shows up, so read it before you worry. For each branch that counts, ask the owner
before the plan is fixed:

1. Land those commits on `main` first, so that the redesign takes them in?
2. Leave those files out of the redesign for now?
3. Accept a merge by hand later, and write down how?

Write the answer in the plan. If the owner says "just go", write the skipped check in the plan as a risk.

## Several pieces of work, one shared file

They can be written side by side, and must be merged one at a time.

1. **The riskiest first, alone:** whatever changes stored data or the backend. Land it, deploy it, and let one real
   run write the new data before you build the screen that shows it. Until then the screen says "not available".
   Never invent the data.
2. **Write the others side by side,** each on its own branch from `origin/main`. Merge them from low risk to high,
   and bring `main` into the next one after each landing.
3. **Name the places that collide:** give each piece its own marker comment in the style block, and agree who is
   last on the page. Each piece inserts only at its own place.
4. **Or split the file first,** in a small pull request that gives each piece its own file. Then they merge in any
   order.
5. Prompts name text to search for, not line numbers. The first merge moves them.

With many agents in one session: commit the shared base and one placeholder file for each panel first. Each agent
then overwrites exactly one file and runs no git. Send a small first group, because it finds the gaps in the base.
At the end check with a freshly started server, not the one that was reloading during the edits.

## Afterwards: the same section on two pages

One pull request moved a section from page X to page Y. Another one, written before that landed, copied the old X
into a new page Z. The files differ, so git sees nothing, every test passes, and the section is on both pages.

```bash
# more than one file: found it
grep -rln '<the section id or heading>' <templates folder>
# a move and a copy that landed close together
gh pr list --state merged --limit 30 --json number,title,mergedAt
```

Delete the copy, usually in the newer page, and correct a test that expects it there. Scripts that look for the
section must still find it on the right page. For a section with one home, a test that opens every page and expects
it on exactly one settles this for good.
