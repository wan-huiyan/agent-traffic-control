"""Which git commands can wipe edits, and in which folder. Text only: no git runs here."""
import os

import pytest

import save_a_copy as sac


@pytest.fixture
def at(tmp_path):
    root = os.path.realpath(str(tmp_path))
    for d in ("wt", "a b", "wt/in"):
        os.makedirs(os.path.join(root, d))
    for f in ("f.txt", "wt/f.txt"):
        open(os.path.join(root, f), "w").close()

    def read(command):
        r = sac.Reader(root)
        r.read_all(command)
        read.unknown = r.unknown
        return [(os.path.relpath(t.folder, root), t.risk) for t in r.targets]
    return read


# each harmless form stands beside a form of the same command that is not
@pytest.mark.parametrize("command, risk", [
    ("git checkout main", ""), ("git checkout f.txt", "t"), ("git checkout -- main", "t"),
    ("git checkout -b new", ""), ("git checkout -fb new", "t"), ("git checkout -qf main", "tn"),
    ("git checkout HEAD -- f.txt", "t"), ("git checkout main -- f.txt", "tn"), ("git checkout f.txt g.txt", "t"),
    ("git checkout .", "t"), ("git checkout '*.py'", "t"), ("git checkout --theirs f.txt", "t"),
    ("git checkout --force", "t"), ("git checkout -m side", "t"), ("git checkout -p", "t"),
    ("git checkout $NOBODY_KNOWS", "t"), ("git checkout -", ""), ("git checkout --detach f.txt", ""),
    ("git switch main", ""), ("git switch -f main", "tn"), ("git switch --discard-changes main", "tn"),
    ("git switch -c new", ""), ("git switch -m main", "t"),
    ("git restore f.txt", "t"), ("git restore --staged f.txt", "s"), ("git restore -SW f.txt", "t"),
    ("git restore --staged --worktree f.txt", "t"), ("git restore -s main f.txt", "tn"),
    ("git reset --hard", "t"), ("git reset --har HEAD", "t"), ("git reset --hard main", "tn"),
    ("git reset --soft HEAD~1", ""), ("git reset", "s"), ("git reset HEAD~1", "s"), ("git reset --merge", "t"),
    ("git reset --keep main", "tn"), ("git reset $MODE", "tn"),
    ("git stash", "t"), ("git stash -u", "tn"), ("git stash push --include-untracked", "tn"),
    ("git stash -a", "tn"), ("git stash save x", "t"), ("git stash -k", "t"), ("git stash pop", ""),
    ("git stash list", ""), ("git stash apply", ""),
    ("git clean -fd", "n"), ("git clean -n", ""), ("git clean -fdn", ""), ("git clean -fdx", "ni"),
    ("git clean -fX", "i"), ("git clean --dry-run -f", ""),
    ("git rm f.txt", ""), ("git rm -f f.txt", "t"), ("git rm -rf wt", "t"), ("git rm --cached -f f.txt", "s"),
    ("git mv a b", ""), ("git mv -f a b", "tn"),
    ("git read-tree main", "s"), ("git read-tree -u --reset main", "tn"), ("git read-tree -mu main", "tn"),
    ("git checkout-index -a", ""), ("git checkout-index -f -a", "tn"),
    ("git apply x.patch", ""), ("git apply -R x.patch", "tn"),
    ("git merge --abort", "t"), ("git merge --continue", ""), ("git rebase --skip", "t"),
    ("git rebase --abort", "t"), ("git cherry-pick --abort", "t"), ("git am --abort", "t"),
    ("git submodule update", ""), ("git submodule update --force", "m"), ("git submodule deinit -f x", "m"),
    ("git submodule foreach 'git status'", ""), ("git submodule foreach --recursive git reset --hard", "m"),
    ("git submodule foreach 'git checkout .'", "m"),
    ("gh pr checkout 3", ""), ("gh pr checkout 3 --force", "tn"), ("gh pr view 3 -f", ""),
    ("git worktree remove x", "i"), ("git worktree remove -f x", "tni"), ("git worktree prune", ""),
    ("git status", ""), ("git commit -am 'reset --hard'", ""), ("git log -- f.txt", ""), ("git diff f.txt", ""),
])
def test_what_each_command_can_wipe(at, command, risk):
    assert "".join(r for _, r in at(command)) == risk


