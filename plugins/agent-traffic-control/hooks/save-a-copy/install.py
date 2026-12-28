#!/usr/bin/env python3
"""Install save-a-copy into ~/.claude/settings.json (or --settings <path>).

    python3 install.py --check      CURRENT, STALE or NOT INSTALLED; changes nothing
    python3 install.py              copy the hook to ~/.claude/tools/save-a-copy/ and
                                    point settings.json at that copy
    python3 install.py --uninstall  remove the entry, then the copy of the program

It is off until somebody runs this. Every other setting and every other hook stays as it
is, also those changed after the installation: only this hook's own handler is added,
replaced or taken out. If nothing changes, the file is not written at all.

RUN A COPY, NEVER THE CHECKOUT
------------------------------
`python3 /gone/hook.py` exits 2, and 2 is the code that BLOCKS a PreToolUse call. A hook
that points into a checkout or a plugin cache therefore blocks every Bash call on the
machine on the day the file moves; leg-guard's first install could have. So the hook runs
from ~/.claude/tools/save-a-copy/, and the command below also tests that the file is there
and exits 1, which Claude Code reports without blocking.

WHY THE COMMAND STARTS IN sh
----------------------------
Thousands of Bash calls have nothing to do with git. `case` in sh lets those go for a
fraction of what starting Python costs (the README has the numbers). It looks at the whole
input, folder names included, so it can only let too many through, never too few.

NO `if` FIELD
-------------
A handler-level `if: "Bash(git *)"` would be cheaper still, but Claude Code's documentation
calls that filter best-effort, and `sh -c "git ..."`, `xargs git ...` and `timeout 5 git ...`
do not start with git. A missed command here loses work. (And an `if` beside `matcher`,
instead of inside the handler, disables a hook without a word.)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import sys
import tempfile
import time
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "save_a_copy.py"
MATCHER = "^Bash$"                  # one tool, even where a matcher is read as a pattern
INTERPRETER = "/usr/bin/python3"    # absolute: hooks do not inherit a login PATH
USERS = "settings-files.json"       # beside the program: which settings files use it
TIMEOUT_S = 40                      # above the hook's own limit, or it could not say NOT SAVED
OURS = re.compile(r"(?<![\w.-])save_a_copy\.py(?![\w.])")    # not somebody's autosave_a_copy.py


def command(deployed):
    """The settings entry's command line: input to sh, and to Python only if it names git."""
    at = shlex.quote(str(deployed))
    return ('in=$(cat); case $in in *git*|*"pr checkout"*) if [ -f %s ]; then printf %%s "$in" | %s %s; '
            'else echo "save-a-copy: its program is missing, no copies are made" >&2; exit 1; fi;; esac'
            % (at, INTERPRETER, at))


def handler(deployed):
    return {"type": "command", "command": command(deployed), "timeout": TIMEOUT_S}


def as_sh_reads(word):
    """A word as sh hands it over: nothing expands in '...', and ~ only where no quote stands around it.

    A path that stays unexpanded names no file. Python then exits 2, and that blocks the call.
    """
    out = ""
    for n, part in enumerate(re.findall(r"""'[^']*'|"[^"]*"|\\.|[^'"\\]+""", word)):
        if part[0] == "'":
            out += part[1:-1]
        elif part[0] == '"':
            out += os.path.expandvars(part[1:-1])
        elif part[0] == "\\":
            out += part[1:]
        else:
            tilde = n == 0 and ("/" in part or part == word)        # ~"/x" is no home folder
            out += os.path.expandvars(os.path.expanduser(part) if tilde else part)
    return out


def is_ours(h):
    return isinstance(h, dict) and any(OURS.search(str(s)) for s in [h.get("command", "")] + (h["args"] if isinstance(h.get("args"), list) else []))


def groups(settings):
    """The PreToolUse list, or [] - and a clear stop if the file has another shape."""
    hooks = settings.get("hooks", {})
    pre = hooks.get("PreToolUse", []) if isinstance(hooks, dict) else None
    if not isinstance(pre, list) or not all(isinstance(g, dict) and isinstance(g.get("hooks", []), list) for g in pre):
        sys.exit("refusing to touch these settings: `hooks` does not have the shape Claude Code documents")
    return pre


