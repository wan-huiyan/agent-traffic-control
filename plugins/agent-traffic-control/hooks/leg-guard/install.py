#!/usr/bin/env python3
"""Install leg-guard into ~/.claude/settings.json (or --settings <path>).

    python3 install.py --check      CURRENT, STALE, NOT INSTALLED or CANNOT COMPARE; changes nothing
    python3 install.py              copy the hook to ~/.claude/tools/leg-guard/ and
                                    point settings.json at that copy
    python3 install.py --uninstall  remove the entry; the copy stays

RUN A COPY, NEVER THE CHECKOUT
------------------------------
The first install pointed settings.json at leg_guard.py inside the git checkout
under ~/Documents. A missing hook file makes Python exit 2 ("can't open file"),
and 2 is exactly the code that BLOCKS a PreToolUse call -- so checking out a
branch without the file, or iCloud evicting it, would have blocked every Bash
call on the machine. The hook now runs from a copy in ~/.claude/tools/leg-guard/,
where every other hook here lives, with a 10 s timeout. Re-run this after
changing leg_guard.py; `--check` says whether the copy is CURRENT or STALE. If the
copy was changed on this machine, installing keeps it beside the new one, with the
date in its name.

THE MISTAKE THAT MAKES THIS SILENT AND TOTAL
--------------------------------------------
The top-level `matcher` is a regex on the TOOL NAME ONLY. It cannot see the
command a Bash call runs. To filter on the command you would use a
HANDLER-level `if`, which is a sibling of `type` and `command` INSIDE the inner
`hooks` array -- never a sibling of `matcher`:

    {"matcher": "^Bash$",
     "hooks": [{"type": "command", "if": "Bash(git push:*)", "command": "..."}]}

Put `if` next to `matcher` and the hook simply never fires. Nothing warns you.

leg-guard deliberately uses NO `if`. Its commands start in too many ways
(`.venv/bin/python -m pytest`, `cd x && python -m pytest`, `scripts/gate_receipt.py
run`) for a prefix-matching permission pattern to catch reliably, and a guard
that misses is worse than one that costs a few milliseconds. The command test
lives in the script, which returns 0 immediately for anything that is not a
heavy leg.

COST: about 28 ms on every Bash call (Python start-up), and about 90 ms on a
call that is a heavy leg, measured on the machine this was written for. If that
is too much, the answer is a handler-level `if`, not a weaker guard.

EXIT CODES: 2 blocks a PreToolUse hook. 0 allows. Anything else is an error and
does NOT block -- so a crash can never be relied upon to refuse, which is why
the script fails open on purpose.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "leg_guard.py"
# Anchored, so that it stays one tool even where a matcher is read as a pattern.
MATCHER = "^Bash$"
INTERPRETER = "/usr/bin/python3"   # absolute: hooks do not inherit a login PATH
DEPLOY_DIR = Path.home() / ".claude" / "tools" / "leg-guard"
TIMEOUT_S = 10   # caps any stall; a PreToolUse hook that times out does not block
PROGRAM = "leg_guard.py"


def _handler(deployed: Path) -> dict:
    return {"type": "command", "command": "%s %s" % (INTERPRETER, shlex.quote(str(deployed))),
            "timeout": TIMEOUT_S}


def deploy(dest_dir: Path) -> tuple[Path, Path | None]:
    """Copy the hook into place whole, then read the bytes back. Returns the copy, and where
    an older or changed one was kept."""
    dest, kept = dest_dir / PROGRAM, None
    if dest.exists() and dest.read_bytes() != SCRIPT.read_bytes():
        kept = dest.with_name("leg_guard.before-%s.py" % time.strftime("%Y%m%d-%H%M%S"))
        replace(kept, dest.read_bytes())
    replace(dest, SCRIPT.read_bytes(), 0o644, follow=False)
    if dest.read_bytes() != SCRIPT.read_bytes():
        sys.exit("refusing to continue: %s does not match %s" % (dest, SCRIPT))
    return dest, kept


# --- the settings file ---------------------------------------------------------------------------
# read(), replace() and write() are the same as in the other two hooks' install.py. Each hook is
# installed as single files, so there is no shared module; tests/repo/test_hook_installers.py
# fails when one copy changes and the others do not.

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


def script_of(handler):
    """The path of our program in a settings entry, or None for somebody else's entry.

    The entry need not be the one written here: it can start a wrapper script or another
    interpreter first, with our program as an argument, or name its words in `args`.
    """
    if not isinstance(handler, dict):
        return None
    command, args = str(handler.get("command", "")), handler.get("args")
    if isinstance(args, list):              # started without a shell, so nothing is expanded
        words = [command] + [str(a) for a in args]
    else:
        words = [as_sh_reads(w) for w in re.findall(r"""(?:'[^']*'|"[^"]*"|\\.|[^\s'"\\])+""", command)]
    for word in words:                      # a path can hold a blank; a blank before / ~ or $ starts another word
        if os.path.basename(word) == PROGRAM and (" " not in word or os.path.isfile(word) or (
                os.path.isabs(word) and not re.search(r"""\s["']?[/~$]""", word))):
            return word
    # inside a longer quoted command, such as sh -c '...'
    found = re.search(r"""[^\s'"=;&|()]*(?<![\w.-])%s(?![\w.])""" % re.escape(PROGRAM),
                      "\n".join(words) if isinstance(args, list) else command)
    return os.path.expandvars(os.path.expanduser(found.group(0))) if found else None


