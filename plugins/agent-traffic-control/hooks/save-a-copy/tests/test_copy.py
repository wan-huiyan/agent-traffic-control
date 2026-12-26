"""What the copy holds, what it must leave alone, and when the hook asks."""
import hashlib
import os
import shutil
import subprocess
import sys
import time

import pytest

import save_a_copy as sac
from conftest import HOOK, ME, Folder, payload

root = os.geteuid() == 0


def everything(folder):
    """What a copy must not change: every file outside .git, the index, HEAD, branches, stashes."""
    files = {}
    for d, dirs, names in os.walk(str(folder.path)):
        dirs[:] = [x for x in dirs if x != ".git"]
        for n in names:
            p = os.path.join(d, n)
            files[p] = os.readlink(p) if os.path.islink(p) else open(p, "rb").read()
    index = folder.path / ".git" / "index"
    refs = [r for r in folder.git("for-each-ref").splitlines() if "refs/save-a-copy/" not in r]
    return files, index.read_bytes() if index.exists() else b"", folder.git("rev-parse", "HEAD", may_fail=True), refs


def test_nothing_to_lose_means_silence_and_no_copy(repo):
    for command in ("git checkout -- .", "git reset --hard side", "git stash -u", "git clean -fdx", "git checkout -f side"):
        assert repo.hook(command) == ("", False)
    assert repo.refs() == []


def test_edits_are_copied_and_nothing_else_changes(repo):
    repo.write("a.txt", "edited\n")
    (repo.path / "b.txt").unlink()
    before = everything(repo)
    said, asks = repo.hook("git checkout -- a.txt")
    assert not asks
    ref, = repo.refs()
    assert ref in said and "2 changed files" in said and "git checkout" in said
    assert repo.holds(ref) == {"a.txt": "M", "b.txt": "D"}
    assert repo.saved(ref, "a.txt") == "edited"
    assert everything(repo) == before


def test_without_a_name_an_email_or_a_key(repo):
    for k, v in (("user.useConfigOnly", "true"), ("commit.gpgSign", "true"), ("gpg.program", "false")):
        repo.git("config", k, v)
    repo.write("a.txt", "edited\n")
    said, asks = repo.hook("git reset --hard")
    assert not asks and len(repo.refs()) == 1


def test_what_was_staged_is_kept_apart(repo):
    repo.write("a.txt", "staged\n")
    repo.git("add", "a.txt")
    repo.write("a.txt", "on disk\n")
    repo.hook("git reset --hard")
    ref, = repo.refs()
    assert repo.saved(ref, "a.txt") == "on disk"
    assert repo.saved(ref + "^2", "a.txt") == "staged"


def test_only_the_index_is_lost_so_only_that_case_is_copied(repo):
    repo.write("a.txt", "edited\n")
    assert repo.hook("git reset") == ("", False)        # not staged: the file on disk stays
    repo.git("add", "a.txt")
    assert repo.hook("git restore --staged a.txt") == ("", False)   # staged, and the same on disk
    repo.write("a.txt", "newer\n")
    repo.hook("git restore --staged a.txt")
    assert repo.saved(repo.refs()[0] + "^2", "a.txt") == "edited"


def test_during_a_merge_conflict(repo):
    repo.write("a.txt", "main\n")
    repo.git("commit", "-qam", "main")
    repo.git("merge", "side", may_fail=True)
    assert "UU a.txt" in repo.git("status", "--short")
    assert "needs merge" in repo.git("stash", "create", may_fail=True)  # why it is not made that way
    repo.write("a.txt", "half resolved\n")
    before = everything(repo)
    said, asks = repo.hook("git merge --abort")
    assert not asks and everything(repo) == before
    ref, = repo.refs()
    assert repo.saved(ref, "a.txt") == "half resolved"
    assert repo.saved(ref + "^2", "a.txt") == "main"
    assert "conflict" in repo.git("log", "-1", "--format=%B", ref)


