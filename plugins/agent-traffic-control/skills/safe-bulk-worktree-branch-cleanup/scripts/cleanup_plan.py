#!/usr/bin/env python3
"""Which worktrees and branches can be deleted without losing anything? It deletes and changes nothing.

    git fetch --all --no-prune
    python3 cleanup_plan.py --keep my-branch

One line for each worktree, local branch and remote branch, then the reason:

  SAFE         what it holds is also somewhere that stays; the line says where
  KEEP         deleting it loses work, breaks something, or may disturb somebody
  ASK          only a person can decide
  CANNOT READ  something did not answer or this clone is out of date, so nothing is known

After the lines: the counts, what it did not look at, and the commands that make backup refs.
A branch that is checked out is KEEP: remove its worktree, then run this again.
It needs git 2.36 or later and, for pull requests, `gh` logged in. It does not fetch.

Exit status: 0 everything was read, 4 something could not be read, 2 a wrong call, 1 the program
itself failed. 0 does not mean that everything is SAFE.
"""
import argparse
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor

SAFE, KEEP, ASK, CANNOT = "SAFE", "KEEP", "ASK", "CANNOT READ"
EXIT_OK, EXIT_WRONG_CALL, EXIT_UNREAD = 0, 2, 4
WORKERS = 6
GH_SECONDS = 180     # the list of all pull requests is one long call
OPEN_LIMIT = 1000    # a full page is not the whole list
FETCH = "run `git fetch --all --no-prune`, then this again"

# --no-optional-locks: `git status` must not write into somebody else's worktree. The file-watching
# service would be started by a read, and lazy fetching would download.
GIT = ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "-c", "core.untrackedCache=false"]
DROP = ("GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_COMMON_DIR GIT_OBJECT_DIRECTORY GIT_NAMESPACE GIT_PREFIX "
        "GIT_ALTERNATE_OBJECT_DIRECTORIES GIT_SHALLOW_FILE GIT_GRAFT_FILE GH_REPO GH_FORCE_TTY CLICOLOR_FORCE").split()
ADD = {"GIT_NO_LAZY_FETCH": "1", "GIT_NO_REPLACE_OBJECTS": "1", "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C",
       "GH_PROMPT_DISABLED": "1", "GH_NO_UPDATE_NOTIFIER": "1", "NO_COLOR": "1"}

GOING_ON = {"MERGE_HEAD": "a merge", "rebase-merge": "a rebase", "rebase-apply": "a rebase", "BISECT_LOG": "a bisect",
            "CHERRY_PICK_HEAD": "a cherry-pick", "REVERT_HEAD": "a revert", "sequencer": "a cherry-pick or revert",
            "NOTES_MERGE_PARTIAL": "a merge of notes", "index.lock": "a git command (index.lock)"}
SECRET = re.compile(r"(^|/)\.env|\.(pem|key|p12|tfvars)$|secret|credential", re.I)
REBUILT = re.compile(r"(^|/)(node_modules|__pycache__|\.DS_Store|\.pytest_cache|\.venv|venv)(/|$)|\.pyc$")

# some versions of git say this after the remote's trunk was renamed; the pointer itself holds no work
HARMLESS = re.compile(r"warning: ignoring (broken ref|dangling symref) refs/remotes/[^/]+/HEAD$")

NOT_LOOKED_AT = """\
a session or program that uses a worktree and has written nothing lately: ask before you remove one
inside folders that git ignores or does not track: only the folder is named
what a clean filter strips on commit, such as notebook outputs: git calls the file clean
commits that only a reflog remembers (amended, reset, or made on a detached HEAD and left)
stashes: they belong to the whole clone and stay when a worktree or branch goes
settings that go too: a worktree's own (`git config --worktree`) and a branch's description
other clones and other computers
whether a branch is still in use, for instance a develop or release branch with nothing new on it: --keep it
a merge that was undone on the trunk later: its commits are in the history, the change is not"""


class Unread(Exception):
    pass


