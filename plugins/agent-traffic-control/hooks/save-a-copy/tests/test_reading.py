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
    ("git submodule deinit x", "m"), ("git submodule foreach 'git status'", ""), ("git submodule foreach --recursive git reset --hard", "m"),
    ("git submodule foreach 'git checkout .'", "m"),
    ("gh pr checkout 3", ""), ("gh pr checkout 3 --force", "tn"), ("gh pr view 3 -f", ""),
    ("git worktree remove x", "i"), ("git worktree remove -f x", "tni"), ("git worktree prune", ""),
    # several words in one variable, braces, a home folder, one of two values
    ("F='f.txt g.txt'; git checkout $F", "tn"), ("git checkout {f,g}.txt", "t"), ("git checkout ~/f.txt", "t"),
    ("git checkout {main,}", "tn"), ("git checkout stash@{0}", ""), ("A='--hard HEAD'; git reset $A", "t"),
    ("S='reset --hard'; git $S", "t"), ("A=pop; [ x ] && A=push; git stash $A", "t"),
    ("A=push; [ x ] && A=pop; git stash $A", "t"), ("S=status; [ x ] && S=stash; git $S", "t"),
    # what `git add` took is wiped like a tracked file
    ("git add -A && git reset --hard", "tn"), ("git add f.txt && git checkout -f", "tn"), ("git add . ; git stash", "tn"),
    ("git add -u && git reset --hard", "t"), ("git add -n . && git reset --hard", "t"), ("git add . && git reset", "s"),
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
    # a `cd` or a variable that depends on something: every folder it can be
    ("cd wt || cd 'a b'; git reset --hard", ["wt"]),     # it is there, so the second never runs
    ("cd nope || cd 'a b'; git reset --hard", [".", "a b"]),
    ("cd wt || exit 1; git reset --hard", ["wt"]),
    ("cd wt || { echo no; exit 1; }; git reset --hard", ["wt"]),
    ("cd wt || { cd 'a b'; }; git reset --hard", ["wt"]),
    ("[ \"$A\" = 1 ] && cd wt; git checkout -- .", ["wt", "."]),
    ("[ \"$A\" = 1 ] && cd $(pwd)/wt; git checkout -- .", ["wt", "."]),
    ("(test -d wt) && cd wt; git checkout -- .", ["wt", "."]),
    ("[ -d wt ] && cd wt && (ls); git reset --hard", ["wt", "."]),
    ("cd nope && (ls); cd wt; git reset --hard", [".", "wt"]),
    ("if [ -n \"$X\" ]; then cd wt; fi; git reset --hard", ["wt", "."]),
    ("if true; then cd wt; else cd 'a b'; fi; git reset --hard", ["a b", "wt", "."]),
    ("if true; then cd wt && git reset --hard; fi", ["wt"]),
    ("if true; then cd wt; else git reset --hard; fi", ["."]),
    ("case x in x) cd wt;; *) cd 'a b';; esac; git reset --hard", ["a b", "wt", "."]),
    ("case x in x) cd wt;; *) git reset --hard;; esac", ["."]),
    ("while read x; do cd wt; done; git reset --hard", ["wt", "."]),
    ("f() { cd wt; }; git reset --hard", ["wt", "."]),
    ("D=wt; [ -d nope ] && D='a b'; cd \"$D\" && git reset --hard", ["a b", "wt"]),
    ("D=wt; [ -d nope ] || D='a b'; git -C \"$D\" reset --hard", ["a b", "wt"]),
    ("D=wt; [ -d x ] && D=$(pwd)/wt/in; git -C $D reset --hard", ["wt/in", "wt"]),
    ("D=wt; [ -d x ] && export D='a b'; git -C \"$D\" reset --hard", ["a b", "wt"]),
    ("if true; then D=wt; else D='a b'; fi; git -C \"$D\" reset --hard", ["a b", "wt"]),
    ("D='a b'; if true; then D=wt; git -C $D reset --hard; fi", ["wt"]),
    ("C=ls; if x; then C='git reset --hard'; fi; eval \"$C\"", ["."]),
    ("CMD=ls; [ x ] && CMD='git reset --hard'; $CMD", ["."]),
    ("C='git reset --hard'; if x; then C=ls; fi; eval \"$C\"", ["."]),
    ("CMD='git reset --hard'; [ x ] && CMD=ls; $CMD", ["."]),
    ("command cd wt && git reset --hard", ["wt"]),
    ("builtin cd wt && git reset --hard", ["wt"]),
    ("command -v cd; git reset --hard", ["."]),
    # other ways to write it
    ("function f { git reset --hard; }; f", ["."]),
    ("trap 'git checkout -- f.txt' EXIT; echo hi", ["."]),
    ("trap 'git checkout -- f.txt' EXIT; cd wt; echo hi", [".", "wt"]),
    ("trap - EXIT; git status", []),
    ("echo 'git reset --hard' | sh", ["."]),
    ("echo 'git reset --hard' | tee log | sh", ["."]),
    ("echo 'git reset --hard' | cat", []),
    ("printf 'cd wt\\ngit reset --hard\\n' | sh", ["wt"]),
    ("printf '%s\\n' 'git reset --hard' | bash -s", ["."]),
    ("printf '%s' 'git reset --hard' | bash", ["."]),
    ("cat <<'E' | bash\ngit reset --hard\nE", ["."]),
    ("ls | sh; echo 'git reset --hard'", []),
    ("$SUDO_OR_NOTHING git reset --hard", ["."]),
    ("S=; $S git reset --hard", ["."]),
    ("$(which git) reset --hard", ["."]),
    ("xcrun git reset --hard", ["."]),
    ("env -C wt git reset --hard", ["wt"]),
    # an array: what `$W` is differs between bash and zsh, so it counts as unknown
    ("F=(f.txt g.txt); git checkout $F", ["."]),
    ("F=(f.txt); F+=(g.txt); git checkout $F", ["."]),
    ("declare -a F=(f.txt); git checkout $F", ["."]),
    ("W=(wt 'a b'); for w in $W; do git worktree remove --force $w; done", ["."]),
    ("W=(wt); cd wt; git reset --hard", ["wt"]),
    # a script that `cat` hands over
    ("bash -c \"$(cat <<'E'\ncd wt\ngit reset --hard\nE\n)\"", ["wt"]),
    ("eval \"$(cat <<E\ncd wt\ngit reset --hard\nE\n)\"; git clean -f", ["wt"]),
    ("git commit -m \"$(cat <<'E'\ngit reset --hard\nE\n)\"", []),
    # (( )) is arithmetic, ((a); b) and $((a) b) are commands
    ("(( n = 1 << 2 ))\ngit reset --hard", ["."]),
    ("(( (1 + 1) << 2 )) && git reset --hard", ["."]),
    ("(( $(git reset --hard; echo 1) ))", ["."]),
    ("(( n )) && cd wt; git reset --hard", ["wt", "."]),
    ("for ((i=0; i<<1; i++)) do git reset --hard; done", ["."]),
    ("((cd wt; git reset --hard); git clean -f)", ["wt", "."]),
    ("x=$((git reset --hard) 2>&1)", ["."]),
    ("x=$((git reset --hard); (echo x))", ["."]),
    ("x=$(( (1 + 2) * 3 )); git reset --hard", ["."]),
    # $OLDPWD is where the last `cd` of this command came from
    ("cd wt; cd in; cd \"$OLDPWD\"; git reset --hard", ["wt"]),
    ("cd wt; git -C \"$OLDPWD\" reset --hard", ["."]),
    ("cd wt; cd in; cd -; git -C $OLDPWD reset --hard", ["wt/in"]),
    ("cd wt; cd $SOMEWHERE_ELSE; cd -; git reset --hard", ["wt"]),
    # faults that no test noticed
    ("[ x ] && cd wt && { ls; }; git reset --hard", ["wt", "."]),
    ("D=$(git -C wt rev-parse --show-toplevel); cd $D && git reset --hard", ["wt"]),
    ("cd wt; pushd; git reset --hard", [".", "wt"]),
    ("D=w; D+=t; cd $D && git reset --hard", ["wt"]),
    # the fourth review: $'...' holds escapes, $"..." is a text, and a quoted backtick stays one
    ("bash -c $'cd wt\\ngit reset --hard\\n'", ["wt"]),
    ("bash -c $'cd \\x77\\164\\ngit reset --hard'", ["wt"]),
    ("git checkout $'\\u0066.txt'", ["."]),
    ("bash -c $'echo it\\'s\\ngit reset --hard'", ["."]),
    ("bash -c $'\\cjgit reset --hard'", ["."]),          # not read, so it counts as able to wipe
    ("bash -c $\"cd wt; git reset --hard\"", ["wt"]),
    ("cat <<$'E'\nx\nE\ngit reset --hard", ["."]),
    ("cat <<$\"E\"\nx\nE\ngit reset --hard", ["."]),
    ("bash -c 'x=`git reset --hard`'", ["."]),
    ("bash -c \"x=\\`git reset --hard\\`\"", ["."]),
    ("echo 'a `git reset --hard` in a text'", []),
    # zsh's options of cd, and the way back through the stack
    ("cd -q wt && git reset --hard", ["wt"]),
    ("cd wt; cd ~-; git reset --hard", ["."]),
    ("pushd wt; pushd in; popd; popd; git reset --hard", ["wt/in", "wt", "."]),
    ("pushd wt; pushd in; pushd +1; git reset --hard", ["wt", ".", "wt/in"]),
])
def test_which_folder_is_meant(at, command, folders):
    assert list(dict.fromkeys(f for f, _ in at(command))) == folders


