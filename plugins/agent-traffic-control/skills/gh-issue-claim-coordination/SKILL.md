---
name: gh-issue-claim-coordination
listing_tier: short
description: |
  Before writing code for a GitHub issue another session might take, claim it with an assignee,
  a `wip` label and this session's id, so a sibling stops, even on the same login. Trigger on
  "pick up issue #N", "work through the open issues", "is anyone on this?". Not for filing.
symptom_area: claim
symptom: "Two sessions may be starting the same issue, even on the same GitHub login."
first_step: "Run the claim script; start only if it prints `CLAIMED` or `RESUMED`."
---
# GitHub issue claim coordination (assignee + label + session id)

When multiple Claude Code sessions (or human + agent) work the same repo in parallel, two sessions can independently pick up the same issue, do parallel implementations, and collide at PR time — burning hours of duplicated work and forcing one branch to be rebased or abandoned.

**Default agent behaviour is silent.** An agent dispatched to "work on the bug-tagged issues" does not automatically check whether another session is already on issue #N. There's no built-in coordination unless this skill (or equivalent) runs at pickup.

This skill gives you a short protocol: claim, stale-claim sweep, release. The claim is visible everywhere (issue list, `gh issue list`, sibling sessions) and names the one session that holds it.

## Why three marks: assignee, `wip` label, session id

- **`assignees`** is GitHub's own "who is on this". `gh issue list --search no:assignee` lists unclaimed work.
- **A `wip` label** is easy to see in the issue list, and `gh issue list --label wip` finds every live claim.
- **A session id, in a comment** is the only mark that tells two sessions apart when both sign in as the same
  account. Without it, the second session reads "assigned to me, has `wip`" as its own claim and starts the
  same work.

## Pickup protocol

Run the script in this skill's folder. The folder is the "Base directory for this skill" shown when the skill loads.

```bash
python3 "<this skill's folder>/scripts/claim.py" claim 123
```

| Exit | It prints | You do |
|---|---|---|
| 0 | `CLAIMED: ...` | Start. |
| 0 | `RESUMED: ...` | This session id had claimed it before. Go on, unless you never did: then another worker shares your id. Stop, and give each worker its own (below). |
| 3 | `STOP: ...` | Do not start. Tell the user who holds it and let them choose. |
| 2 | why it could not tell | Do not start. Fix the cause (no `gh` login, no network, no session id) and run it again. |

A line that starts `NOTE:` names a claim or release that did not count, because GitHub doesn't list whoever wrote it
as owner, member or collaborator. An app (a bot) is never listed, so let it work under a person's login. On a public issue anybody could otherwise block the work, or free your claim by copying its id.

The script reads the issue, and stops if the issue is closed, assigned to someone else, held by another
session, or labelled `wip` with no session named. Otherwise it creates the `wip` label if the repo lacks it, posts a comment that starts `<!-- atc-claim: SESSION_ID -->`, **reads the comments again**, and goes on only
if its claim is the first one since the last release. That second read is what stops two sessions that both
saw the issue as free. The loser leaves the assignee and label alone, because on a shared login they are the
winner's.

**The session id** is `$CLAIM_SESSION_ID`, else `$CLAUDE_CODE_SESSION_ID`, which Claude Code sets in its
shell. With neither, the script refuses. Do not make a new id per call: the next call would not recognise its
own claim. `/clear` starts a new id, so after it an earlier claim reads as another session's.
**Subagents may see their parent's id**, so if several subagents pick up issues, give each one its
own `CLAIM_SESSION_ID`.

**Without the script** (no Python), do the same steps by hand: read `assignees`, `labels` and `comments`;
post the marker comment; read the comments again; then `gh issue edit 123 --add-assignee @me --add-label wip`.

### Surfacing a collision

On exit 3 **do not proceed**. Say something like:

> Issue #123 is held by another session (the id the script printed). Do you want me to (a) wait,
> (b) take a different issue, or (c) clear the claim because you know that session is gone?

The user owns that decision. Do not clear a claim on your own.

## Stale-claim sweep

Sessions crash, get cancelled, get forgotten. Without a sweep, a stale `wip` label can lock an issue forever.

**Default rule:** a claim is stale if `updatedAt` is more than **24 hours** old AND no PR is linked. Adjust the window to your workflow.

Find candidates. The command tests only the age, so look for a pull request too, for each one it
lists: `gh pr list --state all --search <N>`.

```bash
gh issue list --label wip --state open --limit 200 \
  --json number,title,assignees,updatedAt,url \
  --jq '.[] | select((now - (.updatedAt | fromdateiso8601)) > 86400)'
```

(`86400` = 24 hours in seconds. Change to `43200` for 12h, `14400` for 4h, etc.)

When you find a stale claim, **ask the user before clearing it**: the session may have paused on purpose. If they say clear it:

```bash
python3 "<this skill's folder>/scripts/claim.py" release 123 --force
```

It releases whichever session holds the claim and drops `wip`. If the issue is assigned to another account,
also run `gh issue edit 123 --remove-assignee <stale-assignee>`.

## The reverse claim: hands-off lists must cite ownership, never infer it

The protocol above records who *is* working on something. The mirror image — telling
your agents what **not** to touch — has no protocol, and it fails in the opposite
direction: instead of two sessions colliding, **nobody works on it at all**.

**What happened (real):** a pull request was put on every agent's hands-off list for
**three days**, on the assumption that it belonged to another session. It did not. It
was the user's own, opened the day before they left. The instruction not to touch it is
the entire reason nobody did.

