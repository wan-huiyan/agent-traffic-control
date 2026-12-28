#!/usr/bin/env python3
"""save-a-copy — keep a copy of unsaved edits before a git command wipes them.

A PreToolUse hook on Bash, and the program that brings a copy back:

    save_a_copy.py                                   the hook: reads its input on stdin
    save_a_copy.py restore FOLDER REF [FILE ...]     put the files of a copy back
    save_a_copy.py restore FOLDER REF --to NEWDIR    write them somewhere else instead

It exists because a helper that runs `git checkout -- file` to "compare with HEAD"
throws away edits nobody committed, and that helper never saw the page that says not to.

WHAT IT DOES

  the command cannot wipe unsaved edits       -> says nothing, exit 0
  it can, and there is nothing to lose        -> says nothing, exit 0
  it can, and the edits were copied           -> says so, with the command that restores them
  it can, and something was NOT copied        -> says NOT SAVED and why, and asks the person

THINGS THAT ARE EASY TO GET WRONG

1. It never answers "allow". That answer would skip the person's own permission
   question. With a copy made it gives no decision at all, only a line of context.

2. It never exits 2, the code that blocks. An error of its own must not stop work,
   and must not claim a copy. So a ref is read back before it is named.

3. A hook that runs out of time is discarded and the command runs, without a word.
   So this one has its own, shorter limit (SECONDS), and uses what is left to say so.

4. It runs before the person has answered anything, so it must not run programs that
   the repository's config names. `git status` runs `filter.<name>.clean`, and since
   2.54 git runs `hook.<name>.command` even when core.hooksPath points nowhere. Both
   were seen in scratch repositories. Each is switched off by name in _open().

5. Files are stored byte for byte, not through git's filters. That is the content that
   is about to vanish, and it needs no filter program. It would also put the plain text
   of a file that git-crypt or a relative encrypts into git, so those are left out.

6. leg-guard, whose shell reader this one grew from, errs quiet. This one errs the
   other way: a copy too many costs little, a missed one loses work. What it cannot
   read, it treats as able to wipe the current folder.

7. What it reads wrongly it does not know. So safety_net() keeps the edits and new files of the
   current folder unless the reader had both looked at, in silence. Tests of the reader must
   switch that off, or it hides their faults.

The README says what it cannot see, how to list and delete copies, and what it costs.
"""
from __future__ import annotations

import json
import os
import re
import sys

NAMESPACE = "refs/save-a-copy/"
WHO = "save-a-copy@invalid"         # marks a copy as this hook's own; nobody's address
KEEP_DAYS = 14
MAX_CHARS = 1000000                 # a longer command is not read, only searched
MAX_DEPTH = 40
MAX_FOLDERS = 64                    # that one `cd` after another can leave open


def _number(name, default, top):
    try:
        return max(0.0, min(float(os.environ.get(name, "")), top))
    except ValueError:
        return default


MAX_BYTES = int(_number("SAVE_A_COPY_MAX_MB", 100, 100000) * 1000000)
SECONDS = _number("SAVE_A_COPY_SECONDS", 20, 30)     # install.py gives the hook 40

NET_SECONDS = _number("SAVE_A_COPY_NET_SECONDS", 3, 5)      # 0 turns the safety net off
NET_BYTES = 10000000                # its copies are many and nobody is told: they must not fill the disk

# Nothing below is read unless a command holds one of these beside "git" or "gh".
_RISKY = re.compile(r"checkout|restore|reset|switch|stash|clean|worktree|read-tree|submodule"
                    r"|--ab|--sk|\b(?:rm|mv|apply)\b")
_GIT = re.compile(r"(?:\b|\\[a-z])g(?:it|h)\b")      # also in `printf 'ls\ngit ...'`

# All day long, and none of them changes a file of the folder it runs in: no safety net for exactly these.
_PLAIN = re.compile(r"git (?:(?:checkout -b|switch -c) [\w./][\w./-]*|stash list|worktree list(?: --porcelain)?"
                    r"|worktree add [\w./ -]+)", re.A)

# A filter with a name like these may encrypt. Its plain text must not go into git.
_ENCRYPTS = re.compile(r"crypt|cipher|secret|sops|vault|strongbox|gpg|\bage\b", re.I)
# Ignored files that a tool makes again. The same list as cleanup_plan.py, and two caches.
_REBUILT = re.compile(r"(^|/)(node_modules|__pycache__|\.DS_Store|\.pytest_cache|\.mypy_cache"
                      r"|\.ruff_cache|\.venv|venv)(/|$)|\.pyc$")

# ----------------------------------------------------------------------------
# Reading the command
# ----------------------------------------------------------------------------
_DOLLAR = "\ue000"      # a `$` that quotes made an ordinary character
_ANY = "\ue001"         # an argument that is only known when the command runs
_NEW = os.sep + "\ue002"  # the folder that `mktemp -d` will make; it lies in no repository
_FILLED_IN = "$\ue003"    # the `{}` of xargs and find
_TICK = "\ue004"        # a backtick that quotes made an ordinary character
_IN, _OUT = "in", "out"  # a subshell begins, ends

_ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\+?=")
_KEYWORDS = frozenset(("{", "}", "!", "if", "then", "elif", "else", "do", "while", "until"))
_SHELLS = frozenset(("bash", "sh", "zsh", "dash", "ksh"))
_WRAPPERS = frozenset((
    "time", "nohup", "exec", "command", "builtin", "noglob", "env", "nice", "caffeinate",
    "timeout", "gtimeout", "sudo", "doas", "stdbuf", "xargs", "parallel", "watch", "script",
    "setsid", "ionice", "flock", "find", "xcrun"))
_ARITH = re.compile(r"\(\([^()\n]*(?:\([^()\n]*\)[^()\n]*)*\)\)")
_CAT = re.compile(r"\$\(\s*cat\s*<<-?\s*[\\'\"]?(\w+)['\"]?[ \t]*\n(.*?)\n\t*\1\s*\)\s*", re.S)


class Unreadable(Exception):
    """The text is not something this reader can follow."""


_ESCAPE = re.compile(rb"\\(?:([0-7]{1,3})|x([0-9a-fA-F]{1,2})|u([0-9a-fA-F]{1,4})|U([0-9a-fA-F]{1,8})|(.))", re.S)
_ESCAPES = dict(zip(b"abeEfnrtv\\'\"?", b"\a\b\x1b\x1b\f\n\r\t\v\\'\"?"))


def _ansi(text):
    """What `$'text'` stands for. A control character (`\\cx`, `\\C-x`, `\\M-x`) is written
    differently in bash and zsh, so that is not read."""
    def one(m):
        octal, byte, short, long, letter = m.groups()
        if letter in (b"c", b"C", b"M"):
            raise Unreadable("a control character in $''")
        if letter:
            return bytes((_ESCAPES[ord(letter)],)) if ord(letter) in _ESCAPES else m.group()
        if octal or byte:
            return bytes((int(octal or byte, 8 if octal else 16) & 255,))
        return chr(min(int(short or long, 16), 0x10ffff)).encode("utf-8", "surrogatepass")
    return _ESCAPE.sub(one, text.encode("utf-8", "surrogatepass")).decode("utf-8", "surrogateescape")


class _Cmd(object):
    """One simple command: its words, the heredocs fed to it, and what follows it."""
    __slots__ = ("words", "docs", "after")

    def __init__(self):
        self.words, self.docs, self.after = [], [], ""


class _Parser(object):
    """Split shell text into simple commands in the order a shell runs them, with
    _IN and _OUT around each subshell, so that a `cd` counts only where it holds.

    Grown from leg-guard's reader: quoted text is one word, a heredoc's body is data
    unless it is fed to a shell, `$( )`, backticks and `<( )` are commands."""

    def __init__(self, text, out, depth=0):
        if depth > MAX_DEPTH:
            raise Unreadable("nested too deep")
        self.t, self.n, self.out, self.depth = text, len(text), out, depth
        self._cmd, self._word, self._in_word, self._skip = _Cmd(), [], False, ""

    def _take(self, s, quoted=False):
        self._word.append(s.replace("$", _DOLLAR).replace("`", _TICK) if quoted else s)
        self._in_word = True

    def _end_word(self):
        if self._in_word:
            if self._skip == "<<<":         # a here-string is what the command reads
                self._cmd.docs.append("".join(self._word))
            elif not self._skip:            # else a redirection target, not an argument
                self._cmd.words.append("".join(self._word))
            self._skip = ""
        del self._word[:]
        self._in_word = False

    def _end_cmd(self, after=""):
        self._end_word()
        self._skip = ""
        if self._cmd.words or self.out[-1:] == [_OUT]:      # `( ... ) && cd x` hangs on the `( )`
            self._cmd.after = after
            self.out.append(self._cmd)
        self._cmd = _Cmd()

    def _subst(self, i):
        self.out.append(_IN)
        end = _Parser(self.t, self.out, self.depth + 1).parse(i, stop=True) + 1
        self.out.append(_OUT)
        return end

    def _arith_end(self, i):
        """The index past a `$(( ))`, or None for `$((cmd) ...)`, a subshell in a `$( )`."""
        depth, j = 0, i + 1
        while j < self.n:
            depth += {"(": 1, ")": -1}.get(self.t[j], 0)
            j += 1
            if depth == 1 and self.t[j - 1] == ")":
                return j + 1 if self.t.startswith(")", j) else None
        raise Unreadable("unterminated $((")

    def _backticks(self, i):
        j = i + 1
        while j < self.n and self.t[j] != "`":
            j += 2 if self.t[j] == "\\" else 1
        if j >= self.n:
            raise Unreadable("unterminated backtick")
        self.out.append(_IN)
        _Parser(self.t[i + 1:j], self.out, self.depth + 1).parse(0)
        self.out.append(_OUT)
        return j + 1

    def _expansion(self, i):
        """The index past a `$( )`, `$(( ))` or backtick text at `i`, or None."""
        t = self.t
        if t.startswith("$(", i):
            return t.startswith("((", i + 1) and self._arith_end(i) or self._subst(i + 2)
        return self._backticks(i) if t[i] == "`" else None

    def quoted(self, i, closer):
        """Read double-quoted text from `i` to `closer` (None: a heredoc body, to the end)."""
        t, n, buf = self.t, self.n, []
        while i < n:
            c = t[i]
            if c == closer:
                return i + 1, "".join(buf)
            if c == "\\" and i + 1 < n:
                buf.append({"$": _DOLLAR, "\n": "", '"': '"', "\\": "\\", "`": _TICK}
                           .get(t[i + 1], "\\" + t[i + 1]))
                i += 2
                continue
            j = self._expansion(i) or i + 1
            buf.append(t[i:j])
            i = j
        if closer is not None:
            raise Unreadable("unterminated double quote")
        return i, "".join(buf)

    def _delimiter(self, i):
        t, n = self.t, self.n
        while i < n and t[i] in " \t\r":
            i += 1
        buf, quoted = [], False
        while i < n and t[i] not in " \t\r\n;&|<>()":
            c = t[i]
            if c == "$" and t[i + 1:i + 2] in ("'", '"'):
                i += 1                      # <<$'E' ends at E
            elif c in "'\"":
                j = t.find(c, i + 1)
                if j < 0:
                    raise Unreadable("unterminated quote in a heredoc delimiter")
                buf.append(t[i + 1:j])
                quoted, i = True, j + 1
            elif c == "\\" and i + 1 < n:
                buf.append(t[i + 1])
                quoted, i = True, i + 2
            else:
                buf.append(c)
                i += 1
        return "".join(buf), quoted, i

    def _heredocs(self, i, pending):
        t, n = self.t, self.n
        for cmd, delim, tabs, quoted in pending:
            lines = []
            while i < n:                    # an unterminated body runs to the end
                j = t.find("\n", i)
                line = (t[i:] if j < 0 else t[i:j]).rstrip("\r")
                i = n if j < 0 else j + 1
                if (line.lstrip("\t") if tabs else line) == delim:
                    break
                lines.append(line)
            body = "\n".join(lines)
            cmd.docs.append(body)
            if not quoted:                  # an unquoted body still runs $( ) and ``
                _Parser(body, self.out, self.depth + 1).quoted(0, None)
        return i

    def parse(self, i=0, stop=False):
        """Read commands from `i`. With stop=True, return the index of the `)` that
        closes the enclosing substitution."""
        t, n = self.t, self.n
        pending, parens = [], 0
        while i < n:
            c = t[i]
            if c == "\\":
                if i + 1 < n and t[i + 1] != "\n":
                    self._take(t[i + 1], quoted=True)
                i += 2                                  # `\<newline>` joins lines
            elif c == "'" or t.startswith("$'", i):
                j = i = i + (1 if c == "'" else 2)
                while j < n and t[j] != "'":
                    j += 2 if c == "$" and t[j] == "\\" else 1
                if j >= n:
                    raise Unreadable("unterminated single quote")
                self._take(_ansi(t[i:j]) if c == "$" else t[i:j], quoted=True)
                i = j + 1
            elif c == '"' or t.startswith('$"', i):     # $"..." is a text to translate
                i, s = self.quoted(i + (1 if c == '"' else 2), '"')
                self._take(s)
            elif c in "$`" and (c == "`" or t.startswith("$(", i)):
                j = self._expansion(i)
                self._take(t[i:j])
                i = j
            elif c in "<>" and t.startswith("(", i + 1):  # <( ) and >( )
                j = self._subst(i + 2)
                self._take(t[i:j])
                i = j
            elif c == "#" and not self._in_word:        # a comment, to end of line
                j = t.find("\n", i)
                i = n if j < 0 else j
            elif c in " \t\r":
                self._end_word()
                i += 1
            elif c == "\n":
                self._end_cmd()
                i = self._heredocs(i + 1, pending)
                pending = []
            elif t.startswith("&>", i):                 # &> and &>> redirect
                self._end_word()
                i += 3 if t.startswith("&>>", i) else 2
                self._skip = ">"
            elif c in ";&|":
                two = t[i:i + 2] in ("&&", "||", "|&", ";;")
                self._end_cmd(t[i:i + 2] if two else c)
                i += 2 if two else 1
            elif c == "(":
                if _ASSIGNMENT.fullmatch("".join(self._word)):
                    self._take("$()")                   # F=(a b): what $F is, only the shell knows
                self._end_cmd()
                self.out.append(_IN)
                m = _ARITH.match(t, i)
                if m:                                   # (( n = 1 << 2 )): that << is no heredoc
                    _Parser(m.group(), self.out, self.depth + 1).quoted(0, None)
                    self.out.append(_OUT)
                    i = m.end()
                else:
                    parens += 1
                    i += 1
            elif c == ")":
                self._end_cmd()
                if parens:
                    self.out.append(_OUT)
                    parens -= 1
                elif stop:
                    return i
                i += 1
            elif c in "<>":
                if self._in_word and "".join(self._word).isdigit():
                    del self._word[:]                   # the `2` of `2>`
                    self._in_word = False
                else:
                    self._end_word()
                if t.startswith("<<<", i):
                    self._skip = "<<<"
                    i += 3
                elif t.startswith("<<", i):
                    tabs = t.startswith("<<-", i)
                    delim, quoted, i = self._delimiter(i + (3 if tabs else 2))
                    pending.append((self._cmd, delim, tabs, quoted))
                else:
                    i += 2 if t.startswith((">>", ">|", ">&", "<&", "<>"), i) else 1
                    self._skip = ">"
            else:
                self._take(c)
                i += 1
        self._end_cmd()
        if stop:
            raise Unreadable("unterminated $(")
        self.out.extend([_OUT] * parens)
        return i