def test_new_files_are_copied_when_the_command_can_reach_them(repo):
    repo.write("new.txt", "new\n")
    assert repo.hook("git checkout -- .") == ("", False)
    assert repo.hook("git stash") == ("", False)
    said, asks = repo.hook("git clean -fd")
    assert "1 new file" in said and not asks
    assert repo.holds(repo.refs()[0]) == {"new.txt": "A"}
    repo.write("a.txt", "edited\n")
    repo.hook("git reset --hard side")
    repo.hook("git reset --hard")
    assert sorted(len(repo.holds(r)) for r in repo.refs()) == [1, 1, 2]     # new, edited, both


def test_new_files_in_the_way_of_a_tracked_one_are_copied_too(repo):
    """git deletes a folder that stands where a tracked file belongs, with all in it."""
    (repo.path / "a.txt").unlink()
    repo.write("a.txt/precious", "x\n")
    repo.write("other", "not in the way\n")
    repo.hook("git checkout -- a.txt")
    ref, = repo.refs()
    assert repo.saved(ref, "a.txt/precious") == "x" and "other" not in repo.holds(ref)
    repo.git("checkout", "--", "a.txt")
    assert (repo.path / "a.txt").is_file()              # so it really was at risk
    shutil.rmtree(str(repo.path / "d"))
    repo.write("d", "a file where a folder was\n")
    repo.hook("git checkout -- .")
    assert any(repo.holds(r).get("d") == "A" for r in repo.refs())


def test_ignored_files_are_never_copied_and_are_asked_about(repo):
    secret = "TOKEN=do-not-store\n"
    repo.write(".env", secret)
    repo.write("out/x", "x")
    repo.write("node_modules/m/x.js", "x")
    said, asks = repo.hook("git clean -fdx")
    assert asks and "NOT SAVED" in said and ".env" in said and "out/" in said
    assert "node_modules" not in said                   # a tool makes it again
    oid = repo.git("hash-object", "--stdin", input=secret.encode())
    assert repo.git("cat-file", "-t", oid, may_fail=True) == ""
    assert repo.refs() == []
    assert repo.hook("git clean -fd") == ("", False)
    assert repo.hook("git clean -fdx -e .env -e out") == ("", False)
    assert "out/" not in repo.hook("git clean -fx")[0]  # without -d folders stay
    assert repo.hook("git clean -fdx d") == ("", False)


