"""deploy_guard.sh on real scratch repositories, and proof that each test can fail."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SKILL = os.path.join(ROOT, "plugins/agent-traffic-control/skills/deploy-from-stale-worktree-silent-rollback")
SCRIPT = os.environ.get("DEPLOY_GUARD") or os.path.join(SKILL, "scripts/deploy_guard.sh")
# the oldest bash that has to work is the one macOS has here
BASH = "/bin/bash"
NOBODY = "d" * 40  # a commit that is nowhere
GOES = "OK: clean, at current origin/main, and it contains what is live."

# Passes everything on, except the call that $BREAK describes: that one fails, as after a damaged disk.
FAKE_GIT = """#!/bin/sh
if [ -n "$BREAK" ]; then case " $* " in *" $BREAK "*) echo "fatal: broken on purpose" >&2; exit 128 ;; esac; fi
exec "%s" "$@"
""" % shutil.which("git")
# A connection that never answers, with a child of its own.
FAKE_SSH = """#!/bin/sh
sleep 15 &
echo $! > "$PID_FILE"
wait
"""
SETTINGS = """[user]
name = A
email = a@example.com
[init]
defaultBranch = main
[advice]
detachedHead = false
[status]
showUntrackedFiles = no
[protocol "file"]
allow = always
"""


def git(folder, *args):
    return subprocess.run(["git", "-C", folder] + list(args), check=True, capture_output=True, text=True).stdout.strip()


def write(folder, name, text="x\n"):
    path = os.path.join(folder, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write(text)
    return path


def program(folder, name, text):
    os.chmod(write(folder, name, text), 0o755)
    return os.path.join(folder, name)


def commit(folder, name, text="x\n"):
    write(folder, name, text)
    git(folder, "add", "-f", name)
    git(folder, "commit", "-qm", "adds " + name)
    return git(folder, "rev-parse", "HEAD")


def setUpModule():
    global BASE, SAVED
    SAVED = dict(os.environ)
    if "DEPLOY_SCENE" in os.environ:  # a run on a broken copy: the first run has set everything up
        BASE = os.environ["DEPLOY_SCENE"]
        return
    BASE = os.path.realpath(tempfile.mkdtemp())
    # git's own variables too: before a push, git sets GIT_DIR for the hook that runs these tests
    for name in [n for n in os.environ if n.startswith("GIT_")] + ["CLAUDE_CONFIG_DIR"]:
        os.environ.pop(name, None)
    program(BASE, "bin/git", FAKE_GIT)
    program(BASE, "ssh", FAKE_SSH)
    os.environ.update(GIT_CONFIG_GLOBAL=write(BASE, "settings", SETTINGS), GIT_CONFIG_NOSYSTEM="1", HOME=BASE,
                      GIT_TEMPLATE_DIR=os.path.dirname(write(BASE, "template/nothing")))
    remote, app = os.path.join(BASE, "first/the remote.git"), os.path.join(BASE, "first/my app")
    subprocess.run(["git", "init", "-q", "--bare", remote], check=True)
    subprocess.run(["git", "init", "-q", app], check=True)
    git(app, "remote", "add", "origin", "../the remote.git")
    write(app, ".gitignore", ".env*\nout/\n*.log\n*.pem\n")
    git(app, "add", ".")
    commit(app, "service/deploy.sh", "# deploys\n")
    commit(app, "service/app.py")
    git(app, "push", "-q", "origin", "main")


def tearDownModule():
    os.environ.clear()
    os.environ.update(SAVED)
    if "DEPLOY_SCENE" not in SAVED:
        shutil.rmtree(BASE)


class DeployGuard(unittest.TestCase):
    def setUp(self):
        self.new_scene()

    def new_scene(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(dir=BASE))
        shutil.copytree(os.path.join(BASE, "first"), self.dir, dirs_exist_ok=True)
        self.app, self.remote = os.path.join(self.dir, "my app"), os.path.join(self.dir, "the remote.git")
        self.old, self.tip = git(self.app, "rev-parse", "HEAD~1", "HEAD").split()

    def guard(self, *args, folder=None, cwd="/", **env):
        """One run. Without `args` it is told that the commit before the newest one is live."""
        args = list(args or ("--live", self.old)) + ([folder or self.app] if folder != "" else [])
        return subprocess.run([BASH, SCRIPT] + args, capture_output=True, text=True, cwd=cwd, timeout=60,
                              env=dict(os.environ, **env))

    def passes(self, r, *said):
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stderr, "")
        self.assertIn("\nOK: ", r.stdout)
        for text in said:
            self.assertIn(text, r.stdout)

    def refuses(self, r, *said):
        """It says REFUSED once, last, in one line; it never says OK; and it gives the reasons in `said`."""
        out = r.stdout + r.stderr
        self.assertEqual(r.returncode, 1, out)
        self.assertNotIn("OK: ", out)
        self.assertEqual(out.count("REFUSED: "), 1, out)
        self.assertTrue(r.stderr.strip().split("\n")[-1].startswith("REFUSED: "), out)
        for text in said:
            self.assertIn(text, out)

    def somebody_pushes(self, branch="main"):
        other = os.path.join(self.dir, "another clone")
        subprocess.run(["git", "clone", "-q", "-b", branch, self.remote, other], check=True, capture_output=True)
        sha = commit(other, "later.txt")
        git(other, "push", "-q", "origin", branch)
        return sha

    # it passes
    def test_a_clean_folder_at_main_passes_with_every_fact(self):
        self.passes(self.guard(), "folder:            " + self.app + "\n", "its commit:        " + self.tip, "(main)",
                    "origin/main:       " + self.tip, "0 behind, 0 ahead", "uncommitted files: none",
                    self.old + " is contained", "would go live: 1", GOES)
        self.passes(self.guard("--live", self.tip[:7]), "would go live: 0", GOES)
        # seven characters can be digits only, and then capitals prove nothing (it happened)
        self.passes(self.guard("--live", self.tip[:30].upper()), "would go live: 0", GOES)

    def test_a_worktree_without_a_branch_and_another_name_for_the_same_commit_pass(self):
        fresh = os.path.join(self.dir, "a new one")
        git(self.app, "worktree", "add", "-q", "--detach", fresh, "origin/main")
        self.passes(self.guard(folder=fresh), "folder:            " + fresh, "(on no branch)", GOES)
        git(self.app, "switch", "-qc", "same-commit")
        self.passes(self.guard(), "(same-commit)", GOES)

    def test_a_main_branch_with_another_name(self):
        git(self.remote, "branch", "-m", "main", "trunk")
        self.passes(self.guard(), "origin/trunk:", "OK: clean, at current origin/trunk")
        git(self.app, "push", "-q", "origin", self.old + ":refs/heads/live/eu")
        self.refuses(self.guard("--live", self.old, "--main", "live/eu"), "not at origin/live/eu", "0 behind, 1 ahead")
        git(self.app, "remote", "rename", "origin", "upstream")
        self.refuses(self.guard(), "origin could not be read")
        self.passes(self.guard("--live", self.old, "--remote", "upstream"), "at current upstream/trunk")

    def test_called_from_another_folder(self):
        write(self.dir, "decoy/my app/service/app.py")
        r = self.guard(folder="my app/service", cwd=self.dir, CDPATH=os.path.join(self.dir, "decoy"))
        self.passes(r, "folder:            " + self.app + "/service\n")

    def test_git_variables_left_by_a_hook(self):
        dirty = os.path.join(self.dir, "elsewhere")
        subprocess.run(["git", "init", "-q", dirty], check=True)
        commit(dirty, "other.txt")
        r = self.guard(GIT_DIR=dirty + "/.git", GIT_WORK_TREE=dirty, GIT_INDEX_FILE=dirty + "/.git/index", GIT_PREFIX="service/")
        self.passes(r, "its commit:        " + self.tip)

    def test_it_changes_nothing_but_what_a_fetch_changes(self):
        def state():
            seen = {}
            for top, _, names in os.walk(self.app):
                for name in names:
                    path = os.path.join(top, name)
                    if "/.git/objects/" in path or "/refs/remotes/" in path or name in ("FETCH_HEAD", "packed-refs"):
                        continue
                    with open(path, "rb") as fh:
                        seen[path] = fh.read(), os.stat(path).st_mtime_ns
            return seen, git(self.app, "for-each-ref", "refs/heads", "refs/tags")

        self.somebody_pushes()
        os.utime(os.path.join(self.app, "service/app.py"), (1, 1))  # makes git want to refresh its index
        before = state()
        self.refuses(self.guard(), "1 behind")
        self.assertEqual(state(), before)

    # the folder
    def test_behind_main_although_this_clone_does_not_know_it_yet(self):
        new = self.somebody_pushes()
        r = self.guard()
        self.refuses(r, "origin/main:       " + new, "1 behind, 0 ahead", "is not at origin/main", 'worktree add --detach "<new folder>" origin/main')
        self.assertIn(self.app, r.stderr)

    def test_behind_main_in_a_clone_that_does_not_track_it(self):
        git(self.app, "config", "remote.origin.fetch", "+refs/heads/other:refs/remotes/origin/other")
        self.somebody_pushes()
        self.refuses(self.guard(), "1 behind, 0 ahead", "is not at origin/main")

    def test_ahead_or_on_another_branch(self):
        commit(self.app, "mine.txt")
        self.refuses(self.guard(), "0 behind, 1 ahead", "is not at origin/main")
        git(self.app, "switch", "-qc", "feature", self.old)
        commit(self.app, "mine.txt")
        self.refuses(self.guard(), "(feature)", "1 behind, 1 ahead", "is not at origin/main")

    def test_files_that_are_in_no_commit(self):
        # the settings here hide untracked files, as some people's do
        path = write(self.app, "new file.txt")
        self.refuses(self.guard(folder=self.app + "/service"), "uncommitted files: 1", '?? "new file.txt"', "files that are in no commit")
        git(self.app, "add", ".")
        self.refuses(self.guard(), 'A  "new file.txt"', "files that are in no commit")
        git(self.app, "rm", "-qf", "--cached", "new file.txt")
        os.remove(path)
        write(self.app, "service/app.py", "changed\n")
        self.refuses(self.guard(), " M service/app.py", "files that are in no commit")

    def test_a_folder_that_git_can_not_open_is_not_clean(self):
        if os.geteuid() == 0:
            self.skipTest("root can open everything")
        shut = os.path.dirname(write(self.app, "shut/x"))
        os.chmod(shut, 0)
        try:
            self.refuses(self.guard(), "shut", "files that are in no commit")
        finally:
            os.chmod(shut, 0o755)

    def test_changes_that_git_was_told_not_to_watch(self):
        for flag in "--assume-unchanged", "--skip-worktree":
            git(self.app, "update-index", flag, "service/app.py")
            write(self.app, "service/app.py", "changed\n")
            self.refuses(self.guard(), "uncommitted files: none", "  - service/app.py", "not to watch")
            git(self.app, "update-index", flag.replace("--", "--no-"), "service/app.py")

    def test_changes_that_a_setting_hides(self):
        monitor = program(self.dir, "sees-nothing", "#!/bin/sh\nprintf 'token\\0'\n")
        folders = []
        for settings in ({"core.fsmonitor": monitor, "core.fsmonitorHookVersion": "2"}, {"core.trustctime": "false"},
                         {"core.checkStat": "minimal"}):
            self.new_scene()
            folders.append(self.app)
            os.utime(self.app + "/service/app.py", (1, 1))
            for name, value in settings.items():
                git(self.app, "config", name, value)
            for _ in range(2):  # git notes what the file looks like now. With a monitor it takes two calls
                self.assertEqual(git(self.app, "status", "--porcelain"), "")
        time.sleep(1.1)  # git compares whole seconds
        for folder in folders:
            write(folder, "service/app.py", "y\n")
            os.utime(folder + "/service/app.py", (1, 1))
            self.assertEqual(git(folder, "status", "--porcelain"), "", "this scene hides nothing")
            self.refuses(self.guard(folder=folder), " M service/app.py", "files that are in no commit")

    def test_submodules_are_at_their_commit_or_refused(self):
        git(self.app, "submodule", "--quiet", "add", self.remote, "lib")
        git(self.app, "commit", "-qm", "lib")
        git(self.app, "push", "-q", "origin", "main")
        self.passes(self.guard(), "submodules:        1. NOT COVERED")
        write(self.app, "lib/new.txt")
        self.refuses(self.guard(), " lib", "files that are in no commit")
        os.remove(self.app + "/lib/new.txt")
        git(self.app, "submodule", "--quiet", "deinit", "--all")
        self.refuses(self.guard(), "uncommitted files: none", "submodule update --init")

    def test_a_shallow_clone(self):
        shallow = os.path.join(self.dir, "shallow")
        subprocess.run(["git", "clone", "-q", "--depth", "1", "file://" + self.remote, shallow], check=True)
        self.refuses(self.guard("--live", self.tip, folder=shallow), "git fetch --unshallow")

    def test_folders_that_git_knows_nothing_about(self):
        self.refuses(self.guard(folder=self.dir + "/nowhere"), "there is no folder")
        self.refuses(self.guard(folder=self.dir), "can't read", "as a checkout")
        self.refuses(self.guard(folder=self.remote), "as a checkout")
        self.refuses(self.guard(folder=self.app + "/.git"), "as a checkout")
        write(self.app, "out/build.js")
        self.refuses(self.guard(folder=self.app + "/out"), "no commit holds anything")
        empty = os.path.join(self.dir, "empty")
        subprocess.run(["git", "init", "-q", empty], check=True)
        self.refuses(self.guard(folder=empty), "no commit yet")
        git(self.app, "config", "core.worktree", empty)
        self.refuses(self.guard(), "as a checkout")

    def test_ignored_files_are_named_and_never_shown(self):
        for i in range(12):
            write(self.app, "service/a%02d.log" % i)
        write(self.app, "service/z.pem", "PASSWORD=do-not-print\n")
        write(self.app, "out/build.js")
        r = self.guard(folder=self.app + "/service")
        self.passes(r, "ignored files:     may be packed", "\n  - z.pem\n  - a00.log\n", "  - and 3 more\n", GOES)
        self.assertNotIn("do-not-print", r.stdout)
        self.assertNotIn("out/", r.stdout)
        self.assertNotIn("a11.log", r.stdout)

    # the remote
    def test_a_remote_that_can_not_be_read(self):
        git(self.app, "remote", "set-url", "origin", self.dir + "/gone.git")
        self.refuses(self.guard(), "origin could not be read", "gone.git")
        self.refuses(self.guard("--live", self.old, "--main", "main"), "origin could not be read")

    def test_a_remote_that_does_not_name_its_main_branch(self):
        git(self.remote, "symbolic-ref", "HEAD", "refs/heads/nothing")
        self.refuses(self.guard(), "--main")
        self.passes(self.guard("--live", self.old, "--main", "main"), GOES)

    def test_a_remote_that_never_answers_is_given_up_with_everything_it_started(self):
        git(self.app, "remote", "set-url", "origin", "ssh://nobody/x")
        for branch in [], ["--main", "main"]:
            note = os.path.join(self.dir, "pid%d" % len(branch))
            start = time.time()
            r = self.guard("--live", self.old, "--seconds", "1", *branch, GIT_SSH_COMMAND="'%s/ssh'" % BASE, PID_FILE=note)
            self.assertLess(time.time() - start, 12)
            self.refuses(r, "did not answer within 1 seconds")
            self.assertNotRegex(r.stderr, "Terminated|No such process")
            with open(note) as fh:
                child = int(fh.read())
            time.sleep(0.2)
            with self.assertRaises(ProcessLookupError, msg="what git started is still running"):
                os.kill(child, 0)

    # what is live
    def test_live_work_that_main_does_not_have(self):
        git(self.app, "switch", "-qc", "hotfix")
        hotfix = commit(self.app, "hotfix.txt")
        git(self.app, "switch", "-q", "main")
        self.refuses(self.guard("--live", hotfix), hotfix + " is NOT contained", "adds hotfix.txt", "out of production")
        self.refuses(self.guard("--live", NOBODY), "git does not know the live commit " + NOBODY)

    def test_a_history_that_was_rewritten_in_this_clone_only(self):
        unrelated = git(self.app, "commit-tree", "-m", "unrelated", "HEAD^{tree}")
        git(self.app, "config", "advice.graftFileDeprecated", "false")
        for way in "graft", "replace":
            if way == "graft":
                write(self.app, ".git/info/grafts", self.old + " " + unrelated + "\n")
            else:
                os.remove(self.app + "/.git/info/grafts")
                git(self.app, "replace", "--graft", self.old, unrelated)
            git(self.app, "merge-base", "--is-ancestor", unrelated, "HEAD")  # git itself says yes
            self.refuses(self.guard("--live", unrelated), unrelated + " is NOT contained", "out of production")

    def test_what_is_live_must_be_a_commit_id(self):
        self.refuses(self.guard("--live", ""), "the live commit is empty")
        for name in "HEAD", "main", "origin/main", self.old[:6], self.old + "-dirty", "sha256:" + "a" * 64:
            self.refuses(self.guard("--live", name), "is not a commit id")
        git(self.app, "branch", "decade1")
        self.refuses(self.guard("--live", "decade1"), "name of a branch or tag")

    def test_saying_nothing_about_what_is_live_is_not_a_pass(self):
        self.refuses(self.guard("--main", "main"), "nobody said what is live")
        self.passes(self.guard("--live-not-a-commit", "a table; compared by hand"),
                    "NOT COMPARED, because: a table; compared by hand", "Nobody compared it with what is live")
        write(self.app, "new.txt")
        self.refuses(self.guard("--live-not-a-commit", "a table"), "files that are in no commit")

    # the program itself
    def test_a_git_call_that_fails_is_a_refusal(self):
        calls = ("--local-env-vars", "--is-inside-work-tree", "--show-toplevel", "HEAD^{commit}", "ls-tree",
                 "--is-shallow-repository", "ls-remote", "fetch", "refs/remotes/origin/main^{commit}", "HEAD.." + self.tip,
                 self.tip + "..HEAD", "status", "-v", "submodule", "--others", self.old + "^{commit}", "merge-base",
                 self.old + "..HEAD")
        path = BASE + "/bin" + os.pathsep + os.environ["PATH"]
        self.passes(self.guard(PATH=path))
        with ThreadPoolExecutor(4) as pool:
            for r in pool.map(lambda call: self.guard(PATH=path, BREAK=call), calls):
                self.refuses(r)

    def test_a_wrong_call_does_not_look_like_an_answer(self):
        for args, folder in ((["--live", self.old], ""), (["--live", self.old, ""], ""), (["--live"], ""),
                             (["--live", self.old, self.dir], None), (["--force"], None),
                             (["--live", self.old, "--live-not-a-commit", "why"], None), (["--live-not-a-commit", " "], None),
                             (["--live", self.old, "--seconds", "0"], None), (["--live", self.old, "--seconds", "soon"], None),
                             (["--live", self.old, "--main", ""], None), (["--live", self.old, "--remote", ""], None)):
            r = self.guard(*args, folder=folder)
            self.assertEqual((r.returncode, r.stdout), (2, ""), (args, r.stderr))
            self.assertIn("WRONG CALL", r.stderr)
        r = self.guard("--help")
        self.assertEqual(r.returncode, 2)
        self.assertIn("Deploy only on 0", r.stdout)


class LinesForADeployScript(unittest.TestCase):
    """The block in the page that a project copies, run with an installed plugin made up here."""

    def setUp(self):
        self.home = os.path.realpath(tempfile.mkdtemp(dir=BASE, prefix="a home "))
        with open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8") as fh:
            blocks = re.findall(r"^```bash\n(.*?)^```", fh.read(), re.M | re.S)
        lines, = [b for b in blocks if "installed_plugins.json" in b]
        lines, n = re.subn(r"(?m)^LIVE=.*$", 'LIVE="$(cat live)"', lines)
        self.assertEqual(n, 1)
        self.project = os.path.join(self.home, "my app")
        write(self.project, "deploy.sh", lines + "echo DEPLOYED\n")
        write(self.home, "live", "abc1234\n")

    def install(self, *versions, guard='printf "%s;" "$@"; echo'):
        """What Claude Code leaves behind: other plugins, and older versions of this one that stay in the cache."""
        rows, base = [], self.home + "/.claude/plugins/cache/somewhere"
        for name, version in [("agent-traffic-control", v) for v in versions] + [("another", "9.9.9")]:
            rows.append('    "%s@somewhere": [\n      {\n        "installPath": "%s/%s/%s",\n        "version": "%s"\n      }\n    ]'
                        % (name, base, name, version, version))
        write(self.home, ".claude/plugins/installed_plugins.json", '{\n  "plugins": {\n%s\n  }\n}\n' % ",\n".join(rows))
        write(base, "agent-traffic-control/1.0.0/skills/x/SKILL.md")
        if guard:
            write(base, "agent-traffic-control/2.10.0/skills/%s/scripts/deploy_guard.sh" % os.path.basename(SKILL), guard)

    def deploy(self, **env):
        return subprocess.run([BASH, self.project + "/deploy.sh"], capture_output=True, text=True, cwd=self.home,
                              env=dict(os.environ, HOME=self.home, **env))

    def test_the_guard_of_the_installed_version_is_asked_about_this_folder(self):
        self.install("2.10.0")
        r = self.deploy()
        self.assertEqual((r.returncode, r.stdout), (0, "--live;abc1234;%s;\nDEPLOYED\n" % self.project), r.stderr)
        os.rename(self.home + "/.claude", self.home + "/elsewhere")
        with open(self.home + "/elsewhere/plugins/installed_plugins.json", encoding="utf-8") as fh:
            moved = fh.read().replace("/.claude/", "/elsewhere/")
        write(self.home, "elsewhere/plugins/installed_plugins.json", moved)
        self.assertIn("DEPLOYED", self.deploy(CLAUDE_CONFIG_DIR=self.home + "/elsewhere").stdout)

    def test_nothing_is_deployed_without_a_yes(self):
        cases = [("no list at all", lambda: None),
                 ("the plugin is not installed", lambda: self.install()),
                 ("a version from before the guard", lambda: self.install("1.0.0")),
                 ("the version in the list is gone", lambda: self.install("3.0.0")),
                 ("the guard refuses", lambda: self.install("2.10.0", guard="exit 1"))]
        for what, prepare in cases:
            prepare()
            r = self.deploy()
            self.assertEqual((r.returncode, r.stdout), (1, ""), what)
            self.assertIn("Not deployed", r.stderr, what)
        # without their last part, the lines would go on: so the cases above can fail
        with open(self.project + "/deploy.sh", encoding="utf-8") as fh:
            lines, n = re.subn(r" \|\| \{ echo .*exit 1; \}", "", fh.read())
        write(self.project, "deploy.sh", lines)
        self.assertEqual((n, self.deploy().stdout), (1, "DEPLOYED\n"))

    def test_a_shell_that_can_not_name_the_folder_of_the_script_deploys_nothing(self):
        self.install("2.10.0", guard="exit 0")

        def piped():
            with open(self.project + "/deploy.sh", encoding="utf-8") as script:
                return subprocess.run([BASH], stdin=script, capture_output=True, text=True, cwd=self.home,
                                      env=dict(os.environ, HOME=self.home))
        self.assertIn("DEPLOYED", self.deploy().stdout)
        r = piped()
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(r.stdout, "")
        self.assertIn("run this script with bash", r.stderr)
        for shell in filter(None, map(shutil.which, ("dash", "zsh"))):
            r = subprocess.run([shell, self.project + "/deploy.sh"], capture_output=True, text=True, cwd=self.home,
                               env=dict(os.environ, HOME=self.home))
            self.assertNotEqual(r.returncode, 0, shell)
            self.assertEqual(r.stdout, "", shell)
        # without the check in front, the folder you stand in is asked about: so this can fail
        with open(self.project + "/deploy.sh", encoding="utf-8") as fh:
            lines, n = re.subn(r"(?m)^: .*?; (?=HERE=)", "", fh.read())
        write(self.project, "deploy.sh", lines)
        self.assertEqual((n, piped().stdout), (1, "DEPLOYED\n"))

    def test_a_live_commit_that_could_not_be_read_arrives_empty_and_is_refused(self):
        with open(SCRIPT, encoding="utf-8") as fh:
            self.install("2.10.0", guard=fh.read())
        os.remove(self.home + "/live")
        r = self.deploy()
        self.assertEqual((r.returncode, r.stdout), (1, ""))
        self.assertIn("the live commit is empty", r.stderr)


# (text in the program, what replaces it, the test that must then fail)
MUTATIONS = [
    ('[ "$COMMIT" = "$tip" ] ||', "true ||", "behind_main_although"),
    ('[ "$COMMIT" = "$tip" ] ||', '[ "$behind" = 0 ] ||', "ahead_or_on"),
    ('[ "$COMMIT" = "$tip" ] ||', "true ||", "behind_main_in"),
    ('ask_remote fetch --quiet', "true fetch --quiet", "behind_main_although"),
    ('"$REMOTE" "+refs/heads/$MAIN:$ref"', '"$REMOTE"', "behind_main_in"),
    ("git symbolic-ref --quiet --short HEAD || echo 'on no branch'", "echo main", "a_worktree_without"),
    ('    MAIN=$(sed', '    MAIN=main; true $(sed', "a_main_branch_with"),
    ('--main) MAIN=$2;', "--main) true;", "a_main_branch_with"),
    ('--remote) REMOTE=$2;', "--remote) true;", "a_main_branch_with"),
    ("  case \"$FOLDER\" in /*) ;; *) FOLDER=./$FOLDER ;; esac\n", "", "called_from"),
    ("  unset $names", "  true $names", "git_variables"),
    ("git --no-optional-locks ", "git ", "it_changes_nothing"),
    ('[ -z "$changed" ] || refuse', '[ -z "" ] || refuse', "files_that_are_in"),
    ("-c status.showUntrackedFiles=normal status --porcelain", "status --porcelain", "files_that_are_in"),
    ("-c status.showUntrackedFiles=normal status --porcelain", "status --porcelain -unormal", "submodules_are"),
    ("--ignore-submodules=none 2>&1)", "--ignore-submodules=none)", "a_folder_that_git_can"),
    ("--ignore-submodules=none", "--ignore-submodules=all", "submodules_are"),
    ("s/^[a-zS] //p", "s/^[a-z] //p", "changes_that_git"),
    ("s/^[a-zS] //p", "s/^[S] //p", "changes_that_git"),
    ("-c core.fsmonitor=false ", "", "changes_that_a_setting"),
    ("-c core.trustctime=true ", "", "changes_that_a_setting"),
    ("-c core.checkStat=default ", "", "changes_that_a_setting"),
    ("GIT_NO_REPLACE_OBJECTS=1 ", "", "a_history_that"),
    ("GIT_GRAFT_FILE=/dev/null/none ", "", "a_history_that"),
    ("GIT_GRAFT_FILE=/dev/null/none ", "GIT_GRAFT_FILE=/dev/null ", "a_clean_folder"),
    ('[ -z "$hidden" ] || refuse', '[ -z "" ] || refuse', "changes_that_git"),
    ("grep -v '^ ')\" ] || refuse", "grep -v '')\" ] || refuse", "submodules_are"),
    ('fact "submodules"', 'true "submodules"', "submodules_are"),
    ('[ "$(git rev-parse --is-shallow-repository)" = false ] ||', "true ||", "a_shallow"),
    ('[ -n "$(git ls-tree HEAD)" ] ||', "true ||", "folders_that_git"),
    ('[ "$(git rev-parse --is-inside-work-tree)" = true ] &&', "", "folders_that_git"),
    ('some "$(printf \'%s\\n\' "$ignored" | grep -iE "$out"; printf \'%s\\n\' "$ignored" | grep -ivE "$out")" 10',
     'some "$ignored" 10', "ignored_files"),
    ("NR <= most", "1", "ignored_files"),
    ("--ignored --exclude-standard", "--exclude-standard", "ignored_files"),
    ('|| refuse "$REMOTE did not', '|| true "$REMOTE did not', "a_remote_that_never"),
    ("&& return 0\n", "; return 0\n", "a_remote_that_can"),
    ('"$@" </dev/null 2>&3 3>&- &', '"$@" </dev/null &', "a_remote_that_can"),
    ('[ -n "$MAIN" ] || refuse', '[ -n "$MAIN" ] || MAIN=main || refuse', "a_remote_that_does"),
    ('if [ "$SECONDS" -gt "$end" ]', "if false", "a_remote_that_never"),
    ('kill -TERM -- "-$CHILD"; kill -CONT -- "-$CHILD"; sleep 0.5; kill -KILL -- "-$CHILD"', 'kill -KILL "$CHILD"', "a_remote_that_never"),
    ("} 2>/dev/null\nclean_up", "}\nclean_up", "a_remote_that_never"),
    ('git merge-base --is-ancestor "$live" HEAD; status=$?', "status=0", "live_work"),
    ('    "") refuse "the live commit is empty', '    "") exit 0; refuse "the live commit is empty', "what_is_live_must"),
    ("*[!0-9a-fA-F]*|?|??|???|????|?????|??????)", "nothing)", "what_is_live_must"),
    ("*[!0-9a-fA-F]*|?|??|???|????|?????|??????)", "*[!0-9a-fA-F]*)", "what_is_live_must"),
    ("in \"$(printf '%s' \"$LIVE\" | tr A-F a-f)\"*) ;;", 'in *) ;;', "what_is_live_must"),
    ("| tr A-F a-f", "", "a_clean_folder"),
    ('[ -n "$HAVE_LIVE$HAVE_REASON" ] ||', "true ||", "saying_nothing"),
    ('echo "OK: clean and at current $REMOTE/$MAIN. Nobody compared it with what is live."', 'echo "OK: fine"', "saying_nothing"),
    ('0) newer=$(git rev-list --count "$live..HEAD") || refuse', '0) newer=$(git rev-list --count "$live..HEAD") || newer=0 || refuse',
     "a_git_call"),
    ("set -u -o pipefail", "set -u", "a_git_call"),
    ("*) refuse \"git can't tell whether", "*) newer=0; true \"git can't tell whether", "a_git_call"),
    ('  [ -n "$FOLDER" ] || wrong_call', '  [ -n "$FOLDER" ] || FOLDER=. || wrong_call', "a_wrong_call"),
    ('[ -z "$HAVE_LIVE" ] || [ -z "$HAVE_REASON" ] || wrong_call', "true || wrong_call", "a_wrong_call"),
    ('*) [ -z "$HAVE_REASON" ] || wrong_call', "*) true || wrong_call", "a_wrong_call"),
    ('""|0*|*[!0-9]*|?????*) wrong_call', "nothing) wrong_call", "a_wrong_call"),
]


@unittest.skipIf(os.environ.get("DEPLOY_GUARD"), "already running on a broken copy")
class EachTestCanFail(unittest.TestCase):
    maxDiff = None

    def test_breaking_the_program_turns_the_named_test_red(self):
        with open(SCRIPT, encoding="utf-8") as fh:
            text = fh.read()
        tests = [t for t in dir(DeployGuard) if t.startswith("test_")]

        def try_one(numbered):
            i, (old, new, prefix) = numbered
            test = next(t for t in tests if t.startswith("test_" + prefix))
            if text.count(old) != 1:
                return test, "found %d times: %r" % (text.count(old), old)
            broken = write(tmp, "%d/deploy_guard.sh" % i, text.replace(old, new))
            if subprocess.run([BASH, "-n", broken], capture_output=True).returncode:
                return test, "not a program any more: %r" % new
            r = subprocess.run([sys.executable, os.path.abspath(__file__), "DeployGuard." + test], capture_output=True,
                               text=True, timeout=120, env=dict(os.environ, DEPLOY_GUARD=broken, DEPLOY_SCENE=BASE))
            if r.returncode == 0:
                return test, "%s still passes with %r instead of %r" % (test, new, old)
            if "Ran 1 test" not in r.stderr:
                return test, "%s did not run with %r:\n%s" % (test, new, r.stderr)
            return test, ""

        with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(min(8, os.cpu_count() or 4)) as pool:
            answers = list(pool.map(try_one, enumerate(MUTATIONS)))
        self.assertEqual("\n".join(wrong for _, wrong in answers if wrong), "")
        self.assertEqual(sorted(set(tests) - {t for t, _ in answers}), [], "no mutation proves that these can fail")


if __name__ == "__main__":
    unittest.main()
