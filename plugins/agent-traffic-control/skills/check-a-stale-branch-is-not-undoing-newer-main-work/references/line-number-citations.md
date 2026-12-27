# A clean merge that leaves a line number wrong

A test, a page or a docstring says `handler.py:992`. Two branches each correct that number for their own copy.
Git merges both without a conflict, and the merged file matches neither. In one case the two sides said 3154 and
3189, and the line was at 3194.

After any merge that changed the length of a cited file, search for the cited text and read the number off the
result. Do not add the size of your insertion to the old number, and do not trust a number because somebody
corrected it minutes ago.

```bash
# the text stays, the line number moves
grep -n '<the cited text>' <cited file>
# the numbers you just retired: no hits
git grep -nE '<file name>:(<old number>|<other old number>)'
```

- Correct the number, not the code that it points at.
- A dated document describes the commit it was written on. Find that commit before you "correct" it.
- Where a citation has to last, cite the name of a function, or write the commit beside the number.
