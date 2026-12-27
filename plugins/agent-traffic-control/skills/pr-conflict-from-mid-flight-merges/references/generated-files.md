# Files that a script writes: in a conflict, or shared with another session

The built file is output. Work on its sources and let the script write it again. A merged total, index or order
cannot be worked out from two texts.

## The merge conflict is in files a script generates

1. **Find the script.** `head -3 <file>` often says "DO NOT EDIT". Otherwise look in the Makefile or `package.json`.
2. **Settle the source by hand.** That is the real conflict. In lists that only grow, keep every entry of both sides.
3. **Take either side of the output,** run the script, and stage what it writes:

   ```bash
   git add <source>
   git checkout --theirs -- <output files>
   # commits only if the script worked and no marker is left
   <generator command> && git add <output files> && ! git grep -nE '^(<<<<<<<|>>>>>>>)' -- :/ && git commit
   ```

   In a rebase, end with `git rebase --continue` instead of `git commit`.
4. **Check.** A second run changes nothing, and the output holds an entry from each branch.

- You cannot run the script here? Take `main`'s side for **all** of its output, so that the files at least agree, and
  write in the commit that they still have to be built.
- Two **different** files were added under one name: that is no output. Read both, then rename one or keep the fuller.
- One number in a page that people write has no script: [copy neither side](../SKILL.md#a-count-copy-neither-side).

## Another session is editing the same deliverable right now

You need not wait if the page is built from one source file for each section: every build takes in everybody's
saved sources.

1. Never edit the built file. The next build, theirs or yours, overwrites it.
2. See which sources they are in, before each group of edits. Files changed in the last minutes are theirs.
   On macOS `stat -f '%Sm %N' -t '%H:%M:%S' sections/*.html`, on Linux `ls -l --time-style=+%H:%M:%S sections/*.html`.
3. Edit only other sources, and ask the user who has which. The build script and its settings are shared too: to move a
   section, wait until they are done.
4. If a file that you edited changes afterwards, read it again and see that your edit is still there.
5. Build when the user says so. Check that both sessions' content is in the output.

A search in the built page misleads both ways: a phrase can run over a line or hold a tag, and the build can be older than
its sources. To decide whether something is missing, read the sources.

### Wrapping up on a branch you share

`git status` shows both sessions' work, so "commit everything" is wrong here.

- **Commit only your own files, by name.** Never `git add -A` or `-u`. Leave the shared page saved and uncommitted.
- **Stage, look and commit in one step.** The staging area belongs to the folder, not to you: if you stage and pause,
  their next commit takes your files.

  ```bash
  git add -- <your files> && git diff --cached --name-only && git commit -m "..." -- <your files>
  ```

- **Do not push:** `git log @{u}..HEAD` can show their unpushed commits, and a push publishes them. Do not amend a commit
  that others may have cited.
- If your files must reach `main` now, use a separate worktree from `origin/main`.
