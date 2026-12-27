"""One small repository, built once and copied for each test. No test touches the real
home folder, the real git settings or a repository outside its own temporary folder."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOOK))
sys.dont_write_bytecode = True
import save_a_copy as sac  # noqa: E402

# On a Mac /usr/bin/git first looks for the real one, on every call. Tests start hundreds.
_real = subprocess.run(["git", "--exec-path"], stdout=subprocess.PIPE).stdout.decode().strip()
if os.path.exists(os.path.join(_real, "git")):
    os.environ["PATH"] = _real + os.pathsep + os.environ["PATH"]
GIT = shutil.which("git")
# what install.py names; 3.9 on a Mac, and not the one that runs pytest
PYTHON = "/usr/bin/python3" if os.path.exists("/usr/bin/python3") else sys.executable
ME = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@invalid",
      "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@invalid"}


class Folder(object):
    """A worktree to work on, with short names for what the tests keep doing."""

    def __init__(self, path):
        self.path = Path(os.path.realpath(str(path)))

    def git(self, *args, **kw):
        # An absolute program, -C instead of cwd, and close_fds=False let Python start it
        # without copying itself first. That is most of this suite's time on a Mac.
        r = subprocess.run([GIT, "-C", str(self.path)] + list(args), close_fds=False,
                           env=dict(os.environ, **dict(ME, **kw.get("env", {}))),
                           input=kw.get("input"), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        assert r.returncode == 0 or kw.get("may_fail"), r.stderr.decode()
        return r.stdout.decode("utf-8", "surrogateescape").rstrip("\n")

    def write(self, name, text, mode=None):
        p = self.path / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(text if isinstance(text, bytes) else text.encode())
        if mode:
            p.chmod(mode)
        return p

    def read(self, name):
        return (self.path / name).read_bytes().decode()

    def hook(self, command, cwd=None):
        """(everything the hook says, True if it asks)."""
        out = sac.answer({"cwd": str(cwd or self.path), "tool_input": {"command": command}})
        if out is None:
            return "", False
        said = out["hookSpecificOutput"]
        assert said["hookEventName"] == "PreToolUse"
        assert said.get("permissionDecision") in (None, "ask")
        return said["additionalContext"], said.get("permissionDecision") == "ask"

    def refs(self, where=""):
        return self.git("for-each-ref", "--format=%(refname)", "refs/save-a-copy" + where).split()

    def saved(self, ref, name):
        return self.git("show", "%s:%s" % (ref, name))

    def holds(self, ref):
        """Names that differ from the commit in the copy: {name: letter}."""
        rows = self.git("diff-tree", "-r", "--name-status", "--no-renames", ref + "^1", ref).splitlines()
        return {r.split("\t")[1]: r.split("\t")[0] for r in rows}

    def restore(self, ref, *files, **kw):
        """(exit status, text) of the restore command, run the way a session runs it."""
        r = subprocess.run([PYTHON, str(HOOK / "save_a_copy.py"), "restore", str(kw.get("folder", self.path)),
                            ref] + list(files), cwd=str(kw.get("cwd", self.path)),
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        return r.returncode, r.stdout.decode()


@pytest.fixture(autouse=True)
def _own_world(monkeypatch, tmp_path_factory):
    for k in list(os.environ):
        if k.startswith("GIT_"):
            monkeypatch.delenv(k)
    empty = tmp_path_factory.getbasetemp() / "home"
    empty.mkdir(exist_ok=True)
    monkeypatch.setenv("HOME", str(empty))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)     # so there is no name and no email either
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    # A busy machine must not decide a test: far more time than any of them needs.
    monkeypatch.setattr(sac, "SECONDS", 600)
    monkeypatch.setenv("SAVE_A_COPY_SECONDS", "30")
    # The safety net would hide what the reader misses. test_net.py turns it on.
    monkeypatch.setattr(sac, "NET_SECONDS", 0)
    monkeypatch.setenv("SAVE_A_COPY_NET_SECONDS", "0")


@pytest.fixture(scope="session")
def template(tmp_path_factory):
    path = tmp_path_factory.mktemp("template")
    env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", **ME)
    for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        env.pop(k, None)

    def git(*args):
        subprocess.run(["git"] + list(args), cwd=str(path), env=env, check=True, stdout=subprocess.PIPE)
    git("init", "-q", "-b", "main", "--template=")
    for name in ("a.txt", "b.txt", "d/c.txt"):
        (path / name).parent.mkdir(exist_ok=True)
        (path / name).write_text("one\n")
    (path / ".gitignore").write_text(".env\nnode_modules/\nout/\n")
    git("add", ".")
    git("commit", "-q", "-m", "first")
    git("checkout", "-q", "-b", "side")
    (path / "a.txt").write_text("side\n")
    (path / "extra.txt").write_text("extra\n")
    git("add", ".")
    git("commit", "-q", "-m", "side")
    git("checkout", "-q", "main")
    return path


@pytest.fixture
def repo(template, tmp_path):
    shutil.copytree(str(template), str(tmp_path / "work"), symlinks=True)
    return Folder(tmp_path / "work")


@pytest.fixture
def parent(repo, tmp_path):
    p = Folder(tmp_path / "parent")
    p.path.mkdir()
    p.git("init", "-q")
    p.git("-c", "protocol.file.allow=always", "submodule", "add", "-q", str(repo.path), "sub")
    p.git("commit", "-qm", "sub")
    return p


def payload(command, cwd):
    return json.dumps({"session_id": "x", "hook_event_name": "PreToolUse", "tool_name": "Bash",
                       "cwd": str(cwd), "tool_input": {"command": command}}).encode()
