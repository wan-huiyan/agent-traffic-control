#!/usr/bin/env python3
"""Install resume-gate into ~/.claude/settings.json (or --settings <path>).

    python3 install.py --check      CURRENT, STALE, NOT INSTALLED or CANNOT COMPARE; changes nothing
    python3 install.py              put the entries into the settings file
    python3 install.py --uninstall  take them out again; every other setting stays as it is now

Installing is a decision for a human to make explicitly - it edits the
user's GLOBAL Claude Code config, which applies to every project on the
machine, not just this one. The tests always pass --settings and a throwaway
home folder, so they never touch the real settings file.

Two mechanisms, do not conflate them (see DESIGN.md, Component 2):
  - The top-level `matcher` is a regex on the TOOL NAME ONLY. It cannot see
    the command a Bash call runs.
  - The `if` field is what evaluates Bash(git push:*)-style patterns against
    the actual command. It is a HANDLER-level field: a sibling of `type` and
    `command`, INSIDE the inner `hooks` array - NOT a sibling of `matcher`.

      {"matcher": "^Bash$",
       "hooks": [{"type": "command", "if": "Bash(git push:*)", "command": ...}]}

    Putting `if` next to `matcher` is silent and total: it is an
    unrecognised key at that level, so it is dropped, and what remains is a
    handler matching bare Bash with no condition - every Bash call prompts,
    once per ship condition, each prompt preceded by a full JSON parse of an
    11 MB transcript.

Claude Code reads a matcher of plain letters as an exact name, and one with any
other character as an UNANCHORED pattern: "Bash.*" matches BashOutput too. "^Bash$"
means one tool either way.

A matcher like "Bash(git *)" would match no tool name at all and the gate
would silently never fire.

WHERE this runs from is a correctness property, not a preference. The hook
config stores an ABSOLUTE PATH to resume_gate.py, and if that path later
stops existing, `python3 /gone/resume_gate.py` exits 2 - which for PreToolUse
BLOCKS THE TOOL CALL. Every push and merge in every project on the machine
then fails, and the error names nothing that would let you find the cause.
That has happened once already, from a scratch worktree. Installing straight
out of a plugin cache is the same bug with a longer fuse: the path carries a
version segment, so the next plugin upgrade orphans it. See
unstable_install_reason().
"""
import argparse
import copy
import json
import os
import pathlib
import re
import shlex
import shutil
import sys
import tempfile

# Always present on macOS; never resolved via PATH. Hook PATH is not shell
# PATH - observed repeatedly as `hook error: /bin/sh: node: command not
# found` because nvm's node was not on it, and `find` can resolve to a
# different binary inside a hook than in an interactive shell (DESIGN.md,
# Component 3). Resolving the interpreter via `sys.executable`,
# `shutil.which("python3")`, or any Homebrew/pyenv path inherits that same
# problem.
INTERPRETER = "/usr/bin/python3"

# Anchored, so that it stays one tool even where a matcher is read as a pattern.
BASH_MATCHER = "^Bash$"

# Ship set, minimum required by the design: push, the `git push origin
# <branch>:main` merge fallback (contains "push" but not "merge", so it is
# covered by the git push condition below), PR merge, PR create, the
# label-add that triggers auto-deploy with no push or merge verb at all, the
# REST-API merge path, and release creation.
#
# `Bash(git push:*)` is PREFIX matching, so it does not cover
# `git -C <path> push` - the command starts "git -C", not "git push". Any
# worktree-based workflow uses that form constantly, and resume_gate.py
# itself shells out with `git -C`, so it needs its own condition.
#
# A `*` in the MIDDLE of a pattern is documented (https://code.claude.com/docs/en/permissions,
# "Wildcard patterns", read 2026-12-28), and so is `:*` at the end. No live session has
# been watched taking this exact pattern, and a pattern that matches nothing looks like one
# that matches nothing yet. test_ship_conditions_cover_git_dash_c_push pins only that it is EMITTED.
#
# Since 2026-12-21 resume_gate.py looks at the command again and lets every Bash command
# through that holds no `git push`. So the entries for `gh` below reach a program that says
# nothing: they protect nothing today. They stay until somebody decides whether the program
# should ask before a merge again; the README says which half works.
SHIP_CONDITIONS = [
    "Bash(git push:*)",
    "Bash(git -C * push:*)",
    "Bash(gh pr merge:*)",
    "Bash(gh pr create:*)",
    "Bash(gh pr edit:*)",
    "Bash(gh api:*)",
    "Bash(gh release create:*)",
]