@pytest.mark.parametrize("command", [
    "cd link/.. && git reset --hard", "cd link; cd ..; git reset --hard", "cd -P link/.. && git reset --hard",
    "set -P; cd link/..; git reset --hard", "pushd link/..; git reset --hard",
])
def test_cd_through_a_link_can_go_two_ways(tmp_path, command):
    """By the name it stays here, by the disk it does not. A shell option decides, so both are saved."""
    here, far = os.path.realpath(str(tmp_path / "wt")), os.path.realpath(str(tmp_path / "far"))
    os.makedirs(here)
    os.makedirs(far + "/off")
    os.symlink(far + "/off", here + "/link")

    def folders(text):
        return {os.path.realpath(t.folder) for t in sac.Reader(here).read_all(text)}
    assert folders(command) == {here, far}
    assert folders("git -C link/.. reset --hard") == {far}      # git goes by the disk


def test_cd_by_other_rules_is_named(at, monkeypatch):
    for command in ("CDPATH=far; cd wt && git reset --hard", "CDPATH=.:far; cd nope; git reset --hard",
                    "CDPATH=$(cat x); cd wt; git reset --hard", "cd old new && git reset --hard"):
        assert (".", "t") in at(command) and len(set(at.unknown)) == 1, command
    monkeypatch.setenv("CDPATH", ".:/far")
    for command in ("cd wt && git reset --hard", "cd ./nope; git reset --hard", "cd ../wt; git reset --hard", "cd; git status"):
        at(command)
        assert at.unknown == [], command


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


