"""landing_check.py on real scratch repositories with a stand-in `gh`, and proof that each test can fail."""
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
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = os.path.join(
    ROOT, "plugins/agent-traffic-control/skills/check-a-stale-branch-is-not-undoing-newer-main-work/scripts/landing_check.py")
DAY, START = 86400, 1767225600  # 1 January 2026
ODD = "it's \"odd\"\nWARNING  forged *.md"
CLEAN = "Nothing to warn about, within what it can see."

# Answers from $GH_STATE: `view`, `list-head` or `list-base`. With <that>.fails it prints its answer and fails,
# as when only half of it arrives; with <that>.hangs it starts a child and waits.
FAKE_GH = """#!/bin/sh
echo "$*" >> "$GH_STATE/calls"
case "$*" in "pr view"*) k=view ;; *--head*) k=list-head ;; *) k=list-base ;; esac
if [ -f "$GH_STATE/$k.hangs" ]; then sleep 25 & echo $! > "$GH_STATE/pid"; wait; fi
cat "$GH_STATE/$k"
if [ -f "$GH_STATE/$k.fails" ]; then echo "HTTP 502" >&2; exit 1; fi
"""
REAL_GIT = shutil.which("git")
# Passes everything on, but says that it is an old version.
OLD_GIT = """#!/bin/sh
if [ "$1" = version ]; then echo "git version 2.37.9 (Old)"; exit; fi
exec "%s" "$@"
""" % REAL_GIT


def git(folder, *args, **kw):
    if "input" not in kw:
        kw["stdin"] = subprocess.DEVNULL  # a planted program that reads its input must not wait for the keyboard
    p = subprocess.run([REAL_GIT, "-C", folder] + list(args), capture_output=True, **kw)
    if p.returncode:
        raise AssertionError("git %s: %s" % (args, p.stderr))
    return os.fsdecode(p.stdout).strip()


