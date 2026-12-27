"""The safety net: whatever the reader of commands takes for harmless, the edits of the current
folder are kept all the same, without a word. Everywhere else in these tests the net is off
(conftest.py), or it would hide what the reader misses."""
import os
import subprocess
import time
import types

import pytest

import mutation_check
import save_a_copy as sac
from conftest import HOOK, Folder

HARMLESS = "git checkout side"          # the first filter lets it in, and the reader finds nothing to save


@pytest.fixture
def net(monkeypatch):
    monkeypatch.setattr(sac, "NET_SECONDS", 60)         # a busy machine must not decide a test


def contents(repo):
    """What each copy holds beside the commit, oldest first."""
    return [{n: repo.saved(r, n) for n, how in repo.holds(r).items() if how != "D"} for r in repo.refs()]


def test_it_keeps_edits_and_new_files_and_says_nothing(repo, net):
    repo.write("a.txt", "staged\n")
    repo.git("add", "a.txt")
    repo.write("a.txt", "edited\n")
    repo.write("new.txt", "new\n")
    repo.write(".env", "ignored\n")
    assert repo.hook(HARMLESS, repo.path / "d") == ("", False)
    assert contents(repo) == [{"a.txt": "edited", "new.txt": "new"}]
    assert repo.saved(repo.refs()[0] + "^2", "a.txt") == "staged"
    assert repo.hook("git stash pop; echo git clean") == ("", False) and len(repo.refs()) == 1     # the same state
    repo.git("checkout", "--", "a.txt")
    (repo.path / "new.txt").unlink()
    assert repo.restore(repo.refs()[0])[0] == 0 and repo.read("a.txt") == "edited\n" and repo.read("new.txt") == "new\n"


def test_what_the_reader_says_stays_the_same(repo, net, monkeypatch):
    repo.write("a.txt", "edited\n")
    repo.write("new.txt", "new\n")
    repo.write(".env", "ignored\n")
    for command in ("git checkout -- a.txt", "git clean -fdx", "cd $NOBODY_KNOWS && git reset --hard", "git worktree remove $X"):
        with_net = repo.hook(command)
        for r in repo.refs():
            repo.git("update-ref", "-d", r)
        with monkeypatch.context() as m:
            m.setattr(sac, "NET_SECONDS", 0)
            without = repo.hook(command)
        for r in repo.refs():
            repo.git("update-ref", "-d", r)
        cut = [x.split("refs/save-a-copy/")[0] for x in (with_net[0], without[0])]      # the name holds the time
        assert cut[0] == cut[1] and with_net[1] == without[1], command


def test_it_adds_what_the_command_was_not_seen_to_reach(repo, net):
    """`git checkout -- a.txt` was read as edits only. The new file is in a second copy."""
    repo.write("a.txt", "edited\n")
    repo.write("new.txt", "new\n")
    said, asks = repo.hook("git checkout -- a.txt")
    assert "1 changed file)" in said and not asks
    assert sorted(contents(repo), key=len) == [{"a.txt": "edited"}, {"a.txt": "edited", "new.txt": "new"}]


def test_a_large_new_file_stays_out(repo, net, monkeypatch):
    """Copies that nobody is told of must not fill the disk. A copy with a warning may be larger."""
    monkeypatch.setattr(sac, "NET_BYTES", 3000)
    repo.write("a.txt", "edited\n")
    repo.write("new.txt", "new\n")
    repo.write("data.bin", b"x" * 4000)
    assert repo.hook(HARMLESS) == ("", False)
    assert contents(repo) == [{"a.txt": "edited", "new.txt": "new"}]
    said, asks = repo.hook("git stash -u")
    assert "2 new files" in said and not asks


def test_no_second_look_where_the_reader_saved_all(repo, net, monkeypatch):
    repo.write("a.txt", "edited\n")
    monkeypatch.setattr(sac, "safety_net", lambda folder: 1 / 0)
    for command in ("git reset --hard side", "git stash -u", "cd d && git clean -f; git checkout -- .."):
        assert repo.hook(command)[1] is False
    with pytest.raises(ZeroDivisionError):
        repo.hook("git reset --hard")                   # new files were not looked at
    with pytest.raises(ZeroDivisionError):
        repo.hook("GIT_DIR=../other git reset --hard side")


def test_a_removed_worktree_is_not_this_folder(repo, net, tmp_path):
    repo.git("worktree", "add", "-q", "--detach", str(tmp_path / "wt"))
    repo.write("a.txt", "edited here\n")
    assert repo.hook("git worktree remove --force ../wt") == ("", False)
    assert contents(repo) == [{"a.txt": "edited here"}]


def test_its_own_errors_and_its_end_are_silent(repo, net, monkeypatch):
    repo.write("a.txt", "edited\n")
    monkeypatch.setattr(sac, "_record", lambda *a: 1 / 0)
    assert repo.hook(HARMLESS) == ("", False)
    monkeypatch.undo()
    monkeypatch.setattr(sac, "NET_SECONDS", 1e-9)
    assert repo.hook(HARMLESS) == ("", False) and repo.refs() == []


def test_it_has_a_time_limit_of_its_own(repo, monkeypatch):
    limits = []
    real = sac.Repo.__init__
    monkeypatch.setattr(sac.Repo, "__init__", lambda self, folder, place=None, until=None: (
        limits.append(until - time.monotonic()), real(self, folder, place, until))[1])
    monkeypatch.setattr(sac, "NET_SECONDS", 3)
    repo.hook(HARMLESS)
    assert len(limits) == 1 and 0 < limits[0] <= 3


