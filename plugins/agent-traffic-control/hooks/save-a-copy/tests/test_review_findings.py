"""What a review of the first complete version found. Each was seen failing before it was
mended; most of them lost work without a word."""
import os
import shutil
import subprocess

import pytest

import save_a_copy as sac
from conftest import Folder


@pytest.mark.parametrize("command", [
    "mkdir b && cd b && git reset --hard",
    "mkdir -p b/c && cd b && cd c && git checkout -- ..",
    "mkdir b && cd b && true && cd .. && git checkout -- .",
    "mkdir b && cd b && git checkout ../a.txt",
    "cd /not-there && ls; git reset --hard",
    "cd /not-there && cd deeper && ls; git reset --hard",
    "T=$(mktemp -d); cd $T; cd %s && git reset --hard",
    "T=$(mktemp -d); cd $T; git -C %s checkout -- .",
    "T=$(mktemp -d) && cd $T && git init -q . && cd - && git reset --hard",
])
def test_a_folder_that_the_command_makes_first(repo, command):
    """The folder was dropped because it is not there yet, and with it all that followed."""
    repo.write("a.txt", "edited\n")
    repo.hook(command.replace("%s", str(repo.path)))
    assert [repo.saved(r, "a.txt") for r in repo.refs()] == ["edited"]


def test_a_new_folder_from_mktemp_stays_quiet(repo):
    repo.write("a.txt", "edited\n")
    assert repo.hook("T=$(mktemp -d); cd $T; git init; echo x > f; git reset --hard; git clean -fdx") == ("", False)
    assert repo.hook("T=$(mktemp -d); git init $T/r; git -C $T/r reset --hard") == ("", False)


def test_from_a_subfolder_hidden_edits_are_seen(repo):
    repo.git("update-index", "--assume-unchanged", "a.txt")
    repo.write("a.txt", "edited\n")
    repo.hook("git reset --hard", repo.path / "d")
    assert [repo.holds(r) for r in repo.refs()] == [{"a.txt": "M"}]


def test_from_a_subfolder_a_conflict_is_copied_whole(repo):
    repo.write("a.txt", "main\n")
    repo.git("commit", "-qam", "main")
    repo.git("merge", "side", may_fail=True)
    repo.write("a.txt", "half resolved\n")
    repo.hook("git merge --abort", repo.path / "d")
    ref, = repo.refs()
    assert repo.saved(ref, "a.txt") == "half resolved" and repo.saved(ref + "^2", "a.txt") == "main"


def test_from_a_subfolder_an_encrypted_file_stays_out(repo):
    repo.git("config", "filter.git-crypt.clean", "cat")
    repo.write(".git/info/attributes", "/d/c.txt filter=git-crypt\n")
    repo.write("d/c.txt", "plain secret\n")
    said, asks = repo.hook("git reset --hard", repo.path / "d")
    oid = repo.git("hash-object", "--stdin", input=b"plain secret\n")
    assert asks and "NOT SAVED" in said and repo.git("cat-file", "-t", oid, may_fail=True) == ""


def test_places_given_in_the_command_from_a_subfolder(repo, tmp_path):
    repo.write("a.txt", "edited\n")
    repo.hook("GIT_DIR=../.git GIT_WORK_TREE=.. git reset --hard", repo.path / "d")
    assert [repo.holds(r) for r in repo.refs()] == [{"a.txt": "M"}]
    bare = tmp_path / "dotfiles"
    shutil.copytree(str(repo.path / ".git"), str(bare))
    shutil.rmtree(str(repo.path / ".git"))
    Folder(bare).git("config", "core.bare", "true")
    repo.write("a.txt", "edited again\n")
    said, asks = repo.hook("git --git-dir=%s --work-tree=%s checkout -- ." % (bare, repo.path), tmp_path)
    assert not asks and "edited again" in [Folder(bare).git("show", r + ":a.txt") for r in Folder(bare).refs()]
    repo.write("a.txt", "one\n")
    line = said.split("newer edits: ")[1]               # it has to say where the repository is
    assert subprocess.run(["sh", "-c", line], cwd="/", stdout=subprocess.PIPE).returncode == 0
    assert repo.read("a.txt") == "edited again\n"
    repo.write(".env", "x")
    said, asks = repo.hook("git --git-dir=%s --work-tree=%s clean -fdx" % (bare, repo.path), tmp_path)
    assert asks and ".env" in said


def test_no_time_and_submodules_still_asks(repo, monkeypatch):
    repo.write("a.txt", "edited\n")
    monkeypatch.setattr(sac, "SECONDS", 0)
    said, asks = repo.hook("git reset --hard --recurse-submodules")
    assert asks and "no time" in said