def test_removing_a_worktree(repo, tmp_path):
    other = Folder(tmp_path / "other tree")
    repo.git("worktree", "add", "-q", str(other.path), "side")
    assert repo.hook("git worktree remove '../other tree'") == ("", False)
    other.write("a.txt", "edited\n")
    other.write("new.txt", "new\n")
    said, asks = repo.hook("git worktree remove --force '../other tree'")
    assert not asks and "1 changed file and 1 new file" in said
    ref, = repo.refs()
    assert ref.startswith("refs/save-a-copy/worktree-other-tree/")     # it names the worktree
    repo.git("worktree", "remove", "--force", str(other.path))
    line = said.split("newer edits: ")[1]
    p = subprocess.run(["sh", "-c", line], cwd="/", stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    assert p.returncode == 0, p.stdout
    assert other.read("a.txt") == "edited\n" and other.read("new.txt") == "new\n"
    other.write(".env", "x")                            # deleted without --force, and without a word
    said, asks = repo.hook("git worktree remove 'other tree'")
    assert asks and ".env" in said


def test_two_worktrees_and_two_names_that_look_alike(repo, tmp_path):
    names = []
    for path in ("x/a b", "y/a-b", "z/main-folder"):
        repo.git("worktree", "add", "-q", "--detach", str(tmp_path / path))
        w = Folder(tmp_path / path)
        w.write("a.txt", path)
        ref = w.hook("git reset --hard")[0]
        names.append([r for r in w.refs() if r in ref][0].split("/")[2])
    repo.write("a.txt", "main")
    repo.hook("git reset --hard")
    assert len(set(names)) == 3 and "main-folder" not in names and len(repo.refs("/main-folder")) == 1


def test_before_the_first_commit(tmp_path):
    r = Folder(tmp_path)
    r.git("init", "-q")
    r.write("staged", "one\n")
    r.git("add", "staged")
    r.write("staged", "two\n")
    r.write("new", "new\n")
    said, asks = r.hook("git clean -fd; git rm -f staged")
    ref, = r.refs()
    assert not asks and r.holds(ref) == {"staged": "A", "new": "A"} and r.saved(ref + "^2", "staged") == "one"
    r.hook("git clean -fd; git rm -f staged")
    assert r.refs() == [ref]


@pytest.fixture
def parent(repo, tmp_path):
    p = Folder(tmp_path / "parent")
    p.path.mkdir()
    p.git("init", "-q")
    p.git("-c", "protocol.file.allow=always", "submodule", "add", "-q", str(repo.path), "sub")
    p.git("commit", "-qm", "sub")
    return p


def test_submodules(parent):
    sub = Folder(parent.path / "sub")
    sub.write("a.txt", "edited\n")
    assert parent.hook("git reset --hard") == ("", False)           # this leaves it alone
    said, _ = parent.hook("git -C sub reset --hard")
    assert sub.saved(sub.refs()[0], "a.txt") == "edited" and parent.refs() == []
    for n, command in enumerate(("git submodule foreach 'git checkout .'", "git submodule update --force",
                                 "git reset --hard --recurse-submodules")):
        sub.write("a.txt", command)
        parent.hook(command)
        assert command in [sub.saved(r, "a.txt") for r in sub.refs()]
    parent.git("config", "submodule.recurse", "true")
    sub.write("a.txt", "by config")
    parent.hook("git checkout -f")
    assert "by config" in [sub.saved(r, "a.txt") for r in sub.refs()]


def test_sparse_checkout_does_not_look_like_deleted_files(repo):
    repo.git("update-index", "--refresh")               # git only takes away files it knows are unchanged
    repo.git("sparse-checkout", "set", "--cone", "--sparse-index", "nothing-here")
    assert not (repo.path / "d").exists()
    repo.write("a.txt", "edited\n")
    repo.hook("git reset --hard")
    ref, = repo.refs()
    assert repo.holds(ref) == {"a.txt": "M"} and repo.saved(ref, "d/c.txt") == "one"


def test_edits_that_git_status_does_not_show(repo):
    repo.git("update-index", "--assume-unchanged", "a.txt")
    repo.git("update-index", "--skip-worktree", "b.txt")
    assert repo.hook("git reset --hard") == ("", False)
    repo.write("a.txt", "edited\n")
    repo.write("b.txt", "edited too\n")
    assert repo.git("status", "--short") == ""
    repo.hook("git reset --hard")
    assert repo.holds(repo.refs()[0]) == {"a.txt": "M", "b.txt": "M"}


def test_odd_names_links_and_modes(repo, tmp_path):
    odd = ["with space", "new\nline", "quo\"te", "back\\slash", "é", "-f", "tab\t"]
    for n in odd:
        repo.write(n, n)
    (tmp_path / "outside").write_text("not ours\n")
    os.symlink(str(tmp_path / "outside"), str(repo.path / "link"))
    repo.write("run.sh", "#!/bin/sh\n", 0o755)
    os.chmod(str(repo.path / "b.txt"), 0o755)
    said, asks = repo.hook("git stash -u")
    assert not asks
    ref, = repo.refs()
    rows = repo.git("ls-tree", "-r", "-z", ref).split("\0")
    modes = {r.split("\t", 1)[1]: r.split()[0] for r in rows if r}
    assert set(odd) <= set(modes)
    assert repo.saved(ref, "new\nline") == "new\nline"
    assert modes["link"] == "120000" and repo.saved(ref, "link") == str(tmp_path / "outside")
    assert modes["run.sh"] == modes["b.txt"] == "100755"


@pytest.mark.skipif(root, reason="root can write anywhere")
def test_a_repository_that_cannot_be_written(repo):
    repo.write("a.txt", "edited\n")
    objects = repo.path / ".git" / "objects"
    places = [objects] + [p for p in objects.iterdir() if p.is_dir()]
    for p in places:
        p.chmod(0o555)
    try:
        said, asks = repo.hook("git reset --hard")
    finally:
        for p in places:
            p.chmod(0o755)
    assert asks and "NOT SAVED" in said and "were copied" not in said and "restore" not in said
    assert repo.refs() == []


@pytest.mark.skipif(root, reason="root can read anything")
def test_a_file_that_cannot_be_read(repo):
    repo.write("a.txt", "edited\n").chmod(0)
    repo.write("b.txt", "edited\n")
    said, asks = repo.hook("git reset --hard")
    assert asks and "NOT SAVED" in said and "a.txt" in said and "1 changed file)" in said
    assert repo.holds(repo.refs()[0]) == {"b.txt": "M"}


def test_a_reference_that_was_not_written_is_never_named(repo):
    repo.write("a.txt", "edited\n")
    repo.write(".git/refs/save-a-copy", "in the way")           # so that no ref can be made there
    said, asks = repo.hook("git reset --hard")
    assert asks and "NOT SAVED" in said and "restore" not in said


def test_a_leftover_lock_does_not_stop_the_copy(repo):
    repo.write("a.txt", "edited\n")
    repo.write(".git/index.lock", "")
    said, asks = repo.hook("git reset --hard")
    assert not asks and len(repo.refs()) == 1 and (repo.path / ".git/index.lock").exists()


def test_two_sessions_at_once(repo):
    repo.write("a.txt", "edited\n")
    ps = [subprocess.Popen([sys.executable, str(HOOK / "save_a_copy.py")], stdin=subprocess.PIPE,
                           stdout=subprocess.PIPE) for _ in range(4)]
    for p in ps:
        p.stdin.write(payload("git reset --hard", repo.path))
        p.stdin.close()
    outs = [p.stdout.read().decode() for p in ps]
    for p in ps:
        p.stdout.close()
        assert p.wait() == 0
    for out in outs:                    # each names a copy that exists and holds the edit
        ref, = [r for r in repo.refs() if r in out]
        assert repo.saved(ref, "a.txt") == "edited" and "NOT SAVED" not in out


def marker(tmp_path, name="ran"):
    """A program that leaves a mark, and the mark."""
    ran = tmp_path / name
    p = tmp_path / (name + ".sh")
    p.write_text("#!/bin/sh\necho x >> '%s'\nexec cat\n" % ran)
    p.chmod(0o755)
    return str(p), ran


def test_no_program_named_by_the_repository_runs(repo, tmp_path):
    prog, ran = marker(tmp_path)
    for hook in ("reference-transaction", "post-index-change", "pre-commit", "post-commit", "commit-msg"):
        repo.write(".git/hooks/" + hook, "#!/bin/sh\necho x >> '%s'\n" % ran, 0o755)
    for k, v in (("core.fsmonitor", prog), ("filter.x=y.clean", prog), ("filter.x=y.process", prog),
                 ("filter.x=y.required", "true"), ("diff.external", prog), ("diff.x.textconv", prog),
                 ("gpg.program", prog), ("commit.gpgSign", "true"), ("hook.sly.command", prog),
                 ("hook.sly.event", "reference-transaction"), ("core.logAllRefUpdates", "always")):
        repo.git("config", k, v)
    repo.write(".git/info/attributes", "*.txt filter=x=y diff=x\n")
    repo.write("a.txt", "edited\n")
    repo.write("new.txt", "new\n")
    said, asks = repo.hook("git stash -u")
    assert not asks and len(repo.refs()) == 1
    assert not ran.exists(), ran.read_text()
    assert repo.saved(repo.refs()[0], "a.txt") == "edited"


def test_the_bytes_on_disk_are_kept_not_what_a_filter_makes_of_them(repo):
    repo.write(".git/info/attributes", "a.txt filter=lfs\nb.txt text eol=crlf\n")
    repo.git("config", "filter.lfs.clean", "echo pointer")
    repo.write("a.txt", "large\n")
    repo.write("b.txt", "one\r\ntwo\r\n")
    repo.hook("git reset --hard")
    ref, = repo.refs()
    assert repo.saved(ref, "a.txt") == "large"
    assert repo.git("cat-file", "-s", ref + ":b.txt") == "10"


def test_a_file_that_a_filter_encrypts_is_not_stored_as_plain_text(repo):
    repo.git("config", "filter.git-crypt.clean", "cat")
    repo.write(".git/info/attributes", "a.txt filter=git-crypt\n")
    repo.write("a.txt", "plain secret\n")
    repo.write("b.txt", "edited\n")
    said, asks = repo.hook("git reset --hard")
    assert asks and "NOT SAVED" in said and "a.txt" in said and "git-crypt" in said
    assert repo.holds(repo.refs()[0]) == {"b.txt": "M"}
    oid = repo.git("hash-object", "--stdin", input=b"plain secret\n")
    assert repo.git("cat-file", "-t", oid, may_fail=True) == ""


def test_the_same_edits_again_make_no_second_copy(repo):
    repo.write("a.txt", "edited\n")
    first = repo.hook("git reset --hard")[0]
    again = repo.hook("git stash")[0]
    ref, = repo.refs()
    assert ref in first and ref in again and "earlier copy" in again and "earlier copy" not in first
    repo.git("add", "a.txt")                        # the same file, but staged now
    repo.hook("git reset --hard")
    assert len(repo.refs()) == 2
    repo.git("reset", "-q")                         # and back: neither is made a second time
    repo.hook("git reset --hard")
    assert len(repo.refs()) == 2
    # one that is older than a day would be deleted sooner than the message suggests
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(time.time() - 90000))
    for ref in repo.refs():                         # the same copies, under names from yesterday
        repo.git("update-ref", ref.replace(ref.split("/")[3][:16], stamp), ref)
        repo.git("update-ref", "-d", ref)
    said = repo.hook("git reset --hard")[0]
    assert "earlier copy" not in said and len(repo.refs()) == 3


