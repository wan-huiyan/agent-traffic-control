# Two lanes that check each other

One lane can't find its own misreadings. It gets a rule, writes the rule down in its own words, and builds its checks from
those words. From then on every check agrees with the rewording.

In one run two lanes read each other's work and found **26 things that neither lane's own checks had raised**, all of one
kind: something exact had been carried over approximately.

| The source said | What was carried over |
|---|---|
| an upper bound on a clock | a blanket clock |
| exact files, by name | an open path prefix |
| "before **edit**" | "before **commit**" |

Read this when two sessions or models work on one problem, when you are about to put someone else's rule into a brief,
a test or a checklist, or when an agent reviews a commit that another agent may still change.

## 1. Paste the rule, don't retell it

Put the source's own words in a quoted block with their origin, and your reading **beside** it. Watch four changes:
"up to N" becoming "N", named files becoming a folder, a verb moving in time, and a lost "usually" or "for this run".

## 2. Give each lane the original, not your notes

If lane B gets your summary of lane A, it checks your summary. Hand over the file, the finding, the diff. Ask it to say,
per item, whether it quotes or rewords. Where the two lanes' wording differs is what you wanted to find. Two lanes that agree on everything
probably read the same summary. A different model or tool for the second lane helps: you want other habits, not a second
opinion from the same ones.

## 3. Pin the commit under review

An agent amended the commit under review twice during the run. The branch looked healthy, the tests passed, and the
findings would have pointed at a commit that nobody could reach. A ref of its own keeps it:

```bash
# before the review starts, because afterwards there may be nothing left to pin
git update-ref refs/audit/<name> <sha>
git rev-parse refs/audit/<name>
# later: what the review read, and what moved since
git show refs/audit/<name> --stat
git diff refs/audit/<name> <branch>
# when the review is closed
git update-ref -d refs/audit/<name>
```

It survives an amend, a rebase, a squash and a deleted branch, in the clone where you made it. Cite the ref in every finding. This is worth doing with one
lane too.

## 4. Compare in both directions

Sort every difference into: the same finding in other words, a finding one lane missed, or two versions of the same
rule. The third looks like a disagreement about the answer, and is one about the question.

**What it costs:** about a second run. Comparing quotes with their source is easy work for a smaller model; the judgement calls
need the stronger one.
