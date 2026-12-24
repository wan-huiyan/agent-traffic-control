# Planning a big redesign beside other branches

Read this before a redesign, restructure or migration replaces shared templates, layouts or views; when several planned pieces of work all edit one file; or when a section shows up on two pages after two clean merges. The short version is in [../SKILL.md](../SKILL.md).

## Before the plan: which open branches touch these files?

Auditing main is not enough. A long-running branch (a client variant, a release, staging) may hold fixes to a file you are about to rewrite. Every one of your pull requests will merge cleanly, and afterwards those fixes, often accessibility and safety ones, cannot be cherry-picked: they conflict head-on with the new markup. In one redesign, ten commits on a release branch were missed and four of them touched files the redesign replaced.

```bash
git fetch origin
set -- <planned file 1> <planned file 2>
for p in "$@"; do git cat-file -e "origin/main:$p" 2>/dev/null || echo "NOT ON MAIN: $p"; done   # from the repo root; a mistyped path would count as 0
git branch -r --no-merged origin/main --format='%(refname:short)' | while read -r b; do
  n=$(git rev-list --count "origin/main..$b" -- "$@") || { echo "COULD NOT READ $b"; continue; }
  [ "$n" -gt 0 ] && echo "$n commits touch planned files: $b (last: $(git log -1 --format=%ar "$b"))"
done
git log --oneline origin/main..<branch> -- <planned files>     # what they are
```

Branches with commits in the last 30 days or an open pull request count. A branch whose content was squash-merged still shows up: read it before you worry. In a repo with several apps, run it once per app.

For each branch it finds, ask the owner, before the plan is fixed:

1. Land those commits on main first, so the redesign absorbs them?
2. Leave those files out of the redesign for now?
3. Accept a hand merge later, and write down how it will be done?

Put the answer in the plan. If the owner says "just go", write the skipped audit in the plan's risks. After the redesign lands, run the last command again: anything it lists is the hand merge you planned for. Less needed when you only restyle and do not replace files.

## Several pieces of work, one shared file

"Split only if the files do not overlap" would make all of this serial. Work on one file can be written in parallel and merged one at a time.

1. **Riskiest first, alone.** If one piece changes stored data or the backend, must read old records, or depends on a probe that could fail, it goes first. Its result decides what a later panel can show. Land it, deploy it, and let one real run write the new data before the screen that needs it is built. Until then the screen says "not available"; never invent the data.
2. **Write the rest in parallel,** each on its own branch from `origin/main`.
3. **Merge by rising risk:** template only, then template with new routes, then whatever depends on the backend. Each later branch rebases after the one before it lands. If review and CI take longer than writing, write the next piece on the merged previous one instead: no rebase at all. Research for it can still overlap.
4. **Name the two places that collide.** The shared style block: give each piece its own marker comment (`/* === Slice B === */`). The bottom of the page: decide whose section is last, who sits above it, and who replaces something. Each piece inserts only at its own place.
5. **Or split the file first.** A small first pull request that moves the page into partials (`{% include %}`) gives each piece its own file, so they merge in any order. It costs one more pull request and review. Worth it when all the pieces land in this round, not for one or two. Let the owner choose.
6. **Point prompts at text to search for, not line numbers.** They move with the first merge.

Each piece's prompt stands alone: its branch, its place on the page, and which merge it waits for.

### All in one session, with many agents

1. Build and commit the shared base first: design tokens, shared state with its tests, data helpers. Look at it in a browser with real data.
2. Create one placeholder file per panel with its final name and inputs, wired into the page, so the whole app builds. Each agent then overwrites exactly one file.
3. Give each agent both sources: the prototype for how it looks, the existing component for what it is bound to and its edge cases. A prototype often has made-up data and none of the guards.
4. Send a small first wave. It finds gaps in the shared base before the larger wave relies on it.
5. Each agent writes only its own file and prefixes its helpers. No git, no code generation, no dev server, no full build: the coordinator does those.
6. Check with the type checker and a browser on a freshly started dev server, not the one that was hot-reloading during the edits.

One run ported about a dozen components with 16 agents this way, with no two agents editing the same file.

## Afterwards: the same section on two pages

One pull request moved a section from page X to page Y. Another, written before that landed, copied the old X into a new page Z. They touch different files, so git sees nothing, each page's tests pass, and the section is now on both Y and Z. Neither reviewer saw both changes.

```bash
grep -rln '<the section id or heading>' <templates folder>      # more than one file: found it
```

```bash
gh pr list --state merged --limit 30 --json number,title,mergedAt --jq '.[] | "\(.mergedAt)  #\(.number)  \(.title)"'    # a "move" and a "copy" or "promote" close together
```

Then render each route and count the id: exactly one should show it. With Flask, for example, `app.test_client().get(route).data.decode().count("<id>")`. Delete the copy, usually in the newer page, with a comment that says where the section lives now. Update any test that asserted the copy, and check that scripts looking for the id still find it on the right page.

To prevent it, rebase the copying branch before it merges and look for "moved X to Y" among recent merges. "Mergeable" is only a check of the text. For sections with one home, a test settles it whichever lands first:

```python
UNIQUE_SECTIONS = {"Feature Snapshot": "/library/explorer"}      # heading: the one route that shows it

@pytest.mark.parametrize("title,home", UNIQUE_SECTIONS.items())
def test_section_has_one_home(client, title, home):
    assert [r for r in PRIMARY_ROUTES if title in client.get(r).data.decode()] == [home]
```