def old_copy(repo, days, folder="main-folder", email=sac.WHO, name_days=None, tail=None):
    """A copy as this hook would have left it `days` ago."""
    when = int(time.time() - days * 86400)
    env = {"GIT_AUTHOR_EMAIL": email, "GIT_AUTHOR_DATE": "%d +0000" % when, "GIT_COMMITTER_DATE": "%d +0000" % when}
    oid = repo.git("commit-tree", "-m", "old %s %s" % (folder, days), "HEAD^{tree}", env=env)
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(time.time() - (days if name_days is None else name_days) * 86400))
    ref = "refs/save-a-copy/%s/%s" % (folder, tail or stamp + "-" + oid[:10])
    repo.git("update-ref", ref, oid)
    return ref


def test_old_copies_go_and_only_those(repo):
    gone = [old_copy(repo, 15), old_copy(repo, 40), old_copy(repo, 30, "worktree-x")]
    stay = [old_copy(repo, 13), old_copy(repo, 1),
            old_copy(repo, 16, "worktree-x"),                       # the newest of its worktree
            old_copy(repo, 400, "worktree-removed"),
            old_copy(repo, 40, email="somebody@invalid"),           # not made by this hook
            old_copy(repo, 40, tail="my-own-name"),
            old_copy(repo, 40, tail="20269999T999999Z-0123456789"),  # a date that is none
            old_copy(repo, 2, name_days=40), old_copy(repo, 40, name_days=2),   # the two dates disagree
            old_copy(repo, -30, "worktree-x")]                      # from a clock that was wrong
    repo.git("update-ref", "refs/save-a-copy-not/x", "HEAD")
    repo.write("a.txt", "edited\n")
    repo.hook("git reset --hard")
    left = repo.refs()
    assert set(stay) <= set(left) and not set(gone) & set(left) and len(left) == len(stay) + 1
    assert repo.git("rev-parse", "refs/save-a-copy-not/x")


