"""cleanup_plan.py on real scratch repositories with a stand-in `gh`, and proof that each test can fail."""
import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = os.environ.get("CLEANUP_PLAN") or os.path.join(
    ROOT, "plugins/agent-traffic-control/skills/safe-bulk-worktree-branch-cleanup/scripts/cleanup_plan.py")
NOBODY = "d" * 40  # a commit that is nowhere
ODD = "it's \"odd\"\nSAFE         worktree forged"
DAY = 86400

# Prints $GH_STATE/open or $GH_STATE/all; with $GH_STATE/<that>.fails it then fails, as gh does when
# only half of an answer arrives.
FAKE_GH = """#!/bin/sh
echo "$*" >> "$GH_STATE/calls"
case "$*" in *"--state open"*) k=open ;; *) k=all ;; esac
cat "$GH_STATE/$k"
if [ -f "$GH_STATE/$k.fails" ]; then cat "$GH_STATE/$k.fails" >&2; exit 1; fi
"""
# Passes everything on, except `git status` in the folder $HANG: that starts a child and hangs. $WARN is
# a warning that comes with the list of branches.
FAKE_GIT = """#!/bin/sh
case "$*" in
  *for-each-ref*) [ -z "$WARN" ] || echo "$WARN" >&2 ;;
  *"${HANG:-no folder} status"*) sleep 25 & echo $! > "$GH_STATE/pid"; wait ;;
esac
exec "%s" "$@"
""" % shutil.which("git")

SETTINGS = """[user]
name = A
email = a@example.com
[init]
defaultBranch = main
[advice]
detachedHead = false
[status]
showUntrackedFiles = no
[url "%s/"]
insteadOf = https://github.com/
"""


def git(folder, *args):
    return subprocess.run(["git", "-C", folder] + list(args), check=True, capture_output=True, text=True).stdout.strip()


