# Two branches took the same number

Migrations, decision records, handoffs, lessons, tracker rows, error codes: everybody reads the list, takes the next
free number, and sees only what has merged. A separate worktree for each session does not prevent it.

## Before you take a number

Look at every branch, and at every kind of file that uses the number. A prompt written for session 18 has already
taken 18. The memory index can name a session whose work is not pushed yet.

```bash
dir=docs/handoffs
git fetch --all --quiet || echo "FETCH FAILED: the answer below is old"
{ ls "$dir"
  git for-each-ref --format='%(refname)' refs/heads refs/remotes |
    while read -r ref; do git ls-tree -r --name-only "$ref" -- "$dir"; done
  grep -ohE 'session_[0-9]+' <your memory index and session archive>
} | grep -oE 'session_[0-9]+' | sort -t_ -k2 -n | tail -1
```

Take the next one. For other files change the folder and the pattern, and leave out the `grep` line if there is no
index. If the index writes `S167`, search for that form too. Do not search for a range that you typed by hand: it
misses what lies outside it. A number that sits inside one file is on every branch as well:
`git show "$ref:<file>" | grep -oE '<pattern>'`.

## Is there a clash?

```bash
git fetch origin
# each number printed here is used twice: first by files, then by rows in one file
if t=$(git merge-tree --write-tree origin/main HEAD); then
  git ls-tree -r --name-only "$t" -- <folder> | sed 's|.*/||' | grep -oE '^V?[0-9]+' | sort | uniq -d
  git show "$t:<file>" | grep -oE '<pattern of a row that defines an id>' | sort | uniq -d
else
  echo "NOT CHECKED: a conflict, which you settle first, or git printed an error above"
fi
```

**No output proves something only if the folder and the pattern are right.** `^V?[0-9]+` fits `0017-a.md` and
`V025__a.sql`. For other names change it, for example `^ADR-[0-9]+`. Run it once without `| uniq -d`: if no
numbers come out, it checked nothing.

One session writes several files with its number, so for handoffs list the names and see whose they are:

```bash
git fetch origin
if t=$(git merge-tree --write-tree origin/main HEAD); then
  git ls-tree -r --name-only "$t" -- docs/handoffs | grep -E 'session_<N>[^0-9a-z]'
else
  echo "NOT CHECKED: a conflict, which you settle first, or git printed an error above"
fi
```

Your own handoff must be in the list. If it is not, nothing was checked: the folder or the pattern is wrong, or the
file is not committed.

Both see `main` and your branch, not the other open ones. Run it again just before the merge.

## Give yours a new number

The one that merged first keeps the number. If neither has merged, agree with the other session.

1. Take a free number as above, not the one that your old copy of the list shows as free. Or use the suffix that the
   project has, such as `167b`.
2. Rename the file, or change the id in your row. In a conflict, keep their entry as it is and add yours under the
   new number.
3. Change every reference to **your** number: inside the files, in the index, the tracker, the pull request's title and
   text. Leave references to the other one alone.
4. Run the script that builds the site or index again, after the merge and not before.
5. Check that both entries are there and that the clash check, with a pattern that fits, finds no clash.

For a handoff, also rename the prompt that you wrote for the next session, and add one line to each handoff that names
the other: neither replaces the other. A renamed branch needs a new pull request, so keep the branch name if you can.

## A conflict that splits one call in two

In a list of calls that run over several lines (`Item("a7", "label", ...)`), git can put the first line of the **next**
item in both halves of the conflict. Keep both halves, and that line stays behind alone, without its arguments. Python
then reports the error at the end of the list, far from the line that is wrong.

```bash
python3 -c "import ast,sys; ast.parse(open(sys.argv[1]).read()); print('OK')" <file>
```

If it fails, look for an `Item(` line that is followed at once by another `Item(` line, and delete the lonely one. For
other languages, compile or load the file.