# Tools that hand something to other people. KNOWN DEVIATION from DESIGN.md's Component 2,
# accepted: a Python installer cannot ask Claude Code which tools exist, so this list is kept
# by hand. Connectors are matched by the END of the tool's name, because the server in the
# middle is often a random id (mcp__<id>__create_draft). main() prints the list, and
# build_config() takes it as a parameter so that it stays testable.
#
# To add one: a tool of Claude Code itself goes into the first list, the last part of a
# connector's tool name into the second. Then run the installer again.
OWN_PUBLISH_TOOLS = ["Artifact", "ShareOnboardingGuide", "DesignSync"]
CONNECTOR_PUBLISH_TOOLS = [
    "publish_files", "publish_version", "edit_version", "create_from_type",                 # artifacts
    "create_draft", "update_draft", "send_message", "send_draft", "reply", "forward",       # mail
    "createConfluencePage", "updateConfluencePage", "notion-create-pages", "notion-update-page",
    "create_file",                                                                          # a shared drive
    "slack_send_message", "slack_schedule_message", "slack_create_canvas",
    "create_event", "update_event",                                                         # both invite people
]
# Servers whose tools stay on this computer although a name fits: sessions of the desktop
# app write to each other with mcp__ccd_session_mgmt__send_message all day.
LOCAL_SERVERS = ["ccd_", "claude-code-remote__"]


def publish_patterns(own=OWN_PUBLISH_TOOLS, connectors=CONNECTOR_PUBLISH_TOOLS, local=LOCAL_SERVERS):
    """The list for build_config(). It holds a character outside [A-Za-z0-9_ ,|-], so Claude Code
    reads the matcher as a JavaScript regular expression; build_config() anchors it."""
    return list(own) + ["mcp__(?!%s).+__(%s)" % ("|".join(local), "|".join(connectors))]


DEFAULT_PUBLISH_TOOLS = publish_patterns()


def _command(script_path, mode, condition=None):
    handler = {"type": "command", "command": "%s %s %s" % (INTERPRETER, shlex.quote(script_path), mode)}
    if condition is not None:
        # Handler-level, alongside "type" and "command". See the module
        # docstring for what happens when this lands next to "matcher".
        handler["if"] = condition
    return handler


def build_config(script_path, publish_tools):
    """Build the {"SessionStart": [...], "PreToolUse": [...]} hooks block.

    script_path: absolute path to resume_gate.py on disk.
    publish_tools: tool names or patterns (Bash excluded) to gate as publish
        paths, e.g. ["Artifact", "mcp__.+__createConfluencePage"].
        Pass [] to omit the non-Bash handler entirely.
    """
    pre_tool_use = [
        {"matcher": BASH_MATCHER, "hooks": [_command(script_path, "pre-tool-use", condition)]}
        for condition in SHIP_CONDITIONS
    ]
    if publish_tools:
        pre_tool_use.append({
            "matcher": "^(%s)$" % "|".join(publish_tools),
            "hooks": [_command(script_path, "pre-tool-use")],
        })
    return {
        "SessionStart": [
            {"matcher": "resume", "hooks": [_command(script_path, "session-start")]}
        ],
        "PreToolUse": pre_tool_use,
    }


# The one location this installer treats as stable. A whitelist, not a
# blacklist of bad paths: the failure it prevents is severe (every push on the
# machine blocked by a hook whose script no longer exists) and the set of
# disappearing paths is not enumerable - a plugin cache, a git worktree, a
# branch checkout that will be switched, /tmp, a mounted volume, a directory
# you will rename next month. Naming the one place that survives is honest;
# listing the places that do not is a guess.
STABLE_INSTALL_ROOT = "~/.claude/tools"

OVERRIDE_FLAG = "--allow-unstable-path"


