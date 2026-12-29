---
name: control-tower
listing_tier: short
description: Use when a session is told it is the coordinator of a pull request queue, a shared test machine, a shared laptop and peer agent sessions. Covers batching, duplicate test jobs, the census when a batch is built, turn-taking.
author: Claude Code
version: 1.19.0
date: 2026-12-28
---
# Control tower: running the queue as the coordinator

You own some or all of: the queue of open pull requests and the order they land in, a shared test machine, a laptop shared with other sessions, and the peer sessions that report to you. Keep it moving without wasting test time, landing anything unchecked, or leaving the owner guessing. You dispatch the hands-on work; you spend your own effort on the queue.

## On every wake: run this first

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/wake_check.py" --since <the time its last run printed> --production-cmd '<a command that prints the live commit>'
```

If the path above still shows a variable, put this file's folder there. The program takes under a minute and only reads. Run it in the repository's folder, or add `--repo owner/name`. Each line says OK, ACT or UNKNOWN and what it read. Exit 3 means something to do, 4 means something unread, 0 means that every check it ran is OK. Write down the `--since` value it ends with, because it stores nothing. It repeats the old value when the list of runs did not reach back far enough, and the line then names the command that reads the rest. On a busy repository it can still miss a run that took over 6 hours, or an old one started again. `--help` lists the limits you can change, and `--by-design NAME` for a check that is red, or a hook that differs, on purpose.

A program goes first because more words did not help: over three days with about 25 sessions, 12 failures repeated, and for 11 of them a rule existed and had been loaded.

| ACT on | Do this now |
|---|---|
| open pull requests | Build a batch now, not one step on one pull request ([lesson 1](references/test-machine.md#lesson-1), [7](references/landing.md#lesson-7)). |
| landed but still open | The last commit of each is inside the merged one that the line names. Do the four checks of [lesson 34](references/landing.md#lesson-34) before you close it: the merge can have been reverted since. |
| opened against closed | The queue grows however hard you work: tell the owner both numbers, and batch ([1](references/test-machine.md#lesson-1)). |
| conflicts and behind | A conflict starts no new CI run: have the resolution pushed ([70](references/ci.md#lesson-70)) or put it in a batch ([76](references/landing.md#lesson-76)). Several behind: stop merging, land one at a time ([69](references/ci.md#lesson-69)). |
| armed auto-merge | If the red check is required, it will never land and nobody is told; if not, it may land red. Make it a draft, then have it fixed ([39](references/landing.md#lesson-39)). |
| GitHub Actions runs | Read each red run's log before you name a cause, red first ([74](references/laptop.md#lesson-74), [63](references/laptop.md#lesson-63)). |
| this plugin's version | You are reading old rules: update and reload ([62](references/installed-copy.md#lesson-62)). |
| production | Merged is not live. The refused or skipped deploy is the next step ([65](references/landing.md#lesson-65)). |
| installed hooks | Run that hook's `install.py --check`. A missing program can block every call, and `disableAllHooks` stops them all. STALE: it is older, or somebody changed it here on purpose, so compare before you replace it; installing one is the owner's decision. Different on purpose: `--by-design <hook>`, which never quiets a missing program. |
| claims | Ask the owner before you clear one: `claim.py release <n> --force`. "Not seen on this computer" is no proof that the session is gone ([gh-issue-claim-coordination](../gh-issue-claim-coordination/SKILL.md)). |
| free disk, free memory | Start nothing heavy. Free only what can be rebuilt and is proven idle ([47](references/laptop.md#lesson-47), [74](references/laptop.md#lesson-74)). |

**UNKNOWN is not OK.** Read that thing another way, or say that it is unread.

## Then answer these yourself

No program can. They are the ones that came back most often (how many times in one month, in brackets).

- **Finished work outside GitHub Actions is noticed hours late (4).** Read the test machine, the laptop, agents' hand-backs and every other runner, red first ([lesson 63](references/laptop.md#lesson-63)).
- **Work parked with no named blocker (5).** For each step that is not moving, finish the sentence "this moves when ___ does ___". If the blank is you, do it now. If it is a clock time or a budget line of your own, it is no reason ([lesson 59](references/owner-goals.md#lesson-59)).
- **Asking or ordering against what the owner already decided (3, later about 30 in three days).** Before any question or order, search the record of their answers for it ([lesson 60](references/owner-goals.md#lesson-60)).
- **The owner is told something that is then taken back (44 in three days).** Does each sentence with a cause or a number name what you opened? If nothing was opened, it says "not checked yet" ([lesson 61](references/owner-goals.md#lesson-61)).
- **A change built only for the thing that judges the output (4).** For each new variant or allowance the owner asked for: does the thing that makes the output aim at it, as well as the thing that checks it ([lesson 64](references/owner-goals.md#lesson-64))?
- **An answer page with no way to copy the answer out (3).** Does every page you published that asks the owner something carry the shared copy control ([lesson 56](references/agents.md#lesson-56))?
- **A brief that carries the coordinator's own wrong claim (3).** Did you re-measure the brief's central claim yourself before sending it ([lesson 15](references/agents.md#lesson-15))?
- **A peer gets past a rule its brief stated (three ways).** Read each guard's bypass log: every bypass names a yes for that one use, and none cites the brief ([lesson 66](references/agents.md#lesson-66)).
- **An idle slot while work waits.** Fill it ([lesson 27](references/laptop.md#lesson-27)). Every few hours, name the bottleneck from numbers and act on it ([lesson 77](references/laptop.md#lesson-77)).

When a rule here is broken again, do not add words to it: let a program print the answer or refuse the step.

## The lessons, by what you are about to do

Read the file before that kind of work. [references/lessons.md](references/lessons.md) has all 81, one line each. A lesson that was merged into another keeps its number and says where it is now. Numbers never change: "`control-tower` lesson 24" is entry 24, at `#lesson-24` in the file its row names.

