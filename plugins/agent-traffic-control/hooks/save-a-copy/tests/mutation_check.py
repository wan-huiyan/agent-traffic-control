#!/usr/bin/env python3
"""Break the hook's guards one at a time; fail if the named test does not notice.

    python3 tests/mutation_check.py          # exit 0 = every fault was caught

A green suite is no evidence that it can fail: both hooks that came before this one had
tests that could not. So each entry in MUTATIONS plants one fault and names the test that
must turn red. Three rules keep the score honest:

  - Only pytest's exit code 1, "tests ran and failed", counts as caught. With pytest
    missing, or a file that no longer loads, resume-gate's first check scored a perfect
    result and had run nothing.
  - The named tests must pass on the untouched files first, in a copy of their own.
  - The text to replace must be there exactly once, or the entry fails.

Each fault gets its own copy of this folder, so the real files are never changed, and the
list can be split and the parts run side by side.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HOOK = Path(__file__).resolve().parents[1]
COPY, RESTORE, HOOKT, READ, INST = (
    "tests/test_copy.py::test_", "tests/test_restore.py::test_", "tests/test_hook.py::test_",
    "tests/test_reading.py::test_", "tests/test_install.py::test_")
REALLY = COPY + "whatever_a_command_really_wipes_is_in_a_copy_or_asked_about"
P, I = "save_a_copy.py", "install.py"

# (what is broken, file, old text, new text, the test that must notice)
MUTATIONS = [
    # ---- what it answers ----
    ("it answers allow when a copy was made", P,
     '    if asks:\n        out["permissionDecision"] = "ask"',
     '    out["permissionDecision"] = "allow"\n    if asks:\n        out["permissionDecision"] = "ask"',
     HOOKT + "with_a_copy_it_gives_context_and_no_decision"),
    ("it does not ask when nothing was saved", P, '        out["permissionDecision"] = "ask"\n', "",
     HOOKT + "without_a_copy_it_asks_the_person_and_tells_the_session"),
    ("an error inside the hook is raised", P, "    except Exception as e:                  # never block",
     "    except KeyboardInterrupt as e:          # never block", HOOKT + "an_error_inside_the_hook"),
    ("a reference is named without reading it back", P,
     '    if repo.git("rev-parse", "--verify", ref + "^{commit}").decode().strip() != oid:', "    if False:",
     COPY + "a_reference_that_was_not_written_is_never_named"),
    ("a failed copy says nothing", P, "    except (GitFailed, OSError) as e:\n        asks.append(",
     "    except (GitFailed, OSError) as e:\n        str(", COPY + "a_repository_that_cannot_be_written"),
    ("running out of time says nothing", P, "    except OutOfTime:\n        asks.append(",
     "    except OutOfTime:\n        str(", COPY + "no_time_left"),
    ("a file name can start a new line in the message", P, 'c if c.isprintable() else "?"', "c",
     HOOKT + "names_from_outside_stay_on_one_line"),
    ("the raw command goes into the copy", P, 'text = "save-a-copy: before %s\\n\\n" % label',
     'text = "save-a-copy: before %s\\n\\n" % os.environ.get("X", "hunter2")', COPY + "the_command_itself_is_not_stored"),
    # ---- what it runs ----
    ("the repository's filters run", P, "elif kind == \"filter\" and name and not filters:", "elif False:",
     COPY + "no_program_named_by_the_repository_runs"),
    ("hooks named in the config run", P, 'if kind == "hook" and name:', "if False:",
     COPY + "no_program_named_by_the_repository_runs"),
    ("hooks in the hooks folder run", P, '("core.hooksPath", os.devnull), ', "",
     COPY + "no_program_named_by_the_repository_runs"),
    ("the file watcher runs", P, '("core.fsmonitor", "false"), ', "", COPY + "no_program_named_by_the_repository_runs"),
    ("git status writes the index", P, '"GIT_OPTIONAL_LOCKS": "0",', '"X": "0",',
     COPY + "edits_are_copied_and_nothing_else_changes"),
    ("git's filters change what is stored", P, '"hash-object", "--no-filters", ', '"hash-object", ',
     COPY + "the_bytes_on_disk_are_kept_not_what_a_filter_makes_of_them"),
    ("the user's own name is needed", P, '"GIT_COMMITTER_NAME": "save-a-copy", "GIT_COMMITTER_EMAIL": WHO}', "}",
     COPY + "without_a_name_an_email_or_a_key"),
    ("a git that hangs is left running", P, "            p.kill()\n            p.wait()\n", "",
     COPY + "a_git_that_hangs_is_stopped"),
    # ---- what it copies ----
    ("the real index is used", P, '    env = {"GIT_INDEX_FILE": index}\n', "    env = {}\n",
     COPY + "edits_are_copied_and_nothing_else_changes"),
    ("another index is overlooked", P, 'real = os.path.join(repo.folder, own) if own else ', "real = ",
     COPY + "what_is_there_already_is_not_touched_by_a_second_index"),
    ("staged and unstaged become one", P, "second = commit(staged, [base]", "second = commit(disk, [base]",
     COPY + "what_was_staged_is_kept_apart"),
    ("a conflict cannot be copied", P, "    if conflicts:                           # git cannot",
     "    if False:                               # git cannot", COPY + "during_a_merge_conflict"),
    ("deleted files are not recorded", P, 'for e in tracked if e.mode == "000000" and not e.submodule])', "for e in []])",
     COPY + "edits_are_copied_and_nothing_else_changes"),
    ("new files are never copied", P, '    if "n" not in risk:\n        new = in_the_way',
     "    if True:\n        new = in_the_way", COPY + "new_files_are_copied_when_the_command_can_reach_them"),
    ("new files are always copied", P, '    if "n" not in risk:\n        new = in_the_way',
     "    if False:\n        new = in_the_way", COPY + "new_files_are_copied_when_the_command_can_reach_them"),
    ("new files under a tracked name are overlooked", P,
     'or any(b"/".join(p.split(b"/")[:k]) in gone for k in range(1, p.count(b"/") + 1))]', "or False]",
     COPY + "new_files_in_the_way_of_a_tracked_one_are_copied_too"),
    ("a new file where a folder was is overlooked", P, "if p in gone or p in blocked", "if p in gone",
     COPY + "new_files_in_the_way_of_a_tracked_one_are_copied_too"),
    ("a link is followed", P, "            if stat.S_ISLNK(mode):", "            if False and stat.S_ISLNK(mode):",
     COPY + "odd_names_links_and_modes"),
    ("the x bit is lost", P, '"100755" if mode & 0o100 else "100644"', '"100644"', COPY + "odd_names_links_and_modes"),
    ("odd names are not quoted", P, "if c < 32 or c in b'\"\\\\' or c > 126 else", "if False else",
     COPY + "odd_names_links_and_modes"),
    ("edits hidden from git status are overlooked", P, "    hidden = repo.hidden()\n", "    hidden = {}\n",
     COPY + "edits_that_git_status_does_not_show"),
    ("sha256 repositories fail", P, '"0" * (64 if self.config.get("extensions.objectformat") == "sha256" else 40)',
     '"0" * 40', COPY + "sha256_repositories"),
    ("only staged content: always copied", P,
     '    if risk == "s" and not any(e.conflict or (e.x != "." and e.y != ".") for e in tracked):',
     "    if False:", COPY + "only_the_index_is_lost_so_only_that_case_is_copied"),
    ("a submodule's edits are overlooked", P, "    return submodules(repo) if any(", "    return [] if any(",
     COPY + "submodules"),
    ("submodule.recurse is overlooked", P, 'repo.config.get("submodule.recurse") == "true"', "False", COPY + "submodules"),
    ("the temporary folder stays", P, "    finally:\n        shutil.rmtree(scratch, ignore_errors=True)\n\n\ndef _leave",
     "    finally:\n        pass\n\n\ndef _leave", COPY + "nothing_is_left_in_the_temporary_folder"),
    ("new files under a hard reset to another commit are overlooked", P,
     '"tn" if elsewhere else "t", " ".join(["git reset"]', '"t", " ".join(["git reset"]', REALLY),
    ("mv and checkout-index are overlooked", P, 'if sub in ("rm", "mv", "checkout-index"):', 'if sub in ("rm",):', REALLY),
    # ---- what it leaves out, and says ----
    ("ignored files are not asked about", P, '        if "i" in risk:', "        if False:",
     COPY + "ignored_files_are_never_copied_and_are_asked_about"),
    ("every rebuilt folder is asked about", P, "if not _REBUILT.search(n) and", "if",
     COPY + "ignored_files_are_never_copied_and_are_asked_about"),
    ("the clean command's own exceptions are overlooked", P, 'for k in more.get("keep", [])', "for k in []",
     COPY + "ignored_files_are_never_copied_and_are_asked_about"),
    ("plain worktree remove is not looked at", P, '"tni" if force else "i"', '"tni" if force else ""',
     COPY + "removing_a_worktree"),
    ("the size limit is gone", P, "            if total + size > MAX_BYTES:", "            if False:",
     COPY + "the_size_limit"),
    ("a file left out is not said to be at risk", P, "(copy.lost if at_risk else copy.skipped)", "copy.skipped",
     COPY + "the_size_limit"),
    ("a file left out is always asked about", P, "(copy.lost if at_risk else copy.skipped)", "copy.lost",
     COPY + "listing_new_files_took_too_long"),
    ("new files come before edits", P, "((tracked, False), (new, True))", "((new, True), (tracked, False))",
     COPY + "large_new_files_cannot_push_out_an_edit"),
    ("what a filter encrypts is stored as plain text", P, '            elif _ENCRYPTS.search(secret.get(p, "")):',
     "            elif False:", COPY + "a_file_that_a_filter_encrypts_is_not_stored_as_plain_text"),
    ("an unreadable file stops the whole copy", P, "            elif not readable:", "            elif False:",
     COPY + "a_file_that_cannot_be_read"),
    ("a repository inside is overlooked", P, '                if more.get("nested"):', "                if False:",
     COPY + "a_repository_inside"),
    ("folders beyond the limit are dropped without a word", P, "        if done > MAX_FOLDERS:\n            asks.append(",
     "        if done > MAX_FOLDERS:\n            str(", COPY + "too_many_folders"),
    ("a folder it cannot tell is not named", P, "    for u in dict.fromkeys(reader.unknown):", "    for u in []:",
     COPY + "a_folder_the_text_does_not_tell"),
    # ---- names, repeats, old copies ----
    ("worktrees share one name", P, '        return "worktree-" + clean', '        return "main-folder"',
     COPY + "two_worktrees_and_two_names_that_look_alike"),
    ("the same copy is made again and again", P, 'if r["folder"] == repo.folder_name and r["holds"]', 'if False and r["holds"]', COPY + "the_same_edits_again_make_no_second_copy"),
    ("an earlier copy is reused however old", P, 'and time.time() - r["when"] < 86400:', "and True:",
     COPY + "the_same_edits_again_make_no_second_copy"),
    ("old copies stay for ever", P, "    if old:\n", "    if False:\n", COPY + "old_copies_go_and_only_those"),
    ("the newest copy of a worktree goes too", P, ' and r["ref"] != newest[r["folder"]]]', "]",
     COPY + "old_copies_go_and_only_those"),
    ("a future date counts as the newest", P, 'if r["when"] <= time.time() or r["folder"] not in newest:', "if True:",
     COPY + "old_copies_go_and_only_those"),
    ("the date in the name alone decides", P, ' and r["made"] < limit', "", COPY + "old_copies_go_and_only_those"),
    ("the date in the commit alone decides", P, 'if r["when"] < limit and', "if", COPY + "old_copies_go_and_only_those"),
    ("somebody else's reference is deleted", P, 'email == "<%s>" % WHO and ', "", COPY + "old_copies_go_and_only_those"),
    # ---- reading the command ----
    ("an unreadable command counts as harmless", P,
     '            self.targets.append(Target(self.cwd, "tn", "a git command in a text the hook cannot read"))',
     "            pass", READ + "what_cannot_be_read_counts_as_able_to_wipe"),
    ("the reading budget is gone", P, "        if depth > MAX_DEPTH or self.left < 0:", "        if depth > 400:",
     READ + "nested_eval_does_not_make_the_work_explode"),
    ("cd in a subshell leaks out", P, "                sh = outer.pop()", "                outer.pop()", READ + "which_folder_is_meant"),
    ("a failed cd hides what follows the chain", P, 'if e.after != "&&" and sh.after_chain is not None:', "if False:",
     READ + "which_folder_is_meant"),
    ("cd in a pipe is believed", P, '        if after in ("|", "&"):', "        if False:", READ + "which_folder_is_meant"),
    ("variables are not looked up", P, "            if name in sh.vars:", "            if False:", READ + "which_folder_is_meant"),
    ("heredocs fed to a shell are not read", P, "docs if _reads_stdin(rest) else []", "[]", READ + "which_folder_is_meant"),
    ("commands behind xargs are not seen", P, '"setsid", "ionice", "flock", "find"', '"setsid"', READ + "which_folder_is_meant"),
    ("abbreviated options are not known", P, 'n.startswith(x.split("=")[0])', 'n == x.split("=")[0]',
     READ + "what_each_command_can_wipe"),
    ("a file is taken for a branch", P, "or os.path.lexists(\n                        os.path.join(folder, p)):", "or False:",
     READ + "what_each_command_can_wipe"),
    # ---- bringing it back ----
    ("newer edits are written over", P, "    if path in dirty or path not in known:", "    if False:",
     RESTORE + "newer_edits_stay_and_are_named"),
    ("a file committed since is turned back", P, "    if path in moved:\n", "    if False:\n",
     RESTORE + "a_file_committed_since_is_not_turned_back"),
    ("an ignored file is written over", P, "    if path in dirty or path not in known:", "    if path in dirty:",
     RESTORE + "an_ignored_file_in_the_place_stays"),
    ("a hidden edit is written over", P, "        flagged = repo.hidden()\n", "        flagged = {}\n",
     RESTORE + "an_edit_that_git_status_does_not_show_stays"),
    ("the staged version blocks its own file", P, "in held.get(path, ()):", "in ():",
     RESTORE + "after_checkout_of_a_partly_staged_file"),
    ("it stages over newer edits", P, "and p not in dirty and p not in stays]", "]", RESTORE + "newer_edits_stay_and_are_named"),
    ("it stages over a newer commit", P, "p in index and p not in moved and", "p in index and",
     RESTORE + "a_staged_part_alone_does_not_undo_a_newer_commit"),
    ("a staged part that stays out is not mentioned", P, "and p not in stays and known.get(p) != index[p]]", "and False]",
     RESTORE + "a_staged_part_alone_does_not_undo_a_newer_commit"),
    ("nothing is staged again", P, "    if again:\n        rows", "    if False:\n        rows",
     RESTORE + "everything_comes_back_with_what_was_staged"),
    ("it writes through a linked folder", P, "        if os.path.islink(up) or", "        if",
     RESTORE + "it_does_not_write_through_a_link"),
    ("it writes into .git", P, 'or p.lower() == b".git" for p in parts', "for p in parts",
     RESTORE + "a_forged_copy_cannot_write_into_dot_git"),
    ("it replaces a file that appears meanwhile", P, "            if os.path.lexists(full):\n                raise\n", "",
     RESTORE + "something_that_appears_while_it_writes_is_not_replaced"),
    ("it takes any commit", P, "    if not ref.startswith(NAMESPACE):", "    if False:", RESTORE + "only_this_hooks_copies"),
    ("--to writes into a full folder", P, "    if to:\n        if os.path.lexists(to) and", "    if to:\n        if False and",
     RESTORE + "into_another_folder"),
    # ---- the installer ----
    ("a missing program blocks every call", I, "if [ -f %s ]; then", "if : %s; then",
     HOOKT + "a_missing_program_does_not_block_every_call"),
    ("Python starts for every command", I, 'case $in in *git*|', "case $in in *)", HOOKT + "sh_lets_other_commands_go_without_python"),
    ("the matcher is not anchored", I, 'MATCHER = "^Bash$"', 'MATCHER = "Bash"', INST + "the_entry"),
    ("the hook's timeout is shorter than its own limit", I, "TIMEOUT_S = 40", "TIMEOUT_S = 20", INST + "the_entry"),
    ("another hook in the same group goes too", I, "        if inner:\n", "        if False:\n",
     INST + "what_changed_after_the_installation_stays"),
    ("an empty list is left behind", I, "    if not kept:\n", "    if False:\n", INST + "other_settings_file_and_a_link"),
    ("a stale program is called current", I, "deployed.read_bytes() != SCRIPT.read_bytes()", "False",
     INST + "check_tells_what_is_stale"),
    ("a link becomes a file", I, "    path = Path(os.path.realpath(path))\n", "", INST + "other_settings_file_and_a_link"),
    ("a change made meanwhile is lost", I, "!= before:\n", "!= before and False:\n",
     INST + "a_change_made_meanwhile_is_not_overwritten"),
    ("the file's permissions change", I, "        os.chmod(tmp, mode)\n", "", INST + "there_and_back_leaves_the_file_as_it_was"),
    ("the indentation changes", I, "indent=indent.group(1) if indent else 2", "indent=2",
     INST + "there_and_back_leaves_the_file_as_it_was"),
]


def run(tests, change=None):
    """pytest's exit code and output for these tests, in a copy of the hook's folder."""
    work = tempfile.mkdtemp(prefix="save-a-copy-mutant-")
    try:
        there = Path(work) / "hook"
        shutil.copytree(str(HOOK), str(there), ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
        if change:
            name, old, new = change
            text = (there / name).read_text(encoding="utf-8")
            if text.count(old) != 1:
                return "the text to replace is there %d times" % text.count(old), ""
            (there / name).write_text(text.replace(old, new), encoding="utf-8")
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "--tb=line", "-p", "no:cacheprovider"] + tests,
                           cwd=str(there), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", TMPDIR=work))
        return r.returncode, r.stdout.decode("utf-8", "replace")
    finally:
        subprocess.run(["chmod", "-R", "u+w", work], stderr=subprocess.DEVNULL)
        shutil.rmtree(work, ignore_errors=True)


def main():
    code, out = run(sorted({m[4] for m in MUTATIONS}))
    if code != 0:
        print("REFUSING TO SCORE: the named tests do not pass on the untouched files (pytest: %s)" % code)
        print(out[-1500:])
        return 2
    with ThreadPoolExecutor(int(os.environ.get("MUTATION_JOBS", "4"))) as pool:
        results = list(pool.map(lambda m: run([m[4]], m[1:4]), MUTATIONS))
    bad = 0
    for (label, _, _, _, test), (code, out) in zip(MUTATIONS, results):
        ran = re.search(r"\d+ failed", out)
        if code == 1 and ran:
            print("  caught: %s" % label)
        else:
            bad += 1
            print("  FAIL:   %s -- %s (%s)" % (label, test, "the test still passes" if code == 0 else "pytest: %s" % code))
    print("%d mutations, %d caught, %d not" % (len(MUTATIONS), len(MUTATIONS) - bad, bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