def call(cmd, seconds, ok=(0,), warnings=True):
    """(exit status, what it printed). A call that fails, warns or takes too long raises Unread."""
    env = {k: v for k, v in os.environ.items() if k not in DROP}
    env.update(ADD)
    name = cmd[0] if cmd[0] != "git" else "git " + next(
        (w for w in cmd[len(GIT):] if w in ("ls-remote", "worktree", "status", "ls-files", "for-each-ref", "merge-base",
                                            "rev-list", "rev-parse", "cat-file", "config")), "")
    try:
        p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             env=env, start_new_session=True)
    except OSError as e:
        raise Unread("%s did not start: %s" % (name, e.strerror))
    try:
        out, err = p.communicate(timeout=seconds)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            p.kill()
        try:
            p.communicate(timeout=2)
        except subprocess.TimeoutExpired:
            pass  # stuck inside the system, as on a cloud drive: leave it
        raise Unread("%s took longer than %d s" % (name, seconds))
    said = [line for line in os.fsdecode(err).strip().splitlines() if not HARMLESS.match(line)]
    if p.returncode not in ok:
        raise Unread("%s failed: %s" % (name, shown((said or ["exit %d" % p.returncode])[0][:160])))
    if said and p.returncode == 0 and not warnings:
        # `git status` only warns about a folder that it may not open, and then calls the worktree clean
        raise Unread("%s warned: %s" % (name, shown(said[0][:160])))
    return p.returncode, os.fsdecode(out)


def shown(text):
    """A name on one line: a newline in a path must not be able to print a line of its own."""
    return text if text.isprintable() and text == text.strip() else ascii(text)


def lines(out):
    """Not splitlines(): that also breaks at characters which a branch name may hold."""
    return [line for line in out.split("\n") if line]


def few(names):
    """How many, and three of them: likely secrets first, things that a build makes again last."""
    names = sorted(set(names), key=lambda n: (not SECRET.search(n), bool(REBUILT.search(n)), n))
    return "%d (%s%s)" % (len(names), ", ".join(shown(n) for n in names[:3]), ", ..." if len(names) > 3 else "")


def fold(name):
    """The same for two names that are one file on a disk that ignores capitals, as on most Macs."""
    return unicodedata.normalize("NFD", name).casefold()


def inside(path, folder):
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def address(url):
    """HOST/OWNER/NAME for gh, from https://host/owner/name.git or git@host:owner/name.git."""
    m = re.match(r"^(?:(?:https?|ssh|git)://(?:[^@/]*@)?([^/:]+)(?::\d+)?/|(?:[^@/:]+@)?([^/:]+):(?!//))"
                 r"([^/]+)/([^/]+?)(?:\.git)?/?$", url)
    if not m:
        raise Unread("the remote's address is not one of GitHub's; if it is, pass --github OWNER/NAME")
    host = (m.group(1) or m.group(2)).lower()
    host = {"ssh.github.com": "github.com", "www.github.com": "github.com"}.get(host, host)
    # a host without a dot is a short name from the ssh or git settings
    return "/".join(([host] if "." in host else []) + [m.group(3), m.group(4)])


