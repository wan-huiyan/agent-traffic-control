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
COPY, RESTORE, HOOKT, READ, INST, REVIEW = (
    "tests/test_copy.py::test_", "tests/test_restore.py::test_", "tests/test_hook.py::test_",
    "tests/test_reading.py::test_", "tests/test_install.py::test_",
    "tests/test_review_findings.py::test_")
NET = "tests/test_net.py::test_"
REALLY = COPY + "whatever_a_command_really_wipes_is_in_a_copy_or_asked_about"
P, I = "save_a_copy.py", "install.py"

CONFIG_HOOKS = "hooks named in the config run"

# (what is broken, file, old text, new text, the test that must notice)
MUTATIONS = [
    ("an entry with args is not seen", I, """ + (h["args"] if isinstance(h.get("args"), list) else []))""", """)""", INST + "an_entry_with_args_is_ours_too"),
    ("what is taken out is not named", I, "    if entries:\n", "    if False:\n", INST + "what_is_taken_out_is_named_and_a_changed_program_is_kept"),
    ("a program changed on this machine is lost", I, "        replace(kept, deployed.read_bytes())", "        pass", INST + "what_is_taken_out_is_named_and_a_changed_program_is_kept"),
    ("installing writes through a link into somebody's checkout", I,
     "0o644, follow=False)", "0o644)", INST + "a_link_where_the_program_belongs_becomes_a_file_of_its_own"),
    ("--check does not look for the program where the entry points", I,
     "if not os.path.isfile(path)]", "if False]",
     INST + "check_looks_for_the_program_where_the_entry_points"),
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
    ("running out of time says nothing", P, "    except OutOfTime:\n        asks.append(\"NOT SAVED: `%s` can wipe",
     "    except OutOfTime:\n        str(\"NOT SAVED: `%s` can wipe", COPY + "no_time_left"),
    ("a file name can start a new line in the message", P, 'c if c.isprintable() else "?"', "c",
     HOOKT + "names_from_outside_stay_on_one_line"),
    ("the raw command goes into the copy", P, 'text = "save-a-copy: before %s\\n\\n" % label',
     'text = "save-a-copy: before %s\\n\\n" % os.environ.get("X", "hunter2")', COPY + "the_command_itself_is_not_stored"),
    # ---- what it runs ----
    ("the repository's filters run", P, "elif kind == \"filter\" and name and not filters:", "elif False:",
     COPY + "no_program_named_by_the_repository_runs"),
    (CONFIG_HOOKS, P, 'if kind == "hook" and name:', "if False:",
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
    ("a git that hangs is left running", P, "            p.terminate()  ", "            raise OutOfTime()  ",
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
    ("new files are never copied", P, '    if "n" not in risk:\n        new = [p',
     "    if True:\n        new = [p", COPY + "new_files_are_copied_when_the_command_can_reach_them"),
    ("new files are always copied", P, '    if "n" not in risk:\n        new = [p',
     "    if False:\n        new = [p", COPY + "new_files_are_copied_when_the_command_can_reach_them"),
    ("new files under a tracked name are overlooked", P,
     'or any(b"/".join(p.split(b"/")[:k]) in gone for k in range(1, p.count(b"/") + 1))}', "or False}",
     COPY + "new_files_in_the_way_of_a_tracked_one_are_copied_too"),
    ("a new file where a folder was is overlooked", P, "if p in gone or p in blocked", "if p in gone",
     COPY + "new_files_in_the_way_of_a_tracked_one_are_copied_too"),
    ("a link is followed", P, "            if stat.S_ISLNK(mode):", "            if False and stat.S_ISLNK(mode):",
     COPY + "odd_names_links_and_modes"),
    ("the x bit is lost", P, '"100755" if mode & 0o100 else "100644"', '"100644"', COPY + "odd_names_links_and_modes"),
    ("odd names are not quoted", P, "if c < 32 or c in b'\"\\\\' or c > 126 else", "if False else",
     COPY + "odd_names_links_and_modes"),
    ("edits hidden from git status are overlooked", P, "    hidden = hidden_edits(repo)\n", "    hidden = set()\n",
     COPY + "edits_that_git_status_does_not_show"),
    ("sha256 repositories fail", P, '"0" * (64 if self.config.get("extensions.objectformat") == "sha256" else 40)',
     '"0" * 40', COPY + "sha256_repositories"),
    ("only staged content: always copied", P,
     '    if risk == "s" and not any(e.conflict or (e.x != "." and e.y != ".") for e in tracked):',
     "    if False:", COPY + "only_the_index_is_lost_so_only_that_case_is_copied"),
    ("a submodule's edits are overlooked", P, "        subs = submodules(repo) if enter", "        subs = [] if enter",
     COPY + "submodules"),
    ("submodule.recurse is overlooked", P, 'repo.config.get("submodule.recurse") == "true"', "False", COPY + "submodules"),
    ("the temporary folder stays", P, "    finally:\n        shutil.rmtree(scratch, ignore_errors=True)\n\n\ndef _leave",
     "    finally:\n        pass\n\n\ndef _leave", COPY + "nothing_is_left_in_the_temporary_folder"),
    ("new files under a hard reset to another commit are overlooked", P,
     '"tn" if elsewhere else "t", " ".join(["git reset"]', '"t", " ".join(["git reset"]', REALLY),
    ("mv and checkout-index are overlooked", P, 'if sub in ("rm", "mv", "checkout-index"):', 'if sub in ("rm",):', REALLY),
    # ---- what it leaves out, and says ----
    ("ignored files are not asked about", P, '            if "i" in t.risk:', "            if False:",
     COPY + "ignored_files_are_never_copied_and_are_asked_about"),
    ("every rebuilt folder is asked about", P, "if not _REBUILT.search(n) and", "if",
     COPY + "ignored_files_are_never_copied_and_are_asked_about"),
    ("the clean command's own exceptions are overlooked", P, 'for k in more.get("keep", [])', "for k in []",
     COPY + "ignored_files_are_never_copied_and_are_asked_about"),
    ("plain worktree remove is not looked at", P, '"tni" if force else "i"', '"tni" if force else ""',
     COPY + "removing_a_worktree"),
    ("the size limit is gone", P, "            if total + size > most:", "            if False:",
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
    ("cd in a subshell leaks out", P, "                sh, self.before, self.nest,", "                _, self.before, self.nest,",
     READ + "which_folder_is_meant"),
    ("a failed cd hides what follows the chain", P, 'if e.after != "&&" and sh.after_chain is not None:', "if False:",
     REVIEW + "a_folder_that_the_command_makes_first"),
    ("cd in a pipe is believed", P, '        if after in ("|", "&"):', "        if False:", READ + "which_folder_is_meant"),
    ("variables are not looked up", P, "            if name in sh.vars:", "            if False:",
     READ + "which_folder_is_meant"),
    ("heredocs fed to a shell are not read", P, "docs if _reads_stdin(rest) else []", "[]", READ + "which_folder_is_meant"),
    ("commands behind xargs are not seen", P, '"setsid", "ionice", "flock", "find"', '"setsid"', READ + "which_folder_is_meant"),
    ("abbreviated options are not known", P, 'n.startswith(x.split("=")[0])', 'n == x.split("=")[0]',
     READ + "what_each_command_can_wipe"),
    ("a file is taken for a branch", P, "or _is_there(folder, p):", "or False:",
     READ + "what_each_command_can_wipe"),
    # ---- what the review found ----
    ("a folder that is not there yet is dropped", P, "                d = os.path.dirname(d)      # not there yet; it will be in the repository above it",
     "                break", REVIEW + "a_folder_that_the_command_makes_first"),
    ("a second cd forgets the first folder", P, "            elif sh.after_chain is None:", "            else:",
     REVIEW + "a_folder_that_the_command_makes_first"),
    ("a folder from mktemp counts as this one", P, "            if d.startswith(_NEW):", "            if False:",
     READ + "which_folder_is_meant"),
    ("git is asked from the subfolder", P, "        self.folder = self.top\n", "",
     REVIEW + "from_a_subfolder_hidden_edits_are_seen"),
    ("a work tree elsewhere counts as no repository", P, '            self.folder = self.env["GIT_WORK_TREE"]', "            pass",
     REVIEW + "places_given_in_the_command_from_a_subfolder"),
    ("the restore command does not say where the repository is", P,
     '    if gone == "rm" or "GIT_DIR" in repo.place or "GIT_WORK_TREE" in repo.place:', '    if gone == "rm":',
     REVIEW + "places_given_in_the_command_from_a_subfolder"),
    ("submodules are looked for in an unopened repository", P, 'if enter and hasattr(repo, "top") else []', "if enter else []",
     REVIEW + "no_time_and_submodules_still_asks"),
    ("an error in one folder hides the others", P, "    except Exception as e:                  # a fault of the hook",
     "    except KeyboardInterrupt as e:          # a fault of the hook",
     REVIEW + "an_error_in_one_folder_does_not_hide_the_others"),
    ("any large new file raises a question", P, '        if more.get("named"):               # only', "        if False:               # only",
     REVIEW + "a_large_new_file_is_asked_about_only_if_the_command_reaches_it"),
    ("a large new file in the way raises none", P, 'if at == path or info.split()[1] != b"tree":', "if False:",
     REVIEW + "a_large_new_file_in_the_way_of_the_other_commit"),
    ("the names in the command are not looked at", P, "    if paths and not touches(", "    if False and not touches(",
     REVIEW + "a_large_edit_is_asked_about_only_if_the_command_names_it"),
    ("clean without -d is taken to enter new folders", P, '        if target.label == "git clean" and not more.get("deep") and parents:',
     "        if False:", REVIEW + "a_large_new_file_is_asked_about_only_if_the_command_reaches_it"),
    ("only the first clean is looked at", P, "for k, (f, t) in enumerate(group):", "for k, (f, t) in enumerate(group[:1]):",
     REVIEW + "each_clean_is_looked_at_with_its_own_options"),
    ("the {} of xargs is taken for a name", P, 'rest = [w.replace(mark[0] or "{}", _FILLED_IN) for w in rest]', "pass",
     REVIEW + "folders_that_xargs_and_find_fill_in"),
    ("find -execdir counts as this folder only", P, '                sh.unknown = "find " + rest[at[0]]', "                pass",
     REVIEW + "folders_that_xargs_and_find_fill_in"),
    # ---- what the second review found: reading ----
    ("a cd behind && is certain", P, "                    sh.after_chain = was    #", "                    pass    #",
     READ + "which_folder_is_meant"),
    ("a cd behind || is certain", P, 'if self.before == "||" and len(self.nest) == deep:', "if False:",
     READ + "which_folder_is_meant"),
    ("&& behind ( ) is overlooked", P, "        if self._cmd.words or self.out[-1:] == [_OUT]:", "        if self._cmd.words:",
     READ + "which_folder_is_meant"),
    ("&& before a $( ) is forgotten", P, "sh, self.before, self.nest, self.piped = outer.pop()",
     "sh, _, self.nest, self.piped = outer.pop()", READ + "which_folder_is_meant"),
    ("only the state before an if counts", P, "for state in ends + [start]:", "for state in [start]:",
     READ + "which_folder_is_meant"),
    ("an if is taken to run always", P, "for state in ends + [start]:", "for state in ends:", READ + "which_folder_is_meant"),
    ("else goes on from then", P, "            sh.go_back(self.nest[-1][0])\n", "", READ + "which_folder_is_meant"),
    ("the number of folders has no limit", P, "        if len(self.dirs) > MAX_FOLDERS:", "        if False:",
     READ + "many_conditions_do_not_make_the_work_explode"),
    ("only the first value of a command counts", P, "for v in can_be[1:]:", "for v in []:", READ + "which_folder_is_meant"),
    ("only the first value of a script counts", P, 'return "\\n".join(expand(text, sh) or [])',
     'return "".join((expand(text, sh) or [])[:1])', READ + "which_folder_is_meant"),
    ("only the first value of an argument decides", P, "for second in (words[1] if words[1:] else [[]]) or [[]]:",
     "for second in (words[1] if words[1:] else [[]])[:1] or [[]]:", READ + "what_each_command_can_wipe"),
    ("an unknown value beside a known one is not named", P, "                sh.unsure.append(w)\n", "",
     READ + "a_known_value_beside_an_unknown_one_is_used_and_the_other_named"),
    ("read leaves the old value", P, "                sh.vars[w] = [None]\n", "                pass\n",
     READ + "a_known_value_beside_an_unknown_one_is_used_and_the_other_named"),
    ("a subfolder of an unknown folder counts as known", P, "    return all(os.path.isabs(", "    return True or all(os.path.isabs(",
     READ + "an_unknown_folder_stays_unknown_in_its_subfolders"),
    ("trap is not read", P, 'elif base == "trap":', 'elif base == "":', READ + "which_folder_is_meant"),
    ("trap counts only where it is set", P, "for t in list(self.traps):", "for t in []:", READ + "which_folder_is_meant"),
    ("text piped into a shell is not read", P, 'fed = e.docs or (self.piped if self.before in ("|", "|&") else [])', "fed = e.docs",
     READ + "which_folder_is_meant"),
    ("printf's line ends are not read", P, '.replace("\\\\n", "\\n")]', "]", READ + "which_folder_is_meant"),
    ("a variable is one word", P, 'v.split() if "$" in w else [v]\n                if words', "[v]\n                if words",
     READ + "what_each_command_can_wipe"),
    ("braces are not read", P, "    while len(found) <= 200 and", "    while False and", READ + "what_each_command_can_wipe"),
    ("env -C is overlooked", P, 'if base == "env":', "if False:", READ + "which_folder_is_meant"),
    ("command cd is overlooked", P, 'if base in ("command", "builtin") and', "if False and", READ + "which_folder_is_meant"),
    # ---- what the third review found: reading ----
    ("an array counts as empty", P, '                    self._take("$()")  ', "                    pass  ",
     READ + "which_folder_is_meant"),
    ("<< in arithmetic starts a heredoc", P, "                m = _ARITH.match(t, i)\n", "                m = None\n",
     READ + "which_folder_is_meant"),
    ("$((a) b) counts as arithmetic", P, 'return j + 1 if self.t.startswith(")", j) else None', "return j + 1",
     READ + "which_folder_is_meant"),
    ("a script that cat hands over is not read", P, "return m.group(2) if m else text", "return text",
     READ + "which_folder_is_meant"),
    ("$OLDPWD is not followed", P, '        sh.back, sh.vars["OLDPWD"] = been, before\n        if', "        sh.back = been\n        if",
     READ + "which_folder_is_meant"),
    ("$OLDPWD comes from the hook's own surroundings", P, '{"OLDPWD": [None]}', "{}",
     READ + "oldpwd_is_unknown_before_the_first_cd"),
    ("the way back to an unknown folder counts as known", P, "sh.dirs + [None] * bool(sh.unknown)", "sh.dirs",
     READ + "the_way_back_to_an_unknown_folder_is_unknown"),
    ("reading has no end", P, "if self.until is not None and time.monotonic() > self.until:", "if False:",
     READ + "reading_has_an_end"),
    ("the clock starts after the reading", P, "Reader(cwd, until - SECONDS * 0.7)  ", "Reader(cwd, None)  ",
     REVIEW + "what_could_not_be_read_is_said_even_if_this_folder_is_clean"),
    ("a text that was not read to its end is not mentioned", P, "    if reader.unread:\n", "    if False:\n",
     REVIEW + "what_could_not_be_read_is_said_even_if_this_folder_is_clean"),
    ("the top folder is looked up for each added file", P, "if top == here]", "if top == _top(d)]",
     READ + "many_git_add_do_not_make_the_work_explode"),
    ("&& before a { } is forgotten", P, "            sh.after_chain = chain\n", "", READ + "which_folder_is_meant"),
    ("git -C x rev-parse is taken for this folder", P, "expand(m.group(1).strip(\"\\\"'\"), sh) if m.group(1) else sh.dirs", "sh.dirs",
     READ + "which_folder_is_meant"),
    ("pushd alone is taken to stay", P, 'or (base == "pushd" and not args) or', "or", READ + "which_folder_is_meant"),
    ("+= is not joined", P, "env[name] = [None if a is None or b is None else a + b", "env[name] = [a",
     READ + "which_folder_is_meant"),
    ("an unknown GIT_DIR is not named", P, "                unknown = unknown or n\n", "                pass\n", READ + "what_is_unknown_is_named"),
    ("a value has no limit to what it can be", P, "        if len(todo) + len(done) > 32:", "        if False:", READ + "what_is_unknown_is_named"),
    ("GIT_DIR before nice is forgotten", P, "for n, v in env.items() if v and v[0] is not None]", "for n, v in ()]",
     READ + "git_dir_before_another_program_reaches_git"),
    ("conditions cost nothing", P, "        self.left -= len(sh.vars) + 1  ", "        self.left -= 0  ",
     READ + "many_variables_and_many_conditions_count_as_reading"),
    ("a folder given to git add is one name", P, 'any((full + "/").startswith(p.rstrip("/") + "/") for p in more["added"])', 'full in more["added"]',
     REVIEW + "a_large_new_file_is_asked_about_only_if_git_add_took_it"),
    # ---- and what it copies or asks about ----
    ("a worktree known only at run time is dropped", P, '    if _ANY in name or "{" in name:', "    if False:",
     REVIEW + "worktrees_removed_by_a_pattern_or_a_loop"),
    ("a pattern for worktrees is dropped", P, "    if _ANY not in name and re.search(", "    if False and re.search(",
     REVIEW + "worktrees_removed_by_a_pattern_or_a_loop"),
    ("a submodule in a removed worktree is overlooked", P, 'subs = submodules(repo) if removed and "t" in risk else []',
     "subs = []", REVIEW + "a_submodule_in_a_removed_worktree_is_asked_about"),
    ("ignored files in such a submodule are overlooked", P, "            names = ignored(r, r.top, {})\n", "            names = []\n",
     REVIEW + "an_ignored_file_in_a_submodule_of_a_removed_worktree"),
    ("a folder is asked about for what a tool makes again", P, "for p in listed if p not in inside and", "for p in listed if",
     REVIEW + "a_folder_with_only_files_that_a_tool_makes_again"),
    ("any failure of check-ignore counts as none", P, 'if p.returncode == kw.get("none"):', 'if "none" in kw:',
     REVIEW + "a_check_that_really_fails_is_said"),
    ("what git add took is overlooked", P, 'if sub in ("add", "stage"):', 'if sub in ("stage",):',
     REVIEW + "a_new_file_that_git_add_took_is_copied"),
    ("git add is taken to get everything", P, '    if more.get("added"):', "    if False:",
     REVIEW + "a_large_new_file_is_asked_about_only_if_git_add_took_it"),
    ("a .gitignore that goes first is overlooked", P, 'elif t.label == "git clean" and k:', "elif False:",
     REVIEW + "an_ignored_file_whose_line_in_gitignore_goes_first"),
    ("a committed line of .gitignore counts as gone", P, "if pattern not in [x.strip() for x in seen[key]]:", "if True:",
     REVIEW + "an_ignored_file_whose_line_in_gitignore_goes_first"),
    ("the other commit's .gitignore is not read", P, 'key = (None if t.more.get("paths") else t.more.get("named"), source)',
     "key = (None, source)", REVIEW + "an_ignored_file_whose_line_in_gitignore_goes_first"),
    ("a new .gitignore is overlooked", P, "if source not in known and source not in new or", "if source not in known or",
     REVIEW + "a_new_gitignore_that_goes_first"),
    ("--exclude with a space is read as a folder", P, '                args[k:k + 2] = ["--exclude=" + args[k + 1]]\n',
     "                pass\n", REVIEW + "clean_with_an_exception_still_asks_about_the_rest"),
    ("-e with a space is read as a folder", P, '_options(args, "e")', "_options(args)",
     REVIEW + "clean_with_an_exception_still_asks_about_the_rest"),
    ("foreach forgets the options of clean", P, '("i", x.more) for x in', '("i", {}) for x in',
     REVIEW + "ignored_files_in_a_submodule_are_asked_about"),
    ("foreach looks at its first command only", P, 'for x in inner.targets if "i"', 'for x in inner.targets[:1] if "i"',
     REVIEW + "ignored_files_in_a_submodule_are_asked_about"),
    ("deinit without -f is overlooked", P, '"tnmi" if force else "mi", {"gone": "deinit"', '"tnmi" if force else "m", {"gone": "deinit"',
     REVIEW + "ignored_files_in_a_submodule_are_asked_about"),
    ("every submodule counts, named or not", P, 'if not t.more.get("only") or', "if True or",
     REVIEW + "ignored_files_in_a_submodule_are_asked_about"),
    ("a removed submodule cannot come back", P, '    if gone == "rm":  ', "    if False:  ",
     REVIEW + "a_submodule_that_is_emptied_or_removed_comes_back"),
    ("an emptied submodule cannot come back", P, "    elif gone:  ", "    elif False:  ",
     REVIEW + "a_submodule_that_is_emptied_or_removed_comes_back"),
    ("files in the way are searched one by one", P, '    if "n" not in risk:\n        new = [p',
     '    in_the_way = sorted(in_the_way)\n    if "n" not in risk:\n        new = [p', REVIEW + "many_new_files_in_the_way_are_looked_up_not_searched"),
    # ---- what the third review found: the rest ----
    ("a folder comes before the end of a worktree's path", P, '    if os.path.isdir(path) and re.match(', "    if os.path.isdir(path) or re.match(",
     REVIEW + "a_worktree_named_by_the_end_of_its_path"),
    ("two worktrees with the same end are both meant", P, "return ends if len(ends) == 1 or not os.path.isdir(path) else [path]", "return ends",
     REVIEW + "two_worktrees_with_the_same_end"),
    ("what lies in a kept folder is asked about", P, " and not above(p) & kept]", "]",
     REVIEW + "clean_keeps_a_whole_folder_that_an_exception_names"),
    ("clean -X is taken to keep what -e names", P, '"keep": [] if "X" in shorts else keep}', '"keep": keep}',
     REVIEW + "what_an_exception_of_clean_really_keeps"),
    ("new files that clean -X -e deletes are overlooked", P, '"" if "X" in shorts and "e" not in shorts and not keep else "n"', '"" if "X" in shorts else "n"',
     REVIEW + "clean_with_a_capital_x_and_a_pattern_takes_new_files"),
    ("a repository inside is asked about at every clean", P, '    if folders and more.get("nested") is False:', "    if False:",
     REVIEW + "clean_leaves_a_repository_inside_alone"),
    ("clean -ff is taken to leave a repository inside", P, '    if folders and more.get("nested") is False:', "    if folders:",
     REVIEW + "clean_leaves_a_repository_inside_alone"),
    ("a loose file beside a repository is overlooked", P, "or os.fsencode(n) in loose]", "or False]",
     REVIEW + "clean_leaves_a_repository_inside_alone"),
    # ---- what the fourth review found ----
    ("escapes in $'...' are not decoded", P, '_ansi(t[i:j]) if c == "$" else t[i:j]', "t[i:j]", READ + "which_folder_is_meant"),
    ("a control character in $'...' is guessed", P, '        if letter in (b"c", b"C", b"M"):', "        if False:",
     READ + "which_folder_is_meant"),
    ("$ before a double quote is kept", P, """elif c == '"' or t.startswith('$"', i):""", """elif c == '"':""",
     READ + "which_folder_is_meant"),
    ("$ before a heredoc's quoted end is kept", P, """if c == "$" and t[i + 1:i + 2] in ("'", '"'):""", "if False:",
     READ + "which_folder_is_meant"),
    ("a quoted backtick becomes a quote", P, '.replace("`", _TICK) if quoted', """.replace("`", "'") if quoted""",
     READ + "which_folder_is_meant"),
    ("an escaped backtick becomes a quote", P, '"`": _TICK}', """"`": "'"}""", READ + "which_folder_is_meant"),
    ("git behind \\n is not seen", P, r'(?:\b|\\[a-z])g(?:it|h)', r'\bg(?:it|h)', REVIEW + "escapes_through_the_whole_hook"),
    ("cd goes by the disk only", P, "                new.append(named)\n", "                pass\n",
     READ + "cd_through_a_link_can_go_two_ways"),
    ("cd goes by the name only", P, "                new.append(named)\n", "                new[:] = [named]\n",
     READ + "cd_through_a_link_can_go_two_ways"),
    ("CDPATH is overlooked", P, 'lists = sh.vars.get("CDPATH", [os.environ.get("CDPATH", "")])', 'lists = [""]',
     READ + "cd_by_other_rules_is_named"),
    ("CDPATH counts at every cd", P, "        return not all(map(os.path.isdir, new)) or any(", "        return True or any(",
     READ + "cd_by_other_rules_is_named"),
    ("cd OLD NEW is taken for one folder", P, "if len(args) > 1 or self.by_cdpath(", "if self.by_cdpath(",
     READ + "cd_by_other_rules_is_named"),
    ("an option of zsh's cd is a folder", P, "[LPeqs@]", "[LPe@]", READ + "which_folder_is_meant"),
    ("popd goes back one step only", P, "list(dict.fromkeys(old + sh.back))[:MAX_FOLDERS]", "old", READ + "which_folder_is_meant"),
    ("pushd +1 is a folder", P, ' or re.match(r"[-+]\\d+$", "".join(args[:1])):', ":", READ + "which_folder_is_meant"),
    ("clean needs -d also with a path", P, 'bool("d" in shorts or ops or paths)', '"d" in shorts',
     REVIEW + "clean_with_a_path_enters_folders_without_d"),
    ("clean needs -d to reach a large file in a named folder", P, 'bool("d" in shorts or ops or paths)', '"d" in shorts',
     REVIEW + "clean_with_a_path_and_a_large_new_file_in_there"),
    ("clean with a pattern names every ignored folder", P, 'whole = [] if paths[1:] else ["--directory"]', 'whole = ["--directory"]',
     REVIEW + "clean_with_a_path_enters_folders_without_d"),
    ("mv onto an ignored file is overlooked", P, '            elif t.more.get("onto"):', "            elif False:",
     REVIEW + "mv_onto_an_ignored_file_is_asked_about"),
    ("mv into a folder is asked about for all in it", P, "if os.path.isdir(os.path.join(folder, to)) and _ANY not in names:", "if False:",
     REVIEW + "mv_onto_an_ignored_file_is_asked_about"),
    ("hidden edits in a submodule of a removed worktree are overlooked", P, "if any(r.status()[1:]) or hidden_edits(r):", "if any(r.status()[1:]):",
     REVIEW + "hidden_and_nested_edits_in_the_submodules_of_a_removed_worktree"),
    ("a submodule of a submodule is overlooked", P, "            subs += submodules(r)  ", "            pass  ",
     REVIEW + "hidden_and_nested_edits_in_the_submodules_of_a_removed_worktree"),
    ("git is trusted to refuse for hidden edits", P, '"off", "0") or hidden_edits(repo)):', '"off", "0")):',
     REVIEW + "a_removal_without_force_that_git_does_not_refuse"),
    ("git is trusted to refuse for new files", P, 'repo.config.get("status.showuntrackedfiles") in ("no", "false", "off", "0") or', "",
     REVIEW + "a_removal_where_the_settings_hide_new_files"),
    ("a submodule that goes without force keeps its hidden edits quiet", P, 'if (removed or any(t.more.get("gone") for t in targets)) and', "if removed and",
     REVIEW + "a_submodule_with_hidden_edits_that_goes_without_force"),
    ("a git out of time cannot clean up", P, "p.terminate()  ", "p.kill()  ", REVIEW + "a_git_that_runs_out_of_time_can_clean_up"),
    # ---- the safety net ----
    ("there is no net", P, "            safety_net(cwd)\n", "            pass\n", NET + "with_a_mend_undone_the_edit_is_still_in_a_copy"),
    ("the net takes no new files", P, 'save(repo, "tn", "a command', 'save(repo, "t", "a command',
     NET + "it_keeps_edits_and_new_files_and_says_nothing"),
    ("the net's errors come out", P, "    except Exception:                       # it is an extra", "    except KeyboardInterrupt:               # it is an extra",
     NET + "its_own_errors_and_its_end_are_silent"),
    ("the net has no time limit of its own", P, "min(NET_SECONDS, SECONDS)", "SECONDS", NET + "it_has_a_time_limit_of_its_own"),
    ("a large new file costs the net the edits too", P, 'if at_risk_n and not more.get("net") or not have:', "if at_risk_n or not have:",
     NET + "a_new_file_that_takes_too_long_does_not_cost_the_edits"),
    ("the net copies large files too", P, 'min(MAX_BYTES, NET_BYTES) if more.get("net") else MAX_BYTES', "MAX_BYTES",
     NET + "a_large_new_file_stays_out"),
    ("a copy with a warning has the net's small limit", P, 'if more.get("net") else MAX_BYTES', "if True else MAX_BYTES",
     NET + "a_large_new_file_stays_out"),
    ("a large new file gets all the net's time", P, 'if more.get("net") else SECONDS', "if False else SECONDS",
     NET + "a_new_file_that_takes_too_long_does_not_cost_the_edits"),
    ("an error of the reader stops the net", P, "    finally:                                # also after an error",
     "    except KeyboardInterrupt:               # also after an error", NET + "an_error_of_the_reader_does_not_stop_it"),
    ("the net looks again where all is saved", P, 'and not {"t", "n"} <= set(seen.get(_top(cwd), "")) and', "and",
     NET + "no_second_look_where_the_reader_saved_all"),
    ("the net trusts a copy of the edits alone", P, 'not {"t", "n"} <= set(', 'not {"t"} <= set(',
     NET + "it_adds_what_the_command_was_not_seen_to_reach"),
    ("another place counts as this folder", P, "                if not place:\n", "                if True:\n",
     NET + "no_second_look_where_the_reader_saved_all"),
    ("the net runs for the plain commands too", P, " and not _PLAIN.fullmatch(text):", ":",
     NET + "only_whole_commands_that_change_nothing_go_without"),
    ("the beginning of a plain command is enough", P, "not _PLAIN.fullmatch(text)", "not _PLAIN.match(text)",
     NET + "only_whole_commands_that_change_nothing_go_without"),
    # ---- bringing it back ----
    ("a file that git emptied counts as a newer edit", P, '        if e.y == "A":', "        if False:",
     REVIEW + "a_file_added_with_intent_comes_back"),
    ("newer edits are written over", P, "    if path in dirty or path not in known:", "    if False:",
     RESTORE + "newer_edits_stay_and_are_named"),
    ("a file committed since is turned back", P, "    if path in moved:\n", "    if False:\n",
     RESTORE + "a_file_committed_since_is_not_turned_back"),
    ("an ignored file is written over", P, "    if path in dirty or path not in known:", "    if path in dirty:",
     RESTORE + "an_ignored_file_in_the_place_stays"),
    ("a hidden edit is written over", P, "        dirty |= hidden_edits(repo)\n", "",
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
    ("somebody else's hook with a longer name counts as ours", I, 'r"(?<![\\w.-])save', 'r"save',
     INST + "a_hook_with_a_longer_name_is_somebody_elses"),
    ("the program goes while the usual settings use it", I, "[path, usual] + ", "[path] + ",
     INST + "the_program_stays_while_a_usual_entry_made_by_hand_uses_it"),
    ("the program goes while another settings file uses it", I, "[path, usual] + [Path(x) for x in known]", "[path, usual]",
     INST + "the_program_stays_while_any_other_settings_file_uses_it"),
    ("no list of settings files counts as none", I, "or known is None or any(", "or any(",
     INST + "the_program_stays_if_nobody_wrote_down_who_uses_it"),
    ("a file that cannot be written back is accepted", I, '        json.dumps(settings, ensure_ascii=False).encode("utf-8")', "        pass",
     INST + "a_file_it_does_not_understand_is_left_alone"),
    ("a missing program blocks every call", I, "if [ -f %s ]; then", "if : %s; then",
     HOOKT + "a_missing_program_does_not_block_every_call"),
    ("Python starts for every command", I, 'case $in in *git*|', "case $in in *)", HOOKT + "sh_lets_other_commands_go_without_python"),
    ("the matcher is not anchored", I, 'MATCHER = "^Bash$"', 'MATCHER = "Bash"', INST + "the_entry"),
    ("the hook's timeout is shorter than its own limit", I, "TIMEOUT_S = 40", "TIMEOUT_S = 20", INST + "the_entry"),
    ("another hook in the same group goes too", I, "        if inner:\n", "        if False:\n",
     INST + "what_changed_after_the_installation_stays"),
    ("an empty list is left behind", I, "    if not kept:\n", "    if False:\n", INST + "other_settings_file_and_a_link"),
    ("a stale program is called current", I, "    elif deployed.read_bytes() != SCRIPT.read_bytes()", "    elif False",
     INST + "check_tells_what_is_stale"),
    ("a link becomes a file", I, "    path = Path(os.path.realpath(path)) if follow else path\n", "", INST + "other_settings_file_and_a_link"),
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


def config_hooks_run():
    """Does this git run hooks that its config names? Older ones do not, and then no test can tell."""
    with tempfile.TemporaryDirectory() as d:
        def git(*args):
            return subprocess.run(["git", "-C", d] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        git("init", "-q")
        git("config", "hook.x.event", "reference-transaction")
        git("config", "hook.x.command", "touch '%s/ran'; cat" % d)
        tree = subprocess.run(["git", "-C", d, "mktree"], input=b"", stdout=subprocess.PIPE).stdout.decode().strip()
        who = ["-c", "user.name=t", "-c", "user.email=t@invalid"]
        git("update-ref", "refs/x", git(*(who + ["commit-tree", "-m", "x", tree])).stdout.decode().strip())
        return os.path.exists(os.path.join(d, "ran"))


def main():
    faults = MUTATIONS
    if any(m[0] == CONFIG_HOOKS for m in faults) and not config_hooks_run():
        print("  NOT APPLICABLE: %s -- this git has no hooks in its config, so nothing could run" % CONFIG_HOOKS)
        faults = [m for m in faults if m[0] != CONFIG_HOOKS]
    code, out = run(sorted({m[4] for m in faults}))
    if code != 0:
        print("REFUSING TO SCORE: the named tests do not pass on the untouched files (pytest: %s)" % code)
        print(out[-1500:])
        return 2
    with ThreadPoolExecutor(int(os.environ.get("MUTATION_JOBS", "4"))) as pool:
        results = list(pool.map(lambda m: run([m[4]], m[1:4]), faults))
    bad = 0
    for (label, _, _, _, test), (code, out) in zip(faults, results):
        ran = re.search(r"\d+ failed", out)
        if code == 1 and ran:
            print("  caught: %s" % label)
        else:
            bad += 1
            print("  FAIL:   %s -- %s (%s)" % (label, test, "the test still passes" if code == 0 else "pytest: %s" % code))
    print("%d mutations, %d caught, %d not" % (len(faults), len(faults) - bad, bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