def write(folder, name, text="x\n"):
    path = os.path.join(folder, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write(text)
    return path


def pr(number, state, head, oid, merge=None, base="main", fork=False, owner="octo"):
    return {"number": number, "state": state, "headRefName": head, "headRefOid": oid, "baseRefName": base,
            "isCrossRepository": fork, "headRepositoryOwner": {"login": "stranger" if fork else owner},
            "mergeCommit": merge and {"oid": merge}}


class Scene:
    """A clone of a bare remote. The address github.com/<folder>/<name> leads to it."""

    def __init__(self, base, name):
        self.remote, self.repo = os.path.join(base, name + ".git"), os.path.join(base, name)
        subprocess.run(["git", "init", "-q", "--bare", self.remote], check=True)
        subprocess.run(["git", "init", "-q", self.repo], check=True)
        git(self.repo, "remote", "add", "origin", "https://github.com/%s/%s.git" % (os.path.basename(base), name))
        write(self.repo, ".gitignore", ".env*\nout/\nnode_modules/\n")
        write(self.repo, "kept.txt")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-qm", "first")
        self.first = git(self.repo, "rev-parse", "HEAD")
        self.second = self.commit(self.first)

    def commit(self, *parents):
        self.count = getattr(self, "count", 0) + 1
        return git(self.repo, "commit-tree", "HEAD^{tree}", "-m", "commit %d" % self.count,
                   *[x for p in parents for x in ("-p", p)])

    def push(self, **branches):
        self.push_all(branches)

    def push_all(self, branches):
        git(self.repo, "push", "-q", "origin", *["%s:refs/heads/%s" % (sha, name) for name, sha in branches.items()])

    def heads(self, branches):
        for name, sha in branches.items():
            git(self.repo, "update-ref", "refs/heads/" + name, sha)

    def tree(self, name, *where):
        path = os.path.join(os.path.dirname(self.repo), "trees", name)
        git(self.repo, "worktree", "add", "-q", path, *where)
        return path

    def age(self, path, days=9):
        """Everything in this toolkit's scratch folders is new, and new means KEEP."""
        own, then = git(path, "rev-parse", "--absolute-git-dir"), time.time() - days * DAY
        for name in ("index", "HEAD", "logs/HEAD"):
            if os.path.exists(os.path.join(own, name)):
                os.utime(os.path.join(own, name), (then, then))
        os.utime(path, (then, then))
        return own


def build_branches(base):
    """Every kind of branch. Returns the pull requests that `gh` lists."""
    s = Scene(base, "app")
    squash, tip = {}, {}
    main = s.second
    for name in ("squashed", "behind", "added", "gone-merged", "reused-new", "patch-1", "gone-moved"):
        tip[name] = s.commit(s.commit(s.first))
        squash[name] = main = s.commit(main)
    for name in ("elsewhere", "rewritten", "closed", "nopr", "twins", "local-twins", "reused", "unfetched", "moved",
                 "moved-on", "ahead", "gone-lost", "not-squashed"):
        tip[name] = s.commit(s.first)
    release = s.commit(s.first)
    more, new, ahead = s.commit(tip["added"]), s.commit(s.first), s.commit(tip["ahead"])
    parent = git(s.repo, "rev-parse", tip["behind"] + "^")
    git(s.repo, "reset", "-q", "--soft", main)
    odd = ("-dash", "it's-\"quoted\"", "line\u2028break")
    both = {"in-trunk": s.first, "squashed": tip["squashed"], "added": more, "elsewhere": tip["elsewhere"],
            "rewritten": tip["rewritten"], "closed": tip["closed"], "nopr": tip["nopr"], "open": s.first,
            "openbase": s.first, "reused": tip["reused"], "reused-new": new, "unfetched": tip["unfetched"],
            "patch-1": tip["not-squashed"], "patch-2": s.first, "moved": tip["moved"], "ahead": tip["ahead"]}
    s.push_all(dict(both, main=main, release=release, **{n: s.first for n in odd}, **{
        "twin-a": tip["twins"], "twin-b": tip["twins"], "gone-merged": tip["gone-merged"], "gone-lost": tip["gone-lost"],
        "behind-whole": tip["behind"]}))
    s.heads(dict(both, ahead=ahead, behind=parent, mine=s.first, **{n: s.first for n in odd}, **{
        "twin-c": tip["local-twins"], "twin-d": tip["local-twins"]}))
    git(s.repo, "config", "branch.mine.remote", "origin")
    git(s.repo, "config", "branch.mine.merge", "refs/heads/open")
    # behind this clone's back: one branch moved, two went
    git(s.repo, "push", "-q", s.remote, "%s:refs/heads/spare" % tip["moved-on"])
    git(s.remote, "update-ref", "refs/heads/moved", tip["moved-on"])
    for name in ("spare", "gone-merged", "gone-lost"):
        git(s.remote, "update-ref", "-d", "refs/heads/" + name)
    git(s.repo, "update-ref", "refs/remotes/upstream/theirs", tip["nopr"])
    # other remotes: a trunk that this clone does not have, no branch at all, not GitHub
    old, empty = os.path.join(base, "old.git"), os.path.join(base, "empty.git")
    shutil.copytree(s.remote, old)
    git(old, "update-ref", "refs/heads/main", git(old, "commit-tree", "main^{tree}", "-p", "main", "-m", "newer"))
    subprocess.run(["git", "init", "-q", "--bare", empty], check=True)
    for name, url in (("old", "https://github.com/octo/old.git"), ("empty", "https://github.com/octo/empty.git"),
                      ("disk", s.remote)):
        git(s.repo, "remote", "add", name, url)
    git(s.repo, "update-ref", "refs/remotes/old/in-trunk", s.first)
    # this clone also fetches pull requests, into a folder among the remote's branches
    git(s.repo, "config", "--add", "remote.origin.fetch", "+refs/pull/*/head:refs/remotes/origin/pr/*")
    git(s.repo, "update-ref", "refs/remotes/origin/pr/7", tip["closed"])
    git(s.repo, "update-ref", "refs/remotes/origin/pr/mine", s.commit(s.first))  # a real branch, gone from the remote
    # a replacement makes nopr look merged; it stays in this clone, so it proves nothing
    git(s.repo, "replace", "--graft", main, main + "^", tip["nopr"])
    return [pr(1, "MERGED", "squashed", tip["squashed"], squash["squashed"]),
            pr(2, "MERGED", "behind", tip["behind"], squash["behind"]),
            pr(3, "MERGED", "added", tip["added"], squash["added"]),
            pr(4, "MERGED", "unfetched", NOBODY, squash["added"]),
            pr(5, "MERGED", "elsewhere", tip["elsewhere"], release, base="release"),
            pr(6, "MERGED", "rewritten", tip["rewritten"], NOBODY),
            pr(7, "CLOSED", "closed", tip["closed"]),
            pr(8, "OPEN", "open", s.second),
            pr(9, "OPEN", "no-such-branch", NOBODY, base="openbase"),
            pr(10, "MERGED", "reused", tip["squashed"], squash["squashed"]),
            pr(11, "CLOSED", "reused", tip["reused"]),
            pr(12, "MERGED", "reused-new", tip["reused-new"], squash["reused-new"]),
            pr(13, "MERGED", "patch-1", tip["patch-1"], squash["patch-1"], fork=True),
            pr(14, "OPEN", "patch-2", NOBODY, fork=True),
            pr(15, "MERGED", "gone-merged", tip["gone-merged"], squash["gone-merged"])]


def build_trees(base):
    """Every kind of worktree."""
    s = Scene(base, "woods")
    s.push(main=s.second, wanted=s.commit(s.first))
    tree, first = s.tree, s.first

    def branch(name, start=first):
        return tree(name, "-b", name, start)
    branch("clean")
    write(branch("modified"), "kept.txt", "changed\n")
    write(branch("untracked"), "new.txt")
    path = branch("ignored")
    for name in ("node_modules/a", "out/result", "conf/.env.local", "zz/.env"):
        write(path, name)
    path = branch("unwatched")
    git(path, "update-index", "--skip-worktree", "kept.txt")
    write(path, "kept.txt", "my own settings\n")
    git(branch("absent"), "sparse-checkout", "set", "--no-cone", "/.gitignore")
    lost = tree("lost", "--detach", s.commit(first))
    tree("held", "--detach", first)
    git(s.repo, "update-ref", "refs/heads/work", s.commit(s.commit(first)))
    tree("on-a-branch", "--detach", "work^")
    nested = branch("outer")
    git(s.repo, "worktree", "add", "-q", "-b", "inner", os.path.join(nested, "out/inner"), first)
    branch("clean-2")  # the same letters as clean, but not inside it
    git(s.repo, "worktree", "lock", "--reason", "on a USB stick", branch("locked"))
    missing = branch("missing")
    for name, sign in (("merging", "MERGE_HEAD"), ("bisecting", "BISECT_LOG"), ("busy", "index.lock")):
        path = branch(name)
        write(git(path, "rev-parse", "--absolute-git-dir"), sign, first + "\n")
    path = branch("rebasing", s.second)
    subprocess.run(["git", "-C", path, "rebase", "-q", "-x", "false", "HEAD~1"], capture_output=True)
    redirected = branch("redirected")
    write(git(branch("corrupt"), "rev-parse", "--absolute-git-dir"), "index", "not an index")
    git(branch("own-refs"), "update-ref", "refs/worktree/mine", s.second)
    branch("closed-folder")
    path = branch("submodule")
    git(path, "update-index", "--add", "--cacheinfo", "160000,%s,sub" % first)
    git(path, "commit", "-qm", "sub")
    os.makedirs(os.path.join(path, "sub"), exist_ok=True)
    path = branch("submodule-and-more", "submodule")
    write(path, "zoo.txt")
    git(path, "add", "zoo.txt")
    git(path, "commit", "-qm", "zoo")
    git(path, "update-index", "--skip-worktree", "zoo.txt")
    os.makedirs(os.path.join(path, "sub"), exist_ok=True)
    path = branch("submodule-moved", "submodule")
    git(path, "init", "-q", "sub")
    git(os.path.join(path, "sub"), "commit", "-q", "--allow-empty", "-m", "newer")
    os.makedirs(os.path.join(git(branch("submodule-before"), "rev-parse", "--absolute-git-dir"), "modules"))
    path = branch("deep")
    write(path, "lib/a/b.txt")
    git(path, "add", ".")
    git(path, "commit", "-qm", "deep")
    for name, folder in (("repo-inside", "lib/a"), ("repo-inside-2", "lib")):
        git(branch(name, "deep"), "init", "-q", folder)
    path = branch("elsewhere")
    git(s.repo, "config", "extensions.worktreeConfig", "true")
    shutil.copytree(path, os.path.join(base, "copy"), ignore=shutil.ignore_patterns(".git"))
    git(path, "config", "--worktree", "core.worktree", os.path.join(base, "copy"))
    write(path, "kept.txt", "changed\n")
    git(s.repo, "notes", "add", "-m", "ours", first)
    git(s.repo, "notes", "--ref=theirs", "add", "-m", "theirs", first)
    for name in ("notes-done", "notes"):  # git leaves a folder behind when such a merge is over
        path = branch(name)
        subprocess.run(["git", "-C", path, "notes", "merge", "theirs"], capture_output=True)
        if name == "notes-done":
            git(path, "notes", "merge", "--abort")
    path = branch("unborn")
    git(path, "checkout", "-q", "--orphan", "no-commit-yet")
    git(path, "rm", "-rfq", ".")
    branch("standing")
    branch("hanging")
    tree(ODD, "-b", "odd", first)
    for name in os.listdir(os.path.dirname(lost)):
        s.age(os.path.join(os.path.dirname(lost), name))
    s.age(os.path.join(nested, "out/inner"))
    s.age(branch("recent"), days=0.5)
    shutil.rmtree(missing)
    os.makedirs(os.path.join(base, "trees/closed-folder/shut"))
    os.chmod(os.path.join(base, "trees/closed-folder/shut"), 0)
    os.utime(os.path.join(base, "trees/closed-folder"), (1, 1))
    write(redirected, ".git", "gitdir: %s/.git\n" % s.repo)
    os.utime(redirected, (1, 1))


def build(base):
    os.makedirs(os.path.join(base, "home"))
    write(base, "gitconfig", SETTINGS % base)
    for name, text in (("gh", FAKE_GH), ("git", FAKE_GIT)):
        os.chmod(write(base, name + "-bin/" + name, text), 0o755)
    with mock.patch.dict(os.environ, settings(base)):
        with open(os.path.join(base, "prs.json"), "w") as fh:
            json.dump(build_branches(os.path.join(base, "octo")), fh)
        build_trees(os.path.join(base, "octo"))


def settings(base):
    return {"GIT_CONFIG_GLOBAL": os.path.join(base, "gitconfig"), "GIT_CONFIG_NOSYSTEM": "1",
            "HOME": os.path.join(base, "home"), "XDG_CONFIG_HOME": os.path.join(base, "home")}


SCENES = os.environ.get("CLEANUP_SCENES")  # set for a planted fault: it uses the scenes that are already there
BASE, RUNS = SCENES, {}


def setUpModule():
    global BASE
    if not SCENES:
        BASE = os.path.realpath(tempfile.mkdtemp())
        build(BASE)


def tearDownModule():
    if not SCENES:
        os.chmod(BASE + "/octo/trees/closed-folder/shut", 0o700)
        shutil.rmtree(BASE)


def load(path):
    spec = importlib.util.spec_from_file_location("cleanup_plan", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class CleanupPlan(unittest.TestCase):
    def setUp(self):
        self.gh_state = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.gh_state)
        with open(os.path.join(BASE, "prs.json")) as fh:
            self.prs = json.load(fh)
        env = dict(settings(BASE), GH_STATE=self.gh_state, PATH=os.path.join(BASE, "gh-bin") + os.pathsep + os.environ["PATH"])
        patch = mock.patch.dict(os.environ, env)
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(os.chdir, os.getcwd())
        self.gh()

    def gh(self, prs=None, **change):
        """What the stand-in answers: the list, or in `change` the text of a file."""
        prs = self.prs if prs is None else prs
        files = {"all": json.dumps(prs), "open": json.dumps([p for p in prs if p["state"] == "OPEN"])}
        for name, text in dict(files, **change).items():
            write(self.gh_state, name.replace("_", "."), text)

    def plan(self, where, *args):
        """Run it in a folder: the exit status, {"kind name": (verdict, reason)} and everything printed."""
        os.chdir(os.path.join(BASE, "octo", where))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = load(SCRIPT).main(list(args))
        rows = {}
        for verdict, name, why in re.findall(
                r"(?m)^(SAFE|KEEP|ASK|CANNOT READ) +((?:worktree|local branch|remote branch) .+?)(?: \[\w+\])?: (.*)$",
                out.getvalue()):
            name = name.replace(BASE + "/octo/trees/", "").replace("local branch", "local").replace("remote branch origin/", "remote ")
            self.assertNotIn(name, rows)
            rows[name] = (verdict, why)
        return code, rows, out.getvalue()

    def shared(self, where, *args):
        """The same run for several tests."""
        if (where, args) not in RUNS:
            RUNS[where, args] = self.plan(where, *args)
        return RUNS[where, args]

    def expect(self, rows, **want):
        """name=(verdict, words that the reason must hold); __ in a name stands for a space."""
        for name, (verdict, words) in want.items():
            name = name.replace("__", " ").replace("_", "-")
            self.assertIn(name, rows)
            self.assertEqual(rows[name][0], verdict, (name, rows[name]))
            self.assertIn(words, rows[name][1], name)

    # --- branches ------------------------------------------------------------------------------

    def branches(self, *args):
        return self.shared("app", *args)[1]

    def test_merged_by_ancestry_or_by_squash(self):
        self.expect(self.branches(), local__in_trunk=("SAFE", "in origin/main"), remote__in_trunk=("SAFE", "in origin/main"),
                    local__squashed=("SAFE", "#1 merged all its commits"), remote__squashed=("SAFE", "#1 merged all its commits"),
                    local__behind=("SAFE", "#2 merged all its commits"))

    def test_the_trunk_and_a_branch_in_use(self):
        self.expect(self.branches(), local__main=("KEEP", "the trunk"), remote__main=("KEEP", "the trunk"))
        rows = self.shared("woods")[1]
        self.expect(rows, local__clean=("KEEP", "in use by the worktree"), local__rebasing=("KEEP", "in use by the worktree"),
                    remote__wanted=("KEEP", "no pull request"))

    def test_head_or_base_of_an_open_pull_request(self):
        self.expect(self.branches(), local__open=("KEEP", "#8 is open from"), remote__open=("KEEP", "#8 is open from"),
                    local__openbase=("KEEP", "#9 is open into"), remote__openbase=("KEEP", "#9 is open into"),
                    local__mine=("KEEP", "#8 is open from"))

    def test_commits_added_after_the_merge(self):
        self.expect(self.branches(), local__added=("SAFE", "on origin/added, which is KEEP"),
                    remote__added=("KEEP", "1 commit(s) here are not in what #3 merged"))

    def test_merged_but_not_into_the_trunk(self):
        self.expect(self.branches(), remote__elsewhere=("KEEP", "#5 merged it into release"),
                    remote__rewritten=("KEEP", "#6 says merged, but its merge commit is not in the trunk"))

    def test_closed_without_merging(self):
        self.expect(self.branches(), local__closed=("ASK", "#7 was closed"), remote__closed=("ASK", "#7 was closed"))

    def test_no_pull_request_ever(self):
        self.expect(self.branches(), remote__nopr=("KEEP", "no pull request ever"),
                    local__nopr=("SAFE", "on origin/nopr, which is KEEP: true only while that branch stays"))

    def test_a_branch_name_used_twice(self):
        self.expect(self.branches(), remote__reused=("ASK", "#11 was closed"),
                    remote__reused_new=("KEEP", "1 commit(s) here are not in what #12 merged"))

    def test_a_fork_with_the_same_branch_name(self):
        self.expect(self.branches(), remote__patch_1=("KEEP", "no pull request ever"), remote__patch_2=("SAFE", "in origin/main"))

    def test_two_branches_never_make_each_other_safe(self):
        rows = self.branches()
        for name in ("remote twin-a", "remote twin-b", "local twin-c", "local twin-d"):
            self.assertEqual(rows[name][0], "KEEP", (name, rows[name]))

    def test_a_local_branch_and_its_remote_copy_differ(self):
        self.expect(self.branches(), local__ahead=("KEEP", "(origin/ahead is at another commit"), remote__ahead=("KEEP", "no pull"),
                    remote__moved=("CANNOT READ", "git fetch --all --no-prune"), local__moved=("CANNOT READ", "another commit"))
        # the remote's own branch stays, but what it holds now is not what this clone remembers
        rows = self.branches("--keep", "origin/moved")
        self.expect(rows, remote__moved=("KEEP", "you said"), local__moved=("CANNOT READ", "another commit"))

    def test_a_clone_of_one_branch_is_told_how_to_get_the_others(self):
        url = git(os.path.join(BASE, "octo/app"), "config", "remote.origin.url").strip()
        one = os.path.join(self.gh_state, "one")
        git(self.gh_state, "clone", "-q", "--single-branch", url, one)
        _, rows, _ = self.plan(one)
        self.expect(rows, remote__squashed=("CANNOT READ", "run `git remote set-branches origin '*'` first, then `git fetch"))
        self.assertNotIn("set-branches", str(self.branches()))

    def test_gone_from_the_remote_but_still_remembered_here(self):
        self.expect(self.branches(), remote__gone_merged=("SAFE", "already gone from the remote"),
                    remote__gone_lost=("KEEP", "`git fetch --prune` would drop it"))

    def test_a_merged_commit_that_is_not_here(self):
        self.expect(self.branches(), remote__unfetched=("CANNOT READ", "`git fetch origin pull/4/head`"))

    def test_names_to_keep(self):
        rows = self.branches("--keep", "origin/in-trunk", "--keep", "squashed")
        self.expect(rows, remote__in_trunk=("KEEP", "you said"), local__in_trunk=("SAFE", ""),
                    remote__squashed=("KEEP", "you said"), local__squashed=("KEEP", "you said"))
        rows = self.shared("woods", "--keep", "clean", "--keep", os.path.join(BASE, "octo/trees/held"))[1]
        self.expect(rows, worktree__clean=("KEEP", "you said"), worktree__held=("KEEP", "you said"))

    def test_odd_branch_names(self):
        rows = self.branches()
        for name in ("-dash", "it's-\"quoted\"", ascii("line\u2028break")):
            self.assertEqual((rows["local " + name][0], rows["remote " + name][0]), ("SAFE", "SAFE"), name)

    def test_names_that_differ_only_in_capitals(self):
        """On a disk that ignores capitals both names are one file, and deleting one deletes the other."""
        with tempfile.TemporaryDirectory(dir=BASE) as tmp:
            s = Scene(tmp, "small")
            work = s.commit(s.first)
            for where, names in ((s.repo, "refs/heads/"), (s.remote, "refs/heads/"), (s.repo, "refs/remotes/origin/")):
                if where == s.remote:
                    s.push(main=s.second)
                git(where, "update-ref", names + "fix", s.first)
                git(where, "pack-refs", "--all")
                if where == s.remote:
                    s.push(spare=work)
                git(where, "update-ref", names + "Fix", work)
            git(s.repo, "fetch", "-q", "origin", "main")
            for name in ("used", "gone", "Gone"):
                git(s.repo, "update-ref", "refs/heads/" + name, s.first)
            git(s.tree("one", "-b", "one", s.first), "symbolic-ref", "HEAD", "refs/heads/USED")
            _, rows, out = self.plan(s.repo)
            for name in ("local fix", "remote fix", "local used"):
                self.assertEqual(rows[name][0], "ASK", (name, rows[name]))
                self.assertIn("differs only in capitals", rows[name][1])
            self.expect(rows, local__one=("SAFE", "in origin/main"))
            for name in ("local Fix", "remote Fix"):
                self.assertNotEqual(rows[name][0], "SAFE", (name, rows[name]))
            subprocess.run(["sh"], input=out[out.index("\nkeep="):], capture_output=True, text=True, check=True)
            for name in ("refs/heads/fix", "refs/heads/Fix"):
                with contextlib.suppress(subprocess.CalledProcessError):
                    git(s.repo, "update-ref", "-d", name)
            held = git(s.repo, "for-each-ref", "--format=%(objectname) %(refname)", "refs/cleanup-backup")
            for sha in (s.first, work):
                self.assertRegex(held, r"(?m)^%s refs/cleanup-backup/[\d-]+/commits/%s$" % (sha, sha))

    def test_the_remotes_default_branch_stays_when_another_is_the_trunk(self):
        rows = self.branches("--trunk", "release")
        self.expect(rows, remote__release=("KEEP", "the trunk"), local__main=("KEEP", "default branch"),
                    remote__main=("KEEP", "default branch"))

    def test_fetched_pull_requests_are_not_branches(self):
        _, rows, out = self.shared("app")
        self.assertNotIn("remote pr/7", rows)
        self.assertIn("- 1 pull request(s) that this clone fetches among the branches of origin", out)
        self.expect(rows, **{"remote pr/mine": ("KEEP", "no branch on the remote has this name, and `git fetch --prune` may drop it")})

    # --- reading -------------------------------------------------------------------------------

    def test_another_repository_in_the_environment_is_ignored(self):
        with mock.patch.dict(os.environ, GIT_DIR=os.path.join(BASE, "octo/woods/.git")):
            rows = self.plan("app")[1]
        self.assertEqual(rows, self.branches())

    def test_a_trunk_that_is_not_here_makes_nothing_safe(self):
        code, _, out = self.plan("app", "--remote", "old")
        self.assertEqual(code, 4)
        self.assertNotRegex(out, r"(?m)^SAFE .*branch")
        self.assertIn("which this clone does not have", out)

    def test_a_remote_without_an_answer_makes_nothing_safe(self):
        for remote, words in (("empty", "which branch is the trunk"), ("no-such", "ls-remote failed")):
            code, _, out = self.plan("app", "--remote", remote)
            self.assertEqual(code, 4)
            self.assertNotRegex(out, r"(?m)^SAFE .*branch")
            self.assertIn(words, out)

    def test_pull_requests_are_asked_for_at_the_remotes_address(self):
        self.plan("app")
        with open(os.path.join(self.gh_state, "calls")) as fh:
            self.assertEqual(fh.read().count("--repo github.com/octo/app "), 2)
        code, _, out = self.plan("app", "--remote", "disk")
        self.assertEqual(code, 4)
        self.assertIn("not one of GitHub's", out)
        address = load(SCRIPT).address
        for url, want in (("git at github.com:o/n.git", "github.com/o/n"), ("https://user:key at github.com/o/n", "github.com/o/n"),
                          ("ssh://git at ssh.github.com:443/o/n.git", "github.com/o/n"), ("work:o/n.git", "o/n"),
                          ("git at git.example.com:o/n.x.git", "git.example.com/o/n.x")):
            self.assertEqual(address(url.replace(" at ", "@")), want)

    def test_from_a_fork_the_original_repository_can_be_named(self):
        # there, our own branches come "from a fork"
        self.gh([pr(1, "OPEN", "in-trunk", NOBODY, fork=True), pr(2, "OPEN", "patch-2", NOBODY)])
        self.prs[0].update(isCrossRepository=True)
        rows = [dict(p, isCrossRepository=True, headRepositoryOwner={"login": "Octo"}) for p in self.prs]
        self.gh(rows)
        self.expect(self.plan("app", "--github", "big/original")[1], remote__open=("KEEP", "#8 is open from"))

    def test_open_pull_requests_that_were_not_read_make_nothing_safe(self):
        for change in ({"open_fails": "HTTP 403: API rate limit exceeded"}, {"open": ""}, {"open": "null"},
                       {"open": json.dumps([{"number": 1}])}, {"open": json.dumps([pr(1, "OPEN", "x", NOBODY)] * 1000)}):
            self.gh(**change)
            code, rows, out = self.plan("app")
            self.assertEqual(code, 4)
            self.assertNotRegex(out, r"(?m)^SAFE .*branch")
            self.expect(rows, remote__in_trunk=("CANNOT READ", "open pull requests were not read"))
            with contextlib.suppress(FileNotFoundError):
                os.remove(os.path.join(self.gh_state, "open.fails"))

    def test_no_gh_is_never_no_pull_request(self):
        path = os.path.join(self.gh_state, "bin")
        os.makedirs(path)
        for tool in ("git", "sh"):
            os.symlink(shutil.which(tool), os.path.join(path, tool))
        with mock.patch.dict(os.environ, PATH=path):
            code, rows, out = self.plan("app")
        self.assertEqual(code, 4)
        self.assertIn("gh did not start", out)
        self.assertNotIn("no pull request ever", out)
        self.expect(rows, remote__nopr=("CANNOT READ", ""))

    def test_a_full_page_or_half_an_answer_is_never_no_pull_request(self):
        for args, change in ((("--pr-limit", str(len(self.prs))), {}), ((), {"all_fails": "HTTP 502"})):
            self.gh(**change)
            code, rows, out = self.plan("app", *args)
            self.assertEqual(code, 4)
            self.expect(rows, remote__nopr=("CANNOT READ", "not all read"), remote__in_trunk=("SAFE", "in origin/main"))
            self.assertNotIn("no pull request ever", out)

    def test_a_warning_about_a_branch_is_not_an_answer(self):
        path = os.path.join(BASE, "git-bin") + os.pathsep + os.environ["PATH"]
        for ref, want in (("refs/remotes/origin/HEAD", "SAFE"), ("refs/remotes/origin/fix", "CANNOT READ")):
            with mock.patch.dict(os.environ, PATH=path, WARN="warning: ignoring broken ref " + ref):
                code, rows, _ = self.plan("app")
            self.assertEqual((code, rows["remote -dash"][0]), (4, want), ref)

    def test_a_folder_that_hangs_is_given_up_with_everything_it_started(self):
        env = {"PATH": os.path.join(BASE, "git-bin") + os.pathsep + os.environ["PATH"], "HANG": BASE + "/octo/trees/hanging"}
        started = time.monotonic()
        with mock.patch.dict(os.environ, env):
            code, rows, _ = self.plan("woods", "--seconds", "5")
        self.assertLess(time.monotonic() - started, 22)
        self.assertEqual(code, 4)
        self.expect(rows, worktree__hanging=("CANNOT READ", "git status took longer than 5 s"))
        with open(os.path.join(self.gh_state, "pid")) as fh:
            left = subprocess.run(["ps", "-o", "stat=", "-p", fh.read().strip()], capture_output=True, text=True).stdout
        self.assertIn(left.strip()[:1], ("", "Z"))

    def test_it_changes_nothing(self):
        with tempfile.TemporaryDirectory(dir=BASE) as tmp:
            s = Scene(tmp, "small")
            s.push(main=s.first)
            path = s.tree("one", "-b", "one", s.first)
            s.age(path)
            os.utime(os.path.join(path, "kept.txt"), (1, 1))  # now a plain `git status` would write the index again

            def everything():
                return {os.path.join(d, f): os.stat(os.path.join(d, f)).st_mtime_ns for d, _, fs in os.walk(tmp) for f in fs}
            before = everything()
            _, rows, out = self.plan(s.repo)
            self.assertEqual([v for n, (v, _) in rows.items() if n.endswith("/one")], ["SAFE"], out)
            self.assertEqual(before, everything())

    def test_the_backup_commands_give_every_tip_a_ref(self):
        with tempfile.TemporaryDirectory(dir=BASE, prefix="it's here ") as tmp:
            s = Scene(tmp, "small")
            s.push(main=s.first, other=s.second)
            lost = s.commit(s.first)
            s.tree("one", "--detach", lost)
            out = self.plan(s.repo)[2]
            for shell in filter(shutil.which, ("bash", "zsh")):
                run = subprocess.run([shell], input=out[out.index("\nkeep="):], capture_output=True, text=True)
                self.assertEqual(run.returncode, 0, run.stderr)
                for sha, name in ((s.first, "heads/main"), (s.second, "remotes/origin/other"), (lost, "commits/" + lost)):
                    self.assertRegex(run.stdout, r"%s commit\s+refs/cleanup-backup/[\d-]+/%s\n" % (sha, name))
                    ref = re.search(r"\S+/%s\n" % name, run.stdout).group().strip()
                    git(s.repo, "update-ref", "-d", ref)
            for word in ("branch -D", "worktree remove", "--delete"):
                self.assertNotIn(word, out)

    # --- worktrees -----------------------------------------------------------------------------

    def trees(self, *args):
        return self.shared("woods", *args)[1]

    def test_a_clean_worktree_is_safe(self):
        self.expect(self.trees(), worktree__clean=("SAFE", "stay on the branch clean"), worktree__absent=("SAFE", ""),
                    worktree__clean_2=("SAFE", ""))

    def test_files_that_are_in_no_commit(self):
        self.expect(self.trees(), worktree__modified=("KEEP", "changed, not committed: 1 (kept.txt)"),
                    worktree__untracked=("KEEP", "untracked: 1 (new.txt)"))

    def test_ignored_files_are_named_with_secrets_first(self):
        self.expect(self.trees(), worktree__ignored=("ASK", "without a word: 4 (conf/.env.local, zz/.env, out/, ...)"))

    def test_files_that_git_was_told_not_to_watch(self):
        self.expect(self.trees(), worktree__unwatched=("KEEP", "skip-worktree or assume-unchanged), so changes do not show: "
                                                       "1 (kept.txt)"),
                    worktree__submodule_and_more=("KEEP", "1 (zoo.txt); it has submodules"))

    def test_a_detached_head(self):
        self.expect(self.trees(), worktree__lost=("KEEP", "no branch that stays holds its commit"),
                    worktree__held=("SAFE", "is also on"), worktree__on_a_branch=("SAFE", "is also on work"))

    def test_another_worktree_inside(self):
        self.expect(self.trees(), worktree__outer=("KEEP", "another worktree is inside it"))

    def test_another_repository_in_a_tracked_folder(self):
        self.expect(self.trees(), worktree__repo_inside=("KEEP", "another repository is inside a tracked folder: 1 (lib/a)"),
                    worktree__repo_inside_2=("KEEP", "another repository is inside a tracked folder: 1 (lib)"),
                    worktree__deep=("SAFE", ""))

    def test_a_worktree_whose_settings_point_elsewhere(self):
        self.expect(self.trees(), worktree__elsewhere=("CANNOT READ", "core.worktree"))

    def test_a_branch_without_a_commit(self):
        self.expect(self.trees(), worktree__unborn=("SAFE", "the branch no-commit-yet has no commit yet"))

    def test_locked_missing_and_submodules(self):
        self.expect(self.trees(), worktree__locked=("ASK", "locked: on a USB stick"), worktree__submodule=("ASK", "submodules"),
                    worktree__missing=("ASK", "git worktree repair"), worktree__submodule_before=("ASK", "submodules"),
                    worktree__submodule_moved=("KEEP", "changed, not committed: 1 (sub)"))

    def test_the_main_worktree_and_the_one_you_stand_in(self):
        rows = self.shared("trees/standing")[1]
        self.expect(rows, worktree__standing=("KEEP", "you are standing in it"), worktree__clean=("SAFE", ""))
        self.assertEqual(rows["worktree %s/octo/woods" % BASE], ("KEEP", "the main worktree"))

    def test_something_in_progress(self):
        self.expect(self.trees(), worktree__merging=("KEEP", "a merge is in progress"), worktree__busy=("KEEP", "index.lock"),
                    worktree__rebasing=("KEEP", "a rebase is in progress"), worktree__bisecting=("KEEP", "a bisect is in"),
                    worktree__notes=("KEEP", "a merge of notes is in progress"),
                    worktree__notes_done=("SAFE", ""))

    def test_changed_in_the_last_hours(self):
        self.expect(self.trees(), worktree__recent=("KEEP", "changed 12.0 hours ago"))
        self.expect(self.trees("--recent-hours", "3"), worktree__recent=("SAFE", ""))

    def test_a_worktree_that_cannot_be_read(self):
        code, rows, out = self.shared("woods")
        self.assertEqual(code, 4)
        self.expect(rows, worktree__corrupt=("CANNOT READ", "git status failed"),
                    worktree__redirected=("CANNOT READ", "answers for another repository"))
        if os.geteuid():  # root may open every folder
            self.expect(rows, worktree__closed_folder=("CANNOT READ", "git status warned: warning: could not open"))
        self.assertIn("- the worktree %s/octo/trees/corrupt: git status failed" % BASE, out)

    def test_refs_of_its_own(self):
        self.expect(self.trees(), worktree__own_refs=("KEEP", "refs of its own"))

    def test_a_name_with_a_newline_prints_one_line(self):
        out = self.shared("woods")[2]
        self.assertEqual(len(re.findall(r"(?m)^SAFE +worktree .*odd.*\\nSAFE", out)), 1)
        self.assertNotRegex(out, r"(?m)^SAFE +worktree forged")

    # --- the call ------------------------------------------------------------------------------

    def test_everything_read_is_exit_0_with_counts_and_what_it_cannot_see(self):
        with tempfile.TemporaryDirectory(dir=BASE) as tmp:
            s = Scene(tmp, "small")
            s.push(main=s.first, other=s.commit(s.first))
            code, _, out = self.plan(s.repo)
        self.assertEqual(code, 0, out)
        self.assertIn("  remote branch 0 SAFE, 2 KEEP, 0 ASK, 0 CANNOT READ", out)
        self.assertIn("Not looked at:\n- a session or program", out)
        self.assertIn("2 branch(es) of other remotes", self.shared("app")[2])

    def test_a_wrong_call_does_not_look_like_an_answer(self):
        for where, args in (("octo/app", ["--keep", "no-such-branch"]), ("home", []), ("octo/app", ["--recent-hours", "-1"]),
                            ("octo/app", ["--remote", "--upload-pack=x"]), ("octo/app", ["--github", "octo"])):
            r = subprocess.run([sys.executable, SCRIPT] + args, capture_output=True, text=True, cwd=os.path.join(BASE, where),
                               env=dict(os.environ, GIT_CEILING_DIRECTORIES=BASE))
            self.assertEqual((r.returncode, r.stdout), (2, ""), r.stderr)


# (text in the program, what replaces it, the test that must then fail)
MUTATIONS = [
    # branches
    ('in ("refs/heads/*", "refs/*") for s in specs', '!= "" for s in specs', "a_clone_of_one_branch"),
    ("sha in self.in_trunk_refs or self.holds(self.trunk_sha, sha)", "False", "merged_by_ancestry"),
    ('        for p in (p for p in about if p["state"] == "MERGED"):', "        for p in ():", "merged_by_ancestry"),
    ('            return KEEP, "the trunk"\n        if name == self.default:\n            return KEEP, "the remote\'s default branch"\n'
     "        if name in", "            pass\n        if name in", "the_trunk_and"),
    ("        if name in self.used_by:\n", "        if False:\n", "the_trunk_and"),
    ("self.used_by.setdefault(re.sub(\"^refs/heads/\", \"\", fh.read().strip()), path)\n        # every",
     "pass\n        # every", "the_trunk_and"),
    ('p["oid"] == sha or p["own"] and p["head"] in (name, follows)', "False", "head_or_base"),
    ('p["head"] in (name, follows)', 'p["head"] == name', "head_or_base"),
    ('if p["base"] == name:', "if False:", "head_or_base"),
    ('elif not self.holds(p["oid"], sha):', "elif False:", "commits_added_after"),
    ('p["merge"] and self.has(p["merge"]) and self.holds(self.trunk_sha, p["merge"])', "True", "merged_but_not_into"),
    ('closed = [p for p in about if p["state"] == "CLOSED"]', "closed = []", "closed_without"),
    ('return KEEP, "no pull request ever', 'return SAFE, "no pull request ever', "no_pull_request_ever"),
    ("if later and not exact:", "if later:", "a_branch_name_used"),
    ('p["own"] and p["head"] in names', 'p["head"] in names', "a_fork_with"),
    ('"own": not r["isCrossRepository"] or login.lower() == owner', '"own": True', "a_fork_with"),
    ('        if lean:\n            kept = [n for n in (r[len(self.mine):] for r in self.containing(sha, self.mine))\n'
     '                    if self.verdicts.get(("remote", n)) == KEEP and',
     '        if True:\n            kept = [n for n in (r[len(self.mine):] for r in self.containing(sha, self.mine))\n'
     '                    if n not in names and', "two_branches_never"),
    ('self.verdicts.get(("remote", n)) == KEEP and self.live.get(n)', "self.live.get(n)", "closed_without"),
    ("== KEEP and self.live.get(n) == self.tracking.get(n)]", "== KEEP]", "a_local_branch_and"),
    ("        if sha != here:\n", "        if False:\n", "a_local_branch_and"),
    ("gone = sorted(set(self.tracking) - set(live) - self.fetched_prs)", "gone = []", "gone_from_the_remote"),
    ('if p["oid"] != sha and not self.has(p["oid"]):', "if False:", "a_merged_commit"),
    ("return any(n in self.a.keep for n in names)", "return False", "names_to_keep"),
    ('return [line for line in out.split("\\n") if line]', "return out.splitlines()", "odd_branch_names"),
    ("if verdict == SAFE and twins:", "if False:", "names_that_differ"),
    ("(*self.heads, *self.used_by)", "self.heads", "names_that_differ"),
    ('update-ref \\"$keep/commits/$sha\\" \\"$sha\\"\\n"', 'rev-parse -q HEAD >/dev/null\\n"', "names_that_differ"),
    ('            return KEEP, "the trunk"\n        if name == self.default:\n            return KEEP, "the remote\'s default branch"\n'
     "        if self.live is None:", '            return KEEP, "the trunk"\n        if self.live is None:', "the_remotes_default"),
    (" - self.fetched_prs)", ")", "fetched_pull"),
    ('if self.tracking[n] in oids}', "}", "fetched_pull"),
    ('"GIT_NO_REPLACE_OBJECTS": "1", ', "", "no_pull_request_ever"),
    # reading
    ('"GIT_DIR GIT_WORK_TREE', '"GIT_WORK_TREE', "another_repository_in_the"),
    ("        if not self.has(self.trunk_sha):\n", "        if False:\n", "a_trunk_that_is_not"),
    ("        if trunk not in live:\n            raise", "        if False:\n            raise", "a_remote_without"),
    ('"--repo", repo, ', "", "pull_requests_are_asked"),
    (" or login.lower() == owner", "", "from_a_fork"),
    ("        if self.open is None:\n            return CANNOT, \"the open pull requests were not read\"\n        guard = "
     "self.protected(sha or here", "        self.open = self.open or []\n        guard = self.protected(sha or here",
     "open_pull_requests_that"),
    ("if len(prs) >= OPEN_LIMIT:", "if False:", "open_pull_requests_that"),
    ("prs or ([], False)", "prs or ([], True)", "a_full_page"),
    ("    except OSError as e:\n        raise Unread(\"%s did", "    except KeyError as e:\n        raise Unread(\"%s did",
     "no_gh_is_never"),
    ("return prs, False", "return prs, True", "a_full_page"),
    ("if p.returncode not in ok:", "if False:", "a_full_page"),
    (" if not HARMLESS.match(line)]", "]", "a_warning_about"),
    ("/HEAD$\")", "/\")", "a_warning_about"),
    ("os.killpg(p.pid, signal.SIGKILL)", "p.kill()", "a_folder_that_hangs"),
    ('"--no-optional-locks", ', "", "it_changes_nothing"),
    ("worktree list --porcelain |", "worktree list |", "the_backup_commands"),
    ('shlex.quote(self.common)', "self.common", "the_backup_commands"),
    # worktrees
    ('return verdict, shown(w["path"]), "; "', 'return KEEP, shown(w["path"]), "; "', "a_clean_worktree"),
    ("return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)", "return path.startswith(folder)",
     "a_clean_worktree"),
    ('"--untracked-files=normal",\n', "\n", "files_that_are_in"),
    ('if r[:2] not in ("??", "!!")', "if False", "files_that_are_in"),
    ('"--ignored=matching", ', "", "ignored_files"),
    ("not SECRET.search(n), ", "", "ignored_files"),
    ("bool(REBUILT.search(n)), ", "", "ignored_files"),
    ('                found.append((ASK, "it has submodules"))\n',
     '                found.append((ASK, "it has submodules"))\n                break\n', "files_that_git"),
    ("        if hidden:\n", "        if False:\n", "files_that_git"),
    ("found.append((KEEP, w[\"HEAD\"]))", "pass", "a_detached_head"),
    ("in (KEEP, SAFE) and current", "in () and current", "a_detached_head"),
    ("        if nested:\n", "        if False:\n", "another_worktree"),
    ('if "locked" in w:', "if False:", "locked_missing"),
    ('if "prunable" in w:', "if False:", "locked_missing"),
    ('if row[2:8] == "160000" and', "if False and", "locked_missing"),
    ("        if inside(self.here, real):\n", "        if False:\n", "the_main_worktree"),
    ('if w.get("main"):', "if False:", "the_main_worktree"),
    ("        if going:\n", "        if False:\n", "something_in"),
    ("if hours < self.a.recent_hours:", "if False:", "changed_in"),
    ("        if os.path.realpath(points) !=", "        if False and os.path.realpath(points) !=", "a_worktree_that_cannot"),
    ("found.append((CANNOT, str(e)))", "pass", "a_worktree_that_cannot"),
    ("if said and p.returncode == 0 and not warnings:", "if False:", "a_worktree_that_cannot"),
    ('"refs/worktree", ', "", "refs_of_its_own"),
    ("return text if text.isprintable() and text == text.strip() else ascii(text)", "return text", "a_name_with"),
    ("--ignore-submodules=none", "--ignore-submodules=all", "locked_missing"),
    ('if "modules" in there:', "if False:", "locked_missing"),
    ("        if repos:\n", "        if False:\n", "another_repository_in_a"),
    ("            while above and above not in folders:\n", "            if above:\n", "another_repository_in_a"),
    ("if not os.path.samefile(top, path):", "if False:", "a_worktree_whose"),
    ('if w["branch"] and not w["HEAD"].strip("0"):', "if False:", "a_branch_without"),
    # the call
    ('            print("- " + line)\n        if self.others:', "            pass\n        if self.others:", "everything_read"),
    ("EXIT_OK, EXIT_WRONG_CALL, EXIT_UNREAD = 0, 2, 4", "EXIT_OK, EXIT_WRONG_CALL, EXIT_UNREAD = 4, 2, 0", "everything_read"),
    ("            if name not in known and", "            if False and", "a_wrong_call"),
]


@unittest.skipIf(os.environ.get("CLEANUP_PLAN"), "already running on a broken copy")
class EachTestCanFail(unittest.TestCase):
    def test_breaking_the_program_turns_the_named_test_red(self):
        with open(SCRIPT, encoding="utf-8") as fh:
            text = fh.read()
        tests = sorted((t for t in dir(CleanupPlan) if t.startswith("test_")), key=len)

        def try_one(numbered):
            i, (old, new, prefix) = numbered
            test = next(t for t in tests if t.startswith("test_" + prefix))
            if text.count(old) != 1:
                return test, "found %d times: %r" % (text.count(old), old)
            broken = write(tmp, "%d/cleanup_plan.py" % i, text.replace(old, new))
            r = subprocess.run([sys.executable, os.path.abspath(__file__), "CleanupPlan." + test], capture_output=True, text=True,
                               timeout=120, env=dict(os.environ, CLEANUP_PLAN=broken, CLEANUP_SCENES=BASE))
            if r.returncode == 0:
                return test, "%s still passes with %r instead of %r" % (test, new, old)
            if "Ran 1 test" not in r.stderr or "SyntaxError" in r.stderr:
                return test, "%s did not run with %r:\n%s" % (test, new, r.stderr)
            return test, ""

        with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(2) as pool:
            answers = list(pool.map(try_one, enumerate(MUTATIONS)))
        self.assertEqual("\n".join(wrong for _, wrong in answers if wrong), "")
        self.assertEqual(sorted(set(tests) - {t for t, _ in answers}), [], "no mutation proves that these can fail")


if __name__ == "__main__":
    unittest.main()