def install(settings, deployed):
    """Put exactly one current handler in. A group shared with other hooks keeps its matcher."""
    want = {"matcher": MATCHER, "hooks": [handler(deployed)]}
    ours = [g for g in groups(settings) if any(is_ours(h) for h in g.get("hooks", []))]
    if ours == [want]:
        return "already installed, unchanged"
    remove(settings)
    settings.setdefault("hooks", {}).setdefault("PreToolUse", []).append(want)
    return "updated" if ours else "installed"


def remove(settings):
    """Take our handler out, and only what became empty by that."""
    found, kept = False, []
    for g in groups(settings):
        inner = [h for h in g.get("hooks", []) if not is_ours(h)]
        if len(inner) == len(g.get("hooks", [])):
            kept.append(g)
            continue
        found = True
        if inner:
            g["hooks"] = inner
            kept.append(g)
    if not found:
        return "was not installed"
    settings["hooks"]["PreToolUse"] = kept
    if not kept:
        del settings["hooks"]["PreToolUse"]
        if not settings["hooks"]:
            del settings["hooks"]
    return "removed"


def read(path):
    """(settings, the file's text)."""
    if not path.exists():
        return {}, None
    try:
        text = path.read_text(encoding="utf-8")
        settings = json.loads(text) if text.strip() else {}
        json.dumps(settings, ensure_ascii=False).encode("utf-8")    # half a character could not be written back
    except ValueError as e:
        sys.exit("refusing to touch %s: it is not valid JSON in UTF-8 (%s)" % (path, e))
    if not isinstance(settings, dict):
        sys.exit("refusing to touch %s: it does not hold a JSON object" % path)
    return settings, text