def missing_script_reason(script_path):
    """Why `script_path` is not a usable hook target, or None if it is fine.

    Installing a path that does not exist is the same disaster as installing
    one that later stops existing, just arriving sooner: `/usr/bin/python3
    /gone/resume_gate.py` exits 2, and PreToolUse treats exit 2 as "block the
    call". The remedy this installer prints is a two-file `cp`; copy only one
    of them, or delete it later, and every push, merge, PR and publish on the
    machine fails with nothing naming the cause. Verified: a missing script
    really does exit 2, not 127.
    """
    if os.path.isfile(script_path):
        return None
    return (
        "resume-gate cannot install: %s does not exist.\n"
        "The hook config would store that path, and a PreToolUse hook whose script\n"
        "is missing exits 2 - which BLOCKS the tool call. Every push and merge on\n"
        "this machine would fail. Copy BOTH files, not just install.py:\n"
        "\n"
        "  cp resume_gate.py install.py %s/resume-gate/\n"
        % (script_path, STABLE_INSTALL_ROOT)
    )


def unstable_install_reason(script_path, home=None):
    """Why installing from `script_path` is unsafe, or None if it is fine.

    Pure and testable: main() calls it, the tests call it directly, and
    nothing in the test suite has to run main() to exercise the check.

    Both sides are realpath'd. main() resolves symlinks when it derives the
    script path (`Path(__file__).resolve()`), so comparing that against an
    unresolved `~` would refuse the CORRECT directory on any system where the
    home directory sits behind a symlink - and the refusal would tell the
    user to copy the files into the directory they are already standing in.
    """
    home = os.path.realpath(home if home is not None else os.path.expanduser("~"))
    stable = os.path.normpath(os.path.join(home, ".claude", "tools"))
    resolved = os.path.normpath(os.path.realpath(str(script_path)))
    if resolved == stable or resolved.startswith(stable + os.sep):
        return None
    return (
        "resume-gate would be installed from %s, which is not under %s.\n"
        "The hook config stores this absolute path. If it ever stops existing - a\n"
        "plugin upgrade replacing a versioned cache directory, a worktree removed, a\n"
        "branch switched - the hook exits 2, and for PreToolUse exit 2 BLOCKS the tool\n"
        "call. Every push and merge in every project on this machine would fail, with\n"
        "nothing in the error naming the cause.\n"
        "\n"
        "Copy it somewhere stable and install from there:\n"
        "\n"
        "  mkdir -p %s/resume-gate\n"
        "  cp resume_gate.py install.py %s/resume-gate/\n"
        "  cd %s/resume-gate && python3 install.py\n"
        "\n"
        "If you have a stable location of your own, re-run with %s."
        % (resolved, stable, STABLE_INSTALL_ROOT, STABLE_INSTALL_ROOT,
           STABLE_INSTALL_ROOT, OVERRIDE_FLAG)
    )


# --- the settings file ---------------------------------------------------------------------------
# read(), replace() and write() are the same as in the other two hooks' install.py. Each hook is
# installed as single files, so there is no shared module; tests/repo/test_hook_installers.py
# fails when one copy changes and the others do not.

PROGRAM = "resume_gate.py"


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
    """[(event, matcher group)] - and a clear stop if the file has another shape."""
    hooks = settings.get("hooks", {})
    if not isinstance(hooks, dict) or not all(
            isinstance(gs, list) and all(isinstance(g, dict) and isinstance(g.get("hooks", []), list) for g in gs)
            for gs in hooks.values()):
        sys.exit("refusing to touch these settings: `hooks` does not have the shape Claude Code documents")
    return [(event, g) for event, gs in hooks.items() for g in gs]


def remove(settings):
    """Take our handlers out one by one, and only what became empty by that. True if there was one.

    Until 2.13.0 a whole group went, and with it another hook that shared it.
    """
    found = False
    for event in sorted({event for event, g in groups(settings) if any(script_of(h) for h in g.get("hooks", []))}):
        found, kept = True, []
        for g in settings["hooks"][event]:
            inner = [h for h in g.get("hooks", []) if script_of(h) is None]
            if inner or not g.get("hooks"):
                kept.append(dict(g, hooks=inner) if inner else g)
        if kept:
            settings["hooks"][event] = kept
        else:
            del settings["hooks"][event]
    if found and not settings["hooks"]:
        del settings["hooks"]
    return found


