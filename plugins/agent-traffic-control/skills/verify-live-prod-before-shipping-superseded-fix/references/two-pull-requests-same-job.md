# Two pull requests for the same job

Short version in [../SKILL.md](../SKILL.md).

## Which differences count

| Difference | Counts |
|---|---|
| new error path, retry or fallback | yes |
| a different default with a different meaning | yes |
| a check on input, a null check | yes |
| a different order of steps that changes the result | yes |
| a value pinned instead of looked up later (or the reverse) | usually |
| more or better tests of the same code | yes |
| several reviewers and fixes, against one approval | yes, as evidence |
| names, comments, formatting | no |

Why the usual rules mislead: the first author may simply have had less time; "no conflict with main"
measures the cost of a rebase; "wider scope" often means unrelated work that should ship by itself.

## Example

A note said to merge the first of two pull requests for a deploy script: it was older, had no conflict,
had an approval, and carried the docs. The diffs showed that only the second one ran `git fetch` before
counting how far behind the branch was (the first could pass with "0 behind" on old data), and only the
second deployed an image named after the commit, so that a running service shows which code it runs. The
second was merged, and the first one's docs shipped as a small separate pull request.

## Ask, then act

Offer the user three ways: merge the better one and ship the other's docs separately; copy the
improvements onto the one the note prefers; or merge as the note says and accept the gap. Prefer the
first when the advantage is a real correctness fix.

- Close the loser with a neutral comment that names the differences that decided it.
- Its other work (docs, tracker entries) goes into a small follow-up, so it is not lost.
- Check the merge commit for the improvements: `git diff "<merge-sha>^1" <merge-sha> -- <files>`.

## One of them is already live

1. Find out which from the deployed file or revision, not from `main` and not from "my PR merged".
   Search it for text that only one of the two has.
2. Never deploy the second over the first. That can undo the first, or leave two mechanisms doing one
   job. If the live one is good, the other session stands down. If the other is better, take the first
   out and put the second in as **one** change.

## Taking over another pull request on a different branch name

Base your branch on its head: `git switch -c <yours> --no-track origin/<theirs>`, which refuses if you
already have a branch of that name. Then push with the name written out: `git push -u origin <yours>`.
Without `--no-track` the upstream is **their** branch, and a bare `git push` can go there. Open yours with "Supersedes #N" and close theirs.

Before you propose building what a rule asks for, read the rule's full text on `main` and look for
the thing itself. A status word like `open` may mean "built, waiting for review".