def plain(handler):
    """(Python, the program, the words after it) of an entry that does nothing but start Python with our program.
    None for every other entry: a wrapper, `|| true` or a second command can do anything, so nobody can tell from here."""
    command, args = str(handler.get("command", "")), handler.get("args")
    if isinstance(args, list):
        words = [command] + [str(a) for a in args]
    else:
        found = re.findall(r"""(?:'[^']*'|"(?:[^"\\]|\\.)*"|\\.|[^\s'"\\])+""", command)
        bare = [re.sub(r"""'[^']*'|"(?:[^"\\]|\\.)*"|\\.""", "", word) for word in found]
        closed = re.fullmatch(r"""(?:'[^']*'|"(?:[^"\\]|\\.)*"|\\.|[^'"\\])*""", command)
        if not closed or re.search(r"""^[^']*"[^"]*\\""", command) or "\n" in command or "`" in command or "$(" in command:
            return None
        if any(re.search(r"[;&|<>()#*?\[\]]", word) or re.search(r"\s", os.path.expandvars(word)) for word in bare):
            return None                     # more than words, or a value with a blank that sh would cut in two
        words = [as_sh_reads(word) for word in found]
    if not words or not re.fullmatch(r"python[\d.]*", os.path.basename(words[0])):
        return None
    rest = words[1:]
    while rest and re.fullmatch(r"-[BEIPOSsu]+", rest[0]):
        rest = rest[1:]
    return (words[0], rest[0], rest[1:]) if rest and os.path.basename(rest[0]) == PROGRAM else None


def sure_of_path(handler):
    """Is the path that script_of() found the one that is started? Not if the entry names the program more than once."""
    said = [str(handler.get("command", ""))] + [str(a) for a in handler.get("args") or []]
    return plain(handler) is not None or " ".join(said).count(PROGRAM) == 1


def reaches(matcher, name):
    """Does a matcher let this tool through? Claude Code's rule: nothing or * is every tool,
    plain letters are exact names, anything else is a pattern."""
    if matcher in (None, "", "*"):
        return True
    if re.fullmatch(r"[A-Za-z0-9_\-, |]+", str(matcher)):
        return name in [word.strip() for word in re.split(r"[,|]", str(matcher))]
    if re.search(r"\(\?P|\(\?[a-zA-Z]+\)|\\[AZ]", str(matcher)):      # Python knows these, JavaScript doesn't
        return False
    try:
        return bool(re.search(re.sub(r"\(\?<(?![=!])", "(?P<", str(matcher)), name))
    except re.error:
        return False


def groups(settings):
    """The PreToolUse list, or [] - and a clear stop if the file has another shape."""
    hooks = settings.get("hooks", {})
    pre = hooks.get("PreToolUse", []) if isinstance(hooks, dict) else None
    if not isinstance(pre, list) or not all(isinstance(g, dict) and isinstance(g.get("hooks", []), list) for g in pre):
        sys.exit("refusing to touch these settings: `hooks` does not have the shape Claude Code documents")
    return pre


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
    fd, tmp = tempfile.mkstemp(prefix=".leg-guard-", dir=str(path.parent))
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