def test_the_size_limit(repo, monkeypatch):
    monkeypatch.setattr(sac, "MAX_BYTES", 3000)
    repo.write("big.bin", b"x" * 4000)
    repo.write("a.txt", "edited\n")
    repo.write("small", "new\n")
    said, asks = repo.hook("git checkout -- .")
    assert not asks                                     # this command does not reach new files
    said, asks = repo.hook("git clean -fd")
    assert asks and "NOT SAVED" in said and "big.bin (4 KB, over the limit" in said
    assert repo.holds([r for r in repo.refs() if r in said][0]) == {"a.txt": "M", "small": "A"}
    repo.write("b.txt", b"y" * 5000)
    said, asks = repo.hook("git checkout -- .")
    assert asks and "b.txt" in said and "big.bin" not in said


def test_large_new_files_cannot_push_out_an_edit(repo, monkeypatch):
    monkeypatch.setattr(sac, "MAX_BYTES", 3000)
    repo.write("a.txt", b"e" * 2500)
    repo.write("new", b"n" * 1000)
    said, asks = repo.hook("git stash -u")
    assert asks and "new (" in said and repo.holds(repo.refs()[0]) == {"a.txt": "M"}


def test_no_time_left(repo, monkeypatch):
    repo.write("a.txt", "edited\n")
    monkeypatch.setattr(sac, "SECONDS", 0)
    said, asks = repo.hook("git reset --hard")
    assert asks and "NOT SAVED" in said and "no time" in said and repo.refs() == []