class Plan:
    def __init__(self, a):
        self.a, self.unread, self.rows, self.memo = a, [], [], {}
        self.mine = "refs/remotes/%s/" % a.remote
        self.common = self.git("rev-parse", "--path-format=absolute", "--git-common-dir")[1][:-1]

    def git(self, *args, **kw):
        return call(GIT + list(args), self.a.seconds, warnings="ls-remote" in args, **kw)

    def trying(self, what, read, instead=None):
        """Read one thing. If that fails, say so once and carry on with None."""
        try:
            return read()
        except Unread as e:
            why = str(e)
        except (KeyError, TypeError, ValueError, IndexError, AttributeError) as e:
            why = "an answer that this program does not understand (%s)" % type(e).__name__
        self.unread.append("%s: %s" % (what, why))
        return instead

    # --- what is read once ---------------------------------------------------------------------

    def read_all(self):
        with ThreadPoolExecutor(WORKERS) as pool:
            jobs = [pool.submit(self.trying, *job) for job in (
                ("the remote %s" % self.a.remote, self.read_remote), ("branches", self.read_refs),
                ("worktrees", self.read_worktrees), ("open pull requests", self.read_open),
                ("all pull requests", self.read_prs))]
            remote, refs, self.worktrees, self.open, prs = [j.result() for j in jobs]
        self.live, self.default, self.trunk, self.trunk_sha = remote or (None, None, self.a.trunk, None)
        self.heads, self.tracking, self.others, self.doubtful = refs or ({}, {}, [], set())
        self.prs, self.prs_complete = prs or ([], False)
        # only what is the head of a pull request is one: a branch can have such a name too, and get lost
        oids = {p["oid"] for p in self.prs}
        self.fetched_prs = {n for n in self.doubtful - set(self.live or {}) if self.tracking[n] in oids}
        self.in_trunk_refs = None
        if self.trunk_sha:
            self.in_trunk_refs = self.trying("the trunk", self.read_trunk)

    def read_remote(self):
        """What the remote has now, not what this clone remembers of it."""
        live, default = {}, None
        out = self.git("ls-remote", "--symref", "--", self.a.remote, "HEAD", "refs/heads/*")[1]
        for line in lines(out):
            sha, ref = line.split("\t")
            if sha.startswith("ref: refs/heads/") and ref == "HEAD":
                default = sha[len("ref: refs/heads/"):]
            elif ref.startswith("refs/heads/"):
                live[ref[len("refs/heads/"):]] = sha
        trunk = self.a.trunk or default
        if trunk not in live:
            raise Unread("it does not say which branch is the trunk" if not trunk else
                         "it has no branch %s, the trunk" % shown(trunk))
        return live, default, trunk, live[trunk]

    def read_trunk(self):
        if not self.has(self.trunk_sha):
            raise Unread("the remote has it at %s, which this clone does not have: %s" % (self.trunk_sha[:12], self.fetch()))
        return set(self.git("for-each-ref", "--merged=" + self.trunk_sha, "--format=%(objectname)",
                            "refs/heads", "refs/remotes")[1].split())

    def read_refs(self):
        heads, tracking, others, doubtful, places = {}, {}, [], set(), []
        for spec in lines(self.git("config", "--get-all", "remote.%s.fetch" % self.a.remote, ok=(0, 1))[1]):
            source, _, target = spec.lstrip("+").partition(":")
            if source.startswith("refs/") and not source.startswith("refs/heads/") and target:
                places.append(target.partition("*"))  # for instance pull requests, among the remote's branches
        out = self.git("for-each-ref", "--format=%(refname)%00%(objectname)%00%(symref)%00%(upstream:remotename)%00"
                       "%(upstream:remoteref)", "refs/heads", "refs/remotes")[1]
        for line in lines(out):
            ref, sha, symref, remote, upstream = line.split("\0")
            if ref.startswith("refs/heads/"):
                name = ref[len("refs/heads/"):]
                follows = upstream[len("refs/heads/"):] if remote == self.a.remote else name
                heads[name] = (sha, follows)
            elif symref:
                continue
            elif ref.startswith(self.mine):
                tracking[ref[len(self.mine):]] = sha
                if any(ref.startswith(start) and ref.endswith(end) for start, _, end in places):
                    doubtful.add(ref[len(self.mine):])
            else:
                others.append(ref)
        return heads, tracking, others, doubtful

    def read_worktrees(self):
        rows = []
        for part in self.git("worktree", "list", "--porcelain", "-z")[1].split("\0\0"):
            if part:
                row = dict((f.split(" ", 1) + [""])[:2] for f in part.split("\0"))
                row["path"] = row["worktree"]
                row["branch"] = row.get("branch", "")[len("refs/heads/"):]
                rows.append(row)
        rows[0]["main"] = True
        return rows

    def gh(self, state, limit):
        url = self.git("config", "--get", "remote.%s.url" % self.a.remote)[1].strip()
        repo = self.a.github or address(url)
        owner = (re.findall(r"[/:]([^/:]+)/[^/]+$", url) or [""])[0].lower()
        out = call(["gh", "pr", "list", "--repo", repo, "--state", state, "--limit", str(limit), "--json",
                    "number,state,headRefName,headRefOid,baseRefName,isCrossRepository,headRepositoryOwner,mergeCommit"],
                   max(GH_SECONDS, self.a.seconds))[1]
        prs = []
        for r in json.loads(out):
            login = (r["headRepositoryOwner"] or {}).get("login", "")
            prs.append({"n": "#%d" % r["number"], "state": r["state"], "head": r["headRefName"], "oid": r["headRefOid"],
                        "base": r["baseRefName"], "merge": (r["mergeCommit"] or {}).get("oid"),
                        # a branch of the same name in somebody's fork is a different branch
                        "own": not r["isCrossRepository"] or login.lower() == owner})
        return prs

    def read_open(self):
        prs = self.gh("open", OPEN_LIMIT)
        if len(prs) >= OPEN_LIMIT:
            raise Unread("a full page of %d: there may be more" % OPEN_LIMIT)
        return prs

    def read_prs(self):
        prs = self.gh("all", self.a.pr_limit)
        if len(prs) < self.a.pr_limit:
            return prs, True
        self.unread.append("all pull requests: a full page of %d, so there may be more: raise --pr-limit" % len(prs))
        return prs, False

    # --- one commit ----------------------------------------------------------------------------

    def once(self, key, read):
        if key not in self.memo:
            self.memo[key] = read()
        return self.memo[key]

    def has(self, sha):
        return self.once(sha, lambda: self.git("cat-file", "-e", sha + "^{commit}", ok=(0, 1, 128))[0] == 0)

    def fetch(self):
        """What brings this clone up to date. A clone of one branch never gets the others by fetching."""
        specs = self.once("specs", lambda: lines(self.git(
            "config", "--get-all", "remote.%s.fetch" % self.a.remote, ok=(0, 1))[1]))
        if any(s.lstrip("+").partition(":")[0] in ("refs/heads/*", "refs/*") for s in specs):
            return FETCH
        return "this clone follows only some branches: run `git remote set-branches %s '*'` first, then %s" % (
            shown(self.a.remote), FETCH[len("run "):])

    def holds(self, newer, older):
        """Is every commit of `older` also in `newer`? Both must be here."""
        return newer == older or self.once((newer, older), lambda: self.git(
            "merge-base", "--is-ancestor", older, newer, ok=(0, 1))[0] == 0)

    def judge(self, sha, names, lean):
        """Would the work in this commit survive? `lean` lets it count on a remote branch that is KEEP.
        Remote branches never do that, so two branches can't make each other SAFE."""
        if self.in_trunk_refs is None:
            return CANNOT, "the trunk was not read: the end says why"
        if sha in self.in_trunk_refs or self.holds(self.trunk_sha, sha):
            return SAFE, "all its commits are in %s/%s" % (self.a.remote, shown(self.trunk))
        elsewhere, missing, later = [], [], []
        about = [p for p in self.prs if p["oid"] == sha or p["own"] and p["head"] in names]
        for p in (p for p in about if p["state"] == "MERGED"):
            if p["oid"] != sha and not self.has(p["oid"]):
                missing.append(p)
            elif not self.holds(p["oid"], sha):
                later.append(p)
            elif p["merge"] and self.has(p["merge"]) and self.holds(self.trunk_sha, p["merge"]):
                return SAFE, "%s merged all its commits into %s (merge commit %s)" % (
                    p["n"], shown(p["base"]), p["merge"][:12])
            else:
                elsewhere.append(p)
        if lean:
            kept = [n for n in (r[len(self.mine):] for r in self.containing(sha, self.mine))
                    if self.verdicts.get(("remote", n)) == KEEP and self.live.get(n) == self.tracking.get(n)]
            if kept:
                name = next((n for n in kept if n in names), kept[0])
                return SAFE, "all its commits are on %s/%s, which is KEEP: true only while that branch stays" % (
                    self.a.remote, shown(name))
        closed = [p for p in about if p["state"] == "CLOSED"]
        exact = [p for p in closed if p["oid"] == sha]
        if elsewhere:
            p = elsewhere[0]
            if p["base"] != self.trunk:
                return KEEP, "%s merged it into %s, not into the trunk" % (p["n"], shown(p["base"]))
            return KEEP, "%s says merged, but its merge commit is not in the trunk now" % p["n"]
        if later and not exact:
            p = later[0]
            count = self.git("rev-list", "--count", "%s..%s" % (p["oid"], sha))[1].strip()
            return KEEP, "%s commit(s) here are not in what %s merged" % (count, p["n"])
        if exact or closed:
            return ASK, "%s was closed without merging: is the work still wanted?" % (exact or closed)[0]["n"]
        if missing:
            p = missing[0]
            return CANNOT, "%s merged %s, which this clone does not have: `git fetch %s pull/%s/head`" % (
                p["n"], p["oid"][:12], self.a.remote, p["n"][1:])
        if not self.prs_complete:
            return CANNOT, "the pull requests were not all read"
        return KEEP, "no pull request ever, and its commits are not in the trunk"

    def containing(self, sha, *where):
        return lines(self.git("for-each-ref", "--contains=" + sha, "--format=%(refname)", *where)[1])

    def protected(self, sha, name, follows):
        for p in self.open:
            if p["oid"] == sha or p["own"] and p["head"] in (name, follows):
                return KEEP, "%s is open from this branch" % p["n"]
            if p["base"] == name:
                return KEEP, "%s is open into this branch: deleting it closes the pull request" % p["n"]
        return None

    # --- one branch or worktree ----------------------------------------------------------------

    def remote_branch(self, name):
        sha, here = self.live.get(name) if self.live else None, self.tracking.get(name)
        full = "%s/%s" % (self.a.remote, name)
        if self.kept(name, full):
            return KEEP, "you said to keep it"
        if name == self.trunk:
            return KEEP, "the trunk"
        if name == self.default:
            return KEEP, "the remote's default branch"
        if self.live is None:
            return CANNOT, "the remote did not answer"
        if self.open is None:
            return CANNOT, "the open pull requests were not read"
        guard = self.protected(sha or here, name, name)
        if guard:
            return guard
        if not sha:
            verdict, why = self.judge(here, {name}, True)
            gone, would = "already gone from the remote, only this clone still has it", "would"
            if name in self.doubtful:
                gone, would = "no branch on the remote has this name", "may"
            return verdict, "%s%s; %s" % (gone, "" if verdict == SAFE else ", and `git fetch --prune` %s drop it" % would, why)
        if sha != here:
            return CANNOT, "the remote has %s, this clone has %s: %s" % (sha[:12], (here or "nothing")[:12], self.fetch())
        return self.judge(sha, {name}, False)

    def local_branch(self, name):
        sha, follows = self.heads[name]
        if self.kept(name):
            return KEEP, "you said to keep it"
        if name == self.trunk:
            return KEEP, "the trunk"
        if name == self.default:
            return KEEP, "the remote's default branch"
        if name in self.used_by:
            return KEEP, "in use by the worktree %s: remove that first, then run this again" % shown(self.used_by[name])
        if self.worktrees is None:
            return CANNOT, "the worktrees were not read"
        if self.live is None:
            return CANNOT, "the remote did not answer"
        if self.open is None:
            return CANNOT, "the open pull requests were not read"
        guard = self.protected(sha, name, follows if follows != self.trunk else name)
        if guard:
            return guard
        names = {name, follows} - {self.trunk}
        verdict, why = self.judge(sha, names, True)
        copy = self.live.get(name)
        if copy and copy != sha:
            why += " (%s/%s is at another commit, %s)" % (self.a.remote, shown(name), copy[:12])
            if verdict != SAFE and copy != self.tracking.get(name):
                return CANNOT, "%s; %s" % (why, self.fetch())
        return verdict, why

    def kept(self, *names):
        return any(n in self.a.keep for n in names)

    def worktree(self, w):
        """[(verdict, reason)]: nothing in the list means SAFE."""
        path, found = w["path"], []
        if w.get("main"):
            return [(KEEP, "the main worktree")]
        if self.kept(path, os.path.basename(path), w["branch"] or path):
            found.append((KEEP, "you said to keep it"))
        nested = [o["path"] for o in self.worktrees if o is not w and inside(o["path"], path)]
        if nested:
            found.append((KEEP, "another worktree is inside it and would go too: " + few(nested)))
        if "detached" in w:
            found.append((KEEP, w["HEAD"]))  # judged after the branches, in detached()
        if "locked" in w:
            found.append((ASK, "locked%s" % (": " + shown(w["locked"]) if w["locked"] else "")))
        if "prunable" in w:
            found.append((ASK, "its folder is missing. If it was moved, run `git worktree repair <new path>`; `git worktree "
                          "prune` forgets it"))
            return found
        try:
            found += self.folder(w, path)
        except Unread as e:
            found.append((CANNOT, str(e)))
        except OSError as e:
            found.append((CANNOT, "%s: %s" % (shown(str(e.filename)), e.strerror)))
        return found

    def folder(self, w, path):
        """git answers first, under a time limit. Only then does Python touch the folder."""
        found = []
        out = self.git("-C", path, "rev-parse", "--show-prefix", "--absolute-git-dir")[1]
        own = out[1:-1]
        points = ""
        if out[:1] == "\n" and os.path.exists(os.path.join(own, "gitdir")):
            with open(os.path.join(own, "gitdir"), encoding="utf-8", errors="surrogateescape", newline="") as fh:
                points = os.path.join(own, fh.read()[:-1])
        if os.path.realpath(points) != os.path.realpath(os.path.join(path, ".git")):
            return [(CANNOT, "git in this folder answers for another repository, so its own .git file is broken")]
        top = self.git("-C", path, "rev-parse", "--show-toplevel")[1][:-1]
        if not os.path.samefile(top, path):
            return [(CANNOT, "its settings (core.worktree) make git look in another folder: " + shown(top))]
        real = os.path.realpath(path)
        if inside(self.here, real):
            found.append((KEEP, "you are standing in it"))
        there = set(os.listdir(own))
        going = sorted({what for name, what in GOING_ON.items() if name in there})
        if going:
            found.append((KEEP, "%s is in progress or was left half done" % " and ".join(going)))
        for name in ("rebase-merge/head-name", "rebase-apply/head-name", "BISECT_START"):
            if name.split("/")[0] in there and os.path.exists(os.path.join(own, name)):
                with open(os.path.join(own, name), encoding="utf-8", errors="surrogateescape") as fh:
                    self.used_by.setdefault(re.sub("^refs/heads/", "", fh.read().strip()), path)
        # every option is spelled out, because a person's git settings can hide files
        out = self.git("-C", path, "status", "--porcelain", "-z", "--no-renames", "--untracked-files=normal",
                       "--ignored=matching", "--ignore-submodules=none")[1]
        rows = [r for r in out.split("\0") if r]
        for verdict, what, names in (
                (KEEP, "changed, not committed", [r[3:] for r in rows if r[:2] not in ("??", "!!")]),
                (KEEP, "untracked", [r[3:] for r in rows if r[:2] == "??"]),
                (ASK, "ignored, which git deletes without a word", [r[3:] for r in rows if r[:2] == "!!"])):
            if names:
                found.append((verdict, "%s: %s" % (what, few(names))))
        hidden, folders = [], set()
        if "modules" in there:
            found.append((ASK, "it has submodules"))
        for row in self.git("-C", path, "ls-files", "-v", "-s", "-z")[1].split("\0"):
            if row[2:8] == "160000" and (ASK, "it has submodules") not in found:
                found.append((ASK, "it has submodules"))
            # S and small letters: git was told not to look, so `status` hides a change
            if row and (row[0] == "S" or row[0].islower()):
                name = row.split("\t", 1)[1]
                if os.path.lexists(os.path.join(path, name)):
                    hidden.append(name)
            above = os.path.dirname(row.partition("\t")[2])
            while above and above not in folders:
                folders.add(above)
                above = os.path.dirname(above)
        # git never lists a .git, so `status` is empty although a whole history would go
        repos = [f for f in folders if os.path.lexists(os.path.join(path, f, ".git"))]
        if repos:
            found.append((KEEP, "another repository is inside a tracked folder: " + few(repos)))
        if hidden:
            found.append((KEEP, "git was told not to watch (skip-worktree or assume-unchanged), so changes do not show: "
                          + few(hidden)))
        if self.git("-C", path, "for-each-ref", "refs/worktree", "refs/bisect", "refs/rewritten")[1]:
            found.append((KEEP, "it has refs of its own, which go with it"))
        times = [os.stat(real).st_mtime]
        for name in ("index", "HEAD", "logs/HEAD", "reftable"):
            if os.path.exists(os.path.join(own, name)):
                times.append(os.stat(os.path.join(own, name)).st_mtime)
        hours = (time.time() - max(times)) / 3600
        if hours < self.a.recent_hours:
            found.append((KEEP, "changed %.1f hours ago: somebody may be working there" % max(hours, 0)))
        return found

    def detached(self, sha):
        """The commit of a detached HEAD: removing the worktree removes the only pointer to it."""
        for ref in self.containing(sha, "refs/heads/", self.mine):
            kind, name = ("remote", ref[len(self.mine):]) if ref.startswith(self.mine) else (
                "local", ref[len("refs/heads/"):])
            current = kind == "local" or self.live and self.live.get(name) == self.tracking.get(name)
            if self.verdicts.get((kind, name)) in (KEEP, SAFE) and current:
                return SAFE, "its commit %s is also on %s" % (sha[:12], shown(ref.split("/", 2)[2]))
        verdict, why = self.judge(sha, set(), False)
        if verdict in (KEEP, ASK):
            return KEEP, "detached HEAD: no branch that stays holds its commit %s. Make one: `git branch <name> %s`" % (
                sha[:12], sha[:12])
        return verdict, "detached HEAD at %s: %s" % (sha[:12], why)

    # --- all of them ---------------------------------------------------------------------------

    def each(self, kind, names, judge, title):
        def one(name):
            try:
                verdict, why = judge(name)
            except Unread as e:
                return CANNOT, str(e)
            twins = self.names[kind][fold(name)] - {name}
            if verdict == SAFE and twins:
                return ASK, "another branch differs only in capitals: %s. On a disk that ignores them, deleting one can " \
                            "delete the other. Apart from that: %s" % (few(twins), why)
            return verdict, why
        with ThreadPoolExecutor(WORKERS) as pool:
            answers = list(pool.map(one, names))
        for name, (verdict, why) in zip(names, answers):
            self.verdicts[kind, name] = verdict
            self.rows.append((kind, verdict, title(name), why))

    def run(self):
        self.here = os.path.realpath(os.getcwd())
        self.read_all()
        self.verdicts, self.used_by = {}, {}
        rows = self.worktrees or []
        known = set(self.heads) | set(self.live or {}) | set(self.tracking)
        known |= {"%s/%s" % (self.a.remote, n) for n in set(self.live or {}) | set(self.tracking)}
        known |= {w["path"] for w in rows} | {os.path.basename(w["path"]) for w in rows}
        paths = {os.path.realpath(n) for n in self.a.keep if os.path.isdir(n)}
        for name in self.a.keep:
            if name not in known and os.path.realpath(name) not in known:
                raise SystemExit("--keep %s: no branch or worktree that could be read has this name" % shown(name))
        self.a.keep = set(self.a.keep) | paths
        for w in rows:
            if w["branch"]:
                self.used_by[w["branch"]] = w["path"]
        if rows and "bare" not in rows[0]:
            # the main worktree is never removed, but a rebase there also holds a branch
            self.trying("the main worktree", lambda: self.main_in_progress(rows[0]["path"]))
        with ThreadPoolExecutor(WORKERS) as pool:
            trees = list(pool.map(self.worktree, rows))

        def sha(name):
            return (self.live or {}).get(name) or self.tracking.get(name)

        def remote_title(name):
            return "%s/%s [%s]" % (self.a.remote, shown(name), sha(name)[:12])
        self.names = {"remote": {}, "local": {}}  # which names are one file on a disk that ignores capitals
        for kind, name in [("remote", n) for n in (*(self.live or {}), *self.tracking)] + [
                ("local", n) for n in (*self.heads, *self.used_by)]:
            self.names[kind].setdefault(fold(name), set()).add(name)
        live = sorted(self.live if self.live is not None else self.tracking)
        self.each("remote", live, self.remote_branch, remote_title)
        gone = sorted(set(self.tracking) - set(live) - self.fetched_prs)
        self.each("remote", gone, self.remote_branch, remote_title)
        self.each("local", sorted(self.heads), self.local_branch,
                  lambda name: "%s [%s]" % (shown(name), self.heads[name][0][:12]))
        for w, found in zip(rows, trees):
            self.rows.append(("worktree",) + self.settle(w, found))

    def main_in_progress(self, path):
        for name in ("rebase-merge/head-name", "rebase-apply/head-name", "BISECT_START"):
            if os.path.exists(os.path.join(self.common, name)):
                with open(os.path.join(self.common, name), encoding="utf-8", errors="surrogateescape") as fh:
                    self.used_by.setdefault(re.sub("^refs/heads/", "", fh.read().strip()), path)

    def settle(self, w, found):
        reasons, good = [], "clean, nothing ignored"
        for verdict, why in found:
            if "detached" in w and why == w["HEAD"]:
                try:
                    verdict, why = self.detached(w["HEAD"])
                except Unread as e:
                    verdict, why = CANNOT, "detached HEAD: %s" % e
                if verdict == SAFE:
                    good += "; " + why
                    continue
            if (verdict, why) not in reasons:
                reasons.append((verdict, why))
        if w["branch"] and not w["HEAD"].strip("0"):
            good += "; the branch %s has no commit yet" % shown(w["branch"])
        elif w["branch"]:
            good += "; its commits stay on the branch " + shown(w["branch"])
        rank = [KEEP, CANNOT, ASK]
        reasons.sort(key=lambda r: rank.index(r[0]))
        if any(verdict == CANNOT for verdict, _ in reasons):
            self.unread.append("the worktree %s: %s" % (shown(w["path"]), [y for v, y in reasons if v == CANNOT][0]))
        verdict = reasons[0][0] if reasons else SAFE
        return verdict, shown(w["path"]), "; ".join(why for _, why in reasons) or good

    def report(self):
        print("Read at %s. It deletes nothing. Trunk: %s/%s at %s. Pull requests read: %s." % (
            time.strftime("%Y-%m-%d %H:%M:%S"), self.a.remote, shown(self.trunk or "unknown"),
            (self.trunk_sha or "unknown")[:12], len(self.prs) if self.prs_complete else "not all"))
        titles = (("worktree", "worktree"), ("local", "local branch"), ("remote", "remote branch"))
        for kind, title in titles:
            print()
            for verdict in (SAFE, KEEP, ASK, CANNOT):
                for _, _, name, why in (r for r in self.rows if r[:2] == (kind, verdict)):
                    print("%-11s  %s %s: %s" % (verdict, title, name, why))
        print("\nCounts:")
        for kind, title in titles:
            mine = [r[1] for r in self.rows if r[0] == kind]
            print("  %-13s %s" % (title, ", ".join("%d %s" % (mine.count(v), v) for v in (SAFE, KEEP, ASK, CANNOT))))
        if self.unread:
            print("\nCould not be read:")
            for line in dict.fromkeys(self.unread):
                print("- " + line)
        print("\nNot looked at:")
        for line in NOT_LOOKED_AT.splitlines():
            print("- " + line)
        if self.others:
            print("- %d branch(es) of other remotes: run this again with --remote <name>" % len(self.others))
        if self.live is not None and self.fetched_prs:
            print("- %d pull request(s) that this clone fetches among the branches of %s" % (len(self.fetched_prs), self.a.remote))
        print("\nBefore you delete anything, make backup refs. Read the list that the last command prints:\n")
        repo = "git -C " + shlex.quote(self.common)
        print("keep=refs/cleanup-backup/%s" % time.strftime("%Y-%m-%d-%H%M%S"))
        print("%s for-each-ref --format='%%(objectname) %%(refname:lstrip=1)' refs/heads refs/remotes |\n"
              "  while read -r sha name; do %s update-ref \"$keep/commits/$sha\" \"$sha\"\n"
              "    %s update-ref \"$keep/$name\" \"$sha\"; done" % (repo, repo, repo))
        print("%s worktree list --porcelain | sed -n 's/^HEAD //p' |\n"
              "  while read -r sha; do %s update-ref \"$keep/commits/$sha\" \"$sha\"; done" % (repo, repo))
        print("%s for-each-ref \"$keep\"" % repo)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--keep", action="append", default=[], metavar="NAME",
                   help="a branch, or a worktree's folder or path, that must stay; repeat it for more")
    p.add_argument("--recent-hours", type=float, default=24, metavar="N",
                   help="a worktree changed in the last N hours is KEEP (24)")
    p.add_argument("--remote", default="origin", metavar="NAME", help="the remote to compare with (origin)")
    p.add_argument("--trunk", metavar="NAME", help="the branch that work is merged into (the remote's default branch)")
    p.add_argument("--github", metavar="OWNER/NAME",
                   help="where the pull requests are, if not at the remote's address; from a fork, name the original")
    p.add_argument("--pr-limit", type=int, default=10000, metavar="N", help="most pull requests to read (10000)")
    p.add_argument("--seconds", type=int, default=30, metavar="N", help="the longest one git command may take (30)")
    a = p.parse_args(argv)
    if a.recent_hours < 0 or a.pr_limit < 1 or a.seconds < 1:
        p.error("--recent-hours, --pr-limit and --seconds take a positive number")
    if a.remote.startswith("-") or a.github and not re.match(r"^([\w.-]+/)?[\w.-]+/[\w.-]+$", a.github):
        p.error("--remote takes the name of a remote, --github takes OWNER/NAME")
    try:
        plan = Plan(a)
    except (Unread, OSError) as e:
        p.error("stand in the repository that you want to clean up: %s" % e)
    try:
        plan.run()
    except SystemExit as e:
        p.error(str(e))
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")
    plan.report()
    return EXIT_UNREAD if plan.unread or any(r[1] == CANNOT for r in plan.rows) else EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
