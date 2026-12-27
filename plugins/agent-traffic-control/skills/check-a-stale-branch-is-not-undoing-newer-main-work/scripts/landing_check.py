#!/usr/bin/env python3
"""Would this pull request undo somebody's landed work? Run it just before you mark it ready or merge it.

    python3 landing_check.py 123                    pull request 123
    python3 landing_check.py                        the open pull request of the branch in this folder
    python3 landing_check.py --before-delete NAME   may the branch NAME be deleted on the remote?

It merges the pull request into current main on trial, in a scratch folder, and compares main with the
result. It never compares main with the branch itself: that shows everything that landed since as undone.
It prints
  - files that would vanish from main
  - landed commits whose change to a file would be undone, with date and subject
  - two files with the same number at the front of their names in one folder
  - closing words before an issue number, also after "does not"
  - open pull requests that are based on this branch
and says at the end how much it checked. It changes nothing except what a fetch changes.

Exit status:
  0  everything was checked. Read the warnings: only a person can say whether a removal is meant
  1  stop. Either the folder, the pushed branch and the pull request are not the same commit; or, with
     --before-delete, an open pull request is still based on the branch, the branch's own pull request is
     not merged, or somebody pushed since. Nothing else gives 1
  2  a wrong call
  4  not everything was checked: no `gh`, a conflict, no answer, no time left, or the program failed. It is
     not 0, because a script would take that for a pass, and not 1, because nothing was found either

It needs git 2.38 or later and, for what is on GitHub, `gh` logged in.
"""
import argparse
import collections
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time

EXIT_OK, EXIT_STOP, EXIT_WRONG_CALL, EXIT_UNREAD = 0, 1, 2, 4
EACH = 30            # seconds for one call to git or gh, or half of --seconds if that is more
BIG = 1000000        # bytes. A larger file is compared as a whole, not line by line
PATHS_AT_ONCE = 300  # with more files than this, the log is read without a path filter
LANDINGS = 100       # the newest landed commits looked at in one file
PAGE = 100           # a full page of pull requests is not the whole list
SHOWN = 12           # lines of one kind, unless --all is given

# Of the environment, what would send git elsewhere, and what would make it or gh ask, page or colour
DROP = ("GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_COMMON_DIR GIT_OBJECT_DIRECTORY GIT_NAMESPACE GIT_PREFIX "
        "GIT_ALTERNATE_OBJECT_DIRECTORIES GIT_SHALLOW_FILE GIT_GRAFT_FILE GIT_REPLACE_REF_BASE GIT_CONFIG "
        "GIT_CONFIG_PARAMETERS GIT_CONFIG_COUNT GIT_IMPLICIT_WORK_TREE GIT_INTERNAL_SUPER_PREFIX GIT_ATTR_SOURCE "
        "GIT_EXTERNAL_DIFF GIT_DIFF_OPTS GIT_LITERAL_PATHSPECS GIT_GLOB_PATHSPECS GIT_NOGLOB_PATHSPECS "
        "GIT_ICASE_PATHSPECS GH_REPO GH_FORCE_TTY CLICOLOR_FORCE").split()
ADD = {"GIT_NO_LAZY_FETCH": "1", "GIT_NO_REPLACE_OBJECTS": "1", "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C",
       "SSH_ASKPASS_REQUIRE": "never", "GCM_INTERACTIVE": "never", "GIT_PAGER": "cat", "GH_PAGER": "cat",
       "GH_PROMPT_DISABLED": "1", "GH_NO_UPDATE_NOTIFIER": "1", "NO_COLOR": "1"}
# In the scratch repository no setting of the user or the computer counts, so no merge driver, filter or diff
# program from there can run
ALONE = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
         "GIT_ATTR_NOSYSTEM": "1", "HOME": os.devnull, "XDG_CONFIG_HOME": os.devnull}
# In the real one: no hook, no file-watching service, and no clean-up that git would leave running behind it
QUIET = ["-c", "core.hooksPath=" + os.devnull, "-c", "core.fsmonitor=false", "-c", "gc.auto=0", "-c", "maintenance.auto=false",
         "-c", "fetch.writeCommitGraph=false"]

CANNOT_SEE = """\
an edit that writes a NEW value over somebody's landed one: most honest pull requests do that (if the landing had only added lines, and all go, it does warn)
a part of an addition that goes, or a part of a removal that comes back, while the rest stays
one of several places that a landing changed, put back to an old text that is not much like the new one
what landed in a file before main renamed that file
a value put back to one from before the date below, when a later landing had changed it again
an addition that goes while most of its lines are new in another file: that counts as moved
an old line that comes back and also stands elsewhere in that file, or comes back in other words
a conflict over one line that was settled with the branch's own value in a rebase: it looks like a later edit
a conflict that was settled with lines that the branch wrote after the other work had landed, without having it
a change of spaces alone that is put back in a line, when its commit changed other things in that file too
landings from before the date below, and whether a removal is meant
edits in your folder that are in no commit"""