class _Shell(object):
    """What is known at one point of the command: the folders it may be in (a list, because
    a loop or a failed `cd` leaves several), the variables, and an unknown folder's text."""

    def __init__(self, dirs):
        self.dirs, self.back, self.after_chain = dirs, dirs, None
        # {name: values it can have}; None among them stands for one that only the shell knows
        self.vars, self.env, self.unknown = {"OLDPWD": [None]}, {}, ""
        self.unsure = []                    # what expand() met of those

    def copy(self):
        new = _Shell(self.dirs)
        new.__dict__.update(self.__dict__)
        new.vars, new.env, new.after_chain = dict(self.vars), dict(self.env), None
        return new

    def state(self):
        return list(self.dirs), dict(self.vars), dict(self.env), self.unknown

    def go_back(self, state):
        self.dirs, self.unknown = list(state[0]), state[3]
        self.vars, self.env = dict(state[1]), dict(state[2])

    def merge(self, state):
        """What a condition decides is not known here: from now on both states count."""
        dirs, values, env, unknown = state
        self.go_to(self.dirs + dirs, self.unknown or unknown)
        for name, v in values.items():
            self.vars[name] = list(dict.fromkeys(self.vars.get(name, []) + v))
        for name in set(env) | set(self.env):           # "": not set at all
            self.env[name] = list(dict.fromkeys(self.env.get(name, [""]) + env.get(name, [""])))

    def go_to(self, dirs, unknown):
        self.dirs, self.unknown = list(dict.fromkeys(dirs)), unknown
        if len(self.dirs) > MAX_FOLDERS:
            del self.dirs[MAX_FOLDERS:]
            self.unknown = "one of more than %d" % MAX_FOLDERS


_VAR = re.compile(r"\$(?:(\w+)|\{(\w+)(?::?[-=]([^{}]*))?\})")
_ASKS_WHERE = re.compile(r"^(?:\$\(|`)\s*(?:pwd(?: -[LP])?|git (?:-C (\S+) )?rev-parse --show-toplevel)"
                         r"(?: 2>/dev/null)?\s*(?:\)|`)")
_NEW_FOLDER = re.compile(r"^(?:\$\(|`)\s*mktemp\b[^)`]*\s(?:-\w*d|--directory)\b[^)`]*(?:\)|`)")


def expand(word, sh):
    """The values a word can have, or None if only the shell will know."""
    todo, done = [word], []
    while todo:
        if len(todo) + len(done) > 32:
            return None
        w = todo.pop(0)
        if len(w) > MAX_CHARS // 10:        # A=$A$A, again and again
            return None
        m = _ASKS_WHERE.match(w)
        if m:
            at = expand(m.group(1).strip("\"'"), sh) if m.group(1) else sh.dirs
            if at is None:
                return None
            todo += [d.replace("$", _DOLLAR) + w[m.end():] for d in at]
            continue
        m = _NEW_FOLDER.match(w)
        if m:
            todo.append(_NEW + w[m.end():])
            continue
        m = _VAR.search(w)
        if m:
            name = m.group(1) or m.group(2)
            if name in sh.vars:
                values = sh.vars[name]
            elif name == "PWD":
                values = sh.dirs
            elif name in os.environ:
                values = [os.environ[name]]
            else:
                values = None if m.group(3) is None else [m.group(3)]
            if values is None or values == [None]:
                return None
            if not values:
                return []
            if None in values:
                sh.unsure.append(w)
                values = [v for v in values if v is not None]
            todo += [w[:m.start()] + v.replace("$", _DOLLAR) + w[m.end():] for v in values]
            continue
        if "$" in w or "`" in w:
            return None
        done.append(w)
    return [w.replace(_DOLLAR, "$").replace(_TICK, "`") for w in done]


def _braces(word):
    """The words that `x{a,b}` or `x{1..3}` stands for. Too many: the word as it is."""
    found = [word]
    while len(found) <= 200 and len(word) < 10000:
        for k, w in enumerate(found):
            m = re.search(r"(?<!\$)\{(?:([^{}]*,[^{}]*)|(\d{1,4})\.\.(\d{1,4}))\}", w)
            if m:
                break
        else:
            return list(dict.fromkeys(found))
        ends = sorted(int(n) for n in m.group(2, 3) if n)
        parts = [str(n) for n in range(ends[0], ends[1] + 1)] if ends else m.group(1).split(",")
        found[k:k + 1] = [w[:m.start()] + p + w[m.end():] for p in parts]
    return [word]


def _prints(words):
    """What `echo` or `printf` with these words sends down a pipe, as far as a shell reads it."""
    if not words or words[0] not in ("echo", "printf"):
        return []
    args = words[1:]
    while args and re.match(r"-[neE]+$|--$", args[0]):
        args.pop(0)
    return [(" " if words[0] == "echo" else "\n").join(args).replace("\\n", "\n")]


def _folders(dirs, values):
    """The folders at `values`, seen from each of `dirs`. One that is not there yet is kept:
    the command may make it first, and it may lie inside a repository."""
    found = []
    for d in dirs:
        for v in values:
            p = os.path.join(d, os.path.expanduser(v))
            if not os.path.isdir(p) and re.search(r"[*?\[]", p):
                import glob
                found += [g for g in sorted(glob.glob(p))[:200] if os.path.isdir(g)]
            else:
                found.append(p if os.path.isdir(p) else os.path.normpath(p))
    return list(dict.fromkeys(found))


class Target(object):
    """One git command that can wipe something, in one folder.

    risk is a string of letters: t edits to tracked files, n new files, i ignored files,
    s staged content that is nowhere else, m all of it inside the submodules."""

    def __init__(self, folder, risk, label, place=None, **more):
        self.folder, self.risk, self.label, self.place = folder, risk, label, place or {}
        self.more = more