def test_a_git_that_hangs_is_stopped(repo, monkeypatch):
    started = []
    real = subprocess.Popen
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: started.append(real(*a, **k)) or started[-1])
    os.mkfifo(str(repo.path / "pipe"))                  # nobody writes to it, so git waits for ever
    r = sac.Repo(str(repo.path), until=time.monotonic() + 0.3)
    with pytest.raises(sac.OutOfTime):
        r.git("hash-object", "pipe")
    assert started[0].poll() is not None


def test_listing_new_files_took_too_long(repo, monkeypatch):
    repo.write("a.txt", "edited\n")
    repo.write("new", "new\n")
    real = sac.Repo.git

    def slow(self, *args, **kw):
        if "--untracked-files=all" in args:
            raise sac.OutOfTime()
        return real(self, *args, **kw)
    monkeypatch.setattr(sac.Repo, "git", slow)
    said, asks = repo.hook("git checkout -- .")
    assert not asks and "1 changed file" in said
    said, asks = repo.hook("git clean -fd")
    assert asks and "listing them took too long" in said


def test_a_repository_inside(repo):
    inner = Folder(repo.path / "clone")
    inner.path.mkdir()
    inner.git("init", "-q")
    inner.write("x", "x")
    assert repo.hook("git clean -fd") == ("", False)    # one -f leaves it
    said, asks = repo.hook("git clean -ffd")
    assert asks and "clone/" in said and "repository of its own" in said


def test_a_folder_outside_git_and_a_bare_one(repo, tmp_path):
    (tmp_path / "plain").mkdir()
    assert repo.hook("git reset --hard", tmp_path / "plain") == ("", False)
    assert repo.hook("git reset --hard", repo.path / ".git") == ("", False)


def test_a_folder_in_a_subfolder_and_one_copy_for_two_commands(repo):
    repo.write("a.txt", "edited\n")
    said, _ = repo.hook("cd d && git checkout -- . && cd .. && git stash")
    assert len(repo.refs()) == 1 and said.count("were copied") == 1 and "git checkout and git stash" in said


def test_too_many_folders(repo, tmp_path, monkeypatch):
    monkeypatch.setattr(sac, "MAX_FOLDERS", 1)
    shutil.copytree(str(repo.path), str(tmp_path / "second"))
    said, asks = repo.hook("git reset --hard; git -C ../second reset --hard")
    assert asks and "second" in said


def test_a_folder_the_text_does_not_tell(repo):
    said, asks = repo.hook("cd $SOMEWHERE_ELSE && git reset --hard")
    assert not asks and "$SOMEWHERE_ELSE" in said and "Nothing was copied there" in said


def test_the_command_itself_is_not_stored(repo):
    """It can hold a password; the kind of command is enough."""
    repo.write("a.txt", "edited\n")
    said, _ = repo.hook("TOKEN=hunter2 git reset --hard  # hunter2")
    assert "hunter2" not in repo.git("log", "--format=%B", repo.refs()[0]) + said


def test_what_is_there_already_is_not_touched_by_a_second_index(repo):
    """GIT_INDEX_FILE in the command means another index, which must stay as it is too."""
    shutil.copy(str(repo.path / ".git/index"), str(repo.path / ".git/other"))
    repo.write("a.txt", "edited\n")
    repo.git("add", "a.txt", env={"GIT_INDEX_FILE": ".git/other"})
    before = (repo.path / ".git/other").read_bytes()
    repo.write("a.txt", "newer\n")
    repo.hook("GIT_INDEX_FILE=.git/other git read-tree HEAD")
    assert repo.saved(repo.refs()[0] + "^2", "a.txt") == "edited"
    assert (repo.path / ".git/other").read_bytes() == before