NONE = "000000"  # the mode of a file that is not there
# a line with only brackets or dashes says nothing about whose work it is
TELLING = re.compile(rb"[0-9A-Za-z\x80-\xff]")
CLOSING = re.compile(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?):?\s*(?:[\w./-]*#|GH-|https?://\S*/issues/)\d+", re.I)
NOT = re.compile(r"(?:\b(?:not|never|without|cannot|no longer)|n['\u2019]t)\b[^.!?\n]*$", re.I)
NUMBER = re.compile(r"(\d+)[-_. ]")
DATE = re.compile(r"(?:19|20)\d\d[-_.]?(?:0\d|1[0-2])[-_.]?(?:[0-2]\d|3[01])(?!\d)")

Landed = collections.namedtuple("Landed", "sha when day subject")
Step = collections.namedtuple("Step", "commit old_mode mode old new")  # what one landing did to one file


class Unread(Exception):
    pass


class Skipped(Exception):
    """Not tried, because of something that could not be read before it."""


class OutOfTime(Exception):
    pass


class Clock:
    """One limit for the whole run, and one for each call."""

    def __init__(self, seconds):
        self.start, self.seconds, self.each = time.monotonic(), seconds, max(EACH, seconds / 2)

    def left(self):
        left = self.start + self.seconds - time.monotonic()
        if left <= 0:
            raise OutOfTime()
        return left

    def call(self, cmd, ok=(0,), send=None, env=None, raw=False, cwd=None):
        """(exit status, what it printed). A call that fails or takes too long raises."""
        clean = {k: v for k, v in os.environ.items() if k not in DROP}
        clean.update(ADD, **(env or {}))
        name = " ".join([cmd[0]] + [w for w in cmd[1:] if re.match(r"[a-z]+(-[a-z]+)*$", w)][:2 if cmd[0] == "gh" else 1])
        left = self.left()
        try:
            p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL if send is None else subprocess.PIPE, cwd=cwd,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=clean, start_new_session=True)
        except OSError as e:
            raise Unread("%s did not start: %s" % (name, e.strerror))
        try:
            out, err = p.communicate(send, timeout=min(left, self.each))
        except BaseException as e:
            end(p)
            if not isinstance(e, subprocess.TimeoutExpired):
                raise
            if left <= self.each:
                raise OutOfTime()
            raise Unread("%s took longer than %d s" % (name, self.each))
        if p.returncode not in ok:
            said = os.fsdecode(err).strip().splitlines() or ["exit %d" % p.returncode]
            raise Unread("%s failed: %s" % (name, shown(said[0][:200])))
        return p.returncode, out if raw else os.fsdecode(out)


def end(p):
    """End the whole group: git starts ssh and helpers of its own, and they must not stay behind."""
    try:
        os.killpg(p.pid, signal.SIGKILL)
    except OSError:
        p.kill()
    try:
        p.communicate(timeout=2)
    except (subprocess.TimeoutExpired, ValueError, OSError):
        pass  # stuck inside the system, as on a cloud drive: leave it


def shown(text):
    """On one line: a newline in a path must not be able to print a line of its own."""
    return text if text.isprintable() and text == text.strip() else ascii(text)


def short(line):
    text = shown(line.decode("utf-8", "replace"))
    return text if len(text) <= 60 else text[:57] + "..."


def pair(now, then):
    """Two versions of a line, from shortly before the first difference."""
    same = len(os.path.commonprefix([now, then]))
    start = same - 20 if same > 30 else 0
    return tuple(("..." if start else "") + short(x[start:]) for x in (now, then))


def same_but_figures(one, two):
    return re.sub(rb"[0-9]+", b"0", one) == re.sub(rb"[0-9]+", b"0", two)


def similar(one, two):
    """Are these two versions of one line? The same but for the figures, or half of the words in common."""
    if same_but_figures(one, two):
        return True
    a, b = (collections.Counter(re.findall(rb"[0-9A-Za-z_\x80-\xff]+", x)) for x in (one, two))
    return 4 * sum((a & b).values()) >= sum(a.values()) + sum(b.values())


def address(url):
    """HOST/OWNER/NAME for gh, from https://host/owner/name.git or git@host:owner/name.git."""
    m = re.match(r"^(?:(?:https?|ssh|git)://(?:[^@/]*@)?([^/:]+)(?::\d+)?/|(?:[^@/:]+@)?([^/:]+):(?!//))"
                 r"([^/]+)/([^/]+?)(?:\.git)?/?$", url)
    if not m:
        raise Unread("the remote's address is not one of GitHub's; if it is, pass --repo OWNER/NAME")
    host = (m.group(1) or m.group(2)).lower()
    host = {"ssh.github.com": "github.com", "www.github.com": "github.com"}.get(host, host)
    # a host without a dot is a short name from the ssh or git settings
    return "/".join(([host] if "." in host else []) + [m.group(3), m.group(4)])


class Scratch:
    """An empty repository in a temporary folder that borrows the files of the real one. The trial merge is
    written there. It has no settings, attributes or hooks, so nothing of the project can run."""

    def __init__(self, clock, objects, kind):
        self.clock, self.path = clock, tempfile.mkdtemp(prefix="landing-check-")
        try:
            clock.call(["git", "init", "-q", "--bare", "--template=", "--object-format=" + kind, self.path], env=ALONE)
            quoted = objects.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
            with open(os.path.join(self.path, "objects", "info", "alternates"), "wb") as fh:
                fh.write(os.fsencode('"%s"\n' % quoted))
        except BaseException:
            self.remove()
            raise

    def git(self, *args, **kw):
        return self.clock.call(["git", "--git-dir=" + self.path] + list(args), env=ALONE, cwd=self.path, **kw)

    def remove(self):
        shutil.rmtree(self.path, ignore_errors=True)


