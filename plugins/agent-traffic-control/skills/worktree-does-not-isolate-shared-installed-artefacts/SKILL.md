---
name: worktree-does-not-isolate-shared-installed-artefacts
listing_tier: name-led
description: |
  A test or build result in a worktree contradicts one you trust, or shows code you reverted.
author: Claude Code
version: 1.2.0
date: 2026-12-26
symptom_area: wt
symptom: "A test result contradicts one you trust, or shows values from a build you reverted."
first_step: "Compare file contents; caches, simulators and venvs are shared by all worktrees."
---

# A worktree does not isolate anything installed outside it

## When to reach for this

A git worktree isolates the SOURCE TREE and nothing else. Anything installed or cached under a key that is not the worktree path — a simulator keyed by bundle id, DerivedData keyed by project path, a plugin cache keyed by version string, a venv keyed by package name — is shared by every worktree on the machine, so a build/test/run in one worktree can silently exercise ANOTHER worktree's artefact. Use when: (1) a test result contradicts one you already trust, or reports values from a build you reverted; (2) suites you never touched fail, or a "clean worktree" baseline disagrees with a full run; (3) two runs that should differ produce identical output, or a fix appears to have no effect; (4) several sessions/worktrees build the same app on one machine. Fix: check PROVENANCE (bytes and compiled-in source paths), not version labels; uninstall/pin the shared artefact rather than trusting a rebuild; and verify a staleness fix the way you verified the staleness.

## Problem

Worktrees make source isolation cheap, which makes it easy to believe the whole
build is isolated. It is not. The worktree is one input; every other input is
keyed by something else and is therefore **shared by every worktree on the
machine**:

| keyed by | shared artefact |
|---|---|
| package name | venv / editable install (see [Also covers](#also-covers)) |
| bundle id | an installed app on a simulator/emulator/device |
| project path *or* a hash of it | build caches (Xcode DerivedData, gradle, cargo target dirs) |
| version string | a plugin/tool cache directory |
| port | a dev server another worktree started |

So a run in worktree A can exercise worktree B's artefact, and **nothing in the
output says so**. There is no crash and no blank — just a confident, complete,
internally consistent answer about the wrong code.

## Context / Trigger Conditions

- Several sessions or worktrees on one machine building the same app.
- A test result **contradicts one you already trust** — especially if it reports
  values matching a build you reverted earlier.
- Suites your diff never touched fail, or fail *differently* between two runs.
- A "clean worktree" baseline disagrees with a full run. **The baseline is not
  automatically clean** — it shares every artefact in the table above.
- A fix appears to have no effect, or a reverted bug still appears.

## Why it happens

Each of these caches is keyed on identity the worktree does not participate in.
A simulator holds **one app per bundle id**, so whichever worktree installed
last wins and the next `xcodebuild test` may reuse it. A tool cache directory
named for a version is refreshed on the *version*, so republishing the same
version leaves stale content behind a correct-looking label.

**The three worst properties, in order:**

1. **The failure is confident.** It produces detailed, plausible, wrong results
   rather than an error.
2. **Detection by counting does not work** where the artefact is an install
   rather than a bundle — the cases *do* run.
3. **The remedy is where the bug gets created.** Copying, syncing and caching
   are exactly what you reach for to fix staleness, so a sync can reintroduce
   it — including into the directory you were repairing.

## Solution

**1. Check provenance, not labels.** A version number, a directory name and a
filename are labels; a label matching is not evidence the contents match.

```bash
# bytes, not names
md5 -q "$BUILT/App" ; md5 -q "$INSTALLED/App"
diff -q <(git show HEAD:path/to/file) cache/path/to/file
```

Best of all, use identity the toolchain compiled in. Test frameworks print the
**source path recorded at compile time**; if it names another worktree, the run
is void:

```bash
grep -oE "/[^:]*/Tests/[^:]+\.(swift|py|ts)" run.log | sed 's|/Tests/.*||' | sort -u
```

No output means the log holds no such path, not that the run is clean.

**2. Prevent rather than detect**, where the artefact is an install:

```bash
# before every run
xcrun simctl uninstall "$UDID" com.example.app
```

This deletes the app and its data, so use a simulator that only your session uses.

**3. Pin the shared cache to this worktree** where the tool allows it
(`-derivedDataPath`, `PYTHONPATH`, `CARGO_TARGET_DIR`, `GRADLE_USER_HOME`).

**4. When two results contradict each other, stop reasoning and look.** Install
the built artefact somewhere fresh and observe it directly. This is minutes and
it terminates the argument.

## Tests that rewrite real project files

Some tests temporarily rewrite a real file of the project and put it back at the end. Run those one at a
time, with nothing else reading or writing the same files: in one checkout, another test or session can
read the half-changed file or save its own copy over it, and a test that is stopped partway never puts it
back. Afterwards compare the file, byte for byte, with what it was before. If it differs, report that and
do not quietly restore it, because the difference may be somebody's work or the sign of a broken test.

## Verification

- The provenance check prints a path, and it is **only this worktree**.
- Re-run after the fix and confirm the contradicting result flips.
- **Verify a staleness fix the way you verified the staleness** — print what
  each artefact *declares* against what it *contains*, on one line, before
  saying it is fixed.

## Example

One machine, ten worktrees, one iOS app, 2026-08-05. The same shape three times:

1. **Stale test bundle.** `xcodebuild test` printed `** TEST SUCCEEDED **`
   having executed **zero** cases — an `-only-testing:` filter naming a method
   the built bundle predated matches nothing, and matching nothing is not an
   error.
2. **Stale install.** A simulator kept serving an app `xcodebuild` believed it
   had replaced, through a `clean` and a `simctl erase`: seven failing suites
   plus a layout guard reporting the **exact values of a build reverted an hour
   earlier**. The same build, installed by hand on a second simulator and
   photographed, was correct. Then a *clean-worktree baseline* ran test bundles
   built by two **other** worktrees and was silently void — caught only because
   the failure messages carried their compiled-in source paths.
3. **Stale tool cache — self-inflicted.** A cache directory named `1.14.1` held
   content 44 lines short of the published 1.14.1, so a skill step written the
   day before was not running. **While syncing it, the session copied 1.14.2's
   content into the `1.14.1` directory** — recreating "same version string,
   different content", the defect it had just spent twenty minutes diagnosing.

The run that got polluted was the one that bypassed the wrapper doing the
uninstall. Use your own tooling, especially when you are in a hurry.

## Notes

- Scope check before blaming the shared artefact: if only *your* suites fail,
  suspect your change first. This pattern's signature is failures in areas the
  diff never touched, or two runs that should differ agreeing.
- `simctl erase` does **not** guarantee a fresh install on the next run; it was
  observed not to.

## References

- `prove-test-failures-pre-existing-via-clean-worktree` — the right method for
  "mine or pre-existing?", and the one whose baseline this pattern can void.
- `dispatched-bash-agent-git-checkout-clobbers-uncommitted-edit`, `superpowers:using-git-worktrees`.
- [`leg-guard`](../../hooks/leg-guard/) — **the machine is the shared artefact this
  skill is about, and the one nothing isolates.** A worktree gives you a private
  source tree and no private CPU, RAM or disk, so two sessions' test runs collide
  however cleanly their trees are separated. This hook refuses to start a second
  heavy local leg while a peer's is running, which is the only isolation available
  for that particular shared artefact.

## Also covers

Also covers: verify-pytest-imports-worktree-not-primary-checkout.

### Python tests in a worktree run the main checkout's code

Tests in a worktree pass or fail as if your edits were not there. The usual cause is one shared virtual
environment with `pip install -e .` made from the main checkout. That install stores the main checkout's
path, so `import <pkg>` finds that copy from any folder. Ask Python before you trust a result:

```bash
WT="<worktree>"; PY="<main checkout>/.venv/bin/python"
# must be a path under the worktree
cd "$WT" && PYTHONPATH="$WT" "$PY" -c 'import <pkg>; print(<pkg>.__file__)'
cd "$WT" && PYTHONPATH="$WT" "$PY" -m pytest tests/ -q
```

- `PYTHONPATH` must be the folder that **contains** the package: the worktree if the code says
  `import src.app`, `"$WT/src"` if the package lives inside `src/`.
- To see the cause, run the import once from `/` without `PYTHONPATH`: it prints the main checkout. In the
  worktree it can print the right path anyway, because `python -c` looks in the current folder first.
- Put `PYTHONPATH` on every command; it does not last from one tool call to the next.
- `mypy`, coverage and other tools that import the package need the same check.
- The slower and cleaner way is a virtual environment inside the worktree, with `pip install -e .` there.
