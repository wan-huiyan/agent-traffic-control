# Two pull requests for the same job

Two open pull requests do the same job, and a note says which one should win: the first, the one without conflicts, the
approved one. Those rules pick the easier merge, not the better code. Claiming the issue first avoids this:
[../SKILL.md](../SKILL.md).

## Read both diffs before you choose

```bash
# outside the repo, so no commit picks the diffs up
d=$(mktemp -d)
for n in <A> <B>; do
  gh pr view $n --json number,state,mergeable,mergeStateStatus,createdAt,additions,deletions
  gh pr diff $n > "$d/pr-$n.diff"
done
# two files, neither empty
ls -l "$d"
```

- The note may be old. If one has already merged, there is nothing to choose.
- List what only one of them has. It counts when it changes behaviour: a new error path or retry, a check on input, another
  default, another order of steps, a value pinned instead of looked up later, better tests of the same code, several
  reviews with fixes. Names, comments and formatting don't count.
- "No conflict" measures the cost of a rebase. "Wider scope" is often unrelated work that should ship by itself.

In one case the note preferred the older, approved pull request for a deploy script. Only the other one ran `git fetch`
before it counted how far behind the folder was; the first could say "0 behind" from old data.

## Ask, then act

No real difference: follow the note. If the loser has a real advantage, **ask the user before you go against the note**,
because this decides which code ships. Offer three ways: merge the better one and ship the other's docs separately (best
when the advantage is a real fix), copy the improvements onto the preferred one, or merge as the note says and accept the gap.

- Close the loser with a neutral comment that names the differences that decided it.
- Put its other work, such as docs or tracker rows, into a small follow-up, so that it is not lost.
- Check that the improvements are in the merge: `git diff "<merge-sha>^1" <merge-sha> -- <files>`.

## One of them is already live

Find out which from the deployed file or revision, not from `main` and not from "my pull request merged". **Never deploy
the second over the first.** See [what to do when somebody else changed what is live](../../deploy-from-stale-worktree-silent-rollback/SKILL.md#2-has-somebody-else-changed-what-is-live).

## Taking over another pull request on a different branch name

Base your branch on its head: `git switch -c <yours> --no-track origin/<theirs>`. It refuses if you already have a branch
of that name. Then push with the name written out: `git push -u origin <yours>`. Without `--no-track` the upstream is
**their** branch, and a bare `git push` can go there. Open yours with "Supersedes #N" and close theirs.

## Before you build what a rule asks for

Read the rule's full text on `main`, not its title, and look for the thing itself. A status word like `open` may mean "built, waiting
for review".