def changes(out):
    """{path: (old mode, mode, old, new)} from `--raw -z`."""
    parts, files = iter(out.split("\0")), {}
    for head in parts:
        if head:
            old_mode, mode, old, new, _ = head.lstrip(":").split(" ")
            files[next(parts)] = (old_mode, mode, old, new)
    return files


class Compare:
    """Main against the trial result: which landed changes would be gone?

    The history that counts is main's own (--first-parent), a number of days back from its newest commit. It
    is not the part since the branch began: old files committed on top of new main leave nothing in that part."""

    RAW = ("-z", "--raw", "--no-renames", "--no-abbrev")

    def __init__(self, git, main, trial, days, clock):
        self.git, self.main, self.trial, self.days, self.clock = git, main, trial, days, clock
        self.branch, self.steps, self.commits, self.cut = [], collections.defaultdict(list), set(), 0
        self.text, self.counts, self.bare = {}, {}, {}
        self.found, self.judged, self.moved = [], 0, {}

    def read_branch(self, head):
        """The branch's own commits. When each was written is older than when it was rebased."""
        out = self.git("log", "--no-merges", "--no-show-signature", "--format=%x01%at", *self.RAW, self.main + ".." + head)[1]
        for part in out.split("\x01")[1:]:
            written, _, rest = part.partition("\0")
            self.branch.append((int(written), changes(rest.lstrip("\n"))))

    def read(self):
        self.files = changes(self.git("diff-tree", "-r", *self.RAW, self.main, self.trial)[1])
        self.added = [p for p, f in self.files.items() if f[0] == NONE]
        self.vanished = [p for p, f in self.files.items() if f[1] == NONE]
        if self.added and self.vanished:
            parts = iter(self.git("diff-tree", "-r", "-z", "-M", "-l1000", "--diff-filter=R", "--name-status",
                                  self.main, self.trial)[1].split("\0"))
            self.moved = {next(parts): next(parts) for kind in parts if kind}
        for old, new in self.moved.items():  # what landed in the old place must be in the new one
            self.files[old] = (self.files[old][0], self.files[new][1], self.files[old][2], self.files[new][3])
            self.vanished.remove(old)
        # the newest commit that is not dated in the future: one wrong clock would leave out everything else
        newest = self.git("log", "-1", "--first-parent", "--no-show-signature", "--until=%d" % time.time(), "--format=%ct", self.main)[1]
        self.since = max(int(newest or time.time()) - self.days * 86400, 10 ** 8)  # git does not take a smaller number for seconds
        if self.files:
            self.read_landed()

    def read_landed(self):
        paths = list(self.files) if len(self.files) <= PATHS_AT_ONCE else []
        # --since stops at the first commit with an old date, and one wrong clock would hide all landings below it.
        # The filter alone would compare the files of the whole history, so the second call ends at the oldest one.
        window = "--since-as-filter=%d" % self.since
        oldest = self.git("rev-list", "--first-parent", window, self.main)[1].split()[-1]
        out = self.git("--literal-pathspecs", "log", "--first-parent", "-m", "--no-show-signature", window,
                       "--format=%x01%H%x02%ct%x02%as%x02%s", *self.RAW, self.main, "--not", oldest + "^@", "--", *paths)[1]
        parts, commit = iter(out.split("\0")), None
        for part in parts:
            part = part.lstrip("\n")
            if part.startswith("\x01"):
                sha, when, day, subject = part[1:].split("\x02", 3)
                commit = Landed(sha, int(when), day, subject.strip())
            elif part:
                path = next(parts)
                if path in self.files:
                    self.commits.add(commit.sha)
                    if len(self.steps[path]) < LANDINGS:
                        self.steps[path].append(Step(commit, *part[1:].split(" ")[:4]))
                    else:
                        self.cut += 1

    # --- the text of files ---------------------------------------------------------------------

    def load(self, wanted):
        """Read many files with two calls. `wanted` is pairs of mode and name; a submodule has no text."""
        wanted = sorted({b for mode, b in wanted if mode not in (NONE, "160000")} - set(self.text))
        if not wanted:
            return
        out = self.git("cat-file", "--batch-check", send="".join(b + "\n" for b in wanted).encode())[1]
        small = []
        for line in out.splitlines():
            if line.endswith(" missing"):
                raise Unread("this clone does not have every file (a partial clone?): %s is missing" % line[:12])
            blob, _, size = line.split(" ")
            self.text[blob] = None
            if int(size) <= BIG:
                small.append(blob)
        out = self.git("cat-file", "--batch", send="".join(b + "\n" for b in small).encode(), raw=True)[1] if small else b""
        at = 0
        for blob in small:
            start = out.index(b"\n", at) + 1
            at = start + int(out[at:start].split(b" ")[2])
            if b"\0" not in out[start:min(at, start + 8000)]:  # `out` goes on with the next file
                self.text[blob] = out[start:at]
            at += 1

    def lines(self, blob, exact=False):
        """How often each line is in the file. A picture, a very large file or a submodule is one line."""
        if (blob, exact) not in self.counts:
            self.counts[blob, exact] = self.count(blob, exact)
        return self.counts[blob, exact]

    def count(self, blob, exact):
        if not blob.strip("0"):
            return collections.Counter()
        if self.text.get(blob) is None:
            return collections.Counter([blob.encode()])
        rows, found = collections.Counter(self.text[blob].split(b"\n")), collections.Counter()
        for row, times in rows.items():
            bare = self.bare.get(row)  # the versions of a file have most lines in common
            if bare is None:
                bare = row.strip()
                self.bare[row] = bare = bare if TELLING.search(bare) else b""
            if exact and row.strip():
                found[row] += times
            elif bare and not exact:
                found[bare] += times
        return found

    def forget(self):
        self.text, self.counts, self.bare = {}, {}, {}

    # --- what would be undone ------------------------------------------------------------------

    def judge_all(self):
        paths = [p for p in self.steps if self.files[p][1] != NONE]
        # first, every line that is new anywhere: one that only moved to another file is not lost
        self.fresh, names = set(), list(self.files)
        for i in range(0, len(names), 100):
            now = [self.files[p] for p in names[i:i + 100]]
            self.load(x for f in now for x in (f[::2], f[1::2]))
            for _, _, old, new in now:
                self.clock.left()
                self.fresh.update(self.lines(new) - self.lines(old))
            self.forget()
        paths.sort(key=lambda p: -self.steps[p][0].commit.when)  # the newest work first, in case time runs out
        while paths:  # some files at once, because each load starts two processes
            now, landings = [], 0
            while paths and len(now) < 50 and landings < LANDINGS:
                landings += len(self.steps[paths[0]])
                now.append(paths.pop(0))
            self.load(x for path in now for f in [self.files[path]] + [s[1:] for s in self.steps[path]] for x in (f[::2], f[1::2]))
            for path in now:
                self.judge(path)
                self.judged += 1
            self.forget()

    def judge(self, path):
        main_mode, mode, main, trial = self.files[path]
        makers, cutters, undone, whole = {}, {}, set(), set()  # who put a line in last, and who took it out
        for step in reversed(self.steps[path]):  # the oldest first
            self.clock.left()
            for exact in (False, True):  # a change of spaces or brackets shows only in the exact text
                old, new = self.lines(step.old, exact), self.lines(step.new, exact)
                put, cut = list(new - old), list(old - new)
                if put or cut:
                    break
            main_has, trial_has = self.lines(main, exact), self.lines(trial, exact)
            if not exact:
                makers.update((line, step.commit) for line in put)
                cutters.update((line, step.commit) for line in cut)
            # what is left of this change on main today, and what of that the trial result takes away
            added = [n for n in put if main_has[n] > old[n]]
            gone = [n for n in added if trial_has[n] <= old[n]]
            removed = [n for n in cut if main_has[n] < old[n]]
            back = [n for n in removed if trial_has[n] >= old[n]]
            # its own older text is missing too, if an earlier landing is undone with it
            waived = [n for n in removed if n in undone and n not in back]
            if (gone or back) and len(gone) == len(added) and len(back) + len(waived) == len(removed):
                if not removed and 4 * sum(1 for n in gone if n in self.fresh) >= 3 * len(gone):
                    continue  # moved to another file
                undone.update(put)
                whole.add(step.commit.sha)
                self.found.append((step.commit, path, "it took this file away, and it would be back" if step.mode == NONE else
                                   "undone: the text from before it is back" if removed else
                                   "the version that it added would be replaced" if self.text.get(step.new) is None else
                                   "all %d line(s) that it added would be gone, such as \"%s\"" % (len(gone), short(gone[0]))))
            elif gone and not exact and len(gone) == len(added) and self.lost_in_conflict(path, step.commit, gone, cutters):
                self.found.append((step.commit, path, "its %d line(s) are gone, and what stands there was written before it landed: a "
                                   "conflict settled with the branch's side?" % len(gone)))
            elif step.old_mode != step.mode == main_mode and step.old_mode == mode != NONE:
                self.found.append((step.commit, path, "it took this file away, and it would be back with other text"
                                   if step.mode == NONE else "its change of the file mode is undone"))
        self.judge_places(path, makers, cutters, whole)

    def judge_places(self, path, makers, cutters, whole):
        """One place put back, such as a single figure, while the rest of that landing stays."""
        main, trial = self.files[path][2:]
        before, found = self.lines(main), {}
        for was, now in self.places(main, trial):
            # where something new stands too, it is an edit: then only a figure that is put back counts
            alike = similar if all(n in cutters for n in now) else same_but_figures
            for line in (n for n in now if n in cutters and not before[n]):  # a line that main has elsewhere proves nothing
                self.clock.left()
                for own in was:
                    maker = makers.get(own)
                    if maker and maker.sha not in whole and maker.when >= cutters[line].when and alike(own, line):
                        found.setdefault(maker, []).append((own, line))
                        break
        for commit, pairs in found.items():
            self.found.append((commit, path, "put back in %d line(s): \"%s\" becomes \"%s\" again" % (
                (len(pairs),) + pair(*pairs[0]))))

    def places(self, main, trial):
        """The places that differ: (lines on main, lines in the trial result) between the same two neighbours."""
        if (main, trial) in self.counts:
            return self.counts[main, trial]
        found = []
        for blob, other in ((main, trial), (trial, main)):
            changed, ends = self.lines(blob) - self.lines(other), collections.defaultdict(dict)
            last, block = b"", []
            for row in (self.text.get(blob) or b"").split(b"\n") + [b"end"]:
                row = self.bare.get(row, b"") if row != b"end" else b"end"
                if row and row in changed:
                    block.append(row)
                elif row:
                    ends[last, row][tuple(block)] = True
                    last, block = row, []
            found.append(ends)
        self.counts[main, trial] = [(was, now) for key in found[0] if key in found[1] and self.clock.left()
                                    for was in found[0][key] if was for now in found[1][key]]
        return self.counts[main, trial]

    def lost_in_conflict(self, path, commit, gone, older):
        """Were these lines lost in settling a conflict? Then what stands there now is older text, or was written
        on the branch before they landed, and no later commit of the branch took them out."""
        early, rebased = set(), False
        for written, files in self.branch:
            if path in files:
                self.load([files[path][::2], files[path][1::2]])
                had, has = self.lines(files[path][2]), self.lines(files[path][3])
                if written < commit.when:
                    early.update(has - had)
                if any(had[n] > has[n] for n in gone):
                    if written >= commit.when:
                        return False
                    rebased = True
        # after a rebase, a single line can as well be a value that its author has measured again
        if not early or rebased and len(gone) < 2:
            return False
        there = [now for was, now in self.places(*self.files[path][2:]) if set(was) & set(gone)]
        return any(there) and all(n in early or n in older for now in there for n in now)


