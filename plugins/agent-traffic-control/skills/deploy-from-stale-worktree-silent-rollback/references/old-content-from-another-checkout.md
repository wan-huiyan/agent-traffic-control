# Old content on screen: you are looking at another checkout

Read this when a local dev server, a `file://` page or the Read tool shows old content although the edit is saved or merged. The short version is in [../SKILL.md](../SKILL.md).

## The cause

Every git worktree has its own copy of every file. A server, a browser bookmark and a tool call each read one path on disk, and none of them knows which branch is checked out there. Restarting the server, clearing caches or touching a file changes nothing, because the reader is looking at a different file.

Before you suspect a cache, ask both copies:

```bash
git worktree list
grep -c "<a string only the new version has>" <their copy> <your copy>
```

Different counts: this is it. Same counts: look for a real cache instead.

## A local dev server keeps serving the old page

You edited a template in worktree B and the server runs in worktree A. The page comes back byte-identical, and `touch app.py` or clearing a template cache does not help. This happens with any server that watches files, not only Flask.

```bash
pid=$(lsof -tiTCP:<port> -sTCP:LISTEN | head -1); [ -n "$pid" ] && lsof -a -p "$pid" -d cwd     # which folder does the server run in?
git -C <worktree A> status -sb                                                  # its branch, and any open edits
```

1. **Bring the edit to the server.** Commit in B, then, if A is clean and on the branch the work belongs to: `git -C <worktree A> merge --ff-only <your branch>`. It refuses anything that is not a plain fast-forward.
2. **Or run the server from B.** Stop A's server only if you started it, by its process ID, or use another port.
3. Copying one file across proves the point and nothing more. It overwrites A's copy silently, so do not work that way.

Check: `curl -s http://127.0.0.1:<port>/<page> | grep -c "<the string>"` is above 0. A new file you never committed exists only in B, so the server cannot see it either. If your project has a hook that copies files between checkouts, see what it does first: it may bring your edit over or undo it.

## A `file://` bookmark still shows the old page after the merge

The browser reads whatever that folder's branch holds, and merging updates no folder on disk. A path with `.claude/worktrees/<name>/` in it is the giveaway. The main checkout is often parked on an old feature branch too.

```bash
git fetch origin main --quiet
git show origin/main:<path> | grep -c "<the string they still see>"      # 0: main is right, the folder is old
git worktree list                                                        # which branch is the bookmarked folder on?
```

Give people one folder that stays on `main`, update it after merges (`git -C <that folder> pull --ff-only origin main`), and hand them that `file://` address. Write in your handoff which folder it is, because it goes stale again silently if someone parks it on another branch. The file's page on the forge always shows main and needs no folder.

Git allows `main` in only one worktree. If an old one holds it, either use that one as the viewer or remove it, after looking: no session works in it, `git -C <path> status --short --ignored` lists nothing you care about, and `git -C <path> log origin/main..HEAD --oneline` is empty. Then `git worktree remove <path>`, without `--force`. It refuses modified and untracked files, but deletes ignored ones such as `.env` without a word. Stashes belong to the whole repo and survive.

## Read and grep disagree on line numbers

Bash runs in your worktree. Read takes the path exactly as you give it. A path without `.claude/worktrees/<name>/` opens the main checkout, usually another branch and often weeks old, with no error. Signs: a function at line 2926 in Read and 3795 in `grep -n`, or a file that is far too short.

- Build every path from the worktree's root, the folder your session names as its working directory.
- On the first Read of a file, compare one line number with `grep -n` in the worktree.
- `git -C <main checkout> rev-parse --abbrev-ref HEAD` shows which branch you were really reading.

A file you wrote that never appears in the worktree's `git status`, or that a reviewer says does not exist, went to the main checkout the same way: look for it there.