class Reader(object):
    """Finds the git commands in a shell command that can wipe unsaved edits."""

    def __init__(self, cwd, until=None):
        self.cwd, self.targets, self.unknown, self.left = cwd, [], [], 0
        self.until, self.unread = until, False      # when to stop reading; True if it did not get to the end
        self.before = ""                    # what joins this command to the last one
        self.nest = []                      # open `if`, `case`, `do` and `{`: what was known there
        self.piped = []                     # text that comes down a pipe
        self.traps = []
        self.added = []                     # (top, path) that `git add` got: wiped like a tracked file

    def read_all(self, text):
        self.left = 4 * len(text) + 200000
        try:
            if len(text) > MAX_CHARS:
                raise Unreadable("too long")
            sh = self.read(text, _Shell([self.cwd]))
            for t in list(self.traps):      # they run at the end, wherever that is
                self.read(self.plain(t, sh), sh.copy(), 1)
        except (Unreadable, RecursionError):
            # bash runs the lines before a syntax error, so "it would not run" is not safe
            self.unread = True
            self.targets.append(Target(self.cwd, "tn", "a git command in a text the hook cannot read"))
        return self.targets

    def in_time(self):
        import time
        if self.until is not None and time.monotonic() > self.until:
            raise Unreadable("no time left")

    def read(self, text, sh, depth=0):
        self.left -= len(text)              # `eval "$( )"` nested is read again at each level
        if depth > MAX_DEPTH or self.left < 0:
            raise Unreadable("nested too deep")
        events, outer, mine = [], [], (self.before, self.nest, self.piped)
        _Parser(text, events).parse(0)
        self.before, self.nest, self.piped = "", [], []
        for e in events:
            self.in_time()
            if e is _IN:
                outer.append((sh, self.before, self.nest, self.piped))
                sh = sh.copy()
                self.before, self.nest, self.piped = "", [], []
            elif e is _OUT:
                sh, self.before, self.nest, self.piped = outer.pop()
            else:
                if self.before == ";;" and e.words[:1] != ["esac"]:
                    self.block(";;", sh)
                was = self.state(sh) if self.before in ("&&", "||") else None
                if self.before == "&&" and sh.after_chain is None:
                    sh.after_chain = was    # `test && cd x; ...`: maybe it never went to x
                deep = len(self.nest)
                fed = e.docs or (self.piped if self.before in ("|", "|&") else [])
                sh = self.command(e.words, fed, e.after, sh, depth) or sh
                if self.before == "||" and len(self.nest) == deep:
                    sh.merge(was)
                if e.after != "&&" and sh.after_chain is not None:
                    sh.merge(sh.after_chain)
                    sh.after_chain = None
                self.before, self.piped = e.after, _prints(e.words) or fed
        self.before, self.nest, self.piped = mine
        return sh

    def state(self, sh):
        self.left -= len(sh.vars) + 1       # copied for each condition, so it counts as reading
        if self.left < 0:
            raise Unreadable("too long")
        return sh.state()

    def block(self, word, sh):
        """Follow `if`, `case`, loops and `{ }`: any branch may run, or none."""
        if word in ("if", "case", "do", "{"):
            self.nest.append((self.state(sh), [], sh.after_chain))
            sh.after_chain = None
        elif word in ("elif", "else", ";;") and self.nest:
            self.nest[-1][1].append(self.state(sh))
            sh.go_back(self.nest[-1][0])
        elif word in ("fi", "esac", "done", "}") and self.nest:
            start, ends, chain = self.nest.pop()
            for state in ends + [start]:
                sh.merge(state)
            sh.after_chain = chain

    def values(self, word, sh):
        """The values a word can have, with None for one that only the shell will know."""
        del sh.unsure[:]
        values = expand(word, sh)
        return [None] if values is None else values + [None] * bool(sh.unsure)

    def command(self, words, docs, after, sh, depth):
        words = list(words)
        while words and (words[0] in _KEYWORDS or words[0] == "function"):
            self.block(words[0], sh)
            del words[:2 if words[0] == "function" else 1]
        if words[:1] in (["fi"], ["done"], ["esac"], ["case"]):
            self.block(words[0], sh)
            return None
        if words[:1] == ["for"] and len(words) > 1:
            values = []
            for w in words[3:]:
                for v in self.values(w, sh):
                    if v is None or os.path.exists(os.path.join(sh.dirs[0], v)):
                        values.append(v)
                    else:                   # $LIST without quotes is several words
                        values += [b for x in (v.split() if "$" in w else [v]) for b in _braces(x)]
            sh.vars[words[1]] = list(dict.fromkeys(values)) or [None]
            return None
        env = {}
        while words and _ASSIGNMENT.match(words[0]):
            name, _, value = words.pop(0).partition("=")
            if name.endswith("+"):
                name = name[:-1]
                env[name] = [None if a is None or b is None else a + b
                             for a in sh.vars.get(name, [""]) for b in self.values(value, sh)][:32]
            else:
                env[name] = self.values(value, sh)
        if not words:
            sh.vars.update(env)
            return None
        if re.match(r"(?:\$\(|`)\s*(?:which|command -v|type -p)\s+git\b", words[0]):
            words[0] = "git"
        elif words[0].startswith("$"):      # G="git -C x"; $G checkout -- f. Empty or unknown, it can
            can_be = expand(words[0], sh) or [""]       # stand for `sudo`: then the rest is the command
            for v in can_be[1:]:
                self.command(v.split() + words[1:], docs, after, sh, depth)
            words[:1] = can_be[0].split()
            if not words:
                return None
        base, rest = os.path.basename(words[0]), words[1:]
        if base in ("cd", "pushd", "popd"):
            self.change_folder(base, rest, after, sh)
        elif base in ("export", "declare", "typeset", "local", "readonly"):
            for w in rest:
                if _ASSIGNMENT.match(w):
                    name, _, value = w.partition("=")
                    sh.vars[name] = self.values(value, sh)
                name = w.partition("=")[0]
                if name.startswith("GIT_") and base != "local":
                    sh.env[name] = sh.vars.get(name, [None])
        elif base == "read":
            for w in rest:
                sh.vars[w] = [None]
        elif base == "trap":                # trap 'git checkout -- f' EXIT
            text = [w for w in rest if w != "--"][:1]
            if text and text[0] != "-":
                self.traps += text
                self.read(self.plain(text[0], sh), sh.copy(), depth + 1)
        elif base == "eval":
            return self.read(self.plain(" ".join(rest), sh), sh, depth + 1)
        elif base in _SHELLS:
            script = _dash_c(rest)
            for text in ([script] if script is not None else docs if _reads_stdin(rest) else []):
                self.read(self.plain(text, sh), sh.copy(), depth + 1)
        elif base in _WRAPPERS:
            self.wrapper(base, rest, docs, after, sh, depth, env)
        elif base == "git":
            self.git(rest, env, sh, depth)
        elif base == "gh":
            shorts, longs, ops, _ = _options(rest, "Rb")
            if ops[:2] == ["pr", "checkout"] and ("f" in shorts or _has(longs, "--force")):
                self.add(sh, sh.dirs, "tn", "gh pr checkout --force", {})
        return None

    @staticmethod
    def plain(text, sh):
        """A script given as text: `$CMD` alone is looked up, `$(cat <<E ...)` is what `cat` prints,
        the rest is left to its own shell."""
        if _VAR.fullmatch(text):
            return "\n".join(expand(text, sh) or [])
        text = text.replace(_DOLLAR, "$").replace(_TICK, "`")
        m = _CAT.fullmatch(text)
        return m.group(2) if m else text

    def change_folder(self, base, rest, after, sh):
        old, before = sh.dirs, sh.dirs + [None] * bool(sh.unknown)
        args = ["$OLDPWD" if w in ("-", "~-") else w for w in rest if not re.match(r"-[LPeqs@]+$|--$", w)]
        been = list(dict.fromkeys(old + sh.back))[:MAX_FOLDERS]
        if base == "popd" or (base == "pushd" and not args) or re.match(r"[-+]\d+$", "".join(args[:1])):
            sh.go_to(sh.back + old, sh.unknown)         # popd can go back further than one step
            sh.back, sh.vars["OLDPWD"] = been, before
            return
        del sh.unsure[:]
        values = expand(args[0], sh) if args else [os.path.expanduser("~")]
        sh.back, sh.vars["OLDPWD"] = been, before
        if values is None:
            sh.unknown = _text(args[0])
            return
        unknown = _text(sh.unsure[0]) if sh.unsure else "" if _absolute(args[:1], values) else sh.unknown
        new = _folders(old, values) or old
        for p in list(new):                 # `cd link/..` goes by the name, or with -P or `set -P` by the disk
            named = os.path.normpath(p)
            if os.path.isdir(named) and os.path.realpath(named) != os.path.realpath(p):
                new.append(named)
        if len(args) > 1 or self.by_cdpath(args[:1], values, new, sh):  # zsh: `cd OLD NEW` changes the path
            unknown, new = unknown or _text(" ".join([base] + args)), new + old
        if not any(os.path.isdir(p) or p.startswith(_NEW) for p in new):
            # `cd x && ...` with no x yet: either the command makes x first, or the chain ends
            # here and whatever comes after it runs in the old folder.
            if after != "&&":
                new = new + old
            elif sh.after_chain is None:
                sh.after_chain = self.state(sh)
        if after in ("|", "&"):             # that `cd` was in a subshell of its own
            new = new + old
        sh.go_to(new, unknown)

    @staticmethod
    def by_cdpath(args, values, new, sh):
        """True if CDPATH can send this `cd` somewhere else than the folder of that name here."""
        lists = sh.vars.get("CDPATH", [os.environ.get("CDPATH", "")])
        if lists == [""] or not args or all(re.match(r"\.{0,2}(/|$)", v) for v in values):
            return False
        return not all(map(os.path.isdir, new)) or any(x is None or x.split(":")[0] not in ("", ".") for x in lists)

    def wrapper(self, base, rest, docs, after, sh, depth, env):
        if base == "find":                  # only what follows -exec is a command
            at = [k for k, w in enumerate(rest) if w in ("-exec", "-execdir", "-ok", "-okdir")]
            if at and rest[at[0]].endswith("dir"):      # each time in another folder
                sh = sh.copy()
                sh.unknown = "find " + rest[at[0]]
            rest = rest[at[0] + 1:] if at else []
        if base in ("xargs", "parallel", "find"):
            mark = [w[2:] or "".join(rest[k + 1:k + 2]) for k, w in enumerate(rest) if w.startswith("-I")] or ["{}"]
            rest = [w.replace(mark[0] or "{}", _FILLED_IN) for w in rest]
        if base == "env":                   # env -C FOLDER git ...
            for k, w in enumerate(rest):
                if w in ("-C", "--chdir") or w.startswith("--chdir="):
                    sh = sh.copy()
                    self.change_folder("cd", [w.partition("=")[2]] if "=" in w else rest[k + 1:k + 2], "", sh)
                    break
        if base in ("command", "builtin") and rest[:1] and rest[0] in ("cd", "pushd", "popd"):
            self.change_folder(rest[0], rest[1:], after, sh)
            return
        given = []
        for k, w in enumerate(rest):
            name = os.path.basename(w)
            if name in ("git", "gh", "eval") or name in _SHELLS or name in _WRAPPERS:
                more = [_ANY] if base in ("xargs", "parallel", "find") else []
                given += ["%s=%s" % (n, v[0]) for n, v in env.items() if v and v[0] is not None]
                self.command(given + rest[k:] + more, docs, after, sh, depth)
                return
            if _ASSIGNMENT.match(w):
                given.append(w)
            elif " " in w and _GIT.search(w):       # watch "git checkout ."
                self.read(self.plain(w, sh), sh.copy(), depth + 1)

    def git(self, args, env, sh, depth):
        dirs, unknown, i = sh.dirs, sh.unknown, 0
        place = {n: v for n, v in list(sh.env.items()) + list(env.items())
                 if n in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")}
        while i < len(args) and args[i].startswith("-"):
            a, eq, value = args[i].partition("=")
            i += 1
            if not eq and a in ("-C", "-c", "--git-dir", "--work-tree", "--namespace",
                                "--config-env", "--attr-source"):
                value, i = "".join(args[i:i + 1]), i + 1
            if a == "-C" and value:
                del sh.unsure[:]
                values = expand(value, sh)
                if values is None:
                    unknown = _text(value)
                else:
                    unknown = _text(sh.unsure[0]) if sh.unsure else "" if _absolute([value], values) else unknown
                    dirs = _folders(dirs, values)
            elif a in ("--git-dir", "--work-tree"):
                place["GIT_DIR" if a == "--git-dir" else "GIT_WORK_TREE"] = self.values(value, sh)
        places = [{}]                       # each combination the variables allow
        for n, values in place.items():
            if None in values:
                unknown = unknown or n
            known = [v for v in values if v is not None]
            places = [dict(p, **({n: v} if v else {})) for p in places for v in known or [""]][:16]
        words = []                          # for each argument: the word lists it can stand for
        for w in args[i:]:
            can_be = []
            for v in self.values(w, sh):
                parts = [_ANY] if v is None else v.split() if "$" in w else [v]
                if words and len(parts) > 1:    # one name with a space in it, or several words?
                    parts.insert(0, v)
                can_be.append([os.path.expanduser(b) if b.startswith("~/") else b for p in parts for b in _braces(p)])
            words.append(can_be)
        # The first two decide what the command does, so each of their values is looked at by itself.
        rest = [w for can_be in words[2:] for ws in can_be for w in ws]
        for first in (words[0] if words else []):
            for second in (words[1] if words[1:] else [[]]) or [[]]:
                for p in places:
                    self.git_command(first + second + rest, dirs, p, unknown, sh, depth)

    def git_command(self, words, dirs, place, unknown, sh, depth):
        self.in_time()
        if not words:
            return
        sub, rest = words[0], words[1:]
        if sub in ("add", "stage"):
            shorts, longs, ops, paths = _options(rest)
            names = ops + (paths or [])
            if shorts & set("un") or _has(longs, "--update", "--dry-run"):
                return                      # these take no new file
            if any(p == _ANY or re.search(r"[*?\[\\]|^:", p) for p in names) or not names:
                names = [None]              # the whole worktree
            for d in dirs:
                top = _top(d)
                self.added += [(top, top if p is None else os.path.normpath(os.path.join(os.path.realpath(d), p)))
                               for p in names]
            return
        if sub == "submodule" and "foreach" in rest:
            inner = Reader(self.cwd, self.until)
            inner.left = self.left
            text = [w for w in rest[rest.index("foreach") + 1:] if w not in ("--recursive", "--quiet", "-q")]
            inner.read(" ".join(text).replace(_ANY, ""), _Shell(dirs or [self.cwd]), depth + 1)
            for t in inner.targets[:1]:     # each `clean -x` in there with its own options
                self.add(sh, dirs, "m", "git submodule foreach " + t.label, place, unknown, inside=[
                    ("tnm", {} if "--recursive" in rest else {"inside": _INSIDE})] + [
                    ("i", x.more) for x in inner.targets if "i" in x.risk])
            return
        if sub == "worktree" and rest[:1] == ["remove"]:
            shorts, longs, ops, paths = _options(rest[1:])
            force = "f" in shorts or _has(longs, "--force")
            for name in ops + (paths or []):
                self.add(sh, dirs, "tni" if force else "i", "git worktree remove", place, unknown,
                         worktree=name)
            return
        for d in dirs:
            risk, label, more = risk_of(sub, rest, d)
            if risk:
                self.add(sh, [d], risk, label, place, unknown, **more)

    def add(self, sh, dirs, risk, label, place, unknown=None, **more):
        unknown = sh.unknown if unknown is None else unknown
        if unknown:
            self.unknown.append(unknown)
        for d in dirs:
            if d.startswith(_NEW):
                continue                    # nothing can be lost in it yet
            while not os.path.isdir(d):
                d = os.path.dirname(d)      # not there yet; it will be in the repository above it
            here = _top(d) if self.added and "t" in risk else None
            took = [p for top, p in self.added if top == here]
            if took:
                self.targets.append(Target(d, risk + "n" * ("n" not in risk), label, place,
                                           **dict(more, added=took, alone="n" not in risk)))
            else:
                self.targets.append(Target(d, risk, label, place, **more))


def _absolute(words, values):
    """True if these folders do not depend on the one before."""
    return all(os.path.isabs(os.path.expanduser(v)) for v in values) and not re.search(
        "(?i)pwd|show-toplevel", "".join(words))


# What a command that enters submodules can wipe in each: a list of (risk, details).
_INSIDE = [("tnm", {})]


def _dash_c(args):
    """The script of `bash -c SCRIPT` (or -lc, -ec, ...), else None."""
    k = 0
    while k < len(args) and args[k][:1] in "-+" and args[k]:
        a = args[k]
        if a.startswith("-") and not a.startswith("--") and "c" in a[1:]:
            return args[k + 1] if k + 1 < len(args) else None
        k += 2 if a in ("-o", "-O", "+o", "+O") else 1
    return None


def _reads_stdin(args):
    """True if a shell with these arguments reads its script from stdin."""
    k = 0
    while k < len(args) and args[k][:1] in "-+" and args[k]:
        if args[k].startswith("-") and not args[k].startswith("--") and "s" in args[k][1:]:
            return True
        k += 2 if args[k] in ("-o", "-O", "+o", "+O") else 1
    return k >= len(args)


def _options(args, valued=""):
    """(short letters, long options, operands, what follows `--` or None). A letter in
    `valued` takes the rest of its word, or the next word, as its value."""
    shorts, longs, ops, i = set(), [], [], 0
    while i < len(args):
        a = args[i]
        i += 1
        if a == "--":
            return shorts, longs, ops, args[i:]
        if a.startswith("--"):
            longs.append(a)
        elif a.startswith("-") and len(a) > 1:
            for j, c in enumerate(a[1:]):
                shorts.add(c)
                if c in valued:
                    i += 1 if j == len(a) - 2 else 0
                    break
        else:
            ops.append(a)
    return shorts, longs, ops, None


def _has(longs, *names):
    """git accepts any clear beginning of a long option: `--har` is `--hard`."""
    return any(n.startswith(x.split("=")[0]) for x in longs for n in names if len(x) > 2)


def _is_there(folder, name):
    p = os.path.join(folder, name)
    return os.path.lexists(p) or os.path.lexists(os.path.normpath(p))


def risk_of(sub, args, folder):
    """(what `git sub args` in `folder` can wipe, its name for the message, details). The
    harmless forms are the ones spelled out; whatever is unclear counts as able to wipe."""
    label, more = "git " + sub, {}
    if sub in ("checkout", "switch", "restore", "reset", "read-tree"):
        shorts, longs, ops, paths = _options(
            args, {"checkout": "bB", "switch": "cC", "restore": "s"}.get(sub, ""))
        force = "f" in shorts or _has(longs, "--force", "--discard-changes")
        # Another commit can hold a file where a new one lies now, and git deletes the new one.
        elsewhere = [o for o in ops if o not in ("HEAD", "@")]
        more["named"], more["paths"] = "".join(ops[:1]) or None, paths
        risk = ""
        if sub == "checkout":
            if force:
                risk, label = "tn" if elsewhere else "t", "git checkout --force"
            elif paths is not None or len(ops) > 1 or _has(longs, "--pathspec-from-file"):
                named = elsewhere and (paths is not None or not _is_there(folder, ops[0]))
                risk = "tn" if named else "t"
                if paths is None and not _has(longs, "--pathspec-from-file"):
                    more["paths"] = ops[1:] if named else ops
            elif shorts & set("pm23") or _has(longs, "--patch", "--merge", "--ours", "--theirs"):
                risk = "t"
            elif ops and not shorts & set("bBd") and not _has(longs, "--orphan", "--detach"):
                p = ops[0]                          # a branch, or a file?
                if p == _ANY or re.search(r"[*?\[:]|(?<!@)\{|^[~/]|/$|^\.\.?$", p) or _is_there(folder, p):
                    risk, more["paths"] = "t", ops
        elif sub == "switch":
            risk = "tn" if force else "t" if "m" in shorts or _has(longs, "--merge") else ""
        elif sub == "restore":
            if ("S" in shorts or _has(longs, "--staged")) and not (
                    "W" in shorts or _has(longs, "--worktree")):
                risk, label = "s", "git restore --staged"
            else:
                source = [b for a, b in zip(args, args[1:]) if re.match(r"-[A-Za-z]*s$|--so[a-z]*$", a)]
                source += [a.partition("=")[2] for a in args if re.match(r"--so[a-z]*=", a)]
                source += [a[2:] for a in args if re.match(r"-s.", a)]
                risk = "tn" if "s" in shorts or _has(longs, "--source") else "t"
                more["named"] = source[0] if len(source) == 1 else None
                more["paths"] = [o for o in ops if o not in source] + (paths or [])
        elif sub == "reset":
            hard = [n for n in ("--hard", "--merge", "--keep") if _has(longs, n)]
            if hard or _ANY in ops:
                risk, label = "tn" if elsewhere else "t", " ".join(["git reset"] + hard[:1])
            elif not _has(longs, "--soft"):
                risk = "s"
        else:
            risk, more["named"] = "tn" if "u" in shorts or _has(longs, "--reset") else "s", None
        if risk not in ("", "s"):
            more["submodules"] = _has(longs, "--recurse-submodules")
        return risk, label, more
    if sub == "stash":
        first = args[0] if args else "push"
        shorts, longs, ops, paths = _options(args, "m")
        more["paths"] = (ops[1:] + (paths or [])) if first == "push" else paths
        if first not in ("push", "save") and not first.startswith("-"):
            return "", label, more                  # list, show, apply, pop, drop, ...
        new = shorts & set("ua") or _has(longs, "--include-untracked", "--all")
        return ("tn" if new else "t"), label, more
    if sub == "clean":
        args = list(args)
        for k in range(len(args) - 2, -1, -1):      # `--exclude X` is `--exclude=X`
            if len(args[k]) > 2 and "--exclude".startswith(args[k]):
                args[k:k + 2] = ["--exclude=" + args[k + 1]]
        shorts, longs, ops, paths = _options(args, "e")
        if "n" in shorts or _has(longs, "--dry-run"):
            return "", label, more
        keep = [b for a, b in zip(args, args[1:]) if re.match(r"-\w*e$", a)]
        keep += [a.partition("=")[2] for a in args if a.startswith("--exclude=")]
        more = {"nested": sum(a.count("f") for a in args if re.match(r"-\w+$", a))
                + sum(_has([a], "--force") for a in args) > 1,
                "deep": bool("d" in shorts or ops or paths),    # with a path, git needs no -d
                "paths": ops + (paths or []),
                "keep": [] if "X" in shorts else keep}  # with -X a pattern names more to delete
        return ("" if "X" in shorts and "e" not in shorts and not keep else "n") + ("i" if shorts & set("xX") else ""), label, more
    shorts, longs, ops, paths = _options(args)
    force = "f" in shorts or _has(longs, "--force")
    more["named"] = None                            # which new files it can hit is not clear
    if sub in ("rm", "mv", "checkout-index"):
        if sub == "rm" and force and _has(longs, "--cached"):
            return "s", label, more
        if sub == "rm" and not _has(longs, "--cached") and os.path.lexists(os.path.join(_top(folder), ".gitmodules")):
            more["only"] = ops + (paths or [])      # a submodule goes with its ignored files
            more["inside"] = [("tnmi" if force else "mi", {"gone": "rm", "nested": True})]
            return "tm" if force else "m", label + " --force" * force, more
        if sub == "mv" and force and not ("n" in shorts or _has(longs, "--dry-run")):
            *names, to = (ops + (paths or [])) or [_ANY]        # into a folder, or onto one file
            if os.path.isdir(os.path.join(folder, to)) and _ANY not in names:
                more["onto"] = [os.path.join(to, os.path.basename(n.rstrip("/"))) for n in names]
            else:
                more["onto"] = [to]
        return {"rm": "t"}.get(sub, "tn") if force else "", label + " --force", more
    if sub == "apply":
        return "tn" if "R" in shorts or _has(longs, "--reverse") else "", label + " --reverse", more
    if sub in ("merge", "rebase", "cherry-pick", "revert", "am"):
        for n in ("--abort", "--skip"):             # both drop a half-finished resolution
            if _has(longs, n):
                return "t", label + " " + n, more
    if sub == "submodule" and ops[:1] == ["deinit"]:        # it empties the folder, ignored files too
        more["only"] = ops[1:] + (paths or [])
        more["inside"] = [("tnmi" if force else "mi", {"gone": "deinit", "nested": True})]
        return "m", "git submodule deinit" + " --force" * force, more
    if sub == "submodule" and force and ops[:1] == ["update"]:
        return "m", "git submodule update --force", more
    return "", label, more


# ----------------------------------------------------------------------------
# Making the copy
# ----------------------------------------------------------------------------
class OutOfTime(Exception):
    pass


class GitFailed(Exception):
    pass


class Copy(object):
    """What became of one folder's edits."""

    def __init__(self):
        self.ref = self.base = self.common = ""
        self.changed = self.new = 0
        self.again = False                  # an earlier copy holds exactly this
        self.lost, self.skipped = [], []    # (path, why, kind): can be wiped / cannot


_DROP = frozenset((
    "GIT_CONFIG_PARAMETERS", "GIT_EXTERNAL_DIFF", "GIT_LITERAL_PATHSPECS", "GIT_GLOB_PATHSPECS",
    "GIT_NOGLOB_PATHSPECS", "GIT_ICASE_PATHSPECS", "GIT_PREFIX", "GIT_ATTR_SOURCE", "GIT_QUARANTINE_PATH"))
_ADD = {"GIT_OPTIONAL_LOCKS": "0",          # `git status` must not write to somebody's index
        "GIT_NO_LAZY_FETCH": "1", "GIT_TERMINAL_PROMPT": "0", "GIT_NO_REPLACE_OBJECTS": "1", "LC_ALL": "C",
        "GIT_AUTHOR_NAME": "save-a-copy", "GIT_AUTHOR_EMAIL": WHO,
        "GIT_COMMITTER_NAME": "save-a-copy", "GIT_COMMITTER_EMAIL": WHO}
_CONFIG = [("core.fsmonitor", "false"), ("core.hooksPath", os.devnull), ("core.logAllRefUpdates", "false"),
           ("commit.gpgSign", "false"), ("i18n.commitEncoding", "UTF-8")]


class Repo(object):
    """git in one folder, with a time limit and without the programs its config names."""

    def __init__(self, folder, place=None, until=None):
        import time
        self.folder, self.until = folder, until if until is not None else time.monotonic() + SECONDS
        self.env = {k: v for k, v in os.environ.items() if k not in _DROP and not k.startswith("GIT_TRACE")}
        self.env.update(_ADD)
        self.env.update(place or {})
        self.config, self.place = {}, place or {}

    def set_config(self, pairs):
        n = int(self.env.get("GIT_CONFIG_COUNT") or 0)
        for k, v in pairs:
            self.env["GIT_CONFIG_KEY_%d" % n], self.env["GIT_CONFIG_VALUE_%d" % n] = k, v
            n += 1
        self.env["GIT_CONFIG_COUNT"] = str(n)

    def git(self, *args, **kw):
        """git's output as bytes. Raises OutOfTime or GitFailed."""
        import shutil
        import subprocess
        import time
        left = min(self.until - time.monotonic(), kw.get("limit", SECONDS))
        if left <= 0:
            raise OutOfTime()
        # An absolute program, -C instead of cwd, and close_fds=False: with these Python on a
        # Mac starts git without copying itself first, which is most of the cost of a call.
        p = subprocess.Popen([shutil.which("git") or "git", "-C", self.folder] + list(args),
                             env=dict(self.env, **kw.get("env", {})), close_fds=False,
                             stdin=subprocess.PIPE if "stdin" in kw else subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            out, err = p.communicate(kw.get("stdin"), timeout=left)
        except subprocess.TimeoutExpired:
            p.terminate()                   # git then removes its lock files; after a kill they stay
            try:
                p.wait(1)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
            raise OutOfTime()
        if p.returncode != 0:
            said = [x for x in err.decode("utf-8", "replace").splitlines() if x.strip()]
            if p.returncode == kw.get("none"):      # its way to say "nothing found"
                return b""
            raise GitFailed("git %s said: %s" % (args[0], (said or ["nothing"])[0][:200]))
        return out

    def open(self, filters=False):
        """False if git itself cannot work here: then its command wipes nothing either."""
        for n in ("GIT_DIR", "GIT_WORK_TREE"):
            if self.env.get(n):
                self.env[n] = os.path.normpath(os.path.join(self.folder, self.env[n]))
        if os.path.isdir(self.env.get("GIT_WORK_TREE", "")):
            self.folder = self.env["GIT_WORK_TREE"]     # git goes there itself, also from outside it
        ask = ["rev-parse", "--path-format=absolute", "--is-inside-work-tree", "--show-toplevel",
               "--absolute-git-dir", "--git-common-dir"]
        try:
            said = self.git(*ask).split(b"\n")
        except GitFailed:
            return False
        if said[0] != b"true":
            if said[0].startswith(b"--"):
                raise GitFailed("this git is older than 2.31")
            return False
        if len(said) != 5:                  # a folder with a newline in its name
            said = [b""] + [self.git("rev-parse", ask[1], a)[:-1] for a in ask[3:]]
        self.top, self.gitdir, self.common = [os.fsdecode(x) for x in said[1:4]]
        self.set_config(_CONFIG)
        off = []
        for item in self.git("config", "--list", "-z").split(b"\0"):
            key, _, value = os.fsdecode(item).partition("\n")
            self.config[key] = value
            kind, _, name = key.rpartition(".")[0].partition(".")
            if kind == "hook" and name:
                off += [("hook.%s.enabled" % name, "false"), ("hook.%s.event" % name, "")]
            elif kind == "filter" and name and not filters:
                off += [("filter.%s.%s" % (name, x), "") for x in ("clean", "smudge", "process")]
                off += [("filter.%s.required" % name, "false")]
        self.set_config(list(dict.fromkeys(off)))
        self.zero = "0" * (64 if self.config.get("extensions.objectformat") == "sha256" else 40)
        self.folder_name = self._folder_name()
        # From here on at the top: `git ls-files` and `check-attr` count from the current folder.
        self.folder = self.top
        if "GIT_DIR" in self.env or "GIT_WORK_TREE" in self.env:
            self.env["GIT_DIR"], self.env["GIT_WORK_TREE"] = self.gitdir, self.top
        return True

    def within(self, folder):
        """The folder that names in a command count from: `folder`, or the top if it is outside."""
        folder, top = os.path.realpath(folder), os.path.realpath(self.top)
        return folder if (folder + "/").startswith(top.rstrip("/") + "/") else top

    def _folder_name(self):
        """The part of the ref that names the worktree. All worktrees share one set of refs."""
        if os.path.realpath(self.gitdir) == os.path.realpath(self.common):
            return "main-folder"
        name = os.path.basename(self.gitdir)
        clean = re.sub(r"[^A-Za-z0-9_-]", "-", name)
        if clean != name:
            import hashlib
            clean += "-" + hashlib.sha256(os.fsencode(name)).hexdigest()[:6]
        return "worktree-" + clean

    def status(self):
        """(HEAD or "", tracked changes, new files, True if new files were not listed)."""
        import time
        ask = ["status", "--porcelain=v2", "--branch", "-z", "--no-ahead-behind", "--no-renames",
               "--ignore-submodules=dirty"]
        cut = False
        try:                                # new files can be a million; tracked edits come first
            out = self.git(*ask + ["--untracked-files=all"], limit=(self.until - time.monotonic()) * 0.4)
        except OutOfTime:
            out, cut = self.git(*ask + ["--untracked-files=no"]), True
        head, tracked, new = "", [], []
        for line in out.split(b"\0"):
            kind = line[:2]
            if line.startswith(b"# branch.oid "):
                head = "" if b"initial" in line else line.split()[2].decode()
            elif kind == b"? ":
                new.append(line[2:])
            elif kind in (b"1 ", b"u "):
                f = line.split(b" ", 10 if kind == b"u " else 8)
                tracked.append(Edit(f[-1], f[1].decode(), f[6 if kind == b"u " else 5].decode(),
                                    kind == b"u ", f[2][:1] == b"S"))
        return head, tracked, new, cut

    def hidden(self):
        """Tracked files whose edits `git status` does not show: skip-worktree, assume-unchanged."""
        found = {}
        for line in self.git("ls-files", "-v", "-s", "-z").split(b"\0"):
            if line[:1].islower() or line[:1] == b"S":
                info, _, path = line.partition(b"\t")
                full = os.path.join(os.fsencode(self.top), path)
                if os.path.lexists(full):
                    found[path] = info.split()[1:3]
        return found


def hidden_edits(repo):
    """The files with edits that `git status` does not show."""
    import tempfile
    listed = repo.hidden()
    if not listed:
        return set()
    with tempfile.TemporaryDirectory(prefix="save-a-copy-") as scratch:
        now = store(repo, listed, scratch, write=False)
    return {p for p, (mode, oid) in now.items() if [mode.encode(), oid.encode()] != listed[p]}


class Edit(object):
    """A tracked file that differs from HEAD, in the index (x) or on disk (y)."""

    def __init__(self, path, xy, mode, conflict=False, submodule=False):
        self.path, self.x, self.y, self.mode = path, xy[0], xy[1], mode
        self.conflict, self.submodule = conflict, submodule


def _quote(path):
    """A path as git reads it in a list with one path to a line."""
    return b'"' + b"".join(b"\\%03o" % c if c < 32 or c in b'"\\' or c > 126 else bytes((c,))
                           for c in path) + b'"\n'


def store(repo, paths, scratch, write=True, limit=SECONDS):
    """{path: (mode, object id)} of what is on disk now, byte for byte. Whatever is no
    longer a file or a link is left out."""
    import stat
    listed, names = [], []
    for path in paths:
        full = os.path.join(os.fsencode(repo.top), path)
        try:
            mode = os.lstat(full).st_mode
            if stat.S_ISLNK(mode):          # the link itself, never what it points to
                text = os.path.join(os.fsencode(scratch), b"link%d" % len(listed))
                with open(text, "wb") as f:
                    f.write(os.readlink(full))
                full, kind = text, "120000"
            elif stat.S_ISREG(mode):
                kind = "100755" if mode & 0o100 else "100644"
            else:
                continue
        except OSError:
            continue
        listed.append((path, kind))
        names.append(_quote(full))
    if not listed:
        return {}
    args = ["hash-object", "--no-filters", "--stdin-paths"] + (["-w"] if write else [])
    ids = repo.git(*args, stdin=b"".join(names), limit=limit).decode().split()
    if len(ids) != len(listed):
        raise GitFailed("git hash-object answered for %d of %d files" % (len(ids), len(listed)))
    return {path: (kind, oid) for (path, kind), oid in zip(listed, ids)}


def save(repo, risk, label, more):
    """Copy what `risk` says can be wiped. None if there is nothing to lose."""
    import shutil
    import tempfile
    import time
    head, tracked, new, cut = repo.status()
    copy = Copy()
    copy.base, copy.common = head, repo.common
    hidden = hidden_edits(repo)
    tracked = [e for e in tracked if not (e.submodule and e.x == ".")]
    gone = {e.path for e in tracked if "D" in (e.x, e.y) or "T" in (e.x, e.y)}
    # A new file where a tracked one was, or in a folder where a tracked file was, goes too.
    blocked = {b"/".join(p.split(b"/")[:k]) for p in gone for k in range(1, p.count(b"/") + 1)}
    in_the_way = {p for p in new if p in gone or p in blocked
                  or any(b"/".join(p.split(b"/")[:k]) in gone for k in range(1, p.count(b"/") + 1))}
    if "n" not in risk:
        new = [p for p in new if p in in_the_way]
    if risk == "s" and not any(e.conflict or (e.x != "." and e.y != ".") for e in tracked):
        return None                         # what is staged is also on disk, or committed
    tracked += [Edit(p, ".M", "100644") for p in sorted(hidden - {e.path for e in tracked})]
    scratch = tempfile.mkdtemp(prefix="save-a-copy-")
    try:
        at_risk_t, at_risk_n = bool(set("ts") & set(risk)), "n" in risk
        if not (tracked and at_risk_t) and not (new and (at_risk_n or in_the_way)) and not (cut and at_risk_n):
            return None
        files = {e.path: (e.mode, None) for e in tracked}
        todo = _choose(repo, [e.path for e in tracked if e.mode != "000000" and not e.submodule],
                       new, at_risk_t, at_risk_n, in_the_way, more, copy)
        if cut:
            _leave(copy, b"new files", "listing them took too long", at_risk_n, "any")
        have = store(repo, [p for p, is_new in todo if not is_new], scratch)
        try:
            # The net leaves time to record the edits alone if a large new file takes too long.
            limit = (repo.until - time.monotonic()) * 0.6 if more.get("net") else SECONDS
            have.update(store(repo, [p for p, is_new in todo if is_new], scratch, limit=limit))
        except OutOfTime:
            if at_risk_n and not more.get("net") or not have:
                raise
            _leave(copy, b"new files", "copying them took too long", False, "any")
        fresh = {p for p, is_new in todo if is_new}
        copy.changed = sum(1 for e in tracked if e.path in have or e.mode == "000000" or e.submodule)
        copy.new = len(fresh & set(have))
        if not copy.changed and not copy.new:
            return copy
        _record(repo, copy, tracked, have, scratch, label)
        return copy
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def _leave(copy, path, why, at_risk, kind):
    (copy.lost if at_risk else copy.skipped).append((path, why, kind))


def touches(repo, target, paths, full):
    """False if none of the names in the command can mean `full`, a path without links."""
    if any(p == _ANY or re.search(r"[*?\[\\]|^:", p) for p in paths):
        return True
    spots = [os.path.normpath(os.path.join(repo.within(target.folder), p)) + "/" for p in paths]
    return any((full + "/").startswith(s) or s.startswith(full + "/") for s in spots)


def reaches(repo, target, path, kind):
    """False only if it is clear that this one command leaves `path` alone. Asked just for
    what could not be copied: a large data file must not raise a question at every reset."""
    more, top = target.more, os.path.realpath(repo.top)
    name = os.fsdecode(path)
    full, base = os.path.join(top, name.rstrip("/")), repo.within(target.folder)
    if kind == "any" or "worktree" in more:
        return True
    if not set(target.risk) & (set("n") if kind == "new" else set("ts") if kind == "edit" else set("nts")):
        return False
    paths = more.get("paths") or ([base] if target.label == "git clean" else [])
    if paths and not touches(repo, target, paths, full):
        return False
    parents = ["/".join(name.split("/")[:k]) for k in range(1, name.rstrip("/").count("/") + 1)]
    if kind != "new":
        return True
    if more.get("added"):                   # `git add` took it before, or this command alone cannot
        if any((full + "/").startswith(p.rstrip("/") + "/") for p in more["added"]):
            return True
        if more["alone"]:
            return False
    try:
        if target.label == "git clean" and not more.get("deep") and parents:
            return all(repo.git("ls-files", "-z", "--", ":(literal)" + p) for p in parents)
        if more.get("named"):               # only what that commit holds can push a new file away
            for row in repo.git("ls-tree", "-z", more["named"], "--", name, *parents).split(b"\0")[:-1]:
                info, _, at = row.partition(b"\t")
                if at == path or info.split()[1] != b"tree":
                    return True
            return False
    except GitFailed:
        pass
    return True


def _choose(repo, tracked, new, risk_t, risk_n, in_the_way, more, copy):
    """[(path, is new)] to copy: tracked edits first, small before large, up to a limit."""
    secret = {}
    names = {k.split(".", 1)[1].rpartition(".")[0] for k in repo.config if k.startswith("filter.")}
    if any(_ENCRYPTS.search(n) for n in names):
        out = repo.git("check-attr", "-z", "--stdin", "filter",
                       stdin=b"".join(p + b"\0" for p in tracked + new)).split(b"\0")
        secret = {out[k]: os.fsdecode(out[k + 2]) for k in range(0, len(out) - 2, 3)}
    todo, total, most = [], 0, min(MAX_BYTES, NET_BYTES) if more.get("net") else MAX_BYTES
    for paths, is_new in ((tracked, False), (new, True)):
        sized = []
        for p in paths:
            full = os.path.join(os.fsencode(repo.top), p)
            risk = risk_t if not is_new else risk_n or p in in_the_way
            kind = "edit" if not is_new else "in the way" if p in in_the_way else "new"
            try:
                size = os.lstat(full).st_size
                readable = os.path.islink(full) or os.access(full, os.R_OK)
            except OSError:
                continue                    # it went away while we looked
            if p.endswith(b"/"):
                if more.get("nested"):      # `clean -ff`, `worktree remove -f`: only these delete it
                    _leave(copy, p, "a git repository of its own", True, kind)
            elif _ENCRYPTS.search(secret.get(p, "")):
                _leave(copy, p, "git filter %r may encrypt it, and a copy would hold its plain text"
                       % secret[p], risk, kind)
            elif not readable:
                _leave(copy, p, "this account cannot read it", risk, kind)
            else:
                sized.append((size, p, risk, kind))
        for size, p, risk, kind in sorted(sized):
            if total + size > most:
                _leave(copy, p, "%s, over the limit of %s" % (_size(size), _size(most)), risk, kind)
            else:
                total += size
                todo.append((p, is_new))
    return todo


def _record(repo, copy, tracked, have, scratch, label):
    """Two trees (the index, and the files on disk), a commit for each, and one ref."""
    import shutil
    index = os.path.join(scratch, "index")
    own = repo.env.get("GIT_INDEX_FILE")
    real = os.path.join(repo.folder, own) if own else os.path.join(repo.gitdir, "index")
    if os.path.exists(real):
        shutil.copyfile(real, index)
    env = {"GIT_INDEX_FILE": index}

    def enter(rows):                        # each row: mode, object id, path
        if rows:
            repo.git("-c", "core.splitIndex=false", "update-index", "--add", "--replace", "-z", "--index-info",
                     stdin=b"".join(("%s %s\t" % (m, o)).encode() + p + b"\0" for m, o, p in rows), env=env)

    def commit(tree, parents, text, when=None):
        dates = {"GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when} if when else {}
        args = [a for p in parents for a in ("-p", p)]
        return repo.git("commit-tree", "--no-gpg-sign", *(args + [tree]), stdin=text.encode(), env=dates).decode().strip()

    conflicts = [e.path for e in tracked if e.conflict]
    if conflicts:                           # git cannot write a tree from a conflict: take "ours"
        sides = {}
        for line in repo.git("ls-files", "-u", "-z", env=env).split(b"\0")[:-1]:
            info, _, path = line.partition(b"\t")
            mode, oid, stage = info.decode().split()
            if stage != "1" and (path not in sides or stage == "2"):
                sides[path] = (mode, oid)
        enter([("0", repo.zero, p) for p in conflicts])
        enter([sides[p] + (p,) for p in conflicts if p in sides])
    staged = repo.git("write-tree", "--missing-ok", env=env).decode().strip()
    enter([("0", repo.zero, e.path) for e in tracked if e.mode == "000000" and not e.submodule])
    enter([have[p] + (p,) for p in sorted(have)])
    disk = repo.git("write-tree", "--missing-ok", env=env).decode().strip()
    base = copy.base
    if not base:                            # no commit yet: an empty one, always the same
        empty = repo.git("mktree", stdin=b"").decode().strip()
        base = copy.base = commit(empty, [], "nothing committed yet\n", "2000-01-01T00:00:00Z")

    import time
    refs = own_refs(repo)
    # The staged part carries no time, so the same staged state on the same commit is the same id.
    second = commit(staged, [base], "save-a-copy: what was staged\n", "2000-01-01T00:00:00Z")
    for r in refs:
        if r["folder"] == repo.folder_name and r["holds"] == [disk, base, second] \
                and time.time() - r["when"] < 86400:    # a day at most, so that it stays 13 more
            copy.ref, copy.again = r["ref"], True
            return
    text = "save-a-copy: before %s\n\n" % label
    if conflicts:
        text += "In conflict at the time: the files are kept as they were, the merge itself is not.\n"
    oid = commit(disk, [base, second], text)
    ref = "%s%s/%s-%s" % (NAMESPACE, repo.folder_name, time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()), oid[:10])
    try:
        repo.git("update-ref", "-m", "save-a-copy", ref, oid, repo.zero)
    except GitFailed:                       # a second session made the same one just now?
        pass
    if repo.git("rev-parse", "--verify", ref + "^{commit}").decode().strip() != oid:
        raise GitFailed("the reference could not be read back")
    copy.ref = ref
    tidy(repo, refs)


class _Ref(dict):
    def __lt__(self, other):
        return (self["when"], self["ref"]) < (other["when"], other["ref"])


def own_refs(repo):
    """This hook's copies in the repository. Anything whose name, author or date does not
    read exactly as this hook writes it is not listed, so it is never deleted."""
    import calendar
    import time
    found = []
    for line in repo.git("for-each-ref", "--format=%(objectname) %(authoremail) %(committerdate:unix) %(refname)"
                         " %(tree) %(parent)", NAMESPACE).decode("utf-8", "replace").splitlines():
        try:
            oid, email, made, ref, holds = line.split(" ", 4)
            m = re.match(r"([^/]+)/(\d{8}T\d{6})Z-([0-9a-f]{10})$", ref[len(NAMESPACE):])
            if m and email == "<%s>" % WHO and oid.startswith(m.group(3)):
                named = calendar.timegm(time.strptime(m.group(2), "%Y%m%dT%H%M%S"))
                found.append(_Ref(ref=ref, oid=oid, folder=m.group(1), when=named, made=int(made),
                                  holds=holds.split()))
        except ValueError:
            continue
    return found


def tidy(repo, refs):
    """Delete copies older than KEEP_DAYS, except the newest of each worktree. Both dates
    must say so: the one in the name and the one in the commit."""
    import time
    newest = {}
    for r in sorted(refs):                  # a date in the future is a wrong clock, not the newest
        if r["when"] <= time.time() or r["folder"] not in newest:
            newest[r["folder"]] = r["ref"]
    limit = time.time() - KEEP_DAYS * 86400
    old = [r for r in refs if r["when"] < limit and r["made"] < limit and r["ref"] != newest[r["folder"]]]
    if old:
        try:
            repo.git("update-ref", "--stdin", "-z",
                     stdin=b"".join(("delete %s\0%s\0" % (r["ref"], r["oid"])).encode() for r in old))
        except (GitFailed, OutOfTime):
            pass                            # they stay; the next copy tries again


def ignored(repo, folder, more):
    """Ignored files that `git clean -x` or removing the worktree would delete, except
    those a tool makes again."""
    out = Repo(folder, until=repo.until)
    out.env = repo.env

    def ask(*how):
        return out.git("ls-files", "-z", "--others", "--ignored", *how).split(b"\0")[:-1]
    paths = ["--"] + ([] if _ANY in (more.get("paths") or []) else more.get("paths") or [])
    # A whole folder is one name. Not with a path: git then lists each folder where it could match.
    whole = [] if paths[1:] else ["--directory"]
    listed = ask("--exclude-standard", *(whole + paths))
    keep = ["--exclude=" + k for k in more.get("keep", [])]     # git knows best what a pattern means
    kept = set(ask(*(whole + keep + paths)) if keep else [])

    def above(p):
        return {b"/".join(p.split(b"/")[:k]) + b"/" for k in range(1, p.rstrip(b"/").count(b"/") + 1)}
    # `pkg/` is listed beside `pkg/x.pyc`. What is in it speaks for it.
    inside = set().union(*map(above, listed))
    names = [os.fsdecode(p) for p in listed if p not in inside and p not in kept and not above(p) & kept]
    names = [n for n in names if not _REBUILT.search(n) and (more.get("deep", True) or not n.endswith("/"))]
    folders = [":(literal)" + n for n in names if n.endswith("/")]
    if folders and more.get("nested") is False:
        # `git clean` with one -f skips a repository inside. Without --directory only those end in `/`.
        loose = set().union(*(above(p) for p in ask("--exclude-standard", "--", *folders) if not p.endswith(b"/")))
        names = [n for n in names if not n.endswith("/") or os.fsencode(n) in loose]
    return names


def freed(repo, folder, target, earlier):
    """`git checkout . && git clean -fd`: the first takes back an uncommitted line of .gitignore,
    and the second then deletes the files which only that line kept."""
    names = ignored(repo, folder, target.more) if earlier else []
    if not names:
        return []
    found, seen, glob = [], {}, ":(glob)**/.gitignore"
    known = set(repo.git("ls-files", "-z", "--", glob).split(b"\0"))
    new = set(repo.git("ls-files", "-z", "--others", "--exclude-standard", "--", glob).split(b"\0"))

    def lines(commit, source):
        """The lines of that .gitignore as `commit` has it, or as HEAD has it."""
        for c in (commit, "HEAD"):
            try:
                if c:
                    repo.git("rev-parse", "--verify", "--quiet", c + "^{commit}")
                    return repo.git("show", b"%s:%s" % (os.fsencode(c), source)).splitlines()
            except GitFailed as e:
                if str(e).startswith("git show"):
                    return []               # it has no such file
        return []
    inside = Repo(folder, until=repo.until)
    inside.env = repo.env
    rows = inside.git("check-ignore", "-v", "-z", "-n", "--stdin", none=1,
                      stdin=b"".join(os.fsencode(n) + b"\0" for n in names)).split(b"\0")
    for source, pattern, name in zip(rows[::4], rows[2::4], rows[3::4]):
        for t in earlier:
            if source not in known and source not in new or not reaches(
                    repo, t, source, "edit" if source in known else "new"):
                continue
            key = (None if t.more.get("paths") else t.more.get("named"), source)
            if key not in seen:
                seen[key] = lines(*key)
            if pattern not in [x.strip() for x in seen[key]]:
                found.append(os.fsdecode(name))
    return found


# ----------------------------------------------------------------------------
# Saying it
# ----------------------------------------------------------------------------
def _size(n):
    return "%.0f MB" % (n / 1e6) if n >= 1e6 or n == 0 else "%.0f KB" % max(1, n / 1e3)


def _text(value, most=120):
    """A name from outside as one harmless line."""
    s = os.fsdecode(value).replace(_FILLED_IN, "{}").replace(_DOLLAR, "$").replace(_TICK, "`").replace(_ANY, "?").encode("utf-8", "replace").decode("utf-8")
    s = "".join(c if c.isprintable() else "?" for c in s)
    return s if len(s) <= most else s[:most // 3] + "..." + s[-(most * 2 // 3):]     # the end tells most


def _some(names, most=5):
    names = [_text(n) for n in names]
    return ", ".join(names[:most]) + (" and %d more" % (len(names) - most) if len(names) > most else "")


def _count(n, what):
    return "%d %s%s" % (n, what, "" if n == 1 else "s")


def restore_command(repo, copy, removed, gone=None, root=None):
    import shlex
    q = shlex.quote
    python = "/usr/bin/python3" if os.path.exists("/usr/bin/python3") else sys.executable
    line = "%s %s restore %s %s" % (q(python), q(os.path.abspath(__file__)), q(repo.top), copy.ref)
    if gone == "rm" or "GIT_DIR" in repo.place or "GIT_WORK_TREE" in repo.place:    # or it would not find the copy
        line = "GIT_DIR=%s GIT_WORK_TREE=%s %s" % (q(repo.gitdir), q(repo.top), line)
    if removed:                             # its folder is about to go: make it again first
        line = "git --git-dir=%s worktree add --detach %s %s && %s" % (
            q(copy.common), q(repo.top), copy.base, line)
    if gone == "rm":                        # a submodule: only its own .git, kept in the outer one, is left
        line = "mkdir -p %s && %s" % (q(repo.top), line)
    elif gone:                              # `submodule deinit` empties the folder: fill it first
        line = "git -C %s submodule update --init --recursive -- %s && %s" % (q(root[0]), q(root[1]), line)
    return line


def handle(group, until, facts, asks):
    """Save one worktree for all the commands that touch it; add to `facts` and `asks`.
    Returns the targets inside its submodules."""
    folder, targets = group[0][0], [t for _, t in group]
    risk = "".join(sorted({c for t in targets for c in t.risk} - {"m"}))
    label = " and ".join(dict.fromkeys(t.label for t in targets))
    where = _text(folder, 300)
    repo = Repo(folder, targets[0].place, until)
    removed = any("worktree" in t.more for t in targets)
    more = {"nested": removed or any(t.more.get("nested") for t in targets)}
    try:
        if not repo.open():
            return []
        where = _text(repo.top, 300)
        # Without --force git refuses if it sees edits. These it does not see.
        if (removed or any(t.more.get("gone") for t in targets)) and "t" not in risk and (
                repo.config.get("status.showuntrackedfiles") in ("no", "false", "off", "0") or hidden_edits(repo)):
            risk += "tn"
        if set(risk) & set("tns"):
            copy = save(repo, risk, label, more)
            if copy and copy.lost:          # more than a few: do not spend the time, ask
                sure = [x for x in copy.lost if len(copy.lost) > 20
                        or any(reaches(repo, t, x[0], x[2]) for t in targets)]
                copy.skipped += [x for x in copy.lost if x not in sure]
                copy.lost = sure
            if copy and copy.ref:
                what = " and ".join([_count(copy.changed, "changed file")] * bool(copy.changed)
                                    + [_count(copy.new, "new file")] * bool(copy.new))
                facts.append(
                    "Before `%s`, the unsaved edits in %s were copied (%s)%s: %s\n"
                    "This brings them back, all or only the files named after it, and never overwrites newer "
                    "edits: %s" % (label, where, what, ", the same as in an earlier copy" if copy.again else "",
                                   copy.ref, restore_command(repo, copy, removed, *next((
                                       (t.more["gone"], t.more["root"]) for t in targets if t.more.get("gone")), ()))))
            if copy and copy.skipped:
                facts.append("Not in the copy, and as far as can be told not touched by this command: %s." % "; ".join(
                    "%s (%s)" % (_text(p), why) for p, why, _ in copy.skipped[:3]))
            if copy and copy.lost:
                asks.append("NOT SAVED: `%s` can wipe these in %s, and they are not in any copy: %s%s." % (
                    label, where, "; ".join("%s (%s)" % (_text(p), why) for p, why, _ in copy.lost[:3]),
                    " and %d more" % (len(copy.lost) - 3) if len(copy.lost) > 3 else ""))
        names = []
        for k, (f, t) in enumerate(group):  # each with its own options: `clean -x; clean -x -e .env`
            if "i" in t.risk:
                names += ignored(repo, repo.top if "worktree" in t.more else repo.within(f), t.more)
            elif t.more.get("onto"):        # `git mv -f` writes over an ignored file
                names += ignored(repo, repo.within(f), {"paths": [
                    p if p == _ANY else ":(literal)" + p for p in t.more["onto"]]})
            elif t.label == "git clean" and k:
                names += freed(repo, repo.within(f), t, [u for _, u in group[:k] if set(u.risk) & set("tn")])
        if names:
            asks.append("NOT SAVED: `%s` can delete files in %s that git ignores, and those are never copied "
                        "into git: %s." % (label, where, _some(dict.fromkeys(names))))
        subs = submodules(repo) if removed and "t" in risk else []
        for sub in subs:
            r = Repo(sub, until=until)
            if not r.open():
                continue
            subs += submodules(r)           # and theirs
            if any(r.status()[1:]) or hidden_edits(r):
                asks.append("NOT SAVED: `%s` deletes the submodule %s, which has unsaved edits. A copy would "
                            "lie in this worktree's part of .git and go with it." % (label, _text(sub, 300)))
            names = ignored(r, r.top, {})
            if names:
                asks.append("NOT SAVED: `%s` deletes files in the submodule %s that git ignores: %s." % (
                    label, _text(sub, 300), _some(names)))
    except OutOfTime:
        asks.append("NOT SAVED: `%s` can wipe unsaved edits in %s, and there was no time to copy them "
                    "(limit: %g seconds)." % (label, where, SECONDS))
    except (GitFailed, OSError) as e:
        asks.append("NOT SAVED: `%s` can wipe unsaved edits in %s, and the copy failed: %s." % (
            label, where, _text(str(e), 300).rstrip(".")))
    except Exception as e:                  # a fault of the hook: say so, keep what other folders said
        facts.append("The hook itself failed in %s (%s), so count on no copy there." % (where, _text(repr(e))))
        sys.stderr.write("save-a-copy: internal error: %r\n" % (e,))
    config = repo.config.get("submodule.recurse") == "true" and set(risk) & set("tn") and re.search(
        "checkout|reset|switch|restore|read-tree", label)
    enter = [t for t in targets if "m" in t.risk or t.more.get("submodules") or config]
    try:
        subs = submodules(repo) if enter and hasattr(repo, "top") else []
        return [Target(p, r, t.label, **dict({"inside": t.more.get("inside", _INSIDE), "root": t.more.get(
            "root", (repo.top, p))}, **more)) for t in enter for p in subs
            if not t.more.get("only") or touches(repo, t, t.more["only"], os.path.realpath(p))
            for r, more in t.more.get("inside", _INSIDE)]
    except OutOfTime:
        asks.append("NOT SAVED: there was no time to look into the submodules of %s." % where)
        return []


def submodules(repo):
    try:
        out = repo.git("config", "-z", "-f", os.path.join(repo.top, ".gitmodules"),
                       "--get-regexp", r"^submodule\..*\.path$")
    except GitFailed:                       # no submodules
        return []
    paths = [os.path.join(repo.top, os.fsdecode(x.partition(b"\n")[2])) for x in out.split(b"\0")[:-1]]
    return [p for p in paths if os.path.lexists(os.path.join(p, ".git"))]


def worktree_folders(target, until):
    """The folders `git worktree remove NAME` can mean: a path, a pattern, the end of a path, or
    every linked worktree if the name is known only when the command runs (a loop, xargs)."""
    import glob
    name = target.more["worktree"]
    path = os.path.join(target.folder, os.path.expanduser(name))
    if os.path.isdir(path) and re.match(r"\.{0,2}/|\.\.?$|~", name):
        return [path]                       # it cannot be the end of another path
    if _ANY not in name and re.search(r"[*?\[]", name):
        return [p for p in sorted(glob.glob(os.path.join(glob.escape(target.folder), os.path.expanduser(name))))
                if os.path.isdir(p)]
    try:
        out = Repo(target.folder, target.place, until).git("worktree", "list", "--porcelain")
    except (GitFailed, OutOfTime):
        return [path]
    found = [os.fsdecode(x[9:]) for x in out.split(b"\n") if x.startswith(b"worktree ")]
    if _ANY in name or "{" in name:
        return found[1:]                    # the first is the main one, and git never removes that
    # git first looks for the one worktree whose path ends like this, and only then for the folder.
    ends = [p for p in found if p.lower().endswith("/" + name.strip("/").lower())]
    return ends if len(ends) == 1 or not os.path.isdir(path) else [path]


def answer(payload):
    """The hook's JSON for one tool call, or None for silence."""
    given = payload.get("tool_input") if isinstance(payload, dict) else None
    text = given.get("command") if isinstance(given, dict) else None
    if not isinstance(text, str) or not _GIT.search(text) or not _RISKY.search(text):
        return None
    cwd, seen = payload.get("cwd"), {}
    cwd = cwd if isinstance(cwd, str) and os.path.isdir(cwd) else os.getcwd()
    try:
        return read_and_save(text, cwd, seen)
    finally:                                # also after an error up there
        if NET_SECONDS and not {"t", "n"} <= set(seen.get(_top(cwd), "")) and not _PLAIN.fullmatch(text):
            safety_net(cwd)


def safety_net(folder):
    """Every review found commands that the reader takes for harmless, and there will be more. So
    this keeps the current folder's edits and new files too, and says nothing at all."""
    import time
    try:
        repo = Repo(folder, until=time.monotonic() + min(NET_SECONDS, SECONDS))
        if repo.open():
            save(repo, "tn", "a command that looked harmless", {"net": True})
    except Exception:                       # it is an extra: its errors change nothing
        pass


def read_and_save(text, cwd, seen):
    """The hook's JSON for a command, or None. `seen` gets {top folder: what was looked at there}."""
    import time
    until, facts, asks, queue = time.monotonic() + SECONDS, [], [], {}
    reader = Reader(cwd, until - SECONDS * 0.7)     # the rest is for the copies
    targets = reader.read_all(text)
    for t in targets:
        for folder in worktree_folders(t, until) if "worktree" in t.more else [t.folder]:
            if os.path.isdir(folder):
                place = tuple(sorted(t.place.items()))
                queue.setdefault((_top(folder), place), []).append((folder, t))
                if not place:
                    seen[_top(folder)] = seen.get(_top(folder), "") + t.risk
    while queue:                            # the time limit is the only limit on their number
        group = queue.pop(next(iter(queue)))
        for t in handle(group, until, facts, asks):
            queue.setdefault((t.folder, ()), []).append((t.folder, t))
    for u in dict.fromkeys(reader.unknown):
        facts.append("The command also uses a folder known only when it runs (%s). Nothing was copied there."
                     % _text(u))
    if reader.unread:
        facts.append("The hook could not read all of this command, so there may be no copy for other folders it uses.")
    if not facts and not asks:
        return None
    asks[6:] = ["NOT SAVED: the same in %d more places." % (len(asks) - 6)] if len(asks) > 6 else []
    facts[12:] = ["And %d more copies: git for-each-ref %s" % (len(facts) - 12, NAMESPACE[:-1])] if len(facts) > 12 else []
    out = {"hookEventName": "PreToolUse", "additionalContext": "save-a-copy: " + "\n".join(asks + facts)}
    if asks:
        out["permissionDecision"] = "ask"
        out["permissionDecisionReason"] = "save-a-copy: " + "\n".join(
            asks + ["Commit or copy them elsewhere first, or approve to go ahead without a copy."])
    return {"hookSpecificOutput": out}


def _top(folder):
    """The folder that holds `.git`, so that two folders of one worktree are saved once."""
    p = os.path.realpath(folder)
    while not os.path.lexists(os.path.join(p, ".git")):
        up = os.path.dirname(p)
        if up == p:
            return os.path.realpath(folder)
        p = up
    return p


# ----------------------------------------------------------------------------
# Bringing it back
# ----------------------------------------------------------------------------
def _tree_diff(repo, a, b, before=None):
    """{path: (mode, object id) in b, or None if b does not have it}. `before` collects
    {path: object id in a}."""
    parts = repo.git("diff-tree", "-r", "-z", "--no-renames", "--raw", a, b).split(b"\0")[:-1]
    found = {}
    for info, path in zip(parts[::2], parts[1::2]):
        _, mode, was, oid, _ = info.decode().split()
        found[path] = None if mode == "000000" else (mode, oid)
        if before is not None:
            before[path] = {was}
    return found


def _why_not(repo, path, saved, dirty, known, moved, now, held):
    """Why `path` must stay as it is, "" if it may be written, None if it already is."""
    parts = path.split(b"/")
    if any(p in (b"", b".", b"..") or p.lower() == b".git" for p in parts):
        return "not a safe path"
    root = os.fsencode(repo.top)
    for k in range(1, len(parts)):
        up = os.path.join(root, *parts[:k])
        if os.path.islink(up) or (os.path.lexists(up) and not os.path.isdir(up)):
            return "%s is in the way" % _text(b"/".join(parts[:k]))
    full = os.path.join(root, path)
    if not os.path.lexists(full):
        return ""
    if now.get(path) == saved:
        return None
    if os.path.isdir(full) and not os.path.islink(full):
        return "a folder is there now"
    if path in now and now[path][1] in held.get(path, ()):
        return ""                           # what is there is in a commit, this copy or the conflict
    if path in dirty or path not in known:
        return "it holds other edits that are not committed"
    if path in moved:
        return "the committed file has changed since the copy"
    return ""


def _write(full, mode, data):
    """Write beside the place, then move: never half a file, never over one that just appeared."""
    import tempfile
    os.makedirs(os.path.dirname(full), exist_ok=True)
    existed = os.path.lexists(full)
    if mode == "120000":
        tmp = os.path.join(os.path.dirname(full), b".save-a-copy-%d" % os.getpid())
        os.symlink(data, tmp)
    else:
        fd, tmp = tempfile.mkstemp(prefix=b".save-a-copy-", dir=os.path.dirname(full))
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        mask = os.umask(0)
        os.umask(mask)
        os.chmod(tmp, (0o777 if mode == "100755" else 0o666) & ~mask)
    try:
        if existed:
            os.replace(tmp, full)
            return
        try:
            os.link(tmp, full, follow_symlinks=False)   # fails if something is there by now
        except OSError:
            if os.path.lexists(full):
                raise
            os.replace(tmp, full)           # a disk without hard links
    finally:
        if os.path.lexists(tmp):
            os.unlink(tmp)


def restore(folder, ref, wanted, to=None):
    """Put files of a copy back. Whatever is there now and is not committed stays."""
    import shutil
    import tempfile
    import time
    repo = Repo(folder, until=time.monotonic() + 600)
    if not repo.open(filters=True):
        sys.exit("save-a-copy: %s is not a working folder of a git repository" % folder)
    if not ref.startswith(NAMESPACE):
        sys.exit("save-a-copy: %s is not one of this hook's copies (they start with %s)" % (ref, NAMESPACE))
    try:
        disk, base, staged = repo.git("rev-parse", "--verify", ref + "^{commit}").decode().strip(), "", ""
        base, staged = repo.git("rev-parse", disk + "^1", disk + "^2").decode().split()
    except GitFailed as e:
        sys.exit("save-a-copy: there is no copy %s here (%s)" % (ref, e))
    held = {}
    files, index = _tree_diff(repo, base, disk, held), _tree_diff(repo, base, staged)
    every = sorted(set(files) | set(index))
    if wanted:
        picked, here = [], os.path.realpath(os.getcwd())
        for w in wanted:
            tries = {os.path.normpath(w), os.path.relpath(os.path.join(here, w), os.path.realpath(repo.top))}
            hit = [p for p in every if any(p == os.fsencode(t) or p.startswith(os.fsencode(t) + b"/")
                                           or t == "." for t in tries)]
            if not hit:
                sys.exit("save-a-copy: %s is not in this copy. It holds: %s" % (w, _some(every, 20)))
            picked += hit
        every = sorted(set(picked))
    saved = {p: files.get(p) for p in every if p in files}
    blobs = {}

    def content(oid):
        if oid not in blobs:
            blobs[oid] = repo.git("cat-file", "blob", oid)
        return blobs.pop(oid)

    if to:
        if os.path.lexists(to) and (not os.path.isdir(to) or os.listdir(to)):
            sys.exit("save-a-copy: %s already holds something; name a new folder" % to)
        n = 0
        for part, entries in (("files", saved), ("staged", {p: index[p] for p in every if p in index})):
            for p, entry in entries.items():
                if entry and entry[0] != "160000":
                    _write(os.path.join(os.fsencode(to), part.encode(), p), entry[0], content(entry[1]))
                    n += 1
        print("save-a-copy: wrote %s under %s (files/ as they were on disk, staged/ as they were staged)"
              % (_count(n, "file"), to))
        return 0

    head, tracked, _, _ = repo.status()
    dirty = {e.path for e in tracked}
    known = {}                              # what the index holds now
    for line in repo.git("ls-files", "-s", "-z").split(b"\0")[:-1]:
        info, _, p = line.partition(b"\t")
        known[p] = tuple(info.decode().split()[:2])
    for p, entry in index.items():
        held.setdefault(p, set()).add(entry and entry[1])
    for line in repo.git("ls-files", "-u", "-z").split(b"\0")[:-1]:
        info, _, p = line.partition(b"\t")
        held.setdefault(p, set()).add(info.decode().split()[1])
    empty = repo.git("hash-object", "--stdin", stdin=b"").decode().strip()
    for e in tracked:                       # `git checkout` empties a file added with `git add -N`
        if e.y == "A":
            held.setdefault(e.path, set()).add(empty)
    moved = set(_tree_diff(repo, base, head)) if head and head != base else set()
    scratch = tempfile.mkdtemp(prefix="save-a-copy-")
    try:
        now = store(repo, list(saved), scratch, write=False)
        dirty |= hidden_edits(repo)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    back, same, kept, gone = [], [], [], []
    for p, entry in saved.items():
        if entry is None:
            if os.path.lexists(os.path.join(os.fsencode(repo.top), p)):
                gone.append(p)
            continue
        if entry[0] == "160000":
            continue                        # a submodule's commit: the index part below has it
        why = _why_not(repo, p, entry, dirty, known, moved, now, held)
        if why is None:
            same.append(p)
        elif why:
            kept.append((p, why))
        else:
            try:
                _write(os.path.join(os.fsencode(repo.top), p), entry[0], content(entry[1]))
                back.append(p)
            except OSError as e:
                kept.append((p, e.strerror or "could not be written"))
    stays = {p for p, _ in kept}
    again = [p for p in every if p in index and p not in moved and p not in dirty and p not in stays]
    kept += [(p, "its staged part: the file has changed since the copy") for p in every
             if p in index and p not in again and p not in stays and known.get(p) != index[p]]
    if again:
        rows = b"".join(("%s %s\t" % (index[p] or ("0", repo.zero))).encode() + p + b"\0" for p in again)
        try:
            repo.git("update-index", "--add", "--replace", "-z", "--index-info", stdin=rows)
        except GitFailed as e:
            kept += [(p, "its staged part: %s" % e) for p in again]
            again = []
    print("save-a-copy: put back %s%s" % (_count(len(back), "file"), ": " + _some(back, 20) if back else ""))
    if same:
        print("  already as they were saved: %s" % _some(same, 20))
    if again:
        print("  staged again: %s" % _some(again, 20))
    if gone:
        print("  deleted when the copy was made, there now, left alone: %s" % _some(gone, 20))
    for p, why in kept:
        print("  KEPT as it is now: %s (%s)" % (_text(p), why))
    if kept:
        print("  To read the saved version of those, add: --to <a new folder>")
    return 1 if kept else 0


def main(argv):
    if argv[:1] == ["restore"]:
        import argparse
        ap = argparse.ArgumentParser(prog="save_a_copy.py restore")
        ap.add_argument("folder", help="the working folder to write into")
        ap.add_argument("ref", help="the copy, refs/save-a-copy/...")
        ap.add_argument("files", nargs="*", help="only these files or folders")
        ap.add_argument("--to", help="write into this new folder instead")
        a = ap.parse_args(argv[1:])
        try:
            return restore(a.folder, a.ref, a.files, a.to)
        except (GitFailed, OutOfTime, OSError) as e:
            sys.exit("save-a-copy: stopped: %s" % (e or "out of time"))
    if argv:
        print(__doc__)
        return 0
    try:
        said = answer(json.loads(sys.stdin.buffer.read().decode("utf-8", "replace")))
    except Exception as e:                  # never block, never claim a copy
        said = {"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext":
                "save-a-copy: the hook itself failed (%s), so count on no copy." % _text(repr(e))}}
        sys.stderr.write("save-a-copy: internal error: %r\n" % (e,))
    if said:
        print(json.dumps(said))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