@pytest.mark.parametrize("command, folders", [
    ("git reset --hard", ["."]),
    ("cd wt && git reset --hard", ["wt"]),
    ("cd 'a b'; git reset --hard", ["a b"]),
    ("cd a\\ b && git reset --hard", ["a b"]),
    ("cd wt && cd in && git reset --hard", ["wt/in"]),
    ("cd wt; cd -; git reset --hard", ["."]),
    ("(cd wt && ls); git reset --hard", ["."]),
    ("(cd wt && git reset --hard)", ["wt"]),
    ("echo $(cd wt && ls); git reset --hard", ["."]),
    ("cd wt | cat; git reset --hard", ["wt", "."]),
    ("cd wt &> log; git reset --hard", ["wt"]),
    ("git -C wt reset --hard", ["wt"]),
    ("git -C wt -C in reset --hard", ["wt/in"]),
    ("git -c a.b=c --no-pager -C 'a b' reset --hard", ["a b"]),
    ("cd nope && git reset --hard", ["."]),              # the command can make it first, in here
    ("cd nope && ls; git reset --hard", ["."]),          # reached, in the old folder
    ("cd nope; git reset --hard", ["."]),
    ("D=wt; cd \"$D\" && git reset --hard", ["wt"]),
    ("D=wt && git -C ${D}/in reset --hard", ["wt/in"]),
    ("export D=wt; git -C $D reset --hard", ["wt"]),
    ("cd ${NOPE:-wt} && git reset --hard", ["wt"]),
    ("for d in wt 'a b'; do (cd \"$d\" && git reset --hard); done", ["wt", "a b"]),
    ("for d in w*; do git -C $d reset --hard; done", ["wt"]),
    ("cd $(git rev-parse --show-toplevel) && git reset --hard", ["."]),
    ("D=$(mktemp -d); cd $D; git init; git reset --hard", []),
    ("G='git -C wt'; $G reset --hard", ["wt"]),
    ("sh -c 'cd wt && git reset --hard'; git clean -f", ["wt", "."]),
    ("bash -lc \"git -C wt reset --hard\"", ["wt"]),
    ("eval 'cd wt'; git reset --hard", ["wt"]),
    ("C='git reset --hard'; eval \"$C\"", ["."]),
    ("bash <<'E'\ncd wt\ngit reset --hard\nE", ["wt"]),
    ("bash <<< 'git reset --hard'", ["."]),
    ("cat <<E\ngit reset --hard\nE", []),
    ("cat <<E\n$(git reset --hard)\nE", ["."]),
    ("echo 'git reset --hard'", []),
    ("echo \"$(git reset --hard)\"", ["."]),
    ("echo `git reset --hard`", ["."]),
    ("# git reset --hard", []),
    ("grep -r 'git checkout --' .", []),
    ("if true; then git reset --hard; fi", ["."]),
    ("X=1 git reset --hard", ["."]),
    ("env X=1 timeout 5 git reset --hard", ["."]),
    ("sudo -u me git reset --hard", ["."]),
    ("git diff --name-only | xargs git checkout --", ["."]),
    ("git diff --name-only | xargs git checkout", ["."]),
    ("find . -name '*.py' -exec git checkout -- {} \\;", ["."]),
    ("find . -name git", []),
    ("watch 'git reset --hard'", ["."]),
    ("/usr/bin/git reset --hard", ["."]),
    ("git reset --hard\r\n", ["."]),
    ("git reset \\\n  --hard", ["."]),
    ("a=1; git reset --hard # comment 'with a quote", ["."]),
])
def test_which_folder_is_meant(at, command, folders):
    assert list(dict.fromkeys(f for f, _ in at(command))) == folders


@pytest.mark.parametrize("command", [
    "git reset --hard\necho 'never closed",
    "git reset --hard\necho \"never closed",
    "git reset --hard; echo $(never closed",
    "git reset --hard " + "(" * 100 + "$(" * 100,
    "git reset --hard #" + "x" * sac.MAX_CHARS,
])
def test_what_cannot_be_read_counts_as_able_to_wipe(at, command):
    """leg-guard answers "starts nothing" here. bash still runs the lines before a syntax error."""
    assert (".", "tn") in at(command)


def test_nested_eval_does_not_make_the_work_explode(at):
    """Each level is read once inside the outer one and once by its own eval: 2 to the 28th."""
    text = "git reset --hard"
    for _ in range(28):
        text = "eval $(%s)" % text
    calls = []
    real = sac._Parser.parse

    def counted(self, *a, **k):
        calls.append(1)
        assert len(calls) < 30000
        return real(self, *a, **k)
    sac._Parser.parse = counted
    try:
        assert (".", "tn") in at(text) or (".", "t") in at(text)
    finally:
        sac._Parser.parse = real


def test_a_folder_known_only_at_run_time_is_named_and_the_current_one_saved(at):
    assert at("cd $SOMEWHERE_ELSE && git reset --hard") == [(".", "t")]
    assert at.unknown == ["$SOMEWHERE_ELSE"]
    assert at("git -C \"$(cat where)\" reset --hard") == [(".", "t")]
    assert at.unknown == ["$(cat where)"]
    at("cd $SOMEWHERE_ELSE && git status; cd %s && git reset --hard" % os.getcwd())
    assert at.unknown == []


def test_git_dir_and_work_tree_reach_git(tmp_path):
    r = sac.Reader(str(tmp_path))
    r.read_all("GIT_DIR=/x git --work-tree=/y checkout -- . ; export GIT_DIR=/z; git --git-dir /w reset --hard; git clean -f")
    assert [t.place for t in r.targets] == [{"GIT_DIR": "/x", "GIT_WORK_TREE": "/y"}, {"GIT_DIR": "/w"}, {"GIT_DIR": "/z"}]


def test_commands_without_a_risky_word_are_never_parsed(monkeypatch):
    monkeypatch.setattr(sac, "Reader", None)
    for command in ("ls", "git status", "git log -3", "echo checkout", "git add . && git commit -m x"):
        assert sac.answer({"cwd": "/", "tool_input": {"command": command}}) is None