def install(settings: dict, deployed: Path | None = None) -> tuple[dict, str]:
    """Put exactly one current handler in. A group shared with other hooks keeps its matcher."""
    want = {"matcher": MATCHER, "hooks": [_handler(deployed or DEPLOY_DIR / PROGRAM)]}
    ours = [g for g in groups(settings) if any(script_of(h) for h in g.get("hooks", []))]
    if ours == [want]:
        return settings, "already installed, unchanged"
    uninstall(settings)
    settings.setdefault("hooks", {}).setdefault("PreToolUse", []).append(want)
    return settings, "updated in place" if ours else "installed"


def uninstall(settings: dict) -> tuple[dict, str]:
    """Take our handler out, and only what became empty by that."""
    found, kept = False, []
    for g in groups(settings):
        inner = [h for h in g.get("hooks", []) if not script_of(h)]
        if len(inner) == len(g.get("hooks", [])):
            kept.append(g)
            continue
        found = True
        if inner:
            kept.append(dict(g, hooks=inner))
    if not found:
        return settings, "was not installed"
    settings["hooks"]["PreToolUse"] = kept
    if not kept:
        del settings["hooks"]["PreToolUse"]
        if not settings["hooks"]:
            del settings["hooks"]
    return settings, "removed"


def watched(settings: dict, folder: Path) -> list[str]:
    """Which test folders the hook will watch, and whether that means anything here."""
    env = settings.get("env", {})
    own = str(env.get("LEG_GUARD_SUITES", "") if isinstance(env, dict) else "") or os.environ.get("LEG_GUARD_SUITES", "")
    names = [s.strip() for s in own.split(",") if s.strip()]
    if not names:
        text = SCRIPT.read_text(encoding="utf-8") if SCRIPT.exists() else ""
        built_in = re.search(r"(?m)^DEFAULT_SUITES = \(([^)]*)\)", text)
        names = re.findall(r'"([^"]+)"', built_in.group(1)) if built_in else []
    lines = ["watches pytest runs that name: %s (%s)" % (
        ", ".join(names) or "nothing it could read", "your own list" if own.strip(", ") else "the author's list, not yours")]
    if not any((folder / n).is_dir() for n in names):
        lines.append("none of these is a folder in %s: here it guards nothing" % folder)
    if not own.strip(", "):
        lines.append('to name your own, in the settings file:  "env": { "LEG_GUARD_SUITES": "tests,e2e" }')
    return lines