def install(settings, config):
    """Put exactly the entries of `config` in; what happened, in a word or two."""
    ours = {}
    for event, g in groups(settings):
        if any(script_of(h) for h in g.get("hooks", [])):
            ours.setdefault(event, []).append(g)
    if ours == config:
        return "already installed, unchanged"
    remove(settings)
    for event, wanted in config.items():
        settings.setdefault("hooks", {}).setdefault(event, []).extend(copy.deepcopy(wanted))
    return "updated" if ours else "installed"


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
    path = pathlib.Path(os.path.realpath(path)) if follow else path
    path.parent.mkdir(parents=True, exist_ok=True)
    if mode is None:
        mode = path.stat().st_mode & 0o777 if path.exists() else 0o600
    fd, tmp = tempfile.mkstemp(prefix=".resume-gate-", dir=str(path.parent))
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


def _names(event, group, handler):
    """What an entry is for, whatever starts the program."""
    if event == "SessionStart":
        return "SessionStart"
    everything = "every Bash command" if "Bash" in str(group.get("matcher")) else "publishing tools"
    return handler.get("if") or everything


def check(settings, script):
    """(CURRENT, STALE, NOT INSTALLED or CANNOT COMPARE, notes). `script` is the program beside this file."""
    mine = [(event, g, h) for event, g in groups(settings) for h in g.get("hooks", []) if script_of(h)]
    if not mine:
        return "NOT INSTALLED", ["no entry in the settings"]
    wrong, notes, unsure = [], [], False
    for path in sorted({script_of(h) for _, _, h in mine if sure_of_path(h)}):
        if not os.path.isabs(path) and not path.startswith(("~", "$HOME", "${HOME}")):
            unsure = True                   # after a `cd`, or behind a variable that only Claude Code sets
            notes.append("cannot follow this path from here: %s. Look yourself whether the program is there" % path)
        elif not os.path.isfile(path):
            wrong.append("the program is missing: %s. Claude Code then blocks every call that these entries match" % path)
        elif os.path.exists(script) and os.path.samefile(path, script):
            unsure = True
            notes.append("this installer lies beside the installed program, so the two cannot be compared: "
                         "run --check from the plugin's own folder")
        elif not os.access(path, os.R_OK):
            wrong.append("the program cannot be read: %s. Claude Code then blocks every call that these entries match" % path)
        elif pathlib.Path(path).read_bytes() != pathlib.Path(script).read_bytes():
            wrong.append("the installed program differs from this one. It is older, or somebody changed it on this "
                         "machine, so compare before you replace it:")
            wrong.append("  diff %s %s" % (shlex.quote(path), shlex.quote(str(script))))
    have = {_names(*entry) for entry in mine}
    config = build_config("", DEFAULT_PUBLISH_TOOLS)
    want = [_names(event, g, h) for event, gs in config.items() for g in gs for h in g["hooks"]]
    missing = [name for name in want if name not in have]
    if missing:
        wrong.append("not in the settings as this installer writes them: %s. Taken out on purpose, written another way, "
                     "or an older installation" % ", ".join(missing))
    matcher = config["PreToolUse"][-1]["matcher"]
    if any(_names(e, g, h) == "publishing tools" and g.get("matcher") != matcher for e, g, h in mine):
        wrong.append("the list of publishing tools is not the one this installer writes")
    for event, g, h in mine:
        start, entry = event == "SessionStart", _names(event, g, h)
        mode, tool = ("session-start", "resume") if start else ("pre-tool-use", "Bash")
        if event not in config:
            wrong.append("%s: it stands under %s, where it does nothing" % (entry, event))
        elif (start or h.get("if")) and not reaches(g.get("matcher"), tool):
            wrong.append("%s: the matcher %r never lets it run" % (entry, g.get("matcher")))
        if plain(h) is None:
            unsure = True
            notes.append("%s: written another way than this installer does, so it cannot tell from here whether it runs" % entry)
        elif plain(h)[2][:1] != [mode]:                 # it reads its first word, and no other
            wrong.append("%s: the program is not started with %s" % (entry, mode))
        elif shutil.which(plain(h)[0]) is None and not isinstance(h.get("args"), list):
            wrong.append("%s: there is no %s to start it" % (entry, plain(h)[0]))
        if start and h.get("if"):
            wrong.append("%s: it has an `if`, and Claude Code never runs such an entry on this event" % entry)
        if isinstance(h.get("args"), list) and shutil.which(str(h.get("command"))) is None:
            wrong.append("%s: with `args`, `command` must be one program, and %r is none" % (entry, h.get("command")))
        if h.get("type") != "command" or h.get("async") or h.get("asyncRewake"):
            wrong.append("%s: it is not a plain command that Claude Code waits for, so it cannot ask" % entry)
    if any("if" in g for _, g, _ in mine):
        wrong.append("an `if` sits beside `matcher` instead of inside the handler, where nothing reads it")
    if len(mine) > len(have):
        wrong.append("an entry stands there more than once")
    starters = {" ".join(str(h.get("command")).split(script_of(h))[0].split()).rstrip(" '\"") for _, _, h in mine
                if script_of(h) in str(h.get("command"))} - {INTERPRETER}
    if starters:
        notes.append("started by %s, not by %s as this installer writes it" % (", ".join(sorted(starters)), INTERPRETER))
    if settings.get("disableAllHooks"):
        notes.append("WARNING: disableAllHooks is on, so no hook runs at all")
    return ("STALE" if wrong else "CANNOT COMPARE" if unsure else "CURRENT"), wrong + notes


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--settings", default=os.path.join(
        os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude"), "settings.json"))
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--uninstall", action="store_true")
    ap.add_argument(OVERRIDE_FLAG, action="store_true", dest="unstable")
    a = ap.parse_args(argv)
    script = str(pathlib.Path(__file__).resolve().parent / PROGRAM)
    path = pathlib.Path(os.path.expanduser(a.settings))
    settings, before = read(path)

    if a.check:
        state, notes = check(settings, script)
        print("%s  %s" % (state, path))
        for note in notes:
            print("  " + note)
        return 0

    if path.exists() and not os.access(str(path), os.W_OK):
        sys.exit("refusing to touch %s: it is read-only, and somebody may mean that" % path)
    if a.uninstall:
        out = [str(h.get("command")) for _, g in groups(settings) for h in g.get("hooks", []) if script_of(h)]
        gone = sorted({script_of(h) for _, g in groups(settings) for h in g.get("hooks", []) if script_of(h)})
        if remove(settings):
            write(path, settings, before)
            print("removed: %s" % path)
            print("\n".join("  " + command for command in dict.fromkeys(out)))
            print("the program itself stays: %s" % ", ".join(gone))
        else:
            print("was not installed: %s" % path)
        return 0

    # Existence first, and NOT overridable. --allow-unstable-path is a
    # judgement call about where a file lives; a missing file is not a
    # judgement call, and installing one can only ever block the machine.
    missing = missing_script_reason(script)
    if missing:
        sys.stderr.write(missing + "\n")
        return 1

    reason = unstable_install_reason(script)
    if reason and not a.unstable:
        sys.stderr.write(reason + "\n")
        return 1
    if reason:
        print("resume-gate: %s given; installing from an unstable path anyway."
              % OVERRIDE_FLAG)

    print("resume-gate asks before these publishing tools (the lists are in install.py;")
    print("run it again after you have changed one):")
    print("  %s" % ", ".join(OWN_PUBLISH_TOOLS))
    print("  any connector's %s" % ", ".join(CONNECTOR_PUBLISH_TOOLS))

    state, notes = check(settings, script)
    if state == "STALE":
        print("replacing entries that differ from the ones written here:")
        print("\n".join("  " + note for note in notes))
    old = [h for _, g in groups(settings) for h in g.get("hooks", []) if script_of(h)]
    config = build_config(script, DEFAULT_PUBLISH_TOOLS)
    what = install(settings, config)
    new = [h for gs in config.values() for g in gs for h in g["hooks"]]
    gone = [h for h in old if h not in new]
    if not what.startswith("already"):
        write(path, settings, before)
    print("%s: %s" % (what, path))
    if gone:
        print("replaced these entries, whole. If one also started something else or had an `if`, put that back "
              "as an entry of its own:")
        print("\n".join("  " + json.dumps(h, ensure_ascii=False) for h in gone))
    # Read it back, do not trust the write. The program was just checked to lie beside this file.
    state, notes = check(read(path)[0], script)
    undo = "python3 %s --uninstall" % shlex.quote(str(pathlib.Path(__file__).resolve()))
    print("to undo: " + undo + (" --settings " + shlex.quote(os.path.abspath(str(path))) if a.settings != ap.get_default("settings") else ""))
    if state == "STALE":
        print("\n".join([state] + ["  " + note for note in notes]))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
