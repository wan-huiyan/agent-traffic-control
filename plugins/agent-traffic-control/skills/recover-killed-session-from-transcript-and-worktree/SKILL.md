---
name: recover-killed-session-from-transcript-and-worktree
listing_tier: name-led
description: |
  Recover a prior Claude Code session that crashed or was killed mid task — its plan, its work and
  what killed it — from its transcript and its leftover worktree.
author: Claude Code
version: 1.3.0
date: 2026-12-28
symptom_area: claim
symptom: "A session crashed or was killed partway, leaving a worktree and no summary."
first_step: "Read its worktree and transcript for the plan and cause, and check every \"done\" claim again."
---
# Recover a killed Claude Code session from its transcript + worktree

A session was killed in the middle of its work: a hung tool call, an API error, a user who quit. It left uncommitted work and half a plan, but no summary. Starting afresh wastes that work and may repeat what killed it. Its plan and its state are in its transcript and its worktree.

**Often nothing warns you.** The [`resume-gate`](../../hooks/resume-gate/) hook, if it is installed, warns in one case only: the interrupted session itself is resumed. It then names each helper that died, and asks before a `git push` and the publishing tools on its list (not before a merge) until its work was checked. A new session that picks up a dead one's work gets no warning and no question, although the partial output of a dead helper reads like a finished result. In that case step 4 depends on you.

## 1. The worktree first

```bash
# the worktree, its branch and commit
git -C "<repo>" worktree list
# a leftover plan, often named session_N_todo.md
ls "<worktree>/tasks/" "<worktree>/"
# uncommitted work
git -C "<worktree>" status -sb
# what it did just before it died
git -C "<worktree>" reflog -20
```

Read a leftover plan before anything else. It may save you the transcript.

## 2. Find the transcript

It is `~/.claude/projects/<folder>/<session id>.jsonl`. `<folder>` is the session's working folder with every character that is not a letter or a digit turned into `-`, so `_` as well. A name longer than 200 characters is cut and gets a hash at the end. **Each worktree has a folder of its own**, and it stays when the worktree is removed. Claude Code deletes transcripts after 30 days unless the setting `cleanupPeriodDays` says otherwise, so copy one that you still need. If you don't know the folder, see [Also covers](#also-covers).

```bash
DIR=~/.claude/projects/<folder>
# the newest is most likely the killed session
ls -lt "$DIR"/*.jsonl
for f in "$DIR"/*.jsonl; do printf "%6s  %s\n" "$(wc -l < "$f")" "$(basename "$f")"; done
```

It is often short, or it ends abruptly. If the file is still growing, the session is alive. **A quiet file does not prove that it is dead: ask the user before you change its worktree.**

## 3. Read three things out of it

Don't read a file of several megabytes into your context. A user message is sometimes a string and sometimes a list; an assistant message is always a list.

```bash
f=~/.claude/projects/<folder>/<the file you picked>.jsonl
# what the user said: decisions and instructions (messages with a picture are lists: see the last point on this page)
jq -rc 'select(.type=="user" and (.message.content|type=="string")) | .message.content' "$f" \
  | grep -viE 'system-reminder|tool_result'
# the last things that happened, and so the cause
jq -rc 'select(.type=="assistant") | .message.content[]? |
  if .type=="text" then "TEXT:"+(.text[0:200]) elif .type=="tool_use" then "TOOL:"+.name else .type end' "$f" | tail -15
```

- **The plan.** Compare it with the leftover file and the reflog.
- **What killed it:** the last tool call and its error. Don't make the same call again.
- **What the user decided:** scope, approvals, preferences. Quote it, and don't ask again.

For a large file send a helper. Reading transcripts can overload it too; if it dies, use `jq` yourself.

## 4. Check every "done" again

A killed session often wrote "fixed and verified" while it was still checking. One had looked at one symptom of three, and the mend was only half there. Test each inherited mend from end to end before you rely on it.

**An old prompt or plan is not the current state.** If the user says to run it and adds that something has landed since ("but note #12"), read each of those first, say what changes, and ask before you act.

## 5. Bring the work onto current main

Commit it first, in its worktree and after you have read `git status --short`: `git switch -c wip/<name> && git add -A && git commit -m "WIP"`. Then `git fetch origin && git switch --no-track -c <new-name> origin/main` and cherry-pick its commits. **Do not stash:** plain `git stash` leaves untracked files out, and all worktrees share one stash list.

If two sessions took the same number for a handoff, see [same number twice](../pr-conflict-from-mid-flight-merges/references/same-number-twice.md). If the work was going live, first see whether [somebody else has changed what is live](../deploy-from-stale-worktree-silent-rollback/SKILL.md#2-has-somebody-else-changed-what-is-live).

## Also covers

Also covers: claude-code-projects-jsonl-worktree-fanout.

### "Find the session where we discussed X"

Search every directory for that project, not only the one named after the main checkout. A project
that uses worktrees can have dozens, and they stay after `git worktree remove`.

```bash
# more than one line = worktrees
ls ~/.claude/projects/ | grep -i "<project-keyword>"
find ~/.claude/projects -name '*.jsonl' -not -path '*/subagents/*' -path '*<project-keyword>*' \
  -newermt "<earliest date>" -exec grep -ilE "<words from the conversation>" {} +
```

- On a Mac with a long history this can take more than two minutes. Start with a recent date and a
  narrow keyword, or run it in the background.
- `-path` is case sensitive; use `-ipath` if unsure. Drop `-newermt` if nothing comes back.
- `<session-id>/subagents/agent-*.jsonl` are dispatched agents, not conversations with the user, so
  the search leaves them out.
- To read what the user typed, use the first `jq` line in step 3. It leaves out list content; a
  message with an attached image is a list, so also try
  `.message.content[]? | select(.type=="text") | .text`. Skip texts that start with `<` or contain
  "Base directory": those are injected by the harness.

Do not report "no such session" until this search has covered every directory of the project.