def test_an_error_in_one_folder_does_not_hide_the_others(repo, tmp_path, monkeypatch):
    shutil.copytree(str(repo.path), str(tmp_path / "second"))
    second = Folder(tmp_path / "second")
    repo.write("a.txt", "edited\n")
    second.write("a.txt", "edited\n")
    real = sac.save

    def broken(r, *a):
        if r.top.endswith("second"):
            raise ZeroDivisionError()
        return real(r, *a)
    monkeypatch.setattr(sac, "save", broken)
    said, asks = repo.hook("git -C ../second reset --hard; git reset --hard")
    assert repo.refs()[0] in said and "second" in said and "failed" in said and not asks


@pytest.fixture
def heavy(repo, monkeypatch):
    """A repository with a large new file, as many have, and a small limit."""
    monkeypatch.setattr(sac, "MAX_BYTES", 3000)
    repo.write("data/big.bin", b"x" * 4000)
    return repo


@pytest.mark.parametrize("command, asks", [
    ("git reset --hard side", False), ("git checkout -f side", False), ("git switch -f side", False),
    ("git checkout side -- a.txt", False), ("git restore -s side a.txt", False),
    ("git clean -f", False),                            # without -d it does not enter a new folder
    ("git clean -fd d", False), ("git clean -fd", True), ("git clean -fd data", True), ("git stash -u", True),
    ("git reset --hard $SOMETHING", True),              # unclear, so it asks
])
def test_a_large_new_file_is_asked_about_only_if_the_command_reaches_it(heavy, command, asks):
    heavy.write("a.txt", "edited\n")
    assert heavy.hook(command)[1] == asks


def test_a_large_new_file_in_the_way_of_the_other_commit(heavy):
    heavy.write("extra.txt", b"y" * 4000)               # tracked on side
    said, asks = heavy.hook("git reset --hard side")
    assert asks and "extra.txt" in said and "big.bin" not in said.split("Not in the copy")[0]
    (heavy.path / "extra.txt").unlink()
    heavy.git("checkout", "-q", "side")
    heavy.write("tree/file", "x\n")
    heavy.git("add", "tree")
    heavy.git("commit", "-qm", "tree")
    heavy.git("checkout", "-q", "main")
    heavy.write("tree", b"z" * 4000)                    # a file where side has a folder
    assert "tree" in heavy.hook("git checkout -f side")[0]


def test_a_large_edit_is_asked_about_only_if_the_command_names_it(heavy):
    heavy.write("b.txt", b"y" * 4000)
    heavy.write("a.txt", "edited\n")
    assert heavy.hook("git checkout -- a.txt")[1] is False
    assert heavy.hook("cd d && git checkout -- c.txt ../a.txt")[1] is False
    assert heavy.hook("git checkout -- b.txt")[1] is True
    assert heavy.hook("git checkout -- '*.txt'")[1] is True
    assert heavy.hook("git reset --hard")[1] is True


def test_many_clean_folders_do_not_ask(repo, tmp_path):
    for n in range(12):
        shutil.copytree(str(repo.path), str(tmp_path / ("r%d" % n)))
    assert repo.hook("for d in ../r*; do git -C $d reset --hard; done") == ("", False)


@pytest.mark.parametrize("command", [
    "git clean -fdx; git clean -fdx out", "git clean -fx; git clean -fdx -e .env", "git clean -fdx -e .env; git clean -fX",
])
def test_each_clean_is_looked_at_with_its_own_options(repo, command):
    repo.write(".env", "x")
    said, asks = repo.hook(command)
    assert asks and ".env" in said


@pytest.mark.parametrize("command", [
    "ls | xargs -I{} git -C {} reset --hard", "ls | xargs -I % git -C % reset --hard",
    "find .. -name .git -execdir git reset --hard \\;", "find .. -type d -exec git -C {} reset --hard \\;",
    "ls | xargs -I{} sh -c 'cd {} && git reset --hard'",
])
def test_folders_that_xargs_and_find_fill_in(repo, command):
    repo.write("a.txt", "edited\n")
    said, _ = repo.hook(command)
    assert len(repo.refs()) == 1 and "Nothing was copied there" in said


def test_a_second_index_from_a_subfolder(repo):
    """git reads a relative GIT_INDEX_FILE from the top of the worktree, or not? The test asks git."""
    shutil.copy(str(repo.path / ".git/index"), str(repo.path / ".git/other"))
    repo.write("a.txt", "staged there\n")
    repo.git("add", "a.txt", env={"GIT_INDEX_FILE": str(repo.path / ".git/other")})
    repo.write("a.txt", "on disk\n")
    sub = Folder(repo.path / "d")
    for name in (".git/other", "../.git/other"):
        if "a.txt" in sub.git("diff", "--cached", "--name-only", env={"GIT_INDEX_FILE": name}, may_fail=True):
            repo.hook("GIT_INDEX_FILE=%s git read-tree HEAD" % name, sub.path)
            assert repo.saved(repo.refs()[0] + "^2", "a.txt") == "staged there"
            return
    raise AssertionError("git read neither")
