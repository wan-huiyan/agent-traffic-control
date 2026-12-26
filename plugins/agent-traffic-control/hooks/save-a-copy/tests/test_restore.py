"""Bringing a copy back: one file or all, and never over something that is not committed."""
import os
import shutil

import pytest

import save_a_copy as sac
from conftest import Folder


@pytest.fixture
def wiped(repo):
    """Edits copied and then wiped. a.txt was partly staged, b.txt edited, new.txt new."""
    repo.write("a.txt", "staged\n")
    repo.git("add", "a.txt")
    repo.write("a.txt", "on disk\n")
    repo.write("b.txt", b"no newline, \xff\xfe bytes", 0o755)
    repo.write("new.txt", "new\n")
    repo.hook("git reset --hard; git clean -fd")
    repo.ref, = repo.refs()
    repo.git("reset", "-q", "--hard")
    repo.git("clean", "-qfd")
    assert repo.git("status", "--short") == ""
    return repo


def test_everything_comes_back_with_what_was_staged(wiped):
    rc, said = wiped.restore(wiped.ref)
    assert rc == 0 and "put back 3 files" in said and "KEPT" not in said
    assert wiped.read("a.txt") == "on disk\n" and wiped.git("show", ":a.txt") == "staged"
    assert (wiped.path / "b.txt").read_bytes() == b"no newline, \xff\xfe bytes"
    assert os.access(str(wiped.path / "b.txt"), os.X_OK)
    assert wiped.git("status", "--short").splitlines() == ["MM a.txt", " M b.txt", "?? new.txt"]


def test_only_the_named_file_comes_back(wiped):
    rc, said = wiped.restore(wiped.ref, "b.txt")
    assert rc == 0 and wiped.git("status", "--short") == " M b.txt"
    rc, said = wiped.restore(wiped.ref, "nothing.txt")
    assert rc != 0 and "not in this copy" in said and "a.txt" in said


def test_names_may_be_folders_or_seen_from_a_subfolder(repo):
    repo.write("d/c.txt", "edited\n")
    repo.write("a.txt", "edited\n")
    repo.hook("git reset --hard")
    repo.git("reset", "-q", "--hard")
    repo.restore(repo.refs()[0], "c.txt", cwd=repo.path / "d")
    assert repo.git("status", "--short") == " M d/c.txt"
    repo.git("reset", "-q", "--hard")
    repo.restore(repo.refs()[0], "d")
    assert repo.git("status", "--short") == " M d/c.txt"


def test_newer_edits_stay_and_are_named(wiped):
    wiped.write("a.txt", "newer\n")
    wiped.write("new.txt", "a newer new file\n")
    wiped.write("b.txt", "newer and staged\n")
    wiped.git("add", "b.txt")
    rc, said = wiped.restore(wiped.ref)
    assert rc == 1 and said.count("KEPT") == 3 and "put back 0 files" in said and "--to" in said
    assert wiped.read("a.txt") == "newer\n" and wiped.read("new.txt") == "a newer new file\n"
    assert wiped.read("b.txt") == wiped.git("show", ":b.txt") + "\n" == "newer and staged\n"
    assert wiped.git("show", ":a.txt") == "one"         # nor is anything staged under them


def test_an_edit_that_git_status_does_not_show_stays(wiped):
    wiped.git("update-index", "--assume-unchanged", "a.txt")
    wiped.write("a.txt", "hidden edit\n")
    rc, said = wiped.restore(wiped.ref, "a.txt")
    assert rc == 1 and wiped.read("a.txt") == "hidden edit\n"


def test_an_ignored_file_in_the_place_stays(wiped):
    wiped.write(".git/info/exclude", "new.txt\n")
    wiped.write("new.txt", "ignored now\n")
    rc, said = wiped.restore(wiped.ref, "new.txt")
    assert rc == 1 and wiped.read("new.txt") == "ignored now\n"


def test_a_file_committed_since_is_not_turned_back(wiped):
    """Writing the old version over it would undo somebody's landed work."""
    wiped.write("a.txt", "landed\n")
    wiped.git("commit", "-qam", "landed")
    rc, said = wiped.restore(wiped.ref)
    assert rc == 1 and "a.txt (the committed file has changed since the copy)" in said
    assert wiped.read("a.txt") == "landed\n" and wiped.git("show", ":a.txt") == "landed"
    assert "2 files: b.txt, new.txt" in said


def test_a_staged_part_alone_does_not_undo_a_newer_commit(repo):
    repo.write("a.txt", "staged\n")
    repo.git("add", "a.txt")
    repo.write("a.txt", "one\n")                         # on disk it is as committed
    repo.hook("git reset --hard")
    repo.git("reset", "-q", "--hard")
    repo.write("a.txt", "landed\n")
    repo.git("commit", "-qam", "landed")
    rc, said = repo.restore(repo.refs()[0])
    assert rc == 1 and "its staged part" in said and repo.git("status", "--short") == ""


def test_after_checkout_of_a_partly_staged_file(repo):
    """git puts the staged version on disk. That is in the copy too, so it may be replaced."""
    repo.write("a.txt", "staged\n")
    repo.git("add", "a.txt")
    repo.write("a.txt", "on disk\n")
    repo.hook("git checkout -- a.txt")
    repo.git("checkout", "--", "a.txt")
    assert repo.read("a.txt") == "staged\n"
    rc, said = repo.restore(repo.refs()[0])
    assert rc == 0 and repo.read("a.txt") == "on disk\n" and repo.git("show", ":a.txt") == "staged"