That failure is silent in a way a collision is not. A collision produces two branches
and an argument. An over-broad hands-off list produces nothing, and a PR sitting
untouched looks exactly like a PR nobody has got to yet.

**The rule: an exclusion needs evidence of ownership, from the same primitives a claim
uses.** Ownership is recorded, so read it — do not infer it from a branch name, a
timing coincidence, or a style that looks like another session's:

```bash
# Who actually owns this? Author, assignees, and whether anything claims it.
gh pr view "$PR" --json author,assignees,createdAt,headRefName,isDraft \
  --jq '{author: .author.login, assignees: [.assignees[].login], createdAt, headRefName, isDraft}'

# And the issue it is attached to, if any — the wip label is the claim.
gh issue view "$ISSUE" --json assignees,labels,updatedAt
```

If none of those names an owner, **the honest entry is "owner unknown", not "belongs to
another session"** — and an unknown owner is a question for the user, not a reason to
freeze the item indefinitely.

**Three rules that make a hands-off list safe to publish:**

- **Every entry carries its reason and its evidence.** `#123 — hold, assigned to
  @other-session, wip label set 14:02` is checkable. `#123 — someone else's` is not, and
  it is the form that survives for three days.
- **Every entry carries an expiry.** A hands-off list is a claim like any other, so give
  it the same sweep as above: an exclusion older than the stale-claim window gets
  re-checked against `gh pr view`, not renewed by default.
- **A hold you actually need enforced is a state, not a sentence.** If the point is that
  a PR must not merge, the list is the wrong tool —
  [`control-tower`](../control-tower/SKILL.md)
  covers why a disarm does not hold while its agent is live, and why a draft does.

## Release on completion

A merged PR with a closing keyword (`Closes #123` / `Fixes #123` / `Resolves #123`) closes the issue. The
`wip` label is **not** removed by the merge, and a closed issue still showing `wip` confuses the next sweep.

After the PR merges, release your claim:

```bash
python3 "<this skill's folder>/scripts/claim.py" release 123
```

It posts a release comment and removes `wip`. It refuses if another session holds the claim. The assignee
stays as history.

### Partial-scope guardrail

If your PR only addresses **part** of an issue (`Addresses Part 1.3 of #500` rather than `Closes #500`), keep the issue claimed:

- Do **not** release after merging the partial PR.
- Do **not** remove yourself as assignee.
- The claim continues until **all** in-scope parts ship.

GitHub's closing-keyword parser can auto-close the parent issue on a partial PR if the wording drifts (e.g. `Closes #500 (part 1)` closes all of #500). Write "Addresses Part X of #N", with no closing keyword near `#N`.

## When NOT to use this skill

- **Single-session work** with zero parallel risk. The 60-second protocol is overhead with no benefit.
- **Filing new issues.** Claim happens at pickup, not creation.
- **Just reading or commenting** on an issue. The claim signals "I'm about to write code for this," not "I'm thinking about this."
- **Repos where your account can't be assigned** (rare; the script exits 2 on the `gh issue edit` step). The claim comment is already posted and still holds the issue.

## Quick reference

```bash
C="<this skill's folder>/scripts/claim.py"
# 0 go ahead, 3 stop, 2 could not tell
python3 "$C" claim 123
# your own claim, after the merge
python3 "$C" release 123
# someone else’s, only when the user says so
python3 "$C" release 123 --force

gh issue list --label wip --state open --limit 200 --json number,title,assignees,updatedAt,url \
  --jq '.[] | select((now - (.updatedAt | fromdateiso8601)) > 86400)'
```

## Sister skills / memory entries

- [`pr-conflict-from-mid-flight-merges`](../pr-conflict-from-mid-flight-merges/SKILL.md) — also covers conflicts when parallel PRs collide on generated output files, and two branches that took the same number. Downstream of a missed claim; if this skill runs, that one fires less often.

## Related skills in this toolkit

- [`stacked-pr-base-branch-deletion-auto-closes-dependent`](../stacked-pr-base-branch-deletion-auto-closes-dependent/SKILL.md#closing-words-before-an-issue-number) — a prep/planning PR's `Closes #N` closed the issue before the work was done
- [`control-tower`](../control-tower/SKILL.md) — the record that would have stopped you may exist, be correct, and sit on a branch `main` does not have. A session built work its owner had declined by name an hour earlier, because the ruling was unlanded. Search unmerged branches too, not just `main`

## Also covers

Also covers: executed-prompt-not-retired-sibling-redoes-it, parallel-pr-scope-overlap-tiebreaker-delta-check.

### Two open pull requests already do the same job

Do not pick by age, conflicts or approval. Read both diffs, and ask the user before you go against a note that names a
winner. Never deploy the second over a live first: [two pull requests for the same job](references/two-pull-requests-same-job.md).

### The work came from a handoff brief, not an issue

A handoff brief says it is the next one to take, but its work may already be merged. The brief cannot
tell you: the session that did the work is the one that should have updated it. Before you start:

```bash
# the issues it names
grep -oE '#[0-9]+' <brief>.md | sort -u
# for each of them
gh issue view <N> --json state,title
gh pr list --state merged --search "<brief file name>" --json number,title,mergedAt
```

A closed issue or a merged pull request that names the brief means stop and check. If the work is
done, retiring the brief is your job. Doing it again risks a second result that disagrees with the first.

**After you carry out a brief, retire it in both places**, once its pull request has merged: a DONE
banner at the top of the file, and its row in the index. **When you write a brief**, add its index row
in the same commit. Banner, row format and the check for missing rows:
[references/handoff-briefs.md](references/handoff-briefs.md).
