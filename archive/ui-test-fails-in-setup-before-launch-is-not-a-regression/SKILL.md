---
name: ui-test-fails-in-setup-before-launch-is-not-a-regression
description: |
  A batch's device or UI test run reports a block of failures, and you are about
  to blame the batch, hold it, or send an agent to fix them. Read each failure's
  FIRST message before attributing anything. If the test's own setup refused
  before the app launched (a missing environment setting, a missing fixture, a
  device that was not ready), the change under test never ran and cannot be the
  cause. Supply what setup needed, re-run, and if the same tests still fail, run
  the same test class on main to see whether they were already failing. Use when
  many UI tests fail at once, when failures cluster in one test class, when the
  failure count is round or identical across runs, or when a failing test's
  first line mentions setup, launch, configuration or an environment variable.
version: 1.0.0
date: 2026-11-30
author: wan-huiyan
disable-model-invocation: true
symptom_area: other
symptom: "A block of UI or device tests fails at once."
first_step: "Read each first failure message; setup that refused before launch did not test your change."
---
> **Retired on 2026-12-24 (version 2.0.0):** it is general UI test debugging. The part worth keeping is in [`prove-test-failures-pre-existing-via-clean-worktree`](../../plugins/agent-traffic-control/skills/prove-test-failures-pre-existing-via-clean-worktree/SKILL.md). The plugin no longer installs this page.

# A UI Test That Fails in Setup, Before Launch, Is Not a Regression

## Problem

A device test run for a batch comes back with a block of red: 15 UI tests
failed. The batch changed screens those tests cover, so the story writes
itself: the batch broke them. The next steps follow from the story: hold the
batch, dispatch a fix agent, or start reading the batch's diff for the bug.

The story skips one question: **did the app ever launch?**

A UI test has two phases. Setup prepares the run (reads settings from the
environment, installs fixtures, picks a device, launches the app). Only after
that does the test drive the app and check what it sees. A failure in setup
says something about the test machine or the run's configuration. A failure
after launch says something about the app. Both are reported as "test failed",
with the same red mark and the same count.

**Measured, 30 November 2026.** 15 UI tests failed in one batch's device run.
Every one of them failed first in its own setup: the test refused to start
because an environment setting it requires was not set, so the app was never
launched. The batch's change could not have caused that. With the setting
supplied, the same 15 tests still failed, identically. The same test class run
on main failed the same way, so the failures were already there before the
batch. The batch was not the cause in either round.

## Context / Trigger Conditions

1. Many UI or device tests fail in one run, especially in one test class.
2. The failure count is the same across re-runs, or equals the size of a test
   class.
3. A failure's first line mentions setup, launch, configuration, a missing
   setting or variable, a fixture, or a device.
4. You are about to write "the batch broke N tests", hold the batch, or brief a
   fix agent.

## Solution

### Step 1 — Read the first message of every failure

Not the summary, not the last assertion: the first failure message of each
test. Most runners print it first; for an Xcode result bundle, list the test
failures and read the first issue of each. Sort the failures into two piles:

- **Before launch.** Setup threw, skipped or refused: missing setting, missing
  fixture, no device, launch timed out.
- **After launch.** An assertion about the app failed: an element missing, a
  wrong label, a wrong state.

```bash
# a rough locator: every failure line in the log, with its line number
grep -nE 'error:|failed|Failure' <test log>
```

Count the tests you sorted and check it equals the failure total the run
reported; a pile that is short of the total means a failure you have not read.

### Step 2 — A before-launch failure is not the change

If the app never launched, nothing the change does could have run. Do not
count these against the change. Fix the run instead: supply the setting, the
fixture or the device, and run the same tests again.

### Step 3 — If they still fail with setup fixed, run the same class on main

Same device, same settings, same test class, on a clean checkout of main:

```bash
git worktree add /tmp/main-check origin/main
# run the identical test class there, with the identical environment
```

- **Same tests fail the same way on main**: already failing. Record them as
  such, with the main commit you checked, and do not hold the change for them.
- **They pass on main**: the change caused them. Now debug, and only these.

The full method for that comparison, including the traps (a shared build
cache or an installed app that the clean checkout silently reuses), is in
`prove-test-failures-pre-existing-via-clean-worktree`.

### Step 4 — Report with the evidence

Write what you found in a form someone else can check: "15 failures; all 15
first failed in setup (missing setting X, app not launched); with X supplied,
the same 15 fail identically on main at commit <sha>; not caused by this
batch."

## Verification

- Every failure is in one of the two piles, and each pile has the first
  message that put it there.
- No before-launch failure is counted against the change.
- Every after-launch failure has a run on main beside it, with the main commit
  named.

## Example

A batch's device run reported 15 UI test failures, all in one class. Reading
each failure's first message showed the same thing every time: the test's
setup required an environment setting the run had not provided, and it stopped
before launching the app. The batch was not involved. The run was repeated
with the setting provided, and the same 15 tests still failed. The same class
run on main, with the same setting, failed in the same 15 places in the same
way. The batch was
cleared, and the 15 failures were recorded as already failing on main, for a
separate fix.

## Notes

- **A round or repeated count is a hint.** Real regressions rarely fail exactly
  a whole test class, or the same number on every run. Setup failures do.
- **Do not hand a fix agent a setup failure.** An agent told to make 15 tests
  pass will find a way, and the easiest is to change the test. Give it only the
  after-launch failures that pass on main.
- **The reviewer's twin.** `subagent-pre-existing-misattribution` covers a
  review agent blaming the change for failures it never compared against main.