def test_a_known_value_beside_an_unknown_one_is_used_and_the_other_named(at):
    assert at("D=wt; [ x ] && D=$(cat where); git -C $D reset --hard") == [("wt", "t")]
    assert at.unknown == ["$D"]
    assert at("D=wt; [ x ] && D=$(cat where); cd $D && git reset --hard")[0] == ("wt", "t")
    assert at.unknown == ["$D"]
    at("D=$(cat where); if x; then D=wt; git -C $D reset --hard; fi")
    assert at.unknown == []
    at("for w in wt $(cat more); do git -C $w reset --hard; done")
    assert at.unknown == ["$w"]
    at("w=wt; ls | while read w; do git -C $w reset --hard; done")
    assert at.unknown == ["$w"]


def test_many_conditions_do_not_make_the_work_explode(at, monkeypatch):
    """Each `cd` that may fail doubles the folders. Ten make 1024; forty ran past every time limit."""
    monkeypatch.setattr(sac, "MAX_FOLDERS", 8)
    n = len(at("; ".join("[ x ] && cd d%d" % k for k in range(10)) + "; git reset --hard"))
    assert 0 < n <= 8 and any("more than" in u for u in at.unknown)


def test_a_text_that_doubles_and_many_braces_do_not_either(at):
    at("A=xy; " + "A=$A$A; " * 40 + "cd $A; git reset --hard")
    assert at.unknown == ["$A"]
    assert at("git reset --hard " + '{"a":1,"b":2}' * 40) == [(".", "tn")]
    assert sac._braces("x{a,b{3..1}}") == ["xa", "xb1", "xb2", "xb3"]