def doubled(names, before, added):
    """[(folder, number, files)] where an added file has the number of another file in its folder, and
    [folders] where numbers repeat anyway, as in 001_up.sql and 001_down.sql or in names with a year."""
    def numbers(paths):
        found = collections.defaultdict(lambda: collections.defaultdict(dict))
        for path in paths:
            folder, _, name = path.rpartition("/")
            m = NUMBER.match(name)
            if folder in folders and m and not DATE.match(name):
                # 0017-a.md and 0017-a.html belong together, 0017.md and 0017.html too, and 17 is 0017.
                # 001.users.sql and 001.orders.sql do not: there the first dot ends the number, not the name
                rest = name[m.end():]
                title = rest.partition(".")[0] if "." in rest or m.group()[-1] != "." else ""
                found[folder][int(m.group(1))].setdefault((m.group(1), title), []).append(path)
        return found
    folders = {p.rpartition("/")[0] for p in added if NUMBER.match(p.rpartition("/")[2])}
    old, new, clashes, usual = numbers(before), numbers(names), [], []
    for folder in sorted(new):
        repeats = sum(1 for stems in old[folder].values() if len(stems) > 1)
        if repeats and 2 * repeats >= len(old[folder]):
            usual.append(folder)
            continue
        for number, stems in sorted(new[folder].items()):
            paths = [p for stem in stems.values() for p in stem]
            if len(stems) > 1 and set(paths) & set(added):
                clashes.append((folder, number, sorted(paths)))
    return clashes, usual


