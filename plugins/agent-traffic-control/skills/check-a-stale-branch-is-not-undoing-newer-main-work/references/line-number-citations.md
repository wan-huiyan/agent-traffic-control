# A clean merge that leaves a line number wrong

Read this after a clean merge or rebase that touched a file other files cite by line, such as a test, page or docstring that says `handler.py:992`. The short version is in [../SKILL.md](../SKILL.md).

## The rule

After any merge, search the merged file for the cited text and read the new line number off the result. Never add the size of your insertion to the old number. Never trust the number because someone fixed it minutes ago.

Two branches can each correct the same citation for their own tree. The edits sit on different lines, so git merges them without a conflict, and the merged tree matches neither. A line number is a measurement of one commit. A clean merge says nothing about it either way: in one morning, one clean merge kept the right number and another cited 3154 on one side and 3189 on the other, while the real line was 3194.

Signs: both sides changed the length of a file others cite, a cited `path:NNN` or a test about line numbers is in the diff, or the cited file shows up in `git log --oneline <base>..origin/main -- <cited file>`.

## The check

```bash
grep -n "<the cited text>" <cited file>            # the text stays, the address moves
<test runner> <the tests that pin line numbers>    # on the merge commit, before the long tests
git grep -nE "handler\.py:(970|1537|1560)"         # the numbers you just retired, in every file type: no hits
```

Fix the number, not the code it points at. One exception: if the citing page must not be edited, because its owner has already answered on it, move your inserted block below the cited code and run the whole documentation test set again, since the move shifts every line in between.

- A dated document that disagrees with main is expected: it describes the tree it was measured on. Find that commit before you "fix" it.
- Tests in your worktree speak for your branch. For main, read `git show origin/main:<path>`.
- Where a citation has to last, cite a function or constant name, or write the commit beside the number.
- Not for a conflict in a generated file: see `pr-conflict-from-mid-flight-merges`.
