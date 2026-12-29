#!/usr/bin/env python3
"""Break each of leg-guard's guards in turn; fail if the suite does not notice.

A passing suite is not evidence the suite can fail. This one earned its place:
on first run it found that `test_a_wrapper_shell_is_not_counted_as_a_leg`
passed for the wrong reason -- its fixture lacked the `python -m pytest` text,
so it never reached the wrapper filter it was named after.
"""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOOK = HERE.parent / "leg_guard.py"
INSTALLER = HERE.parent / "install.py"

MUTATIONS = [
    ("the block never fires",
     "    return 2                                       # 2 is what blocks",
     "    return 0                                       # 2 is what blocks"),
    ("wrapper shells are counted as legs",
     "        if WRAPPER_PATTERN.search(cmd):\n            continue",
     "        if False:\n            continue"),
    ("your own suite names are ignored",
     "               if s.strip()) or DEFAULT_SUITES",
     "               if False) or DEFAULT_SUITES"),
    ("a suite name is read as a pattern",
     "\"|\".join(map(re.escape, SUITES))",
     "\"|\".join(SUITES)"),
    ("the override is ignored",
     "    if OVERRIDE in cmd:",
     "    if False:"),
    ("xdist workers are not collapsed",
     "        if ppid in {h[0] for h in hits}:\n            continue                      # a worker of another matched row",
     "        if False:\n            continue                      # a worker of another matched row"),
    ("the peer match becomes case-sensitive",
     "% _SUITE_ALT, re.I)", "% _SUITE_ALT, 0)"),
    ("a leg is matched as flat text again (fires on a mere mention)",
     "    try:\n        argvs = command_argvs(cmd)\n    except _Unparseable:\n        return False                        # the shell would refuse it too\n    return any(_is_leg(a) for a in argvs)",
     "    import re as _re\n    return bool(_re.search(r\"pytest[^|;&]*\\b(%s)\\b\" % _SUITE_ALT, cmd))"),
    ("single quotes are not honoured",
     "            elif c == \"'\":\n                j = t.find(\"'\", i + 1)",
     "            elif False:\n                j = t.find(\"'\", i + 1)"),
    ("heredoc bodies are read as commands",
     "                i = self._heredoc_bodies(i + 1, pending)\n",
     "                i = i + 1\n"),
    ("commands inside $( ) and <( ) are dropped",
     "        return _Parser(self.t, self.out, self.depth + 1).parse(i, stop=True) + 1",
     "        return _Parser(self.t, [], self.depth + 1).parse(i, stop=True) + 1"),
    ("an unquoted heredoc's $( ) is not read",
     "            if not quoted:                 # an unquoted body still runs $( ) and ``",
     "            if False:                      # an unquoted body still runs $( ) and ``"),
    ("wrapper commands are not stripped",
     "    return argv[i:]\n\n\ndef _dash_c_string",
     "    return argv\n\n\ndef _dash_c_string"),
    ("`sh -c` strings are not read",
     "            script = _dash_c_string(argv[1:])",
     "            script = None"),
    ("the fast path forgets the receipt runner",
     "_FAST_WORDS = (\"pytest\", \"py.test\", \"gate_receipt\")",
     "_FAST_WORDS = (\"pytest\", \"py.test\")"),
    ("the fast path forgets py.test",
     "_FAST_WORDS = (\"pytest\", \"py.test\", \"gate_receipt\")",
     "_FAST_WORDS = (\"pytest\", \"gate_receipt\")"),
    ("inner texts are not memoized (nesting goes exponential again)",
     "    if cmd in memo:\n        return memo[cmd]\n",
     "    if False:\n        return memo[cmd]\n"),
    ("the size cap is removed",
     "    if len(cmd) > _MAX_CHARS:\n        return False",
     "    if False:\n        return False"),
    ("`sh -s` is not read from stdin",
     "        elif a.startswith(\"-\") and not a.startswith(\"--\") and \"s\" in a[1:]:\n            return True\n",
     "        elif False:\n            return True\n"),
    ("a carriage return is part of a word again",
     "            elif c in \" \\t\\r\":\n                self._end_word()",
     "            elif c in \" \\t\":\n                self._end_word()"),
    ("a non-string command reaches the reader",
     "    if not isinstance(cmd, str) or not cmd or not starts_a_leg(cmd):",
     "    if not cmd or not starts_a_leg(cmd):"),
    ("`ps` output is decoded strictly again",
     "text=True, errors=\"replace\", timeout=10,",
     "text=True, timeout=10,"),
    ("an unparseable command blocks instead of starting nothing",
     "    except _Unparseable:\n        return False                        # the shell would refuse it too",
     "    except _Unparseable:\n        return True                         # the shell would refuse it too"),
    ("the nesting limit is removed (a crash would stand in for an answer)",
     "_MAX_DEPTH = 64 ",
     "_MAX_DEPTH = 10 ** 9 "),
    ("our own ancestry is not excluded",
     "        if pid in my_pids or ppid in my_pids:\n            continue",
     "        if False:\n            continue"),
]