class Check:
    PR = "number,title,body,state,headRefName,headRefOid,baseRefName,isCrossRepository"

    def __init__(self, a):
        self.a, self.clock = a, Clock(a.seconds)
        self.stop, self.unread, self.skipped, self.warnings, self.did = [], [], [], 0, []
        self.pr, self.scratch, self.compare = None, None, None
        self.todo, self.folder, self.branch, self.source = [], None, "", None

    def git(self, *args, **kw):
        return self.clock.call(["git"] + QUIET + list(args), **kw)

    def gh(self, *args):
        return json.loads(self.clock.call(["gh"] + list(args) + ["--repo", self.repo()])[1])

    def repo(self):
        return self.a.repo or address(self.git("config", "--get", "remote.%s.url" % self.a.remote)[1].strip())

    def warn(self, text, more=()):
        """One warning, with the lines that belong to it."""
        self.warnings += 1
        print("WARNING  " + text)
        more = list(more)
        most = len(more) if self.a.all else SHOWN
        for line in more[:most]:
            print("  - " + line)
        if len(more) > most:
            print("  - and %d more: --all shows them" % (len(more) - most))

    def attempt(self, what, read):
        """One check. If something can't be read, say so and go on with the next one."""
        try:
            return read()
        except Skipped:
            self.skipped.append(what)
            return None
        except Unread as e:
            why = str(e)
        except (KeyError, TypeError, ValueError, IndexError, AttributeError, StopIteration) as e:
            why = "an answer that this program does not understand (%s: %s)" % (type(e).__name__, shown(str(e)[:80]))
        self.unread.append("%s: %s" % (what, why))
        return None

    def run(self, steps):
        """The checks, one after another. What time does not allow is named."""
        self.todo = [what for what, _ in steps]
        try:
            for what, read in steps:
                self.attempt(what, read)
                self.todo.pop(0)
        except OutOfTime:
            self.unread.append("stopped after %g seconds, not checked: %s. Give it more with --seconds" % (
                self.a.seconds, "; ".join(self.todo)))
        finally:
            if self.scratch:
                self.scratch.remove()

    def verdict(self):
        if self.did:
            print("\nChecked in %.1f s: %s." % (time.monotonic() - self.clock.start, "; ".join(self.did)))
        for line in self.unread:
            print("COULD NOT READ  " + line)
        if self.skipped:
            print("NOT CHECKED, because of that: " + "; ".join(self.skipped))
        for line in self.stop:
            print("STOP     " + line)
        if self.stop:
            return EXIT_STOP
        if self.unread or self.skipped:
            print("NOT EVERYTHING WAS CHECKED, so this is no pass. %d warning(s) so far." % self.warnings)
            return EXIT_UNREAD
        return EXIT_OK

    # --- before a pull request lands -----------------------------------------------------------

    def landing(self):
        self.run([("the folder", self.read_folder), ("the pull request", self.read_pr), ("the remote", self.read_remote),
                  ("open pull requests based on this branch", self.read_dependents),
                  ("the trial merge with main", self.read_trial), ("closing words in commit messages", self.read_messages),
                  ("files that would vanish", self.read_files), ("doubled numbers", self.read_numbers),
                  ("landed work that would be undone", self.read_undone)])
        if self.compare:
            print("\nIt can't see:")
            for line in CANNOT_SEE.splitlines():
                print("  - " + line)
        code = self.verdict()
        if code == EXIT_OK:
            print("%d warning(s). Decide for each one whether it is meant." % self.warnings if self.warnings else
                  "Nothing to warn about, within what it can see.")
        return code

    def read_folder(self):
        self.folder = self.git("rev-parse", "--verify", "HEAD^{commit}")[1].strip()
        self.branch = self.git("symbolic-ref", "--quiet", "--short", "HEAD", ok=(0, 1))[1].strip()

    def read_pr(self):
        if self.a.number:
            self.pr = self.gh("pr", "view", str(self.a.number), "--json", self.PR)
        else:
            if not self.branch:
                raise Unread("this folder is on no branch: give the number of the pull request")
            found = [p for p in self.whole(self.gh("pr", "list", "--head", self.branch, "--state", "open", "--limit", str(PAGE), "--json", self.PR))
                     if not p["isCrossRepository"] or p["headRefOid"] == self.folder]
            if len(found) != 1:
                raise Unread("%s open pull request(s) from the branch %s: give its number" % (len(found) or "no", shown(self.branch)))
            self.pr = found[0]
        print("Pull request #%d: %s" % (self.pr["number"], shown(self.pr["title"])))
        if self.pr["state"] != "OPEN":
            self.unread.append("the landing: #%d is %s already, so there is nothing left to check before it" % (
                self.pr["number"], self.pr["state"]))
        for where in ("title", "body"):
            self.closing("the " + where.replace("body", "description"), self.pr[where] or "")
        self.did.append("title and description")

    def closing(self, where, text):
        # a sentence that goes on in the next line: "does not" may stand at the end of the line before
        for line in re.sub(r"[ \t\r]*\n[ \t]*(?=[a-z])", " ", text).splitlines():
            for m in CLOSING.finditer(line):
                words = shown(" ".join(m.group().split()))
                if NOT.search(line[:m.start()]):
                    self.warn("\"%s\" in %s closes the issue although \"not\" stands before it: GitHub reads only these words" % (words, where))
                else:
                    print("CLOSES   \"%s\" in %s closes that issue on landing. Does this do all of its work?" % (words, where))

    def read_remote(self):
        """What the remote has now, not what this clone remembers of it. And is it what this folder has?"""
        self.base = self.a.base or self.pr and self.pr["baseRefName"]
        name = self.pr["headRefName"] if self.pr else self.branch
        self.source = "refs/pull/%d/head" % (self.pr["number"] if self.pr else self.a.number) if self.pr or self.a.number else None
        # without gh, and for the branch of a fork, this is where GitHub keeps what was pushed
        mine = self.source if self.a.number and not self.pr or self.pr and self.pr["isCrossRepository"] else "refs/heads/" + name
        there, default = {}, None
        for line in self.git("ls-remote", "--symref", "--", self.a.remote, "HEAD", *(
                [mine] if name or self.source else []), *(["refs/heads/" + self.base] if self.base else ["refs/heads/*"]))[1].split("\n"):
            sha, _, ref = line.partition("\t")
            if sha.startswith("ref: ") and ref == "HEAD":
                default = sha[len("ref: refs/heads/"):]
            elif ref:
                there[ref] = sha
        self.base = self.base or default
        self.main = there.get("refs/heads/%s" % self.base)
        pushed = there.get(mine)
        have = [("this folder", None if self.a.any_folder else self.folder), ("the pushed branch", pushed),
                ("the pull request", self.pr and self.pr["headRefOid"])]
        # what GitHub would merge, else what is pushed, else what is here
        self.head = next((sha for _, sha in reversed(have) if sha), None)
        if len({sha for _, sha in have if sha}) > 1:
            self.stop.append("not the same commit: %s. Push, or pull, or go to the right folder. For somebody else's pull request "
                             "add --any-folder. Just pushed? GitHub needs some seconds." % ", ".join(
                                 "%s is at %s" % (who, sha[:12]) for who, sha in have if sha))
        elif not pushed and (name or self.source):
            self.stop.append("%s is not on %s: push it first" % (shown(re.sub("^refs/heads/", "the branch ", mine)), self.a.remote))
        if not self.main:
            raise Unread("%s has no branch %s" % (self.a.remote, shown(self.base or "that it calls its main one")))
        if not self.head:
            raise Unread("nothing says which commit would be merged")
        if default and self.base != default:
            print("Compared with %s, the base of this pull request, not with %s." % (shown(self.base), shown(default)))

    def read_dependents(self):
        if not self.pr or self.pr["isCrossRepository"]:
            if self.pr:
                return  # nobody can base a pull request here on a branch of a fork
            raise Skipped()
        found = self.based_on(self.pr["headRefName"])
        if found:
            self.warn("%d open pull request(s) are based on this branch. Move them to %s before the branch is deleted, or GitHub may "
                      "close them" % (len(found), shown(self.pr["baseRefName"])), found)
        self.did.append("pull requests based on it")

    def whole(self, found):
        if len(found) >= PAGE:
            self.unread.append("a list of pull requests: a full page of %d, there may be more" % PAGE)
        return found

    def based_on(self, branch):
        found = self.whole(self.gh("pr", "list", "--base", branch, "--state", "open", "--limit", str(PAGE), "--json", "number,title"))
        return ["#%d %s" % (p["number"], shown(p["title"])) for p in found]

    def needs(self, *names):
        if not all(getattr(self, name, None) for name in names):
            raise Skipped()

    def read_trial(self):
        self.needs("main", "head")
        version = self.clock.call(["git", "version"])[1]
        m = re.search(r"(\d+)\.(\d+)", version)
        if not m or (int(m.group(1)), int(m.group(2))) < (2, 38):
            raise Unread("%s can't merge on trial, that needs git 2.38 or later" % shown(version.strip()))
        if self.git("rev-parse", "--is-shallow-repository")[1].strip() != "false":
            raise Unread("this clone has only a part of the history (shallow): run `git fetch --unshallow %s` first" % self.a.remote)
        for sha, source in ((self.main, "+refs/heads/%s:refs/remotes/%s/%s" % (self.base, self.a.remote, self.base)),
                            (self.head, self.source)):
            if source and self.git("cat-file", "-e", sha + "^{commit}", ok=(0, 1, 128))[0]:
                self.git("fetch", "--quiet", "--no-tags", "--no-prune", "--no-recurse-submodules", "--no-write-fetch-head", "--",
                         self.a.remote, source)
        out = self.git("rev-parse", "--path-format=absolute", "--show-object-format", "--git-path", "objects")[1]
        kind, _, objects = out[:-1].partition("\n")
        self.scratch = Scratch(self.clock, objects, kind)
        for sha in (self.main, self.head):
            self.scratch.git("cat-file", "-e", sha + "^{commit}")
        code, out = self.scratch.git("merge-tree", "--write-tree", "-z", "--name-only", "--no-messages", self.main, self.head, ok=(0, 1))
        tree, *files = out.rstrip("\0").split("\0")
        self.did.append("%s at %s against the trial merge of %s" % (shown(self.base), self.main[:12], self.head[:12]))
        if code:
            # the tree that git writes then is full of conflict marks, so nothing may be read from it
            self.warn("CONFLICT with %s, so there is no trial result. Merge %s in, then run this again" % (
                shown(self.base), shown(self.base)), [shown(f) for f in files])
            raise Unread("a conflict in %d file(s)" % len(files))
        self.trial = tree

    def read_messages(self):
        self.needs("scratch")
        rows = [r for r in self.scratch.git("log", "-z", "--no-show-signature", "--format=%h%x02%B", self.main + ".." + self.head)[1].split("\0") if r]
        for row in rows:
            sha, _, text = row.partition("\x02")
            self.closing("the message of commit " + sha, text)
        self.did.append("%d commit message(s)" % len(rows))

    def read_files(self):
        self.needs("trial")
        c = Compare(self.scratch.git, self.main, self.trial, self.a.days, self.clock)
        c.read()
        self.compare = c
        if not c.files:
            self.warn("it would change nothing on %s. Has it landed already?" % shown(self.base))
        if c.vanished:
            self.warn("%d file(s) would vanish from %s" % (len(c.vanished), shown(self.base)), (
                shown(p) + (", last changed by " + self.name(c.steps[p][0].commit) if p in c.steps else "") for p in sorted(c.vanished)))
        for old, new in sorted(c.moved.items())[:None if self.a.all else SHOWN]:
            print("MOVED    %s to %s" % (shown(old), shown(new)))
        self.did.append("%d changed file(s)" % len(c.files))

    def read_undone(self):
        self.needs("compare")
        c = self.compare
        try:
            c.read_branch(self.head)
            c.judge_all()
        finally:
            self.report_undone(c)

    def name(self, commit):
        subject = commit.subject
        if len(subject) > 100:  # the number of the pull request stands at the end
            subject = subject[:90].strip() + "... " + "".join(re.findall(r"\(#\d+\)$", subject))
        return "%s %s \"%s\"" % (commit.sha[:9], commit.day, shown(subject.strip()))

    def report_undone(self, c):
        landed = collections.defaultdict(list)
        for commit, path, why in c.found:
            landed[commit].append("%s: %s" % (shown(path), why))
        order = sorted(landed, key=lambda commit: -commit.when)
        most = len(order) if self.a.all else SHOWN
        for commit in order[:most]:
            self.warn("undoes landed work: " + self.name(commit), landed[commit])
        if len(order) > most:
            self.warnings += len(order) - most
            print("WARNING  and %d more landed commits: --all shows them" % (len(order) - most))
        self.did.append("%d landed commit(s) in those files since %s, the last %d days of %s" % (
            len(c.commits), time.strftime("%Y-%m-%d", time.gmtime(c.since)), self.a.days, shown(self.base)))
        wanted = len([p for p in c.steps if c.files[p][1] != NONE])
        if c.judged < wanted:
            self.did.append("ONLY %d of the %d files that others changed too, the newest work first" % (c.judged, wanted))
        if c.cut:
            self.unread.append("%d older landings in files that change very often: it looks at the newest %d in each. "
                               "A smaller --days covers less time, but all of it" % (c.cut, LANDINGS))

    def read_numbers(self):
        self.needs("compare")
        c = self.compare
        after, before = (self.scratch.git("ls-tree", "-r", "-z", "--name-only", t)[1].split("\0") for t in (self.trial, self.main))
        clashes, usual = doubled(after, before, c.added)
        if clashes:
            self.warn("two files with one number: the one that landed first keeps it", (
                "%d in %s: %s" % (n, shown(folder or "the top folder"), ", ".join(shown(p.rpartition("/")[2]) for p in paths[:4]))
                for folder, n, paths in clashes))
        self.did.append("numbers at the front of %d new file name(s)" % len(c.added) + (
            ", but not in %s, where numbers repeat anyway" % ", ".join(shown(f or "the top folder") for f in usual[:3]) if usual else ""))

    # --- before a branch is deleted ------------------------------------------------------------

    def deletion(self):
        self.tip = None
        self.run([("the remote", self.read_tip), ("open pull requests based on it", self.read_based), ("its own pull request", self.read_own)])
        code = self.verdict()
        name = self.a.before_delete
        if code != EXIT_OK:
            print("Do not delete %s." % shown(name))
        elif self.tip:
            print("Nothing needs it on the remote. Delete it with this command, which refuses if somebody pushes first:\n"
                  "git push --force-with-lease=%s %s --delete %s" % (
                      shlex.quote("refs/heads/%s:%s" % (name, self.tip)), shlex.quote(self.a.remote), shlex.quote("refs/heads/" + name)))
        else:
            print("There is nothing to delete.")
        return code

    def read_tip(self):
        ref = "refs/heads/" + self.a.before_delete
        for line in self.git("ls-remote", "--", self.a.remote, ref)[1].split("\n"):
            sha, _, name = line.partition("\t")
            if name == ref:
                self.tip = sha
        print("%s is at %s on %s." % (shown(self.a.before_delete), self.tip[:12], self.a.remote) if self.tip else
              "%s is not on %s (any more)." % (shown(self.a.before_delete), self.a.remote))
        self.did.append("the branch on the remote")
        self.tip_read = True

    def read_based(self):
        found = self.based_on(self.a.before_delete)
        if found:
            self.stop.append("%d open pull request(s) are based on it, and GitHub may close them: %s. Move each with "
                             "`gh pr edit <n> --base <main branch>` first" % (len(found), ", ".join(found[:5])))
        self.did.append("open pull requests based on it")

    def read_own(self):
        self.needs("tip_read")
        own = [p for p in self.whole(self.gh("pr", "list", "--head", self.a.before_delete, "--state", "all", "--limit", str(PAGE), "--json",
                                             "number,state,headRefOid,baseRefName,isCrossRepository")) if not p["isCrossRepository"]]
        self.did.append("%d pull request(s) from it" % len(own))
        merged = [p for p in own if p["state"] == "MERGED"]
        if any(p["state"] == "OPEN" for p in own):
            self.stop.append("#%d from this branch is still open, not merged" % next(p["number"] for p in own if p["state"] == "OPEN"))
        elif not merged:
            self.stop.append("no pull request from this branch is merged")
        elif self.tip and self.tip not in [p["headRefOid"] for p in merged]:
            self.stop.append("somebody pushed since: the branch is at %s, and #%d merged %s" % (
                self.tip[:12], merged[0]["number"], merged[0]["headRefOid"][:12]))
        else:
            p = next(p for p in merged if not self.tip or p["headRefOid"] == self.tip)
            print("#%d merged it into %s." % (p["number"], shown(p["baseRefName"])))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("number", nargs="?", type=int, help="the pull request. Default: the open one of the branch in this folder")
    p.add_argument("--before-delete", metavar="BRANCH", help="check whether this branch may be deleted, and nothing else")
    p.add_argument("--any-folder", action="store_true", help="this folder holds something else: compare only the pushed branch and the pull request")
    p.add_argument("--base", help="the branch it lands on. Default: the pull request's own base, else the remote's main branch")
    p.add_argument("--remote", default="origin", help="default: origin")
    p.add_argument("--repo", metavar="OWNER/NAME", help="for gh. Default: from the remote's address")
    p.add_argument("--days", type=int, default=60, help="how far back landed commits count, from the newest one. Default: 60")
    p.add_argument("--seconds", type=float, default=60, help="for the whole run. Default: 60")
    p.add_argument("--all", action="store_true", help="print every line")
    a = p.parse_args(argv)
    if a.days < 1 or not 0 < a.seconds < 100000 or a.before_delete == "" or a.remote.startswith("-") or a.number is not None and a.number < 1:
        p.error("--days, --seconds and the number must be above 0, and names must not be empty or start with a dash")
    if a.before_delete and (a.number or a.base or a.any_folder):
        p.error("--before-delete takes a branch and no pull request: it finds that itself")
    check = Check(a)
    return check.deletion() if a.before_delete else check.landing()


def ended(number, frame):
    sys.exit(128 + number)  # so that the scratch folder goes and git is ended


if __name__ == "__main__":
    for ending in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(ending, ended)
    try:
        sys.stdout.reconfigure(errors="backslashreplace")
        code = main()
        sys.stdout.flush()
    except KeyboardInterrupt:
        code = 130
    except Exception as e:  # python would end with 1, and that means STOP here
        try:
            print("COULD NOT READ  the program itself failed (%s: %s). This is no pass." % (type(e).__name__, ascii(str(e))[:200]), flush=True)
        except OSError:
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())  # nobody reads the answer any more
        code = EXIT_UNREAD
    sys.exit(code)
