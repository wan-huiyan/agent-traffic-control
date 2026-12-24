---
name: prep-pr-close-keyword-auto-closes-issue
description: |
  Diagnose and prevent the trap where a scaffolding/prep/planning/handoff PR
  (one that ships a paste-ready prompt, an ADR, an implementation plan, or
  any docs-only artefact describing FUTURE work) contains a close-keyword
  like `closes #N` / `fixes #N` / `resolves #N` in its TITLE or BODY, which
  GitHub auto-applies at merge time — closing issue #N BEFORE the actual
  implementation work has been done. Use when: (1) `gh issue view <N>` reports
  the issue CLOSED but you know the work hasn't run, (2) you're about to open
  a PR shipping a "next-session prompt" / "implementation plan" / "ADR
  proposal" / "scaffolding" and the title or body references an issue,
  (3) `gh api repos/<O>/<R>/issues/<N>/timeline` shows the closing commit is
  a docs-only PR (only `docs/handoffs/`, `docs/plans/`, `docs/decisions/`,
  or `docs/specs/` paths changed), (4) a fresh session is asked to execute
  an issue that already shows as CLOSED. Different from
  the one-keyword-one-issue case (THERE: one of many issues closed
  on merge; HERE: an issue closed correctly per its keyword but at the wrong
  TIME — during prep, not during implementation). Includes a paste-ready
  diagnostic snippet, a reopen-comment template, an audit recipe for scanning
  closed issues for false-positives across a repo, and a prevention
  convention (use bare `#N` references in non-implementation PRs). v1.2.0 adds
  the NEGATED-KEYWORD variant: writing `Does not close #N` / `does not resolve #N`
  / `partial — closes #N later` in a commit or PR body STILL auto-closes #N
  (GitHub's parser ignores the negation), and this fires for CODE PRs too (not
  just docs/prep) — and squash-merge reads the COMMIT body, which can differ
  from the PR description. Use when an issue closed despite a "does not close"
  hedge, or a partial-implementation PR closed a multi-part issue.
author: Claude Code
version: 1.3.0
date: 2026-12-24
disable-model-invocation: true
symptom_area: pr
symptom: "An issue is closed although the work was never done; a planning pull request said \"closes #N\"."
first_step: "Reopen the issue and remove closing keywords from planning pull requests."
---

# Prep PR close-keyword auto-closes issue prematurely

## When to use

- `gh issue view <N>` says CLOSED but you know the work has not run, or a fresh session is asked
  to do an issue that already shows as CLOSED.
- You are about to open a PR that ships a prompt, plan, ADR, handoff or other docs about future
  work, and its title or body has a closing keyword before an issue number.
- An issue closed despite "does not close", or after a partial implementation.
- You want to scan a repo for issues closed this way.

Not for: a PR that really implements the issue. Several issues named and only the first closed is
the one-keyword-one-issue case in [the check](#the-check).

## The rule

Merging into the default branch closes `#N` when a closing keyword stands before it in the PR
description or in a commit message (a squash commit's message can carry the PR title and body).
GitHub does not ask whether the diff did the work, or read the words around the keyword:
`Does not close #N` **still closes it**.

Documented keywords: `close`, `closes`, `closed`, `fix`, `fixes`, `fixed`, `resolve`, `resolves`,
`resolved`, with or without a colon, in any case. Put one only in the PR that holds the
implementing diff (`fix(<area>): <what shipped> (closes #N)`). Elsewhere write `#N`, `Tracks #N`,
`Partial for #N` or `Scopes only part of #N`.

## The check

```bash
gh api --paginate repos/<OWNER>/<REPO>/issues/<N>/timeline \
  --jq '.[] | select(.event=="closed") | {created_at, commit_id, source: (.source.issue.number // .source.pull_request.number // null)}'
gh api repos/<OWNER>/<REPO>/commits/<COMMIT_ID>/pulls --jq '.[] | {number, title, merged_at}'
gh pr view <M> --json files,title,body --jq '{title, files: [.files[].path]}'
```

Read the merge commit's message too; it can differ from the PR description. Only docs paths plus a
closing keyword means the trap fired. Reopen with the reason:

```bash
gh issue reopen <N> --comment "Re-opened: PR #<M> closed this by keyword, but its diff does not do the work."
gh issue view <N> --json state --jq .state   # OPEN
```

## Example

A docs PR titled `docs: next-session prompt for the historical backfill (closes #672)`
changed only a handoff and generated docs pages. Merging it closed #672 with the backfill not run.
The next session saw CLOSED, traced the close to that PR, reopened the issue, ran the backfill and
closed it from the implementing PR.

**The opposite case: one keyword closes one issue.** `Closes #4, #5, #6` closes only #4. Write the
keyword before each number, or close the rest by hand.

## Read more

- [references/diagnose-and-audit.md](references/diagnose-and-audit.md): the verdict table, the full
  reopen comment and the repo-wide audit commands.
- [references/evidence.md](references/evidence.md): how often it fired in real audits, false matches
  to filter before reopening, and a CI check that flags docs-only PRs with a closing keyword.