def test_a_new_file_that_takes_too_long_does_not_cost_the_edits(repo, net, monkeypatch):
    repo.write("a.txt", "edited\n")
    repo.write("huge", "new\n")
    real, limits = sac.store, []

    def slow(r, paths, scratch, write=True, limit=600):
        if b"huge" in paths:
            limits.append(limit)
            raise sac.OutOfTime()
        return real(r, paths, scratch, write, limit)
    monkeypatch.setattr(sac, "store", slow)
    assert repo.hook(HARMLESS) == ("", False)
    assert contents(repo) == [{"a.txt": "edited"}] and 0 < limits[0] < 40       # 60 % of the 60 seconds
    said, asks = repo.hook("git clean -fd")             # there it is still asked about
    assert asks and "no time to copy" in said


def test_an_error_of_the_reader_does_not_stop_it(repo, net, monkeypatch):
    repo.write("a.txt", "edited\n")
    monkeypatch.setattr(sac, "Reader", None)
    with pytest.raises(TypeError):                      # main() says it, as before
        repo.hook("git reset --hard")
    assert contents(repo) == [{"a.txt": "edited"}]


@pytest.mark.parametrize("command, kept", [
    ("git checkout -b new", 0), ("git switch -c a/b-1", 0), ("git stash list", 0), ("git worktree list", 0),
    ("git worktree list --porcelain", 0), ("git worktree add ../wt -b new main", 0),
    ("ls", 0), ("git status", 0), ("git commit -m 'x'", 0),             # the first filter
    ("git checkout -b new side", 1), ("git switch -c -f", 1), ("git stash list; make", 1),
    ("git worktree add ../wt\nmake", 1), ("git worktree add $(make)", 1), ("git stash list ", 1), ("cd d && git stash list", 1),
])
def test_only_whole_commands_that_change_nothing_go_without(repo, net, command, kept):
    repo.write("a.txt", "edited\n")
    assert repo.hook(command) == ("", False) and len(repo.refs()) == kept
    assert not sac._PLAIN.fullmatch("git checkout -b new -f") and not sac._PLAIN.fullmatch("git switch -c n\u00e9w")


def test_secrets_and_size_count_here_too(repo, net, monkeypatch):
    monkeypatch.setattr(sac, "MAX_BYTES", 3000)
    repo.git("config", "filter.git-crypt.clean", "cat")
    repo.write(".git/info/attributes", "/b.txt filter=git-crypt\n")
    repo.write("a.txt", "edited\n")
    repo.write("b.txt", "plain secret\n")
    repo.write("big", b"x" * 4000)
    assert repo.hook(HARMLESS) == ("", False)
    assert contents(repo) == [{"a.txt": "edited"}]
    oid = repo.git("hash-object", "--stdin", input=b"plain secret\n")
    assert repo.git("cat-file", "-t", oid, may_fail=True) == ""


def test_outside_a_repository_it_is_quiet(net, tmp_path):
    assert Folder(tmp_path).hook(HARMLESS) == ("", False)


# Undo the mend of a fault that a review found, run its command: without the net the edit is lost
# without a word, with it the edit is in a copy. The number says which review it was.
@pytest.mark.parametrize("fault, command", [
    ("a folder that is not there yet is dropped", "mkdir b && cd b && git reset --hard"),                       # 1
    ("a second cd forgets the first folder", "cd /not-there && cd deeper && ls; git reset --hard"),             # 1
    ("text piped into a shell is not read", "echo 'git reset --hard' | sh"),                                    # 2
    ("trap is not read", "trap 'git checkout -- a.txt' EXIT; true"),                                            # 2
    ("an array counts as empty", "F=(a.txt b.txt); git checkout $F"),                                           # 3
    ("a script that cat hands over is not read", "bash -c \"$(cat <<'E'\ngit reset --hard\nE\n)\""),             # 3
    ("$((a) b) counts as arithmetic", "x=$((git checkout -- .) 2>&1)"),                                         # 3
    ("escapes in $'...' are not decoded", "bash -c $'git reset --hard\\n'"),                                    # 4
    ("$ before a double quote is kept", "bash -c $\"git reset --hard\""),                                       # 4
    ("a quoted backtick becomes a quote", "bash -c 'x=`git checkout -- a.txt`'"),                               # 4
    ("$ before a heredoc's quoted end is kept", "cat <<$'E'\nx\nE\ngit reset --hard"),                          # 4
    ("cd goes by the disk only", "cd link/.. && git reset --hard"),                                             # 4
])
def test_with_a_mend_undone_the_edit_is_still_in_a_copy(repo, tmp_path, monkeypatch, fault, command):
    (_, name, old, new, _), = [m for m in mutation_check.MUTATIONS if m[0] == fault]
    text = (HOOK / name).read_text(encoding="utf-8")
    assert text.count(old) == 1 and name == "save_a_copy.py"
    broken = types.ModuleType("broken")
    broken.__file__ = str(HOOK / name)
    exec(compile(text.replace(old, new), "broken", "exec"), broken.__dict__)
    (tmp_path / "far/off").mkdir(parents=True)
    repo.write(".git/info/exclude", "link\n")
    os.symlink(str(tmp_path / "far/off"), str(repo.path / "link"))
    repo.write("a.txt", "edited\n")
    payload = {"cwd": str(repo.path), "tool_input": {"command": command}}
    monkeypatch.setattr(broken, "SECONDS", 600)
    monkeypatch.setattr(broken, "NET_SECONDS", 0)
    assert broken.answer(payload) is None and repo.refs() == []         # the fault is real, and silent
    monkeypatch.setattr(broken, "NET_SECONDS", 60)
    assert broken.answer(payload) is None
    subprocess.run(["bash", "-c", command], cwd=str(repo.path), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert repo.read("a.txt") == "one\n"                                # really gone
    assert contents(repo) == [{"a.txt": "edited"}]