def test_a_half_resolved_conflict(repo):
    repo.write("a.txt", "main\n")
    repo.git("commit", "-qam", "main")
    repo.git("merge", "side", may_fail=True)
    repo.write("a.txt", "half resolved\n")
    repo.hook("git checkout --ours a.txt")
    repo.git("checkout", "--ours", "a.txt")
    rc, said = repo.restore(repo.refs()[0])
    assert rc == 0 and repo.read("a.txt") == "half resolved\n"
    assert repo.git("status", "--short").startswith("UU a.txt")     # the conflict is as it was
    repo.git("merge", "--abort")
    rc, said = repo.restore(repo.refs()[0])
    assert rc == 0 and repo.read("a.txt") == "half resolved\n"


def test_twice_changes_nothing_the_second_time(wiped):
    wiped.restore(wiped.ref)
    rc, said = wiped.restore(wiped.ref)
    assert rc == 0 and "put back 0 files" in said and "already as they were saved: a.txt, b.txt, new.txt" in said


def test_a_file_deleted_in_the_copy_is_left_alone(repo):
    (repo.path / "a.txt").unlink()
    repo.hook("git checkout -- .")
    repo.git("checkout", "--", ".")
    rc, said = repo.restore(repo.refs()[0])
    assert rc == 0 and repo.read("a.txt") == "one\n" and "left alone: a.txt" in said


def test_into_another_folder(wiped, tmp_path):
    wiped.write("a.txt", "newer\n")
    to = tmp_path / "saved"
    rc, said = wiped.restore(wiped.ref, "--to", str(to))
    assert rc == 0 and (to / "files/a.txt").read_text() == "on disk\n"
    assert (to / "staged/a.txt").read_text() == "staged\n" and (to / "files/new.txt").exists()
    assert wiped.read("a.txt") == "newer\n" and not (wiped.path / "new.txt").exists()
    (to / "files/a.txt").write_text("mine\n")
    rc, said = wiped.restore(wiped.ref, "--to", str(to))
    assert rc != 0 and "already holds something" in said and (to / "files/a.txt").read_text() == "mine\n"


def test_it_does_not_write_through_a_link(repo, tmp_path):
    (tmp_path / "elsewhere").mkdir()
    repo.write("d/c.txt", "edited\n")
    repo.hook("git reset --hard")
    shutil.rmtree(str(repo.path / "d"))
    os.symlink(str(tmp_path / "elsewhere"), str(repo.path / "d"))
    rc, said = repo.restore(repo.refs()[0])
    assert rc == 1 and "d is in the way" in said and os.listdir(str(tmp_path / "elsewhere")) == []


def test_links_come_back_as_links(repo):
    os.symlink("a.txt", str(repo.path / "link"))
    repo.hook("git clean -f")
    os.unlink(str(repo.path / "link"))
    rc, said = repo.restore(repo.refs()[0])
    assert rc == 0 and os.readlink(str(repo.path / "link")) == "a.txt"


def test_something_that_appears_while_it_writes_is_not_replaced(tmp_path, monkeypatch):
    full = os.fsencode(str(tmp_path / "f"))
    real = os.link

    def late(src, dst, **kw):
        (tmp_path / "f").write_text("just made by somebody else\n")
        return real(src, dst, **kw)
    monkeypatch.setattr(os, "link", late)
    with pytest.raises(OSError):
        sac._write(full, "100644", b"old\n")
    assert (tmp_path / "f").read_text() == "just made by somebody else\n" and len(os.listdir(str(tmp_path))) == 1


def test_a_disk_without_hard_links(tmp_path, monkeypatch):
    def none(*a, **k):
        raise OSError(45, "Operation not supported")
    monkeypatch.setattr(os, "link", none)
    sac._write(os.fsencode(str(tmp_path / "new/f")), "100755", b"x")
    assert (tmp_path / "new/f").read_bytes() == b"x" and os.listdir(str(tmp_path / "new")) == ["f"]


def test_only_this_hooks_copies(repo):
    repo.git("merge", "-q", "--no-ff", "-m", "two parents, like a copy", "side")
    for ref in ("main", "HEAD"):
        rc, said = repo.restore(ref)
        assert rc != 0 and "not one of this hook's copies" in said
    rc, said = repo.restore("refs/save-a-copy/main-folder/none")
    assert rc != 0 and "there is no copy" in said and "Traceback" not in said


def test_a_forged_copy_cannot_write_into_dot_git(repo):
    """Such a tree cannot come from the hook; a fetched reference could hold one."""
    blob = repo.git("hash-object", "-w", "--stdin", input=b"#!/bin/sh\n")
    inner = repo.git("mktree", input=("100755 blob %s\tpre-commit\n" % blob).encode())
    outer = repo.git("mktree", input=("040000 tree %s\t.GIT\n" % inner).encode())
    c1 = repo.git("commit-tree", "-p", "HEAD", "-m", "x", "HEAD^{tree}")
    c2 = repo.git("commit-tree", "-p", "HEAD", "-p", c1, "-m", "x", outer)
    repo.git("update-ref", "refs/save-a-copy/main-folder/x", c2)
    rc, said = repo.restore("refs/save-a-copy/main-folder/x")
    assert rc == 1 and "not a safe path" in said and not (repo.path / ".git/pre-commit").exists()


def test_before_the_first_commit(tmp_path):
    r = Folder(tmp_path)
    r.git("init", "-q")
    r.write("one", "staged\n")
    r.git("add", "one")
    r.write("one", "on disk\n")
    r.hook("git rm -f one")
    r.git("rm", "-qf", "one")
    rc, said = r.restore(r.refs()[0])
    assert rc == 0 and r.read("one") == "on disk\n" and r.git("show", ":one") == "staged"


def test_a_locked_index_is_said_and_the_files_still_come_back(wiped):
    wiped.write(".git/index.lock", "")
    rc, said = wiped.restore(wiped.ref)
    assert rc == 1 and "its staged part" in said and wiped.read("a.txt") == "on disk\n"
