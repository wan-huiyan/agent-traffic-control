---
name: recover-killed-session-from-transcript-and-worktree
listing_tier: name-led
description: |
  Recover a prior Claude Code session that crashed or was killed mid task — its plan, its work and
  what killed it — from its transcript and its leftover worktree.
author: Claude Code
version: 1.2.1
date: 2026-12-26
symptom_area: claim
symptom: "A session crashed or was killed partway, leaving a worktree and no summary."
first_step: "Read its worktree and transcript for the plan and cause, and check every \"done\" claim again."
---
# Recover a killed Claude Code session from its transcript + worktree

## Problem
A prior session was doing real work (building a feature, fixing a batch of issues) and got killed
mid-task — a hung tool call, an API 529 after a long run, the user quit. It left uncommitted WIP and
a half-finished plan, but no handoff. Starting fresh wastes the work AND risks repeating whatever
killed it. The session's full intent + state lives in its **transcript JSONL** + its **worktree
artifacts** — recover from there.

## Context / Trigger Conditions

**Every trigger below depends on a human noticing.** That is this skill's weak point, not its
scope: a subagent killed mid-run leaves its partial output sitting in the parent's transcript, and
a later session resuming that branch reads it as a finished result. Nothing prompts anyone to
reach for this skill at all.

The [`resume-gate`](../../hooks/resume-gate/) hook in this same plugin is an automatic trigger
for one case: the interrupted session itself is resumed.
It runs on `SessionStart:resume`, detects the two ways a subagent dies (the harness's own
partial-output notice for a synchronous one; a non-`completed` task-notification status for an
async one), names each affected subagent, and puts an `ask` prompt in front of `git push` and
the publishing tools on its list (not merges) until they have been re-verified. Its warning points back here. **A new session that picks
up a dead one's work gets no warning and no `ask`**: the start-up part does not run there, and the
hook reads only the current session's transcript. In that case step 4 below depends on you.

- User: "the session yesterday on worktree X got killed, the transcript might help" / "resume it".
- A `resume-gate` warning on session start naming a subagent whose work was never assessed.
- An isolated git worktree with uncommitted WIP + a leftover `tasks/session_N_todo.md` (or similar
  plan file) + maybe a baseline screenshot, but no matching merged PRs.
- A branch with uncommitted changes whose intent you need.

## Solution

### 1. Find the worktree + leftover artifacts (cheap, do first)
```bash
# find the named worktree + its branch/HEAD
git -C "<repo>" worktree list
# leftover plan, named session_N_todo.md, and baseline pngs
ls "<worktree>/tasks/" "<worktree>/"
# uncommitted WIP from the killed run
git -C "<worktree>" status -sb
# what it did right before dying
git -C "<worktree>" reflog -20
```
A leftover `tasks/session_N_todo.md` is gold — it's usually the killed session's (often advisor-vetted)
plan with specific implementation notes. Read it FIRST; it may make transcript-mining optional.

### 2. Locate + identify the transcript
Transcripts live at `~/.claude/projects/<encoded-cwd>/*.jsonl`, where `<encoded-cwd>` is the session's
working dir with `/` and `.` → `-` (a worktree at `.../.claude/worktrees/token-app` →
`...--claude-worktrees-token-app`). **Each worktree gets its own directory**, so an earlier session's
transcript may not be under `~/.claude/projects/` where you looked. If the folder is unknown, see
[Also covers](#also-covers).
```bash
DIR=~/.claude/projects/<encoded-worktree-path>
# newest = most likely the killed session
ls -lt "$DIR"/*.jsonl
for f in "$DIR"/*.jsonl; do printf "%6s  %s\n" "$(wc -l < "$f")" "$(basename "$f")"; done
```
The killed session is usually the **most-recently-modified** file; it's often abnormally SHORT (died
early) or ends abruptly. Confirm by reading its tail (below). If the file is still growing, the
session is alive. A quiet file does not prove it is dead: ask the user before changing its worktree.

### 3. Mine it for the three things that matter
Each JSONL line is a JSON object; `user` content is a string, `assistant` content an array of
text/tool_use blocks. Extract with `jq` (don't read whole multi-MB files into context):
```bash
f=~/.claude/projects/<encoded-worktree-path>/<the file you picked>.jsonl
# user messages: decisions and instructions. Content is a STRING for type==“user”
jq -rc 'select(.type=="user" and (.message.content|type=="string")) | .message.content' "$f" \
  | grep -viE 'system-reminder|tool_result'
# the last things that happened before death, so the cause
jq -rc 'select(.type=="assistant") | .message.content[]? |
  if .type=="text" then "TEXT:"+(.text[0:200]) elif .type=="tool_use" then "TOOL:"+.name else .type end' "$f" | tail -15
```
Recover:
- **The plan** — what it was building (cross-check the leftover `tasks/*.md`).
- **The cause of death** — the last tool call + any error. (Real example: the tail showed
  `browser_take_screenshot` hung on "waiting for element to be stable" then API 529 — the screenshot
  trap, see `playwright-screenshot-hangs-on-infinite-animation`. Knowing this, you AVOID the same call.)
- **User decisions made in that session** — scope choices, approvals, preferences. Quote them; do NOT
  re-ask the user things they already decided in the dead run.

For large transcripts, dispatch a subagent to mine them (protects your context) — but **transcript
mining can overload** (a fan-out subagent 529'd here); if it fails, fall back to `jq` yourself.

### 4. Re-verify the dead session's "done" claims — they're often PARTIAL
A killed session's "fixed and verified" notes were frequently written mid-verification (it died before
finishing). Real example: the dead run claimed "#50 fixed and verified numerically" but had only
checked ONE symptom (the right-edge); the fix was actually incomplete (label still wrapped, value still
clipped) — caught only by re-measuring fully. **Re-verify inherited fixes end-to-end before trusting them.**

**An old prompt or plan is not the current state.** If the user says to run it and adds that
something has landed since ("but note #12"), read each of those first, say what changes, and ask
before you act.

## Verification
- The recovered plan matches the leftover artifacts + reflog.
- You can state the cause of death and have a concrete way to avoid it.
- You've listed the user decisions from the dead session and are not re-asking them.
- Inherited "done" items are re-verified, not assumed.

## Notes
- **Recovery is the second-best outcome; being told is the first**, so install the
  [`resume-gate`](../../hooks/resume-gate/) hook described above. It tells you only when the
  interrupted session itself is resumed.
- To move the dead session's work onto current main, commit it first, in its worktree and after
  reading `git status --short`: `git switch -c wip/<name> && git add -A && git commit -m "WIP"`. Then
  `git fetch origin && git switch --no-track -c <new-name> origin/main` and cherry-pick its commits.
  Do not stash: plain `git stash` leaves untracked files out, and all worktrees share one stash list.
- See also: `playwright-screenshot-hangs-on-infinite-animation` (a common session-killer),
  `claude-code-session-shipped-and-agent-labels-from-transcript` (extraction mechanics).

## Related skills in this toolkit

The first is hidden from the skill list, so the Skill tool refuses it: open the file with Read.

- [`pr-conflict-from-mid-flight-merges`](../pr-conflict-from-mid-flight-merges/references/same-number-twice.md) — two sessions picked the same handoff number because each only sees what merged on its own branch
- [`deploy-from-stale-worktree-silent-rollback`](../deploy-from-stale-worktree-silent-rollback/SKILL.md#2-has-somebody-else-changed-what-is-live) — a parallel session already shipped a different fix to the same live artefact while you were building yours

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