def test_an_unknown_folder_stays_unknown_in_its_subfolders(at):
    for command in ("cd $SOMEWHERE; cd wt; git reset --hard", "cd $SOMEWHERE; git -C wt reset --hard",
                    "cd $SOMEWHERE; cd $(git rev-parse --show-toplevel) && git reset --hard"):
        at(command)
        assert at.unknown == ["$SOMEWHERE"], command


def test_each_place_a_variable_can_name_is_looked_at(tmp_path):
    r = sac.Reader(str(tmp_path))
    r.read_all("if x; then export GIT_DIR=/x; else export GIT_DIR=/y; fi; git reset --hard")
    assert sorted(t.place["GIT_DIR"] for t in r.targets if t.place) == ["/x", "/y"]


def test_oldpwd_is_unknown_before_the_first_cd(at, monkeypatch):
    """Where sh is dash, the hook inherits the OLDPWD of the shell that started the session."""
    monkeypatch.setenv("OLDPWD", "/")
    assert at("cd \"$OLDPWD\" && git reset --hard") == [(".", "t")]
    assert at.unknown == ["$OLDPWD"]


@pytest.mark.parametrize("back", ["cd \"$OLDPWD\"", "cd -"])
def test_the_way_back_to_an_unknown_folder_is_unknown(at, back):
    """`cd /tmp` is known again, and the folder before it still is not."""
    at("cd $SOMEWHERE_ELSE; cd /; %s && git reset --hard" % back)
    assert at.unknown == ["$OLDPWD"]


def test_reading_has_an_end(tmp_path):
    """The clock ran only for the copies. A long command was read past Claude Code's own limit."""
    import time
    r = sac.Reader(str(tmp_path), time.monotonic() - 1)
    assert [(t.folder, t.risk) for t in r.read_all("cd x; git reset --hard")] == [(str(tmp_path), "tn")]
    r = sac.Reader(str(tmp_path), time.monotonic() - 1)
    r.read_all("git status")
    assert r.targets and r.unread


def test_many_git_add_do_not_make_the_work_explode(at, monkeypatch):
    calls = []
    real = sac._top
    monkeypatch.setattr(sac, "_top", lambda d: calls.append(1) or real(d))
    at("git add f; git reset --hard; " * 60)
    assert len(calls) < 1000                # 60 * 60 / 2 before


def test_what_is_unknown_is_named(at):
    at("GIT_DIR=$(cat where) git reset --hard")
    assert at.unknown == ["GIT_DIR"]
    at("for d in d{1..40}; do git -C $d reset --hard; done")        # more than it follows
    assert at.unknown == ["$d"]


def test_git_dir_before_another_program_reaches_git(tmp_path):
    r = sac.Reader(str(tmp_path))
    assert [t.place for t in r.read_all("GIT_DIR=/x nice git reset --hard")] == [{"GIT_DIR": "/x"}]


def test_many_variables_and_many_conditions_count_as_reading(at):
    """All variables are copied for each condition."""
    text = "".join("v%d=1; " % k for k in range(1500)) + "[ x ] && ls; " * 1500
    assert at(text + "git reset --hard") == [(".", "tn")]
