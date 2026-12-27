"""What two reviews found. Each was seen failing before it was mended; most of them lost
work without a word. Those that only concern reading the command are in test_reading.py."""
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
    monkeypatch.setattr(sac.Reader, "in_time", lambda self: None)   # the command is read; the time ends after that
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


# ---- the second review ----
@pytest.fixture
def three(repo, tmp_path):
    """Two linked worktrees with edits, one of them with an ignored file."""
    for n in ("wt-1", "wt-2"):
        repo.git("worktree", "add", "-q", "--detach", str(tmp_path / n))
        Folder(tmp_path / n).write("a.txt", n)
        Folder(tmp_path / n).write("new.txt", "new in " + n)
    return repo


@pytest.mark.parametrize("command", [
    'for w in ../wt-*; do git worktree remove --force "$w"; done',
    'ls -d ../wt-* | while read w; do git worktree remove --force "$w"; done',
    "ls -d ../wt-* | xargs -n1 git worktree remove --force",
    "ls -d ../wt-* | xargs -I{} git worktree remove --force {}",
    "for w in $(git worktree list --porcelain | sed -n 's/^worktree //p'); do git worktree remove --force $w; done",
    "git worktree remove --force ../wt-{1,2}", "for n in {1..2}; do git worktree remove --force ../wt-$n; done",
])
def test_worktrees_removed_by_a_pattern_or_a_loop(three, command):
    three.write("a.txt", "the main one is never removed\n")
    said, asks = three.hook(command)
    refs = three.refs()
    assert sorted(three.saved(r, "a.txt") for r in refs) == ["wt-1", "wt-2"], said
    assert sorted(three.saved(r, "new.txt") for r in refs) == ["new in wt-1", "new in wt-2"] and not asks


def test_an_unknown_worktree_with_an_ignored_file_is_asked_about(three, tmp_path):
    Folder(tmp_path / "wt-2").write(".env", "x")
    said, asks = three.hook('git worktree remove "$UNKNOWN"')
    assert asks and "wt-2" in said and "can delete" in said and ".env" in said


def test_a_submodule_in_a_removed_worktree_is_asked_about(parent, tmp_path):
    """Its references lie in the worktree's own part of .git, so a copy would go with it."""
    parent.git("worktree", "add", "-q", "--detach", str(tmp_path / "wt"))
    Folder(tmp_path / "wt").git("-c", "protocol.file.allow=always", "submodule", "update", "-q", "--init")
    assert parent.hook("git worktree remove --force ../wt") == ("", False)
    Folder(tmp_path / "wt/sub").write("a.txt", "edited\n")
    said, asks = parent.hook("git worktree remove --force ../wt")
    assert asks and "NOT SAVED" in said and "submodule" in said


