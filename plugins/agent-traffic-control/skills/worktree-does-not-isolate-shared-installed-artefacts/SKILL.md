---
name: worktree-does-not-isolate-shared-installed-artefacts
listing_tier: name-led
description: |
  A test or build result in a worktree contradicts one you trust, or shows code you reverted.
author: Claude Code
version: 1.3.0
date: 2026-12-28
symptom_area: wt
symptom: "A test result contradicts one you trust, or shows values from a build you reverted."
first_step: "Compare file contents; caches, simulators and venvs are shared by all worktrees."
---

# A worktree does not isolate anything installed outside it

A git worktree gives you your own source files and nothing else. Whatever is installed or cached under another key is shared by every worktree on the machine, so a test in one worktree can run another one's build. Nothing in the output says so. There is no error, only a complete and confident answer about the wrong code.

| kept under | shared by all worktrees |
|---|---|
| package name | a Python environment, an editable install (see [Also covers](#also-covers)) |
| bundle id | the installed app on a simulator, emulator or device: one app per id, the last install wins |
| project path, or a hash of it | build caches (Xcode DerivedData, gradle, cargo target folders) |
| version string | a plugin or tool cache folder: the same version published again leaves old content behind the right label |
| port | a dev server that another worktree started |

**Suspect it when** a result contradicts one you trust, or shows the values of a build you reverted; when suites that your change never touched fail, or fail differently in two runs; when two runs that should differ agree, or a fix has no effect; or when a "clean worktree" baseline disagrees with the full run, because the baseline shares all of this too. If only your own suites fail, suspect your change first.

## See what really ran

**Compare contents, not labels.** A version number, a folder name and a file name are only labels.

```bash
# bytes, not names
md5 -q "$BUILT/App" ; md5 -q "$INSTALLED/App"
diff -q <(git show HEAD:path/to/file) cache/path/to/file
```

The best proof is the source path that the toolchain compiled in, which test frameworks print. If it names another worktree, the run is void:

```bash
grep -oE "/[^:]*/Tests/[^:]+\.(swift|py|ts)" run.log | sed 's|/Tests/.*||' | sort -u
```

No output means that the log holds no such path, not that the run is clean.

**Count the tests as well.** `xcodebuild test` can print `** TEST SUCCEEDED **` after it ran **zero** tests: an `-only-testing:` filter that names a method the built bundle does not have matches nothing, and that is no error. With an app that is installed wrongly, counting does not help, because the tests do run.

**When two results contradict each other, stop reasoning and look.** Install the build somewhere fresh and look at it. That takes minutes and ends the argument.

## Keep them apart

- **Remove the installed app before every run:** `xcrun simctl uninstall "$UDID" com.example.app`. This deletes the app and its data, so use a simulator that only your session uses. A `clean` and a `simctl erase` were seen not to be enough.
- **Pin the shared cache to this worktree** where the tool allows it (`-derivedDataPath`, `PYTHONPATH`, `CARGO_TARGET_DIR`, `GRADLE_USER_HOME`).
- **Use your project's own test wrapper, most of all in a hurry.** The one polluted run of a long day had gone around the wrapper that uninstalls the app.
- **Mend a stale copy with care.** Copying and syncing is how the fault is made in the first place: one session, mending a cache folder named `1.14.1`, copied the content of 1.14.2 into it. Check the mend the way you found the fault: print on one line what each copy says it is and what it holds. Then run again and see the contradicting result change.

See also `prove-test-failures-pre-existing-via-clean-worktree`, whose baseline this can spoil. The machine itself is shared too: [`leg-guard`](../../hooks/leg-guard/) refuses to start a second heavy test run while another session's is going.

## Tests that rewrite real project files

Some tests temporarily rewrite a real file of the project and put it back at the end. Run those one at a
time, with nothing else reading or writing the same files: in one checkout, another test or session can
read the half-changed file or save its own copy over it, and a test that is stopped partway never puts it
back. Afterwards compare the file, byte for byte, with what it was before. If it differs, report that and
do not quietly restore it, because the difference may be somebody's work or the sign of a broken test.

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
