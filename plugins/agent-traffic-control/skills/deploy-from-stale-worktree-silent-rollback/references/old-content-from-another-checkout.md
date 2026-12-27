# Old content on screen: you are looking at another checkout

Read this when a dev server, a `file://` page, the Read tool or your own CLAUDE.md shows old text although the change is
saved or merged. Short version: [../SKILL.md](../SKILL.md).

Every worktree has its own copy of every file, and a reader opens one path without knowing its branch. Restarting the
server or clearing a cache changes nothing. Ask both copies first:

```bash
git worktree list
grep -c "<text that only the new version has>" "<their copy>" "<your copy>"
```

Different counts: this is it. Same counts: look for a real cache.

## A local dev server keeps serving the old page

```bash
# which folder does the server run in?
pid=$(lsof -tiTCP:<port> -sTCP:LISTEN | head -1); [ -n "$pid" ] && lsof -a -p "$pid" -d cwd
git -C "<that folder>" status -sb
```

- **Run the server from your worktree**, on another port. Stop the old server only if you started it, by its process ID.
- **Or bring the change to it:** commit, then, if that folder is clean, on the branch the work belongs to and not pinned,
  `git -C "<that folder>" merge --ff-only <your branch>`.
- Don't copy the file across: that overwrites the other copy without a word. If a hook copies files between checkouts,
  read what it does first.

## A `file://` bookmark still shows the old page after the merge

Merging updates no folder on disk. `.claude/worktrees/<name>/` in the address gives it away; the main checkout is often
parked on an old branch too. `git show origin/main:<path>`, after a fetch, shows whether main is right.

Give people one folder that stays on `main`, update it after merges with `git pull --ff-only origin main`, and write in
your handoff which one it is. Only one worktree can hold `main`. If an old one does, use that one, or remove it after the
checks in [the clean-up page](../../safe-bulk-worktree-branch-cleanup/SKILL.md): a plain `git worktree remove` deletes
ignored files such as `.env` without a word.

## Read and grep disagree on line numbers

Bash runs in your worktree; Read opens exactly the path you give. Without `.claude/worktrees/<name>/` in it, that is the
main checkout, often weeks old, and no error says so. Build every path from the worktree's root, and compare one line
number with `grep -n` on the first Read. A file you wrote that never shows in `git status` went to the main checkout.

## Your CLAUDE.md is the copy from where the session started

The CLAUDE.md, AGENTS.md or GEMINI.md in your context comes from the checkout the session started in. It carries no date,
and in an old worktree it is weeks old. **So when it seems wrong, the file on main is usually right**, and an issue about
it would blame the wrong thing. Before you write what the file says or that it is outdated, read main's:

```bash
git fetch origin main && git log -1 --format='%h %ci %s' origin/main -- CLAUDE.md \
  && git show origin/main:CLAUDE.md | grep -n "<what your claim is about>"
```

- Say which copy: "mine, from `<folder>` at `<commit>`, says A; main's, read just now, says B".
- **Did a message at session start say that your copy differs from main's?** Then say nothing about the file until you have
  read main's. One session skimmed that message and used old rules for hours.
- **Longer or more detailed does not mean newer.** Old copies are often longer: a rewrite removes old correction notes.
- **The age of a session proves nothing.** After a compaction the file may be read from disk again (seen once), so the
  text can change under you. Look in your context for a sentence that only one version has.
- **You can't read another session's context from disk.** Ask it to look for that sentence. What it quotes to you as a
  house rule comes from its own checkout too, and a worktree named after a session may not be the one it works in.
- To refresh an old worktree of your own, merge main into it. If another session uses it, ask that session, and never
  reset it. **Never move one that is pinned to a commit for a measurement**: read main's file with `git show` instead.
- The same goes for an installed plugin or skill: the version in a cache folder's name is not proof of the latest one.