INSTALLER_MUTATIONS = [
    ('check: `|| true` or a second command passes', '        if any(re.search(r"[;&|<>()#*?\\[\\]]", word) or ',
     '        if any('),
    ('check: a value with a blank passes', 're.search(r"\\s", os.path.expandvars(word)) for word in bare',
     'False for word in bare'),
    ('check: ~ before a quote is taken for the home folder', '("/" in part or part == word)',
     'True'),
    ('check: any first word passes as Python', '    if not words or not re.fullmatch(r"python[\\d.]*", os.path.basename(words[0])):',
     '    if not words:'),
    ('check: words in `args` are read as a shell reads them', '        words = [command] + [str(a) for a in args]\n    else:\n        found',
     '        words = [command] + [as_sh_reads(str(a)) for a in args]\n    else:\n        found'),
    ('check: an unreadable program passes', '        elif not os.access(path, os.R_OK):',
     '        elif False:'),
    ('check: an interpreter that is not there passes', '        elif shutil.which(plain(h)[0]) is None and',
     '        elif False and'),
    ('check: the first path named is taken for the one started', 'return plain(handler) is not None or " ".join(said).count(PROGRAM) == 1',
     'return True'),
    ('check: $HOME in a path is taken for a missing program', 'os.path.expandvars(os.path.expanduser(part) if tilde else part)',
     'os.path.expanduser(part) if tilde else part'),
    ("installing writes through a link into somebody's checkout",
     "    replace(dest, SCRIPT.read_bytes(), 0o644, follow=False)", "    replace(dest, SCRIPT.read_bytes(), 0o644)"),
    ("uninstalling takes somebody else's hook in a shared group",
     "        if inner:\n            kept.append(dict(g, hooks=inner))",
     "        if False:\n            kept.append(dict(g, hooks=inner))"),
    ("a program that another settings file uses is deleted",
     '        if deployed.exists():               # nobody can list every settings file that may point at it\n',
     '        if deployed.exists():\n            deployed.unlink()\n'),
    ("a program changed on this machine is lost",
     "        replace(kept, dest.read_bytes())", "        pass"),
    ("a program that differs is called CURRENT",
     "        elif Path(path).read_bytes() != SCRIPT.read_bytes():\n            wrong",
     "        elif False:\n            wrong"),
    ("the program is compared with itself",
     "        elif SCRIPT.exists() and os.path.samefile(path, SCRIPT):", "        elif False:"),
    ("a missing program passes",
     "        elif not os.path.isfile(path):\n            wrong", "        elif False:\n            wrong"),
    ("the folders in the settings file are not read",
     'str(env.get("LEG_GUARD_SUITES", "") if isinstance(env, dict) else "")', '""'),
    ("it does not say that it guards nothing here",
     "    if not any((folder / n).is_dir() for n in names):", "    if False:"),
    ('check: a program named in `args` is not seen',
     '    if isinstance(args, list):              # started', '    if False:              # started'),
    ('install: a settings file that somebody locked is written',
     '    if path.exists() and not os.access(str(path), os.W_OK):', '    if False:'),
    ('install: the way back names the wrong settings file',
     'if a.settings != ap.get_default("settings") else "")', 'if False else "")'),
    ('check: an entry that can never run passes',
     '        if not reaches(g.get("matcher"), "Bash"):', '        if False:'),
    ('check: a quoted ~ is taken for the home folder',
     '            out += os.path.expandvars(part[1:-1])',
     '            out += os.path.expandvars(os.path.expanduser(part[1:-1]))'),
    ('check: a path nobody can follow counts as missing',
     '        if not os.path.isabs(path) and not path.startswith(("~", "$HOME", "${HOME}")):',
     '        if False:'),
    ('install: what it replaced is not named',
     '    if gone:\n',
     '    if False:\n'),
    ('check: a pattern that only Python reads passes',
     '    if re.search(r"\\(\\?P|\\(\\?[a-zA-Z]+\\)|\\\\[AZ]", str(matcher)):',
     '    if False:'),
    ('check: a command that is no program passes',
     'if isinstance(h.get("args"), list) and shutil.which(str(h.get("command"))) is None:',
     'if False:'),
    ('check: an entry that nobody waits for passes',
     '        if h.get("type") != "command" or h.get("async") or h.get("asyncRewake"):', '        if False:'),
]


def main() -> int:
    failures = []
    for file, mutations in ((HOOK, MUTATIONS), (INSTALLER, INSTALLER_MUTATIONS)):
        failures += check(file, mutations)

    r = subprocess.run([sys.executable, "-m", "pytest", str(HERE), "-q"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        failures.append("the suite does not pass on the RESTORED files")

    if failures:
        for f in failures:
            print("  FAIL: %s" % f)
        return 1
    print("all %d mutations caught; suite green on the restored files" % len(MUTATIONS + INSTALLER_MUTATIONS))
    return 0


def check(file, mutations) -> list:
    original = file.read_text()
    failures = []
    try:
        for name, old, new in mutations:
            if original.count(old) != 1:
                failures.append("%s: anchor matched %d times, not 1"
                                % (name, original.count(old)))
                continue
            file.write_text(original.replace(old, new))
            r = subprocess.run([sys.executable, "-m", "pytest", str(HERE), "-q"],
                               capture_output=True, text=True)
            if r.returncode == 0:
                failures.append("%s: SURVIVED -- the suite passed with this broken"
                                % name)
            else:
                print("  caught: %s" % name)
    finally:
        file.write_text(original)
    return failures


if __name__ == "__main__":
    sys.exit(main())