def check(settings: dict) -> tuple[str, list[str]]:
    """(CURRENT, STALE, NOT INSTALLED or CANNOT COMPARE, notes)."""
    mine = [(g, h) for g in groups(settings) for h in g.get("hooks", []) if script_of(h)]
    if not mine:
        return "NOT INSTALLED", ["no entry in the settings"]
    wrong, notes, unsure = [], [], False
    for path in sorted({script_of(h) for _, h in mine if sure_of_path(h)}):
        if not os.path.isabs(path) and not path.startswith(("~", "$HOME", "${HOME}")):
            unsure = True                   # after a `cd`, or behind a variable that only Claude Code sets
            notes.append("cannot follow this path from here: %s. Look yourself whether the program is there" % path)
        elif not os.path.isfile(path):
            wrong.append("the program is missing: %s. Claude Code then blocks every Bash call" % path)
        elif SCRIPT.exists() and os.path.samefile(path, SCRIPT):
            unsure = True
            notes.append("this installer lies beside the installed program, so the two cannot be compared: "
                         "run --check from the plugin's own folder")
        elif not os.access(path, os.R_OK):
            wrong.append("the program cannot be read: %s. Claude Code then blocks every Bash call" % path)
        elif Path(path).read_bytes() != SCRIPT.read_bytes():
            wrong.append("the installed program differs from this one. It is older, or somebody changed it on this "
                         "machine, so compare before you replace it:")
            wrong.append("  diff %s %s" % (shlex.quote(path), shlex.quote(str(SCRIPT))))
    if len(mine) > 1:
        wrong.append("there is more than one entry")
    for g, h in mine:
        if "if" in g:
            wrong.append("an `if` sits beside `matcher` instead of inside the handler, where nothing reads it")
        if not reaches(g.get("matcher"), "Bash"):
            wrong.append("the matcher %r never lets it run" % g.get("matcher"))
        elif reaches(g.get("matcher"), "Read"):
            notes.append("the matcher %r starts it on other tools as well, which costs time and guards nothing" % g.get("matcher"))
        if h.get("if"):
            notes.append("it runs only for calls that fit `if`: %s. A test run that does not fit is not guarded" % h["if"])
        if isinstance(h.get("args"), list) and shutil.which(str(h.get("command"))) is None:
            wrong.append("with `args`, `command` must be one program, and %r is none" % h.get("command"))
        if h.get("type") != "command" or h.get("async") or h.get("asyncRewake"):
            wrong.append("it is not a plain command that Claude Code waits for, so it cannot refuse anything")
        if plain(h) is None:
            unsure = True
            notes.append("written another way than this installer does, so it cannot tell from here whether it runs and can refuse")
        elif shutil.which(plain(h)[0]) is None and not isinstance(h.get("args"), list):
            wrong.append("there is no %s to start it" % plain(h)[0])
        command = str(h.get("command"))
        started = " ".join(command.split(script_of(h))[0].split()).rstrip(" '\"") if script_of(h) in command else INTERPRETER
        if started != INTERPRETER:
            notes.append("started by %s, not by %s as this installer writes it" % (started, INTERPRETER))
    if settings.get("disableAllHooks"):
        notes.append("WARNING: disableAllHooks is on, so no hook runs at all")
    return ("STALE" if wrong else "CANNOT COMPARE" if unsure else "CURRENT"), wrong + notes


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--settings", default=os.path.join(
        os.environ.get("CLAUDE_CONFIG_DIR") or str(Path.home() / ".claude"), "settings.json"))
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--uninstall", action="store_true")
    ap.add_argument("--deploy-dir", default=str(DEPLOY_DIR))
    a = ap.parse_args(argv)
    path = Path(os.path.expanduser(a.settings))
    deployed = Path(os.path.abspath(os.path.expanduser(a.deploy_dir))) / PROGRAM
    settings, before = read(path)

    if a.check:
        state, notes = check(settings)
        print("%s  %s" % (state, path))
        for note in notes + watched(settings, Path.cwd()):
            print("  " + note)
        return 0

    if path.exists() and not os.access(str(path), os.W_OK):
        sys.exit("refusing to touch %s: it is read-only, and somebody may mean that" % path)
    if a.uninstall:
        out = [str(h.get("command")) for g in groups(settings) for h in g.get("hooks", []) if script_of(h)]
        settings, what = uninstall(settings)
        if what == "removed":
            write(path, settings, before)
        print("\n  ".join(["%s: %s" % (what, path)] + out))
        if deployed.exists():               # nobody can list every settings file that may point at it
            print("the program stays: %s. Delete it only when no settings file points at it any more: "
                  "a missing program blocks every Bash call there" % deployed)
        return 0

    if not SCRIPT.exists():
        sys.exit("refusing to install: %s does not exist" % SCRIPT)
    state, notes = check(settings)          # and a stop, before anything is copied, if the file has another shape
    if state == "STALE":
        print("replacing what differs from this installer's:")
        print("\n".join("  " + note for note in notes))
    _, kept = deploy(deployed.parent)       # the copy exists BEFORE anything points at it
    if kept:
        print("kept the program that was there: %s" % kept)
    old = [h for g in groups(settings) for h in g.get("hooks", []) if script_of(h)]
    settings, what = install(settings, deployed)
    gone = [h for h in old if h != _handler(deployed)]
    if not what.startswith("already"):
        write(path, settings, before)
    state, notes = check(read(path)[0])     # read it BACK, do not trust the write
    print("%s: %s" % (what, path))
    if gone:
        print("replaced these entries, whole. If one also started something else or had an `if`, put that back "
              "as an entry of its own:")
        print("\n".join("  " + json.dumps(h, ensure_ascii=False) for h in gone))
    undo = "python3 %s --uninstall" % shlex.quote(str(HERE / "install.py"))
    print("to undo: " + undo + (" --settings " + shlex.quote(os.path.abspath(str(path))) if a.settings != ap.get_default("settings") else ""))
    print("\n  ".join([state] + notes + watched(settings, Path.cwd())))
    return 0 if state == "CURRENT" else 1


if __name__ == "__main__":
    sys.exit(main())