def write(folder, name, text="x\n"):
    path = os.path.join(folder, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(text if isinstance(text, bytes) else os.fsencode(text))
    return path


def program(folder, name, text):
    os.chmod(write(folder, name, text), 0o755)


class Scene:
    """A remote, a clone of it, and commits made without a checkout. The program never looks at one."""

    def __init__(self, base):
        self.base, self.remote, self.repo = base, os.path.join(base, "octo/app.git"), os.path.join(base, 'my "clone"')

    def commit(self, start, files, message, day, parents=None, written=None, modes=None):
        """`start`: whose files it begins with. `files`: {path: text, or None to delete it}."""
        index = os.path.join(self.base, "index")
        env = dict(os.environ, GIT_INDEX_FILE=index, GIT_COMMITTER_DATE="%d +0000" % (START + day * DAY),
                   GIT_AUTHOR_DATE="%d +0000" % (START + (day if written is None else written) * DAY))
        git(self.repo, "read-tree", *([start] if start else ["--empty"]), env=env)
        rows = b""
        for path, text in files.items():
            blob = "0" * 40 if text is None else git(self.repo, "hash-object", "-w", "--stdin", env=env, input=os.fsencode(text))
            rows += b"%s %s\t%s\0" % (("0" if text is None else (modes or {}).get(path, "100644")).encode(), blob.encode(), os.fsencode(path))
        git(self.repo, "update-index", "-z", "--add", "--index-info", env=env, input=rows)
        tree = git(self.repo, "write-tree", env=env)
        parents = [start] if parents is None and start else parents or []
        return git(self.repo, "commit-tree", tree, "-m", message, *[x for p in parents for x in ("-p", p)], env=env)

    def land(self, message, day, files, **kw):
        self.main = self.commit(self.main, files, message, day, **kw)

    def text(self, path, commit=None):
        return os.fsdecode(subprocess.run([REAL_GIT, "-C", self.repo, "cat-file", "blob", "%s:%s" % (commit or self.main, path)],
                                          check=True, capture_output=True).stdout)

    def push(self, **refs):
        git(self.repo, "push", "-q", "-f", self.remote, *["%s:refs/%s" % (sha, ref) for ref, sha in refs.items()])


APP = "".join("def step_%d():\n    return work(%d)\n\n" % (i, i) for i in range(12))
FIGURES = "".join("| row %d | 10 |\n" % i for i in range(9))


def settings(base):
    return {"GIT_CONFIG_GLOBAL": base + "/gitconfig", "GIT_CONFIG_NOSYSTEM": "1", "HOME": base + "/home", "TMPDIR": base + "/tmp",
            "XDG_CONFIG_HOME": base + "/home", "GH_STATE": base + "/gh", "PATH": base + "/bin" + os.pathsep + os.environ["PATH"]}


def configure(base):
    write(base, "gitconfig", "[user]\nname = A\nemail = a@example.com\n[init]\ndefaultBranch = main\n[gc]\nauto = 0\n"
          "[url \"%s/\"]\ninsteadOf = https://github.com/\n" % base)


def build(base):
    """main with ten landings, one a day. Each touches something that a pull request can undo."""
    for name in ("home", "tmp", "gh"):
        os.makedirs(os.path.join(base, name))
    program(base, "bin/gh", FAKE_GH)
    configure(base)
    with mock.patch.dict(os.environ, settings(base)):
        s = Scene(base)
        git(base, "init", "-q", "--bare", s.remote)
        git(base, "init", "-q", s.repo)
        git(s.repo, "remote", "add", "origin", "https://github.com/octo/app.git")
        s.first = s.main = s.commit(None, {
            "app.py": APP, "figures.md": FIGURES, "list.md": "- one\n- two\n", "old.txt": "an old page\nof two lines\n", "run.sh": "go\n",
            "picture": b"\0one", "conf.yaml": "top:\n  inner: 1\n  other: 2\n", "adr/0016-first.md": "sixteen\n", "adr/0015-x.md": "x\n",
            "sql/001_up.sql": "u\n", "sql/001_down.sql": "d\n", ODD: "- odd one\n- odd two\n"}, "first", 0)
        s.land("Faster steps (#1)", 1, {"app.py": APP.replace("work(3)", "fast(3)").replace("work(8)", "fast(8)")})
        s.land("New figures (#2)", 2, {"figures.md": FIGURES.replace("row 3 | 10", "row 3 | 20").replace("row 7 | 10", "row 7 | 70")})
        s.land("Row three again (#3)", 3, {"figures.md": s.text("figures.md").replace("row 3 | 20", "row 3 | 30")})
        s.land("A new module (#4)", 4, {"new.py": "import os\nprint(os.name)\nprint('new')\nprint('module')\n"})
        s.land("Old page goes (#5)", 5, {"old.txt": None})
        s.land("Entry three (#6)", 6, {"list.md": "- one\n- two\n- three, by a sibling\n"})
        s.land("Make it executable (#7)", 7, {"run.sh": "go\n"}, modes={"run.sh": "100755"})
        s.land("A better picture (#8)", 8, {"picture": b"\0two"})
        s.land("Indent it (#9)", 9, {"conf.yaml": "top:\n  inner: 1\n    other: 2\n"})
        s.land("Decision 17 (#10)", 10, {"adr/0017-theirs.md": "seventeen\n", ODD: "- odd one\n- odd two\n- odd three\n"})
        s.push(**{"heads/main": s.main})
        git(s.repo, "fetch", "-q", "origin")
        write(base, "commits", s.first + " " + s.main)


BASE = None


def setUpModule():
    global BASE
    BASE = os.path.realpath(tempfile.mkdtemp())
    build(BASE)


def tearDownModule():
    shutil.rmtree(BASE)


def load(path):
    spec = importlib.util.spec_from_file_location("landing_check", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Case(unittest.TestCase):
    """Each test works in a copy of the scene."""

    def setUp(self):
        self.base = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.base)
        shutil.copytree(BASE, self.base, dirs_exist_ok=True)
        configure(self.base)
        for patch in (mock.patch.dict(os.environ, settings(self.base)), mock.patch.object(tempfile, "tempdir", self.base + "/tmp")):
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(os.chdir, os.getcwd())
        self.s = Scene(self.base)
        with open(self.base + "/commits") as fh:
            self.s.first, self.s.main = fh.read().split()
        os.chdir(self.s.repo)
        self.lc = load(SCRIPT)

    def gh(self, **answers):
        for name, text in answers.items():
            write(self.base, "gh/" + name.replace("_", "-", 1).replace("_", "."), text if isinstance(text, str) else json.dumps(text))

    def pull(self, head, branch="mine", **change):
        """Push it as pull request 50 and stand on its branch."""
        self.pr = dict({"number": 50, "title": "Mine", "body": "", "state": "OPEN", "headRefName": branch, "headRefOid": head,
                        "baseRefName": "main", "isCrossRepository": False}, **change)
        self.s.push(**{"heads/" + branch: head, "pull/50/head": head})
        git(self.s.repo, "update-ref", "refs/heads/" + branch, head)
        git(self.s.repo, "symbolic-ref", "HEAD", "refs/heads/" + branch)
        self.gh(view=self.pr, list_head=[self.pr], list_base=[])

    def run_it(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.code = self.lc.main(list(args))
        self.out = out.getvalue()
        self.assertEqual(os.listdir(self.base + "/tmp"), [], "it leaves its scratch folder behind")
        return self.out

    def check(self, files, *args, start=None, **kw):
        """What it says about a pull request with one commit."""
        self.pull(self.s.commit(start or self.s.main, files, "my work", 20, **kw))
        return self.run_it(*args)

    def undone(self):
        return sorted(int(n) for n in re.findall(r"^WARNING  undoes landed work: .*\(#(\d+)\)\"$", self.out, re.M))

    def silent(self):
        self.assertIn(CLEAN, self.out)
        self.assertNotIn("WARNING", self.out)
        self.assertEqual(self.code, 0)


class Undoing(Case):
    """What it is for: would landed work be undone?"""

    def test_a_branch_that_is_only_behind_is_silent(self):
        self.check({"app.py": APP.replace("work(5)", "mine(5)"), "mine.txt": "mine\n"}, start=self.s.first)
        self.silent()
        self.assertIn("2 changed file(s)", self.out)
        self.assertRegex(self.out, r"2 landed commit\(s\) in those files since 2025-11-12, the last 60 days of main")
        self.assertIn("It can't see:", self.out)

    def test_old_files_on_top_of_new_main(self):
        self.check({"mine.txt": "mine\n"}, start=self.s.first, parents=[self.s.main])
        self.assertEqual(self.undone(), [1, 2, 3, 5, 6, 7, 8, 9, 10])
        self.assertRegex(self.out, r"WARNING  2 file\(s\) would vanish from main\n  - adr/0017-theirs.md, last changed by "
                                   r"[0-9a-f]{9} 2026-01-11 \"Decision 17 \(#10\)\"\n  - new.py, last")
        self.assertRegex(self.out, r"#5\)\"\n  - old.txt: it took this file away, and it would be back")
        self.assertRegex(self.out, r"#7\)\"\n  - run.sh: its change of the file mode is undone")
        self.assertEqual(self.code, 0)
        self.assertNotIn(CLEAN, self.out)
        self.assertNotIn(": put back in", self.out)  # a landing that is undone as a whole is named once for each file

    def test_one_figure_put_back(self):
        self.check({"figures.md": self.s.text("figures.md").replace("row 7 | 70", "row 7 | 10")})
        self.assertEqual(self.undone(), [2])
        self.assertIn('put back in 1 line(s): "| row 7 | 70 |" becomes "| row 7 | 10 |" again', self.out)
        # two landings changed this one, and the value from before both comes back
        self.check({"figures.md": self.s.text("figures.md").replace("row 3 | 30", "row 3 | 10")})
        self.assertEqual(self.undone(), [3])

    def test_a_figure_put_back_beside_an_edit(self):
        self.check({"figures.md": self.s.text("figures.md").replace("row 7 | 70", "row 7 | 10").replace("row 8 | 10", "row 8 | 12")})
        self.assertEqual(self.undone(), [2])
        self.assertIn('put back in 1 line(s): "| row 7 | 70 |" becomes "| row 7 | 10 |" again', self.out)

    def test_a_new_value_is_silent(self):
        self.check({"figures.md": self.s.text("figures.md").replace("row 7 | 70", "row 7 | 75").replace("row 3 | 30", "row 3 | 35"),
                    "conf.yaml": "top:\n  inner: 1\n    other: 3\n"})
        self.silent()
        # what a later landing has replaced or brought back already is not this pull request's doing
        self.s.land("Entry three in other words (#11)", 11, {"list.md": "- one\n- two\n- number three\n"})
        self.s.land("Old page returns (#12)", 12, {"old.txt": "an old page\nof two lines\n"})
        self.s.push(**{"heads/main": self.s.main})
        self.check({"list.md": "- one\n- 2\n- number three\n", "old.txt": "an old page\nof two lines\nand one more\n"})
        self.silent()

    def test_an_addition_that_goes(self):
        self.check({"list.md": "- one\n- two\n- mine, in its place\n"})
        self.assertEqual(self.undone(), [6])
        self.assertIn('all 1 line(s) that it added would be gone, such as "- three, by a sibling"', self.out)
        self.check({"list.md": "- one\n- two\n", "other.md": "- three, by a sibling\n"})  # it moved
        self.silent()

    def test_a_conflict_settled_with_the_old_side(self):
        mine = self.s.commit(self.s.first, {"figures.md": FIGURES.replace("row 3 | 10", "row 3 | 15")}, "mine", 1)
        settled = {"figures.md": self.s.text("figures.md").replace("row 3 | 30", "row 3 | 15")}
        self.pull(self.s.commit(self.s.main, settled, "merge", 12, parents=[mine, self.s.main]))
        self.run_it()
        self.assertEqual(self.undone(), [3])
        self.assertIn("a conflict settled with the branch's side?", self.out)
        # the same value, but written by somebody who had seen the landed one
        merged = self.s.commit(self.s.main, {}, "merge", 12, parents=[mine, self.s.main])
        self.pull(self.s.commit(merged, settled, "mine again", 13))
        self.run_it()
        self.silent()
        ours = {"app.py": self.s.text("app.py").replace("fast(", "own(")}
        mine2 = self.s.commit(self.s.first, ours, "mine", 0.5)
        merged = self.s.commit(self.s.main, {}, "merge", 12, parents=[mine2, self.s.main])
        self.pull(self.s.commit(merged, ours, "mine again", 13))
        self.run_it()
        self.silent()
        # written after #3 had landed, on a branch that did not have it. The page says that it can't see this
        late = self.s.commit(self.s.first, {"figures.md": FIGURES.replace("row 3 | 10", "row 3 | 15")}, "mine", 5)
        self.pull(self.s.commit(self.s.main, settled, "merge", 12, parents=[late, self.s.main]))
        self.run_it()
        self.silent()
        # a new value that was found while merging
        self.pull(self.s.commit(self.s.main, {"figures.md": settled["figures.md"].replace("15", "45")}, "merge", 12, parents=[mine, self.s.main]))
        self.run_it()
        self.silent()

    def test_a_conflict_settled_in_a_rebase(self):
        ours = self.s.text("app.py").replace("fast(3)", "own(3)").replace("fast(8)", "own(8)")
        self.check({"app.py": ours}, written=0.5)
        self.assertEqual(self.undone(), [1])
        self.check({"app.py": ours}, written=15)
        self.silent()
        # one line only: as likely a value that was measured again. The page says that it can't see this
        self.check({"figures.md": self.s.text("figures.md").replace("row 3 | 30", "row 3 | 15")}, written=0.5)
        self.silent()


class WhichFiles(Case):
    """The same question for other kinds of files and landings, and how much it looks at and prints."""

    def test_files_that_have_no_lines_to_compare(self):
        self.check({"picture": b"\0one"})
        self.assertEqual(self.undone(), [8])
        self.check({"conf.yaml": "top:\n  inner: 1\n  other: 2\n"})
        self.assertEqual(self.undone(), [9])
        self.check({"old.txt": "an old page\nof two lines\n"})
        self.assertEqual(self.undone(), [5])
        self.check({"run.sh": "go\n"})
        self.assertEqual(self.undone(), [7])
        self.lc.BIG = 20
        self.check({"app.py": APP})
        self.assertEqual(self.undone(), [1])

    def test_a_file_that_moves(self):
        text = self.s.text("new.py")
        self.check({"new.py": None, "lib/new.py": text})
        self.silent()
        self.assertIn("MOVED    new.py to lib/new.py", self.out)
        self.check({"figures.md": None, "lib/figures.md": self.s.text("figures.md").replace("row 7 | 70", "row 7 | 10")})
        self.assertEqual(self.undone(), [2])

    def test_how_far_back_and_how_much(self):
        self.check({"app.py": APP}, "--days", "3")
        self.silent()
        self.assertIn("0 landed commit(s) in those files since 2026-01-08, the last 3 days of main", self.out)
        self.lc.LANDINGS = 1
        self.check({"figures.md": self.s.text("figures.md").replace("row 3 | 30", "row 3 | 20")})
        self.assertEqual((self.undone(), self.code), ([3], 4))
        self.assertIn("2 older landings in files that change very often", self.out)

    def test_long_lists_are_cut_and_counted(self):
        self.lc.SHOWN = 2
        self.check({}, start=self.s.first, parents=[self.s.main])
        self.assertEqual(self.undone(), [9, 10])
        self.assertIn("WARNING  and 7 more landed commits: --all shows them", self.out)
        self.assertIn("10 warning(s). Decide", self.out)
        self.run_it("--all")
        self.assertEqual(len(self.undone()), 9)

    def test_a_long_subject_keeps_its_number(self):
        self.s.land("word " * 40 + "(#88)", 11, {"long.md": "one long subject\n"})
        self.s.push(**{"heads/main": self.s.main})
        self.check({"long.md": "mine\n"})
        self.assertEqual(self.undone(), [88])
        self.assertNotIn("word " * 25, self.out)

    def test_a_landing_by_merge_commit_counts(self):
        side = self.s.commit(self.s.first, {"side.md": "side one\nside two\n"}, "inner", 11)
        self.s.main = self.s.commit(self.s.main, {"side.md": "side one\nside two\n"}, "Merge pull request (#77)", 12, parents=[self.s.main, side])
        self.s.push(**{"heads/main": self.s.main})
        self.check({"side.md": "mine\n"})
        self.assertEqual(self.undone(), [77])


class Edges(Case):
    """Where an answer could look clean, or name the wrong thing, though the rules above are right."""

    def land(self, message, day, files):
        self.s.land(message, day, files)
        self.s.push(**{"heads/main": self.s.main})

    def figure(self, *args):
        """Put one landed figure back, and expect that it is noticed."""
        self.check({"figures.md": self.s.text("figures.md").replace("row 7 | 70", "row 7 | 10")}, *args)
        self.assertEqual(self.undone(), [2])

    def test_a_figure_beside_a_new_picture(self):
        """git gives the files one after another: a picture must not make the text before it count as one too."""
        for n in range(4):  # the order goes by the names that git gives them
            self.check({"figures.md": self.s.text("figures.md").replace("row 7 | 70", "row 7 | 10"), "picture": b"\0new %d" % n})
            self.assertIn(2, self.undone())

    def test_two_landings_undone_in_one_picture(self):
        self.land("The best picture (#11)", 11, {"picture": b"\0three"})
        self.check({"picture": b"\0one"})
        self.assertEqual(self.undone(), [8, 11])

    def test_a_wrong_clock_hides_nothing(self):
        self.land("Too early (#11)", -400, {"early.md": "x\n"})
        self.land("In between (#12)", 12, {"between.md": "x\n"})
        self.figure()
        self.land("Too late (#13)", 20000, {"late.md": "x\n"})
        self.figure()

    def test_a_very_long_time(self):
        self.figure("--days", "30000")

    def test_it_says_what_happened_to_the_file(self):
        self.check({"old.txt": "an old page\nof 2 lines\n"})
        self.assertRegex(self.out, r"#5\)\"\n  - old.txt: it took this file away, and it would be back with other text\n")
        self.land("An icon (#11)", 11, {"icon": b"\0a"})
        self.check({"icon": b"\0b"})
        self.assertRegex(self.out, r"#11\)\"\n  - icon: the version that it added would be replaced\n")

    def test_an_old_line_that_proves_nothing(self):
        # 4 stood beside 5, not in its place: another landing took it away later
        self.land("Pairs (#11)", 10.1, {"pairs.md": "a\n| east | 4 |\nb\nc\nd\n"})
        self.land("East again (#12)", 10.2, {"pairs.md": "a\n| east | 4 |\n| east | 5 |\nb\nc\nd\ne\n"})
        self.land("Fewer (#13)", 10.3, {"pairs.md": "a\n| east | 5 |\nb\nd\ne\n"})
        self.check({"pairs.md": "a\n| east | 4 |\nb\nd\ne\n"})
        self.silent()
        # the old line also stands elsewhere
        self.land("Twice (#14)", 10.4, {"twice.md": "a\n| west | 1 |\nb\n| west | 1 |\nc\nd\n"})
        self.land("Once (#15)", 10.5, {"twice.md": "a\n| west | 2 |\nb\n| west | 1 |\nc\ne\n"})
        self.check({"twice.md": "a\n| west | 1 |\nb\n| west | 1 |\nc\ne\n"})
        self.silent()


class TheRest(Case):
    """Numbers, closing words, other pull requests, and which commit this is about."""

    def test_two_files_with_one_number(self):
        self.check({"adr/17-mine.md": "x\n", "adr/0018-new.md": "x\n"})
        self.assertIn("WARNING  two files with one number: the one that landed first keeps it\n  - 17 in adr: 0017-theirs.md, 17-mine.md\n",
                      self.out)
        self.check({"log/2026-01-02-a.md": "a\n", "log/2026-01-02-b.md": "b\n", "adr/0017-theirs.html": "x\n", "sql/002_up.sql": "u\n",
                    "sql/002_down.sql": "d\n"})
        self.silent()
        self.assertIn("but not in sql, where numbers repeat anyway", self.out)

    def test_two_numbered_files_with_dots(self):
        self.check({"sql2/001.users.sql": "u\n", "sql2/001.orders.sql": "o\n", "sql2/002.users.sql": "u\n",
                    "docs/0017.md": "x\n", "docs/0017.html": "x\n", "docs/0018-a.md": "x\n", "docs/0018-a.en.md": "x\n"})
        self.assertIn("\n  - 1 in sql2: 001.orders.sql, 001.users.sql\n", self.out)
        self.assertNotIn(" in docs", self.out)

    def test_closing_words(self):
        self.pull(self.s.commit(self.s.main, {"a": "a\n"}, "x\n\nresolves octo/app#7", 20), title="Fixes: #4", body="This does not\nand it doesn't close #5.")
        self.run_it()
        self.assertIn('CLOSES   "Fixes: #4" in the title closes', self.out)
        self.assertIn('WARNING  "close #5" in the description closes the issue although "not" stands before it', self.out)
        self.assertRegex(self.out, r'CLOSES   "resolves octo/app#7" in the message of commit [0-9a-f]+ closes')
        self.assertIn("1 warning(s). Decide", self.out)
        self.pull(self.pr["headRefOid"], body="It doesn\u2019t close #5.\n\nThis does not\nfix #6 yet.\n\nNot today\n\nfixes #8\n- not here\n- fixes #9")
        self.run_it()
        self.assertEqual(re.findall(r'^WARNING  "(.*?)"', self.out, re.M), ["close #5", "fix #6"])
        self.assertEqual(re.findall(r'^CLOSES   "(.*?)" in the desc', self.out, re.M), ["fixes #8", "fixes #9"])

    def test_pull_requests_that_are_based_on_it(self):
        self.pull(self.s.commit(self.s.main, {"a": "a\n"}, "x", 20))
        self.gh(list_base=[{"number": 61, "title": "Upper"}])
        self.run_it()
        self.assertRegex(self.out, r"WARNING  1 open pull request\(s\) are based on this branch.*\n  - #61 Upper\n")
        with open(self.base + "/gh/calls") as fh:
            self.assertIn("pr list --base mine --state open --limit 100 --json number,title --repo github.com/octo/app\n", fh.read())

    def test_not_the_same_commit(self):
        old = self.s.commit(self.s.main, {"a": "a\n"}, "x", 20)
        new = self.s.commit(old, {"a": "b\n"}, "y", 21)
        self.pull(old)
        git(self.s.repo, "update-ref", "refs/heads/mine", new)  # not pushed
        self.run_it()
        self.assertEqual(self.code, 1)
        self.assertRegex(self.out, "STOP     not the same commit: this folder is at %s, the pushed branch is at %s" % (new[:12], old[:12]))
        self.run_it("50", "--any-folder")
        self.silent()
        self.s.push(**{"heads/mine": new})  # GitHub has not noticed yet
        self.run_it()
        self.assertEqual(self.code, 1)
        self.assertIn("against the trial merge of " + old[:12], self.out)
        git(self.s.remote, "update-ref", "-d", "refs/heads/mine")
        git(self.s.repo, "update-ref", "refs/heads/mine", old)
        self.run_it()
        self.assertEqual(self.code, 1)
        self.assertIn("STOP     the branch mine is not on origin", self.out)

    def test_a_pull_request_from_a_fork_and_one_on_another_base(self):
        head = self.s.commit(self.s.first, {"a": "a\n"}, "x", 20)
        self.pull(head, isCrossRepository=True)
        self.s.push(**{"heads/mine": self.s.first})  # a branch of the same name here is another one
        for number in ("50",), ():  # without a number, it is the one with the commit of this folder
            self.run_it(*number)
            self.silent()
        self.s.push(**{"heads/release": self.s.first})
        self.pull(head, baseRefName="release")
        self.run_it()
        self.silent()
        self.assertIn("Compared with release, the base of this pull request, not with main.", self.out)
        self.assertIn("release at " + self.s.first[:12], self.out)

    def test_too_late_or_nothing_to_do(self):
        self.pull(self.s.commit(self.s.main, {}, "x", 20), state="MERGED")
        self.run_it()
        self.assertEqual(self.code, 4)
        self.assertIn("#50 is MERGED already", self.out)
        self.assertIn("WARNING  it would change nothing on main", self.out)

    def test_before_delete(self):
        head = self.s.commit(self.s.main, {"a": "a\n"}, "x", 20)
        self.pull(head, state="MERGED")
        fork = dict(self.pr, number=49, isCrossRepository=True, state="OPEN")
        self.gh(list_head=[fork, self.pr])
        out = self.run_it("--before-delete", "mine")
        self.assertEqual(self.code, 0)
        self.assertIn("#50 merged it into main.", out)
        self.assertIn("\ngit push --force-with-lease=refs/heads/mine:%s origin --delete refs/heads/mine\n" % head, out)
        for why, answers in (("1 open pull request(s) are based on it", {"list_base": [{"number": 61, "title": "Upper"}]}),
                             ("no pull request from this branch is merged", {"list_head": [dict(self.pr, state="CLOSED")]}),
                             ("no pull request from this branch is merged", {"list_head": [dict(fork, state="MERGED")]}),
                             ("#51 from this branch is still open", {"list_head": [self.pr, dict(self.pr, number=51, state="OPEN")]}),
                             ("somebody pushed since", {"list_head": [dict(self.pr, headRefOid=self.s.first)]})):
            self.gh(**dict({"list_head": [self.pr], "list_base": []}, **answers))
            out = self.run_it("--before-delete", "mine")
            self.assertEqual((self.code, "git push" in out), (1, False), why)
            self.assertIn(why, out)
        self.gh(list_head=[self.pr], list_base=[])
        with mock.patch.object(self.lc, "PAGE", 1):
            out = self.run_it("--before-delete", "mine")
        self.assertEqual((self.code, "git push" in out), (4, False))
        self.assertIn("a full page of 1, there may be more", out)
        # the command that it prints: it refuses after a push, and deletes otherwise
        command = re.search(r"^git push .*", self.run_it("--before-delete", "mine"), re.M).group()
        for shell in filter(shutil.which, ("bash", "zsh")):
            for tip, code in ((self.s.first, 1), (head, 0)):
                self.s.push(**{"heads/mine": tip})
                self.assertEqual(subprocess.run([shell, "-c", command], capture_output=True).returncode, code, shell)
                self.assertEqual(git(self.s.remote, "for-each-ref", "refs/heads/mine") == "", code == 0)
        self.s.push(**{"heads/mine": head})
        self.gh(list_head=[self.pr], list_base=[], list_base_fails="")
        out = self.run_it("--before-delete", "mine")
        self.assertEqual((self.code, "git push" in out), (4, False))
        os.remove(self.base + "/gh/list-base.fails")
        git(self.s.remote, "update-ref", "-d", "refs/heads/mine")
        out = self.run_it("--before-delete", "mine")
        self.assertEqual((self.code, "git push" in out, "There is nothing to delete." in out), (0, False, True))


class NotRead(Case):
    """What fails, hangs or tries to interfere. None of it may look like a clean answer."""

    def not_clean(self, *said):
        self.assertEqual(self.code, 4)
        self.assertNotIn(CLEAN, self.out)
        self.assertIn("NOT EVERYTHING WAS CHECKED, so this is no pass.", self.out)
        for text in said:
            self.assertIn(text, self.out)

    def test_a_conflict(self):
        self.check({"figures.md": FIGURES.replace("row 3 | 10", "row 3 | 15")}, start=self.s.first)
        self.not_clean("WARNING  CONFLICT with main, so there is no trial result.", "\n  - figures.md\n",
                       "NOT CHECKED, because of that: files that would vanish; doubled numbers; landed work that would be undone")
        self.assertEqual(self.undone(), [])

    def test_without_gh_or_with_half_an_answer(self):
        self.pull(self.s.commit(self.s.first, {}, "fixes #3", 20, parents=[self.s.main]))
        for number in ((), ("50",)):
            for name, text in (("view.fails", ""), ("list-head.fails", ""), ("view", "{"), ("list-head", "[")):
                write(self.base, "gh/" + name, text)
            self.run_it(*number)
            self.not_clean("COULD NOT READ  the pull request: ", "open pull requests based on this branch", 'CLOSES   "fixes #3"')
            self.assertEqual(len(self.undone()), 9)
        os.remove(self.base + "/bin/gh")
        with mock.patch.dict(os.environ, PATH=os.path.dirname(REAL_GIT) if not os.path.exists(os.path.dirname(REAL_GIT) + "/gh") else self.only_git()):
            self.run_it()
        self.not_clean("gh pr list did not start: No such file")
        self.assertEqual(len(self.undone()), 9)

    def only_git(self):
        os.makedirs(self.base + "/only")
        os.symlink(REAL_GIT, self.base + "/only/git")
        return self.base + "/only"

    def test_the_remote_does_not_answer(self):
        self.pull(self.s.commit(self.s.main, {"a": "a\n"}, "x", 20))
        os.rename(self.s.remote, self.s.remote + ".away")
        self.run_it()
        self.not_clean("COULD NOT READ  the remote: git ls-remote failed", "NOT CHECKED, because of that: the trial merge with main")

    def test_a_shallow_clone_a_partial_clone_and_an_old_git(self):
        self.pull(self.s.commit(self.s.main, {"app.py": APP}, "x", 20))
        blob = git(self.s.repo, "rev-parse", self.s.main + ":app.py")
        self.assertEqual(len(self.run_it()) > 0 and self.undone(), [1])
        moved = os.path.join(self.s.repo, ".git/objects", blob[:2], blob[2:])
        os.rename(moved, self.base + "/kept")
        self.run_it()
        self.not_clean("this clone does not have every file (a partial clone?)")
        os.rename(self.base + "/kept", moved)
        write(self.s.repo, ".git/shallow", self.s.first + "\n")
        self.run_it()
        self.not_clean("(shallow): run `git fetch --unshallow origin` first")
        os.remove(self.s.repo + "/.git/shallow")
        program(self.base, "bin/git", OLD_GIT)
        self.run_it()
        self.not_clean("git version 2.37.9 (Old) can't merge on trial, that needs git 2.38 or later")

    def child_is_gone(self):
        with open(self.base + "/gh/pid") as fh:
            pid = int(fh.read())
        for _ in range(40):
            state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
            if not state or state.startswith("Z"):
                return
            time.sleep(0.05)
        self.fail("a child process stayed behind")

    def test_time_runs_out(self):
        self.pull(self.s.commit(self.s.main, {"app.py": APP}, "x", 20))
        self.gh(list_base_hangs="")
        start = time.time()
        self.run_it("--seconds", "2")
        self.assertLess(time.time() - start, 6)
        self.not_clean("stopped after 2 seconds, not checked: open pull requests based on this branch; the trial merge with main; ")
        self.child_is_gone()
        self.lc.EACH = 1  # one call that hangs does not stop the others
        self.run_it("--seconds", "1.9")
        self.not_clean("gh pr list took longer than 1 s")
        self.assertEqual(self.undone(), [1])
        self.child_is_gone()

    def test_time_runs_out_in_the_middle(self):
        self.pull(self.s.commit(self.s.first, {}, "x", 20, parents=[self.s.main]))
        judge, seen = self.lc.Compare.judge, []

        def slow(compare, path):
            if seen:
                raise self.lc.OutOfTime()
            seen.append(path)
            judge(compare, path)
        with mock.patch.object(self.lc.Compare, "judge", slow):
            self.run_it()
        self.not_clean("ONLY 1 of the 8 files that others changed too, the newest work first",
                       "stopped after 60 seconds, not checked: landed work that would be undone. Give")
        self.assertEqual(self.undone(), [10])

    def test_nothing_of_the_project_runs_and_nothing_changes(self):
        s, ran = self.s, self.base + "/ran"
        program(self.base, "evil", "#!/bin/sh\necho \"$0 $*\" >> '%s'\ncat\n" % ran)
        evil = self.base + "/evil"
        attributes = "* merge=evil diff=evil filter=evil\n"
        s.land("Attributes (#11)", 11, {".gitattributes": attributes, "app.py": s.text("app.py").replace("work(0)", "fast(0)")})
        head = s.commit(s.first, {".gitattributes": attributes, "app.py": APP.replace("work(11)", "mine(11)")}, "x", 20)
        s.push(**{"heads/main": s.main})
        self.pull(head)
        write(s.repo, ".git/info/attributes", attributes)
        write(s.repo, ".gitattributes", attributes)
        for name in ("reference-transaction", "post-checkout", "post-merge", "pre-auto-gc", "post-index-change"):
            program(s.repo, ".git/hooks/" + name, "#!/bin/sh\necho hook %s >> '%s'\n" % (name, ran))
        for key, value in (("merge.evil.driver", evil + " %A"), ("diff.evil.textconv", evil), ("diff.evil.command", evil),
                           ("diff.external", evil), ("filter.evil.clean", evil), ("filter.evil.smudge", evil), ("core.fsmonitor", evil),
                           ("merge.renormalize", "true"), ("core.pager", evil), ("log.showSignature", "true"), ("gpg.program", evil)):
            git(s.repo, "config", "--global", key, value)
            git(s.repo, "config", key, value)
        with contextlib.suppress(FileNotFoundError):
            os.remove(ran)
        with mock.patch.dict(os.environ, GIT_EXTERNAL_DIFF=evil, GIT_PAGER=evil):
            before, fetched = self.everything(), s.repo + "/.git/FETCH_HEAD"
            self.run_it()
            self.silent()
            self.assertFalse(os.path.exists(ran), "something ran")
            self.assertEqual(self.everything(), before)
            # and when something must be fetched, only that branch moves
            other = Scene(self.base)
            other.main = s.commit(s.main, {"later.txt": "x\n"}, "Later (#12)", 12)
            s.push(**{"heads/main": other.main, "tags/v1": other.main})
            with contextlib.suppress(FileNotFoundError):
                os.remove(ran)
            loose = os.path.join(s.repo, ".git/objects", other.main[:2], other.main[2:])
            os.remove(loose)
            self.run_it()
            self.silent()
            self.assertFalse(os.path.exists(ran), "something ran during the fetch")
            self.assertEqual(git(s.repo, "rev-parse", "origin/main"), other.main)
            self.assertEqual(git(s.repo, "tag"), "")
            with open(fetched, "rb") as fh:
                self.assertEqual(fh.read(), before[fetched])

    def everything(self):
        found = {}
        for folder, _, names in os.walk(self.s.repo):
            for name in names:
                with open(os.path.join(folder, name), "rb") as fh:
                    found[os.path.join(folder, name)] = fh.read()
        return found

    def test_odd_names_cannot_forge_a_line(self):
        self.pull(self.s.commit(self.s.main, {ODD: "- odd one\n- odd two\n", "-dash": "x\n", ":(top)x": "x\n"}, "x", 20),
                  title="Mine\nWARNING  forged title")
        self.run_it()
        self.assertEqual(self.undone(), [10])
        self.assertNotRegex(self.out, r"(?m)^WARNING  forged")
        self.check({ODD: None})
        self.assertIn("1 file(s) would vanish", self.out)
        self.assertNotRegex(self.out, r"(?m)^WARNING  forged")

    def test_a_failure_of_the_program_is_not_a_stop(self):
        self.pull(self.s.commit(self.s.main, {"a": "a\n"}, "x", 20))
        r = subprocess.run([sys.executable, "-c", "import runpy, sys, tempfile; tempfile.mkdtemp = lambda **k: 1 / 0; sys.argv = sys.argv[1:]; "
                            "runpy.run_path(sys.argv[0], run_name='__main__')", SCRIPT], capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stderr), (4, ""))
        self.assertIn("COULD NOT READ  the program itself failed (ZeroDivisionError", r.stdout)
        for args in (["--days", "0"], ["--seconds", "0"], ["--before-delete", ""], ["--before-delete", "x", "5"], ["--remote=-x"], ["0"]):
            r = subprocess.run([sys.executable, SCRIPT] + args, capture_output=True, text=True)
            self.assertEqual((r.returncode, r.stdout), (2, ""), args)


class Pages(Case):
    """The commands on the pages that start the program, in both shells."""

    def test_the_commands_run_in_bash_and_zsh(self):
        skills, ran = os.path.dirname(os.path.dirname(os.path.dirname(SCRIPT))), 0
        self.pull(self.s.commit(self.s.main, {"app.py": APP}, "x", 20))
        for skill, code, said in ((os.path.basename(os.path.dirname(os.path.dirname(SCRIPT))), 0, "WARNING  undoes landed work"),
                                  ("stacked-pr-base-branch-deletion-auto-closes-dependent", 1, "#50 from this branch is still open")):
            with open(os.path.join(skills, skill, "SKILL.md"), encoding="utf-8") as fh:
                blocks = [b for b in re.findall(r"^```bash\n(.*?)^```", fh.read(), re.M | re.S) if "landing_check.py" in b]
            self.assertEqual(len(blocks), 1, skill)
            for shell in filter(shutil.which, ("bash", "zsh")):
                r = subprocess.run([shell, "-c", blocks[0].replace("<n>", "50").replace("<branch>", "mine")], capture_output=True, text=True,
                                   env=dict(os.environ, CLAUDE_SKILL_DIR=os.path.join(skills, skill)))
                self.assertEqual((r.returncode, r.stderr), (code, ""), shell)
                self.assertIn(said, r.stdout)
                ran += 1
        self.assertGreaterEqual(ran, 2)


# (what the program says, what a planted fault says instead, the test that must notice). In parts, so that
# each class stays short.
FAULTS = {
    "Undoing": [
        [("self.main, self.trial)[1])\n        self.added", "self.main, self.main)[1])\n        self.added", "old_files_on_top"),
         ("added = [n for n in put if main_has[n] > old[n]]", "added = put", "a_new_value"),
         ("removed = [n for n in cut if main_has[n] < old[n]]", "removed = cut", "a_new_value"),
         ("waived = [n for n in removed if n in undone and n not in back]", "waived = []", "two_landings_undone"),
         ("len(back) + len(waived) == len(removed):", "True:", "a_new_value"),
         ("        self.judge_places(path, makers", "        0 and self.judge_places(path, makers", "one_figure"),
         ("if all(n in cutters for n in now) else same_but_figures", "if all(n in cutters for n in now) else (lambda a, b: False)",
          "a_figure_put_back_beside"),
         ('"".join(re.findall(r"\\(#\\d+\\)$", subject))', '""', "a_long_subject"),
         ("        for old, new in self.moved.items():", "        for old, new in ():", "a_file_that_moves"),
         ("4 * sum(1 for n in gone if n in self.fresh) >= 3 * len(gone)", "False", "an_addition")],
        [("if written >= commit.when:\n                        return False", "if False:\n                        return False", "a_conflict_settled_with"),
         ("not early or rebased and len(gone) < 2", "not early", "a_conflict_settled_in"),
         ("all(n in early or n in older for now", "all(True for now", "a_conflict_settled_with"),
         ("self.lost_in_conflict(path, step.commit, gone, cutters):", "False:", "a_conflict_settled_with"),
         ("            c.read_branch(self.head)\n", "", "a_conflict_settled_with"),
         ("elif step.old_mode != step.mode == main_mode", "elif False and step.old_mode != step.mode == main_mode", "files_that_have"),
         ("for exact in (False, True):  #", "for exact in (False,):  #", "files_that_have"),
         ("return collections.Counter([blob.encode()])", "return collections.Counter()", "files_that_have"),
         ("if step.mode == NONE else\n", "if False else\n", "old_files_on_top")],
        [('"--since-as-filter=%d" % self.since', '"--since-as-filter=%d" % (self.since - 99 * 86400)', "how_far_back"),
         ("            self.unread.append(\"%d older", "            print(\"%d older", "how_far_back"),
         ("for commit in order[:most]:", "for commit in order:", "long_lists"),
         ("self.warnings += len(order) - most", "pass", "long_lists"),
         ('"--first-parent", "-m", "--no-show-signature"', '"--no-show-signature"', "a_landing_by_merge"),
         ("if c.vanished:", "if False:", "old_files_on_top"),
         ("self.trial = tree", "self.trial = self.head", "only_behind")]],
    "Edges": [
        [("start:min(at, start + 8000)", "start:start + 8000", "a_figure_beside_a_new_picture"),
         ('"--since-as-filter=%d"', '"--since=%d"', "a_wrong_clock"),
         ('"--until=%d" % time.time(), ', "", "a_wrong_clock"),
         (", 10 ** 8)", ", 0)", "a_very_long_time"),
         ("if step.mode == NONE else \"its change", "if False else \"its change", "it_says_what"),
         ("if self.text.get(step.new) is None else", "if False else", "it_says_what")],
        [("and maker.when >= cutters[line].when", "", "an_old_line_that_proves"),
         ("if n in cutters and not before[n])", "if n in cutters)", "an_old_line_that_proves"),
         ("and maker.sha not in whole", "", "old_files_on_top")]],
    "TheRest": [
        [("            if len(stems) > 1 and", "            if False and", "two_files"),
         ("[int(m.group(1))]", "[m.group(1)]", "two_files"),
         ("and not DATE.match(name)", "", "two_files"),
         ("if repeats and 2 * repeats >=", "if False and 2 * repeats >=", "two_files"),
         ('rest.partition(".")[0] if', "rest if", "two_files"),
         ("(m.group(1), title)", "name.partition('.')[0]", "two_numbered"),
         ('"." in rest or m.group()[-1] != "."', "True", "two_numbered"),
         ("if NOT.search(line[:m.start()]):", "if False:", "closing_words"),
         ("['\\u2019]t)", "'t)", "closing_words"),
         ('re.sub(r"[ \\t\\r]*\\n[ \\t]*(?=[a-z])", " ", text)', "text", "closing_words"),
         ('for where in ("title", "body"):', 'for where in ("body",):', "closing_words"),
         ('            self.closing("the message', '            0 and self.closing("the message', "closing_words"),
         ("        found = self.based_on(self.pr[", "        found = 0 and self.based_on(self.pr[", "pull_requests_that"),
         ("if len({sha for _, sha in have if sha}) > 1:", "if False:", "not_the_same"),
         ("None if self.a.any_folder else self.folder", "self.folder", "not_the_same"),
         ("reversed(have)", "have", "not_the_same"),
         ("elif not pushed and (name or self.source):", "elif False:", "not_the_same")],
        [('self.pr and self.pr["isCrossRepository"] else "refs/heads/" + name', 'False else "refs/heads/" + name', "a_pull_request_from"),
         ('if not p["isCrossRepository"] or p["headRefOid"] == self.folder]', 'if not p["isCrossRepository"]]', "a_pull_request_from"),
         ('self.a.base or self.pr and self.pr["baseRefName"]', "self.a.base", "a_pull_request_from"),
         ('if self.pr["state"] != "OPEN":', "if False:", "too_late"),
         ("        if not c.files:\n", "        if False:\n", "too_late"),
         ("        found = self.based_on(self.a.before_delete)", "        found = 0", "before_delete"),
         ("        elif not merged:", "        elif False:", "before_delete"),
         ("        if len(found) >= PAGE:", "        if False:", "before_delete"),
         ("elif self.tip and self.tip not in", "elif False and self.tip not in", "before_delete"),
         ('if any(p["state"] == "OPEN" for p in own):', "if False:", "before_delete"),
         ('"number,state,headRefOid,baseRefName,isCrossRepository")) if not p["isCrossRepository"]]',
          '"number,state,headRefOid,baseRefName,isCrossRepository"))]', "before_delete"),
         ("        if self.stop:\n            return EXIT_STOP", "        if False:\n            return EXIT_STOP", "before_delete")]],
    "NotRead": [
        [("        if code:\n            # the tree", "        if False:\n            # the tree", "a_conflict"),
         ("            return EXIT_UNREAD\n        return EXIT_OK", "            return EXIT_OK\n        return EXIT_OK", "a_conflict"),
         ("            self.skipped.append(what)", "            pass", "a_conflict"),
         ('        self.unread.append("%s: %s" % (what, why))', "        pass", "without_gh"),
         ("        if p.returncode not in ok:", "        if False:", "the_remote_does_not"),
         ('if line.endswith(" missing"):', "if False:", "a_shallow"),
         ('!= "false":', '!= "false" and False:', "a_shallow"),
         ("< (2, 38):", "< (2, 0):", "a_shallow"),
         ("os.killpg(p.pid, signal.SIGKILL)", "p.kill()", "time_runs_out")],
        [("max(EACH, seconds / 2)", "seconds", "time_runs_out"),
         ("        except OutOfTime:\n            self.unread.append", "        except OutOfTime:\n            print", "time_runs_out_in"),
         ("        if c.judged < wanted:", "        if False:", "time_runs_out_in"),
         ("paths.sort(key=lambda p: -", "paths.sort(key=lambda p: ", "time_runs_out_in"),
         ("                self.scratch.remove()", "                pass", "nothing_of"),
         ('"core.hooksPath=" + os.devnull', '"core.nothing=" + os.devnull', "nothing_of"),
         ('return self.clock.call(["git", "--git-dir=" + self.path] + list(args), env=ALONE, cwd=self.path, **kw)',
          'return self.clock.call(["git"] + list(args), **kw)', "nothing_of"),
         ('"--no-tags", ', "", "nothing_of"),
         ('"--no-write-fetch-head", ', "", "nothing_of")],
        [("return text if text.isprintable() and text == text.strip() else ascii(text)", "return text", "odd_names"),
         ("        code = EXIT_UNREAD\n", "        code = 1\n", "a_failure_of"),
         ("if a.days < 1 or", "if", "a_failure_of")]]}


CASES = Undoing, WhichFiles, Edges, TheRest, NotRead


class Faults:
    """Each test can fail: a copy of the program with one fault turns the named test red."""
    faults = ()

    def test_a_planted_fault_is_noticed(self):
        with open(SCRIPT, encoding="utf-8") as fh:
            text = fh.read()
        wrong, tests = [], sorted(((t, case) for case in CASES for t in dir(case) if t.startswith("test_")), key=lambda x: len(x[0]))
        for old, new, name in self.faults:
            if text.count(old) != 1:
                wrong.append("found %d times: %r" % (text.count(old), old))
                continue
            test, case = next(x for x in tests if x[0].startswith(("test_" + name, "test_a_branch_that_is_" + name)))
            with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(globals(), SCRIPT=write(tmp, "landing_check.py", text.replace(old, new))):
                compile(text.replace(old, new), "fault", "exec")
                result = unittest.TestResult()
                case(test).run(result)
            if result.testsRun != 1 or result.wasSuccessful():
                wrong.append("%s still passes with %r instead of %r" % (test, new, old))
        self.assertEqual("\n".join(wrong), "")


for _kind, _parts in FAULTS.items():
    _all = [fault for part in _parts for fault in part]
    for _at in range(0, len(_all), 6):  # a few in each class, so that one class stays short
        _name = "FaultsIn%s%d" % (_kind, _at // 6 + 1)
        globals()[_name] = type(_name, (Faults, unittest.TestCase), {"faults": _all[_at:_at + 6], "__doc__": Faults.__doc__})


class EveryTestHasAFault(unittest.TestCase):
    def test_no_test_is_left_out(self):
        names = tuple("test_" + x + n for parts in FAULTS.values() for part in parts for _, _, n in part for x in ("", "a_branch_that_is_"))
        self.assertEqual([t for case in CASES for t in dir(case) if t.startswith("test_") and not t.startswith(names)], [])


if __name__ == "__main__":
    unittest.main()