| Before you | Lessons | File |
|---|---|---|
| rely on this skill on a new machine or after a long gap, or on rule files in worktrees elsewhere | 62 | [installed-copy.md](references/installed-copy.md) |
| queue, drop or explain a job on the shared test machine, or change anything all sessions on a machine share | 1, 2, 3, 19, 30, 32, 41, 43, 44 | [test-machine.md](references/test-machine.md) |
| choose a batch's members, build it or test it | 4, 5, 6, 23, 25, 26, 45, 46, 67, 68 | [batches.md](references/batches.md) |
| merge anything, and straight after each landing | 7, 8, 18, 21, 24, 34, 38, 39, 40, 42, 49, 65, 75, 76, 79 | [landing.md](references/landing.md) |
| explain why nothing lands, or quote a CI saving | 69, 70, 71, 72 | [ci.md](references/ci.md) |
| start, stop or watch anything on a shared laptop | 9, 10, 11, 12, 16, 20, 27, 28, 29, 35, 47, 63, 74, 77, 80 | [laptop.md](references/laptop.md) |
| answer the owner, or report to them | 57, 58, 59, 60, 61, 64, 78, 81 | [owner-goals.md](references/owner-goals.md) |
| start or brief an agent, relay its report, or ask the owner | 13, 14, 15, 17, 22, 31, 33, 36, 37, 48, 50, 51, 52, 53, 54, 55, 56, 66, 73 | [agents.md](references/agents.md) |

Before somebody judges two versions without knowing which is which, read [blind-comparison.md](references/blind-comparison.md): your status messages are what gives it away.

The stories behind lessons 1 to 66 are in [the archive](https://github.com/wan-huiyan/agent-traffic-control/blob/main/archive/control-tower-pitfalls/pitfalls.md); you need them only to see where a rule came from.

## Load it again, and hand it on

After Claude Code compacts a conversation it keeps only the first 5,000 tokens of a skill, and it can drop the skill altogether when several were loaded. Load this one again then. A handoff to a new coordinator names this skill on its first line; if the one you inherited does not, add the line now.

## Related skills

- `gh-issue-claim-coordination`: claim work so that two peers do not pick up the same thing.
- `pr-conflict-from-mid-flight-merges`: a pull request that went stale while it sat open.
- `stacked-pr-base-branch-deletion-auto-closes-dependent`: review and merge a stack of pull requests.
- `poll-loop-treats-an-unreadable-status-as-finished`: a peer or runner that has gone quiet, and waits that mislead.
- `usage-limit-handoff-one-page-with-paste-in-starters`: hand the whole desk to another account or agent family.
- `parallel-impl-agent-dies-mid-stream-verify-working-tree`: an agent stopped or says it is done; find what it really left before you rerun, finish or merge.