@pytest.mark.parametrize("command", [
    "git add -A && git reset --hard", "git add . && git checkout -f", "git add -A && git stash && git stash drop",
    "git add new.txt && git rm -f new.txt", "cd d; git add -A; cd ..; git restore --staged --worktree .",
])
def test_a_new_file_that_git_add_took_is_copied(repo, command):
    repo.write("new.txt", "new\n")
    said, asks = repo.hook(command)
    assert "1 new file" in said and not asks and [repo.saved(r, "new.txt") for r in repo.refs()] == ["new"]
    subprocess.run(["sh", "-c", command], cwd=str(repo.path), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert not (repo.path / "new.txt").exists()         # so it really was at risk


@pytest.mark.parametrize("command, asks", [
    ("git add a.txt && git reset --hard", False), ("git add . && git reset --hard", True),
    ("git add . && cd d && git reset --hard", True),    # git add ran further up
    ("cd d && git add . && git reset --hard", False), ("git add data && git checkout -- a.txt", False),
    ("git add data && git reset --hard", True), ("git add 'dat*' && git reset --hard", True), ("git -C ../work add -A; git reset --hard", True),
])
def test_a_large_new_file_is_asked_about_only_if_git_add_took_it(heavy, command, asks):
    heavy.write("a.txt", "edited\n")
    assert heavy.hook(command)[1] == asks


def test_an_ignored_file_whose_line_in_gitignore_goes_first(repo):
    repo.write(".gitignore", ".env\nnode_modules/\nout/\nlocal.key\n")
    repo.write("local.key", "K")
    repo.write(".env", "kept by a committed line")
    for command in ("git reset --hard && git clean -fd", "git checkout . && git clean -fd", "git stash && git clean -fd"):
        said, asks = repo.hook(command)
        assert asks and "local.key" in said and ".env" not in said, command
    for command in ("git clean -fd", "git checkout -- a.txt && git clean -fd", "git clean -fd && git checkout .",
                    "git reset --hard && git clean -f d"):
        assert "local.key" not in repo.hook(command)[0], command
    repo.git("commit", "-qam", "now it is committed")
    assert repo.hook("git reset --hard && git clean -fd") == ("", False)
    said, asks = repo.hook("git reset --hard HEAD~1 && git clean -fd")
    assert asks and "local.key" in said and ".env" not in said


def test_a_new_gitignore_that_goes_first(repo):
    repo.write("d/.gitignore", "*.key\n")
    repo.write("d/local.key", "K")
    assert not repo.hook("git reset --hard && git clean -fd")[1]        # reset leaves a new file alone
    said, asks = repo.hook("git stash -u && git clean -fd")
    assert asks and "local.key" in said
    repo.write("d/.gitignore", "*\n")                                   # it hides itself, so it stays
    assert repo.hook("git stash -u && git clean -fd") == ("", False)


@pytest.mark.parametrize("command", [
    "git clean -fdx --exclude node_modules", "git clean -fdx -e node_modules", "git clean -fdx --exc node_modules",
    "git clean -fdxq --exclude node_modules --exclude=out", "git clean -fdx {d,.env}",
])
def test_clean_with_an_exception_still_asks_about_the_rest(repo, command):
    repo.write(".env", "x")
    said, asks = repo.hook(command)
    assert asks and ".env" in said


def test_clean_with_an_exception_leaves_that_out(repo):
    repo.write(".env", "x")
    assert repo.hook("git clean -fdx --exclude .env") == ("", False)


@pytest.fixture
def ignored_in_sub(parent):
    sub = Folder(parent.path / "sub")
    sub.write(".env", "x")
    return parent, sub


@pytest.mark.parametrize("command, asks", [
    ("git submodule foreach --recursive git clean -xfd", True), ("git submodule foreach 'git clean -fdx'", True),
    ("git submodule foreach 'git reset --hard; git clean -fdx'", True),
    ("git submodule foreach 'git clean -fdx -e .env'", False), ("git submodule foreach 'git clean -fdx d'", False),
    ("git submodule foreach git clean -fd", False), ("git submodule deinit -f sub", True),
    ("git submodule deinit sub", True), ("git submodule deinit -f elsewhere", False),
    ("git rm sub", True), ("git rm -rf .", True), ("git rm --cached sub", False), ("git submodule update --force", False),
])
def test_ignored_files_in_a_submodule_are_asked_about(ignored_in_sub, command, asks):
    said, asked = ignored_in_sub[0].hook(command)
    assert asked == asks and (".env" in said) == asks


@pytest.mark.parametrize("command", ["git submodule deinit -f sub", "git rm -qf sub"])
def test_a_submodule_that_is_emptied_or_removed_comes_back(parent, command):
    sub = Folder(parent.path / "sub")
    sub.write("a.txt", "edited\n")
    sub.write("new.txt", "new\n")
    said, _ = parent.hook(command)
    parent.git(*command.split()[1:])
    assert not (sub.path / "a.txt").exists()
    line = said.split("newer edits: ")[1]
    p = subprocess.run(["sh", "-c", line], cwd="/", stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    assert p.returncode == 0, p.stdout
    assert sub.read("a.txt") == "edited\n" and sub.read("new.txt") == "new\n"


def test_a_file_added_with_intent_comes_back(repo):
    repo.write("ita", "KEEP\n")
    repo.git("add", "-N", "ita")
    repo.hook("git checkout -- .")
    ref, = repo.refs()
    repo.git("checkout", "--", ".")
    assert repo.read("ita") == ""
    assert repo.restore(ref)[0] == 0 and repo.read("ita") == "KEEP\n"
    repo.write("ita", "NEWER\n")
    assert repo.restore(ref)[0] == 1 and repo.read("ita") == "NEWER\n"


def test_many_new_files_in_the_way_are_looked_up_not_searched(repo, monkeypatch):
    """`git rm --cached .` leaves every file new and in the way. A list was searched for each."""
    names = ["f%d" % n for n in range(300)]
    for n in names:
        repo.write(n, n)
    repo.git("add", ".")
    repo.git("commit", "-qm", "many")
    repo.git("rm", "-rq", "--cached", ".")
    seen = {}
    real = sac._choose

    def look(repo, tracked, new, risk_t, risk_n, in_the_way, *more):
        seen["kind"], seen["n"] = type(in_the_way), len(in_the_way)
        return real(repo, tracked, new, risk_t, risk_n, in_the_way, *more)
    monkeypatch.setattr(sac, "_choose", look)
    repo.hook("git reset --hard")
    assert seen["n"] >= 300 and seen["kind"] is set and repo.saved(repo.refs()[0], "f7") == "f7"


@pytest.mark.parametrize("command", [
    "git checkout . && git clean -fd", "git clean -fdx", "git add -A && git reset --hard && git clean -fd",
])
def test_a_folder_with_only_files_that_a_tool_makes_again(repo, command):
    """git lists `pkg/` beside what is in it, and no pattern matches `pkg/` itself."""
    repo.write(".gitignore", "__pycache__/\n")
    repo.git("commit", "-qam", "ignore")
    repo.write("pkg/__pycache__/x.pyc", "x")
    repo.write("a.txt", "edited\n")
    said, asks = repo.hook(command)
    assert not asks and "failed" not in said
    repo.write("pkg/.env", "x")
    repo.write(".gitignore", "__pycache__/\n.env\n")    # not committed, so `git checkout .` takes it back
    said, asks = repo.hook(command)
    assert asks and "pkg/.env" in said


def test_a_check_that_really_fails_is_said(repo, monkeypatch):
    repo.write(".env", "x")
    repo.write("a.txt", "edited\n")
    real = sac.Repo.git
    monkeypatch.setattr(sac.Repo, "git", lambda self, *a, **k: real(self, *(
        ("check-ignore", "--no-such-option") if a[0] == "check-ignore" else a), **k))
    said, asks = repo.hook("git checkout . && git clean -fd")
    assert asks and "NOT SAVED" in said


def test_an_ignored_file_in_a_submodule_of_a_removed_worktree(parent, tmp_path):
    parent.git("worktree", "add", "-q", "--detach", str(tmp_path / "wt"))
    Folder(tmp_path / "wt").git("-c", "protocol.file.allow=always", "submodule", "update", "-q", "--init")
    Folder(tmp_path / "wt/sub").write("node_modules/x", "x")
    assert parent.hook("git worktree remove --force ../wt") == ("", False)
    Folder(tmp_path / "wt/sub").write(".env", "x")
    said, asks = parent.hook("git worktree remove --force ../wt")
    assert asks and ".env" in said and "sub" in said


# ---- the third review ----
def test_what_could_not_be_read_is_said_even_if_this_folder_is_clean(repo, tmp_path, monkeypatch):
    """Only the current folder is looked at then, so silence would hide the loss elsewhere."""
    repo.git("worktree", "add", "-q", "--detach", str(tmp_path / "wt"))
    Folder(tmp_path / "wt").write("a.txt", "edited\n")
    command = "cd ../wt && git reset --hard"
    assert "could not read all" not in repo.hook(command)[0]
    assert "could not read all" in repo.hook(command + "\necho 'never closed")[0]
    monkeypatch.setattr(sac, "SECONDS", 0)
    said, asks = repo.hook(command)
    assert asks and "could not read all" in said


@pytest.fixture
def nested(repo):
    """A linked worktree in an ignored folder, as coding agents make them. Its path ends in `d`,
    and the repository has a folder `d` too."""
    repo.write(".gitignore", ".env\n.trees/\n")
    repo.git("commit", "-qam", "ignore")
    repo.git("worktree", "add", "-q", "--detach", ".trees/d")
    return repo


def test_a_worktree_named_by_the_end_of_its_path(nested):
    """git looks for that first, and only then for a folder of the name."""
    inner = Folder(nested.path / ".trees/d")
    inner.write("a.txt", "in the worktree\n")
    nested.write("a.txt", "here\n")
    nested.write(".env", "x")
    said, asks = nested.hook("git worktree remove --force d")
    assert [nested.saved(r, "a.txt") for r in nested.refs()] == ["in the worktree"] and not asks, said
    nested.git("worktree", "remove", "--force", "d")
    assert not inner.path.exists() and nested.read("d/c.txt") == "one\n"


def test_two_worktrees_with_the_same_end(nested, tmp_path):
    """Then git takes the name as a path."""
    nested.git("worktree", "add", "-q", "--detach", str(tmp_path / "d"))
    Folder(tmp_path / "d").write("a.txt", "beside\n")
    Folder(nested.path / ".trees/d").write("a.txt", "inside\n")
    nested.hook("cd .trees && git worktree remove --force d")
    assert [nested.saved(r, "a.txt") for r in nested.refs()] == ["inside"]
    Folder(nested.path / ".trees").git("worktree", "remove", "--force", "d")
    assert not (nested.path / ".trees/d").exists() and (tmp_path / "d").exists()


@pytest.mark.parametrize("command, named", [
    ("git clean -fdx -e /.env", ["d/.env"]), ("git clean -fdx -e '/*env'", ["d/.env"]),
    ("git clean -fdx -e d/.env", [".env"]), ("git clean -fdx -e .env/", [".env", "d/.env"]),
    ("cd d && git clean -fdx -e /.env", [".env"]), ("git clean -fdx -e '**/.env'", []), ("git clean -fdx -e 'd/*'", [".env"]),
    ("git clean -fdx -e .env", []), ("git clean -fdx -e /.env -e /d/.env", []),
    ("git clean -fdX -e .env", [".env", "d/.env"]),     # with -X it names more to delete
])
def test_what_an_exception_of_clean_really_keeps(repo, command, named):
    repo.write(".env", "1")
    repo.write("d/.env", "2")
    said, asks = repo.hook(command)
    assert asks == bool(named)
    assert not named or said.split("into git: ")[1].split(".\n")[0].rstrip(".") == ", ".join(named)
    subprocess.run(["sh", "-c", command], cwd=str(repo.path), stdout=subprocess.PIPE)
    at = repo.path / ("d" if command.startswith("cd d") else "")
    assert [n for n in (".env", "d/.env") if not (at / n).exists() and (at != repo.path / "d" or n == ".env")] == named


@pytest.mark.parametrize("pattern", ["-e new.txt", "-enew.txt", "--exclude=new.txt"])
def test_clean_with_a_capital_x_and_a_pattern_takes_new_files(repo, pattern):
    repo.write("new.txt", "new\n")
    repo.hook("git clean -fX " + pattern)
    assert [repo.saved(r, "new.txt") for r in repo.refs()] == ["new"]
    repo.git("clean", "-fX", *pattern.split())
    assert not (repo.path / "new.txt").exists()


def test_clean_keeps_a_whole_folder_that_an_exception_names(repo):
    """git lists such a folder as one name, and the ignored file in it by its own."""
    repo.write("d/deep/.env", "x")
    for pattern in ("d", "d/*", "deep/"):
        assert repo.hook("git clean -fdx -e '%s'" % pattern) == ("", False), pattern
        repo.git("clean", "-fdx", "-e", pattern)
        assert repo.read("d/deep/.env") == "x"
    assert repo.hook("git clean -fdx -e dee")[1]


def test_clean_leaves_a_repository_inside_alone(nested):
    """It takes a second -f to delete one. A false question stops a session that has nobody to ask."""
    inner = Folder(nested.path / ".trees/d")
    inner.write("a.txt", "edited\n")
    for command in ("git clean -fdx", "git clean -fdX", "git clean -xdf -e .env"):
        assert nested.hook(command) == ("", False), command
        nested.git(*command.split()[1:])
        assert inner.read("a.txt") == "edited\n"
    assert nested.hook("git clean -ffdx")[1]
    nested.write(".trees/loose", "x")
    assert nested.hook("git clean -fdx")[1]
    (nested.path / ".trees/loose").unlink()
    shutil.rmtree(str(nested.path / ".git/worktrees/d"))        # its repository is gone: git deletes it
    assert nested.hook("git clean -fdx")[1]
    nested.git("clean", "-fdx")
    assert not inner.path.exists()