def replace(path, data, mode=None, follow=True):
    """Write the whole file or nothing. A settings file that is a link stays one, and the permissions stay.
    The hook's own program takes follow=False: it must not live, or change, in the checkout a link leads to."""
    path = Path(os.path.realpath(path)) if follow else path
    path.parent.mkdir(parents=True, exist_ok=True)
    if mode is None:
        mode = path.stat().st_mode & 0o777 if path.exists() else 0o600
    fd, tmp = tempfile.mkstemp(prefix=".save-a-copy-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(tmp, mode)
        os.replace(tmp, str(path))
    except BaseException:
        os.unlink(tmp)
        raise


def write(path, settings, before):
    indent = re.search(r'\n([ \t]+)"', before or "")
    text = json.dumps(settings, indent=indent.group(1) if indent else 2, ensure_ascii=False) + "\n"
    if (path.read_text(encoding="utf-8") if path.exists() else None) != before:
        sys.exit("%s changed while this ran, so nothing was written. Run it again." % path)
    replace(path, text.encode("utf-8"))


def where(h):
    """The program that this entry names, as sh or Claude Code would read the path, or None if that can't be told."""
    if isinstance(h.get("args"), list):
        words = [str(a) for a in h["args"]]
    else:
        words = [as_sh_reads(w) for w in re.findall(r"""(?:'[^']*'|"[^"]*"|\\.|[^\s'"\\;&|()])+""", str(h.get("command", "")))]
    paths = {w for w in words if os.path.basename(w) == "save_a_copy.py" and (os.path.isabs(w) or w[0] == "~")
             and not re.search(r"""\s["']?[/~$]""", w)}
    return paths.pop() if len(paths) == 1 else None


def check(settings, deployed):
    """(CURRENT, STALE or NOT INSTALLED, notes)."""
    mine = [(g, h) for g in groups(settings) for h in g.get("hooks", []) if is_ours(h)]
    if not mine:
        return "NOT INSTALLED", ["no entry in the settings"] + ["the program is there without one: %s" % deployed] * deployed.exists()
    notes = []
    if not any(shlex.quote(str(deployed)) in str(h.get("command", "")) or where(h) == str(deployed) for _, h in mine):
        notes.append("the entry points somewhere else than %s. If you installed with --deploy-dir, give it here too" % deployed)
        notes += ["the program is missing: %s" % path for path in sorted({where(h) for _, h in mine} - {None}) if not os.path.isfile(path)]
    elif not deployed.exists():
        notes.append("the program is missing: %s" % deployed)
    elif not os.access(str(deployed), os.R_OK):
        notes.append("the program cannot be read: %s" % deployed)
    elif deployed.read_bytes() != SCRIPT.read_bytes():
        notes.append("the installed program differs from this one")
    if len(mine) > 1:
        notes.append("there is more than one entry")
    if any(h != handler(deployed) or g.get("matcher") != MATCHER or "if" in g for g, h in mine):
        notes.append("the entry in the settings is not the one this installer writes")
    if settings.get("disableAllHooks"):
        notes.append("WARNING: disableAllHooks is on, so no hook runs at all")
    current = [n for n in notes if not n.startswith("WARNING")] == []
    return "CURRENT" if current else "STALE", notes


def may_use(path, deployed):
    """False only if this settings file can be read and has no entry for the program."""
    try:
        return check(read(path)[0], deployed)[0] != "NOT INSTALLED"
    except (SystemExit, OSError):
        return True


def users(deployed):
    """The settings files that were pointed at this program, or None if nobody wrote that down."""
    try:
        return [str(x) for x in json.loads((deployed.parent / USERS).read_text(encoding="utf-8"))]
    except (OSError, ValueError, TypeError):
        return None


def say_what_went(entries):
    if entries:
        print("took these entries out, whole. If one also started something else, put that back as an entry of its own:")
        print("\n".join("  " + json.dumps(h, ensure_ascii=False) for h in entries))


def main(argv=None):
    home = Path(os.path.expanduser("~"))
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--settings", default=os.path.join(
        os.environ.get("CLAUDE_CONFIG_DIR") or str(home / ".claude"), "settings.json"))
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--uninstall", action="store_true")
    ap.add_argument("--deploy-dir", default=str(home / ".claude" / "tools" / "save-a-copy"))
    a = ap.parse_args(argv)
    path = Path(os.path.expanduser(a.settings))
    deployed = Path(os.path.abspath(os.path.expanduser(a.deploy_dir))) / "save_a_copy.py"
    settings, before = read(path)

    if a.check:
        state, notes = check(settings, deployed)
        print("%s  %s" % (state, path))
        for n in notes:
            print("  " + n)
        return 0

    if path.exists() and not os.access(str(path), os.W_OK):
        sys.exit("refusing to touch %s: it is read-only, and somebody may mean that" % path)
    if a.uninstall:
        old = [h for g in groups(settings) for h in g.get("hooks", []) if is_ours(h) and h != handler(deployed)]
        what = remove(settings)
        if what == "removed":
            write(path, settings, before)
        print("%s: %s" % (what, path))
        say_what_went(old)
        usual = home / ".claude" / "settings.json"      # another --settings file can share the program
        known = users(deployed)
        if deployed.exists() and (what == "was not installed" or known is None or any(
                may_use(p, deployed) for p in [path, usual] + [Path(x) for x in known])):
            print("the program stays, because another settings file may use it. If none does, delete %s" % deployed)
        elif deployed.exists():
            deployed.unlink()
            (deployed.parent / USERS).unlink()
            try:
                deployed.parent.rmdir()
            except OSError:
                pass
            print("removed %s" % deployed)
        print("Copies already made stay in their repositories. Without the program the restore command is gone;")
        print("  list them:  git for-each-ref refs/save-a-copy")
        print("  one file:   git show <ref>:<path> > <a new file>")
        return 0

    if not os.path.exists(INTERPRETER):
        sys.exit("refusing to install: there is no %s to run the hook" % INTERPRETER)
    groups(settings)                            # stop before copying anything
    known = users(deployed)
    if known is None and not deployed.exists():
        known = []
    if known is not None:                       # else others may use it, and nobody knows which
        replace(deployed.parent / USERS, json.dumps(sorted({*known, os.path.abspath(path)})).encode("utf-8"), 0o644)
    if deployed.exists() and deployed.read_bytes() != SCRIPT.read_bytes():
        kept = deployed.with_name("save_a_copy.before-%s.py" % time.strftime("%Y%m%d-%H%M%S"))
        replace(kept, deployed.read_bytes())
        print("kept the program that was there: %s" % kept)
    old = [h for g in groups(settings) for h in g.get("hooks", []) if is_ours(h) and h != handler(deployed)]
    replace(deployed, SCRIPT.read_bytes(), 0o644, follow=False)   # the copy exists BEFORE anything points at it
    what = install(settings, deployed)
    if not what.startswith("already"):
        write(path, settings, before)
    say_what_went(old)
    state, notes = check(read(path)[0], deployed)   # read it back, do not trust the write
    print("%s: %s" % (what, path))
    print("\n  ".join([state] + notes))
    return 0 if state == "CURRENT" else 1


if __name__ == "__main__":
    sys.exit(main())