def test_nothing_is_left_in_the_temporary_folder(repo, tmp_path, monkeypatch):
    import tempfile
    (tmp_path / "tmp").mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "tmp"))
    repo.write("a.txt", "edited\n")
    repo.hook("git reset --hard")
    assert len(repo.refs()) == 1 and os.listdir(str(tmp_path / "tmp")) == []


def test_sha256_repositories(tmp_path):
    r = Folder(tmp_path)
    r.git("init", "-q", "--object-format=sha256")
    r.write("a", "one\n")
    r.write("b", "one\n")
    r.git("add", ".")
    r.git("commit", "-qm", "x")
    r.write("a", "two\n")
    (r.path / "b").unlink()
    said, asks = r.hook("git reset --hard")
    assert not asks and r.holds(r.refs()[0]) == {"a": "M", "b": "D"}


def contents(repo):
    """{git's id of the content: where}, for every file on disk and everything in the index."""
    found = {}
    for d, dirs, names in os.walk(str(repo.path)):
        dirs[:] = [x for x in dirs if x != ".git"]
        for n in names:
            data = open(os.path.join(d, n), "rb").read()
            found[hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()] = n
    for row in repo.git("ls-files", "-s").splitlines():
        found.setdefault(row.split()[1], "staged " + row.split("\t")[1])
    return found


@pytest.mark.parametrize("command", [
    "git checkout -- .", "git checkout .", "git checkout HEAD -- .", "git checkout side -- .", "git checkout -f",
    "git checkout -f side", "git checkout side extra.txt", "git switch -f side", "git switch --discard-changes side",
    "git restore .", "git restore --staged .", "git restore -SW .", "git restore -s side -W .", "git restore -s side extra.txt",
    "git reset", "git reset --hard", "git reset --hard side", "git reset --merge", "git reset side",
    "git stash", "git stash -u", "git stash -a", "git stash -k", "git stash push -- a.txt",
    "git clean -fd", "git clean -fdx", "git clean -fdX", "git clean -f d", "git rm -rf .", "git rm -f --cached a.txt",
    "git mv -f new.txt a.txt", "git mv -f b.txt a.txt", "git read-tree HEAD", "git read-tree -u --reset side",
    "git checkout-index -f -a", "git checkout -m side", "git checkout side", "git switch side", "git reset --keep side",
    "git diff > ../p; git apply -R ../p", "git diff --name-only | xargs git checkout --", "git checkout -p < /dev/null",
    "find . -name a.txt -exec git checkout -- {} \\;", "cd d && git checkout -- ..", "git stash; git stash pop",
])
def test_whatever_a_command_really_wipes_is_in_a_copy_or_asked_about(repo, command):
    """The command is run for real in an untidy folder. What is gone afterwards must be
    reachable from a reference (a copy, or git's own stash), or the hook must have asked."""
    repo.write("a.txt", "a staged\n")
    repo.git("add", "a.txt")
    repo.write("a.txt", "a on disk\n")
    repo.write("b.txt", "b on disk\n")
    (repo.path / "d/c.txt").unlink()
    repo.write("d/c.txt/deep", "a new folder where a file was\n")
    repo.write("d/other", "new in d\n")
    repo.write("new.txt", "new\n")
    repo.write("extra.txt", "new here, tracked on side\n")
    repo.write("added.txt", "added\n")
    repo.git("add", "added.txt")
    repo.write("added.txt", "added, then edited\n")
    repo.write(".env", "ignored\n")
    before = contents(repo)
    said, asks = repo.hook(command)
    assert contents(repo) == before
    subprocess.run(["sh", "-c", command], cwd=str(repo.path), env=dict(os.environ, **ME), stdin=subprocess.DEVNULL,
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    kept = {x.split()[0] for x in repo.git("rev-list", "--all", "--objects").splitlines()}
    lost = {before[oid] for oid in set(before) - set(contents(repo)) - kept}
    assert not lost or (asks and lost == {".env"}), (command, lost, said)
