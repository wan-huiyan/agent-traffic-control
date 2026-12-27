# save-a-copy — keep a copy of unsaved edits before git wipes them

A `PreToolUse` hook on `Bash`. Before a git command that can wipe uncommitted work, it stores that
work in the repository, out of sight, and tells the session how to get it back. It refuses nothing.
It asks only when something the command can wipe is **not** in a copy.

    python3 install.py --check      # CURRENT, STALE or NOT INSTALLED; changes nothing
    python3 install.py              # copy to ~/.claude/tools/save-a-copy/, point settings.json at it
    python3 install.py --uninstall

It is off until you install it. It needs git 2.31 or later, and `/usr/bin/python3`.
`--settings <path>` uses another settings file. Your other settings and hooks stay as they are, also
those you change later. `--uninstall` leaves the program in place, and says so, if another settings file
may still use it.

## Why it exists

A review helper ran `git checkout <file>` to compare with the last commit. That threw away an edit
nobody had committed, and the helper then reported the edit as missing. There is
[a page about it](../../skills/dispatched-bash-agent-git-checkout-clobbers-uncommitted-edit/SKILL.md),
but the helper that does the damage never reads that page. A hook runs either way: Claude Code's
[hooks documentation](https://code.claude.com/docs/en/hooks) says that hooks from settings files also
run for a helper's commands.

## What a session sees

With a copy made, two lines beside the command's result, and no decision:

    save-a-copy: Before `git checkout`, the unsaved edits in /work/shop were copied (2 changed files): refs/save-a-copy/main-folder/20261226T214030Z-490ab1d2ea
    This brings them back, all or only the files named after it, and never overwrites newer edits: /usr/bin/python3 /home/me/.claude/tools/save-a-copy/save_a_copy.py restore /work/shop refs/save-a-copy/main-folder/20261226T214030Z-490ab1d2ea

Without one, a question to the person, and the same text for the session:

    save-a-copy: NOT SAVED: `git clean` can delete files in /work/shop that git ignores, and those are never copied into git: .env.
    Commit or copy them elsewhere first, or approve to go ahead without a copy.

It never answers "allow". That would skip your own permission question. With nothing to say it is silent.

**What the question does**, from the documentation of
[hooks](https://code.claude.com/docs/en/hooks), [helpers](https://code.claude.com/docs/en/sub-agents),
[runs without a person](https://code.claude.com/docs/en/headless) and
[permission modes](https://code.claude.com/docs/en/permission-modes), read on 26 December 2026. None of
it was tried in a live session yet.

| Where | What happens |
|---|---|
| Your own session | You get the permission question |
| Your own session in auto mode | Normally the same, and the classifier does not answer it for you. The page names exceptions: for a call that Claude Code's own checks flag too, the classifier can deny it before you are asked |
| A helper | The question comes to you in the main session, also for a helper in the background |
| `claude -p` with nobody to ask, `--permission-prompts none`, or `dontAsk` mode | The command is denied, and Claude reads why |
| `bypassPermissions` mode | The documentation does not say. Copies are made all the same |

**A question to expect often:** `git worktree remove` of a finished worktree that still holds an ignored
folder such as `dist/`. The hook cannot tell a build from the only copy of something. An unattended
clean-up stops there, so let it first delete the folders that it can build again.

## When it acts

| Command | What it can wipe, so what is copied |
|---|---|
| `checkout` or `restore` of files, `stash`, `rm -f`, `reset --hard`, and `--abort` or `--skip` of a merge, rebase, cherry-pick, revert or `am` | edits to tracked files |
| `reset --hard <commit>`, `checkout -f <branch>`, `switch -f`, `checkout <commit> -- <file>`, `restore --source`, `read-tree -u`, `checkout-index -f`, `apply -R`, `mv -f`, `stash -u`, `gh pr checkout --force` | the same, and new files: git may delete one that stands in the way |
| `clean -f` | new files, but not a repository or linked worktree inside: git deletes those only with a second `-f` |
| any of these after `git add` in the same command | also the new files that `git add` took: `git add -A && git reset --hard` deletes them |
| `worktree remove --force` | everything in that worktree. If the name is known only when the command runs (a loop, `xargs`), every linked worktree is copied |
| `reset` and `restore --staged` | only what is staged and different on disk; otherwise it stays silent |
| `submodule update --force`, `deinit -f`, `foreach`, `rm -f <submodule>`, and `--recurse-submodules` | the same, inside the submodules |
| `clean -x`, and `worktree remove`, `submodule deinit` and `rm <submodule>` with or without force | asks about ignored files, except those a tool makes again, such as `node_modules` |
| `clean` after a command that takes back an uncommitted line of `.gitignore`, as in `git checkout . && git clean -fd` | asks about the files that only that line kept |

It reads the command as a shell does: `cd`, `-C`, `--work-tree`, `GIT_DIR=`, quotes, `$VAR` set earlier
in the command, `{a,b}`, subshells, loops, `sh -c`, `eval`, `trap`, `xargs`, `find -exec`, and text that `echo`,
`printf` or a heredoc sends into a shell, also as `bash -c "$(cat <<'EOF' ...)"`. An array counts as
unknown, because bash and zsh read `$NAME` of one differently. If a `cd` or a variable depends on an `if`, `case`, `&&` or `||`, every
folder it can mean is copied. Text that is only quoted or printed does not count. leg-guard, whose reader this one grew from, stays quiet when it cannot follow.
This one saves the current folder instead, because **a copy too many costs little and a missed one
loses work**.

## What a copy holds

One commit under `refs/save-a-copy/<worktree>/<UTC time>-<id>`. No branch, no entry in the stash list.
HEAD, the index and your files stay as they are.

- **The files as they are on disk**, byte for byte, and **what was staged** beside them, so both come back.
- **New files**, when the command can reach them.
- **Files in a merge conflict**, with your half-done resolution. The merge itself is not kept.
- **The worktree's name**, because all worktrees of a repository share one set of references.
- Not the command: it can hold a password.

The same edits again within a day make no second copy. No name, email or signing key is needed.

**Left out, and asked about if the command can wipe it.** Whether it can is looked up: a large new data file
raises no question at `git reset --hard main` unless `main` holds a file of that name. If it is not clear,
the hook asks.

- Files over the limit: 100 MB for one copy, edits first, then small new files before large ones.
- Ignored files such as `.env`. They never go into git, because git can be pushed.
- Files that pass through a git filter whose name says it encrypts (`git-crypt` and the like). A copy
  would hold the plain text. A filter with a name that does not say so is not recognised.
- A git repository inside this one, and files this account cannot read.
- Edits in a submodule of a worktree that `worktree remove --force` deletes. A copy would lie in that
  worktree's own part of `.git` and go with it.
- Everything, when 20 seconds are over. Claude Code drops what a hook says after its own limit (40
  seconds here) and runs the command, so this hook gives up sooner and says NOT SAVED. Reading the command
  gets the first 6 of them. If that is too short, which takes thousands of lines, or if the text cannot be
  read, the hook copies the current folder and says that others may have no copy.

Set other limits in the `env` part of settings.json: `SAVE_A_COPY_MAX_MB` and `SAVE_A_COPY_SECONDS` (30
at most).

## List, look, restore, delete

    git for-each-ref refs/save-a-copy                      # list
    git diff <ref>^1 <ref>                                 # look: all that was not committed
    git diff <ref>^1 <ref>^2                               # look: only what was staged
    python3 ~/.claude/tools/save-a-copy/save_a_copy.py restore <folder> <ref> [file ...]
    git update-ref -d <ref>                                # delete one

`restore` writes a file only where nothing is, or where what is there now is in a commit or in the copy
itself. It leaves alone, and names, a file that has newer edits, that is ignored now, or whose committed
version has changed since: writing an old version over somebody's landed work would undo it. It deletes
nothing. With `--to <new folder>` it writes the copy there, `files/` and `staged/` apart, for you to
compare. It ends with 1 if something was left as it was.

Without the program, plain git works: `git show <ref>:<path> > <new file>`.

**Old copies go after 14 days**, when the next copy is made. The newest of each worktree stays. A copy is
deleted only if its name, its author and both its dates read exactly as this hook writes them.

## `git push --mirror` would publish the copies

A normal push, pull or clone does not touch them. `git push --mirror`, `git clone --mirror` and
`git bundle create <file> --all` take every reference, these too, and `git log --all` shows them. Tried on
scratch repositories, these keep them out of a push:

    # instead of --mirror
    git push --prune <remote> '+refs/heads/*:refs/heads/*' '+refs/tags/*:refs/tags/*'

    # or a .git/hooks/pre-push that stops every push that contains one
    #!/bin/sh
    if grep -q " refs/save-a-copy/"; then echo "this would publish refs/save-a-copy" >&2; exit 1; fi

For `git log --all`, add `--exclude='refs/save-a-copy/*'` before `--all`.

## What it cannot see

- **Edits made earlier in the same command.** The hook runs once, before all of it: in
  `echo x > f && git checkout -- f` the copy does not have the `x`.
- **Scripts, Makefiles and programs that call git inside**, git aliases, shell aliases and functions
  from your profile, and what `ssh` or `docker exec` runs elsewhere.
- **Other ways to lose a file:** `rm`, `mv`, `>`, `sed -i`, an editor, the Edit and Write tools, PowerShell.
  Shell commands of the Monitor tool do reach it, by the documentation.
- **A folder known only when the command runs**, such as `cd "$(some-program)"`, or `$1` in a function. It
  says so, and saves the current folder. It does not ask, because such commands are common.
- **git under another name or with another start:** an alias given with `-c alias.x=`, `$GIT` set outside the
  command, `source /dev/stdin`, and `-c submodule.recurse=true` for what lies in submodules.
- **Options in an array, or in a variable the hook cannot read.** After `OPTS=(-f side)`, zsh runs
  `git checkout $OPTS` with `-f`. The edits are copied, but a new file that `side` also has is not.
- **A script kept in a variable that a program filled**, as in `CMD=$(cat <<'EOF' ...); eval "$CMD"`. Nothing
  is copied and nothing is said.
- **A file that only this branch ignores.** In `git checkout main && git clean -fd`, `main` may lack the
  `.gitignore` line, and `clean` then deletes the file, without a question. `reset --hard <commit>` before
  `clean` is looked at.
- **An ignored file added with `git add -f`** and wiped in the same command. It is neither copied nor asked about.
- **An ignored file that another commit tracks, or that lies outside a new `sparse-checkout`.** Switching to
  that commit, also with `reset --hard <commit>` or `checkout -f <branch>`, replaces it without a word.
- **`git stash drop` and `git stash clear`.** Those edits are commits already; `drop` prints the id.

## Risks

- **It runs git before you have answered any question.** A repository's config can name programs: a file
  watcher, clean filters, hooks, and since git 2.54 hooks inside the config itself. All of these are
  switched off for the hook's own calls, and a test plants each one. A way to run a program that this list
  does not know would run. The config of a clone is written by your git, not by the author; an unpacked
  archive with a `.git` folder is another matter. `restore` does use your filters, as `git checkout` would.
- **A copy keeps what it holds for 14 days or longer.** A new file with a password that git does not
  ignore goes into it, as with `git stash -u`. So do edits to tracked files that are hidden with
  `git update-index --skip-worktree` or `--assume-unchanged`, and people keep local passwords in those.
- **Disk space.** Each copy can add up to the size limit; git frees it some time after the copy is gone.
- **Asking stops an unattended run's command**, see the table above. That is the point: nobody was there
  to say that the files could go.

## Cost

Measured on a busy 10-core laptop, middle of 9 calls, 300 tracked files. Time on the clock is noisy
there, so read the processor time.

| Command | Processor time | On the clock |
|---|---|---|
| Any command without `git` in it | 6 ms | 14 ms |
| The same if Python started every time | 38 ms | 52 ms |
| `git status` and other harmless git commands | 50 ms | 60 ms |
| `git reset --hard`, nothing to lose | 107 ms | 137 ms |
| `git reset --hard`, one edited file, copy made | 213 ms | 266 ms |

So the installed command starts in `sh`, which lets everything without `git` go. The whole input is
searched, so in a folder with `git` in its path every command takes the 50 ms.

**Why not `git stash create`?** It is faster, but it fails in a merge conflict and leaves out new files.
A temporary index covers both. The price is new files, once, in processor time:

| Unsaved | `git stash create` | temporary index, `git add -A` | this hook |
|---|---|---|---|
| one edit | 0.02 s | 0.04 s | 0.18 s |
| and 3,000 small new files | 0.02 s, new files missing | 1.5 s | 1.8 s |
| and 90 MB of new text | 0.02 s, missing | 0.7 s | 0.7 s |
| and 90 MB that cannot be packed | 0.03 s, missing | 2.0 s | 2.4 s |

`git add` was not used because it runs the repository's filters and stores what they make of a file, not
the file. The 100 MB limit comes from the last row: a few seconds at worst, inside the time limit.

## Tests

    python3 -m pytest tests/ -q
    python3 tests/mutation_check.py

The tests use scratch repositories, a throwaway home and no git identity. Those in `test_hook.py` run the
exact command that `install.py` writes, on the interpreter it names. The mutation check plants one fault
at a time in a copy of this folder, and counts it as caught only if the test named for it ran and failed.
One test runs dozens of git commands for real in an untidy folder, and fails if anything vanished that is
in no copy and was not asked about.

What the tests found while this was built: `--git-dir` was passed on under a wrong name; a copy dated in
the future by a wrong clock counted as the newest, so the real newest one was deleted; and restoring a
partly staged file after `git checkout` was refused, because the staged version on disk looked like a
newer edit.

A review of the first complete version then found more, each now a test in `test_review_findings.py`:

- `mkdir b && cd b && git reset --hard` was missed, because `b` did not exist yet and was dropped.
- From a subfolder, hidden edits were not seen and the rule for encrypted files was looked up under the
  wrong name.
- A large data file raised a question at every `git reset --hard <commit>`.
- Of two `git clean` commands, only the options of the second one counted.

A second review, of about 150 commands run for real, found more. In each of these work was lost without a word:

- `for w in ../wt-*; do git worktree remove --force "$w"; done`: a pattern, a loop or `xargs` hid the name.
- `git add -A && git reset --hard`: the new files were in no copy, and the message did not say so.
- `git clean -fdx --exclude node_modules`: with a space, `node_modules` was read as the only folder to clean.
- `[ -d x ] && cd x; git reset --hard`: only the last folder it read was saved, not every one it could be.
- `trap 'git checkout -- f' EXIT`, `git checkout $FILES`, `git checkout {a,b}.txt` and `echo ... | sh` were not seen.
- `git submodule deinit`, with or without `-f`, and `git rm <submodule>` took ignored files along.
- Forty `cd` in a row to folders that are not there doubled the work each time, past every time limit.

A third review ran about 160 commands for real, in bash and in zsh. In these, work was lost and the hook
said nothing, or named the wrong folder:

- `FILES=(a b); git checkout $FILES`: the array counted as empty.
- `bash -c "$(cat <<'EOF' ...)"` was not read. `(( n = 1 << 2 ))` hid every line after it, and
  `x=$((git checkout -- .) 2>&1)` was taken for arithmetic.
- `git worktree remove --force docs`: git means the worktree `.worktrees/docs`, the hook saved the folder `docs`.
- `git clean -fdx -e /.env` keeps only the `.env` at the top, and `git clean -fdX -e .env` deletes them all.
- A command of thousands of lines was read for longer than Claude Code waits.
