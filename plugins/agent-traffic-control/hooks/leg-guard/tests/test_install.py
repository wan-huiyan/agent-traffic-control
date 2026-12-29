"""install.py: the live hook must run from a copy nothing else can move.

The first install pointed settings.json at leg_guard.py INSIDE the git checkout
under ~/Documents. Two ways that blocks every Bash call on the machine, found by
review on 2026-09-22: a missing hook file makes Python exit 2 ("can't open
file"), and 2 is exactly the code that BLOCKS a PreToolUse call. The file goes
missing if anyone checks out a branch without it (main did not have it while
the hook's pull request was open), and ~/Documents is iCloud-synced, where
files can be evicted. With no `timeout`, a stalled read could also hold a Bash
call for the 600 s default. Every other hook here lives in ~/.claude/tools/<name>/
with a 10 s timeout; this pins leg-guard to the same shape.
All tests use temp dirs and never touch the real settings or home directory.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import install as ins  # noqa: E402


HOME = tempfile.mkdtemp()      # an empty home folder, so that no test reads the real one


def _run(*args, **kw):
    env = {k: v for k, v in os.environ.items() if k not in ("LEG_GUARD_SUITES", "CLAUDE_CONFIG_DIR")}
    return subprocess.run([sys.executable, "-B", str(kw.get("program", HERE / "install.py"))] + list(args),
                          capture_output=True, text=True, timeout=60, cwd=kw.get("cwd"), env=dict(env, HOME=kw.get("home", HOME)))


def _entry(settings):
    for e in settings["hooks"]["PreToolUse"]:
        for h in e["hooks"]:
            if "leg_guard.py" in h["command"]:
                return e, h
    raise AssertionError("no leg-guard entry")


def test_the_handler_runs_the_deployed_copy_with_a_timeout():
    d = Path(tempfile.mkdtemp())
    settings, what = ins.install({}, deployed=d / "leg_guard.py")
    e, h = _entry(settings)
    assert e["matcher"] == "^Bash$"
    assert h["command"] == "%s %s" % (ins.INTERPRETER, d / "leg_guard.py")
    assert h["timeout"] == ins.TIMEOUT_S == 10
    assert str(ins.SCRIPT.parent) not in h["command"], "must not run from the checkout"


def test_an_old_entry_pointing_into_the_checkout_is_replaced_in_place():
    d = Path(tempfile.mkdtemp())
    old = {"hooks": {"PreToolUse": [{"matcher": "^Bash$", "hooks": [
        {"type": "command",
         "command": "/usr/bin/python3 /Users/x/Documents/repo/hooks/leg-guard/leg_guard.py"}]}]}}
    settings, what = ins.install(old, deployed=d / "leg_guard.py")
    assert what == "updated in place"
    entries = [h for e in settings["hooks"]["PreToolUse"] for h in e["hooks"]
               if "leg_guard.py" in h["command"]]
    assert len(entries) == 1 and entries[0]["timeout"] == 10
    assert "/Documents/" not in entries[0]["command"]


def test_install_deploys_before_it_points_settings_at_the_copy_and_reads_it_back():
    d = Path(tempfile.mkdtemp())
    settings_path, tools = d / "settings.json", d / "tools" / "leg-guard"
    p = _run("--settings", str(settings_path), "--deploy-dir", str(tools))
    assert p.returncode == 0, p.stderr
    deployed = tools / "leg_guard.py"
    assert deployed.read_bytes() == ins.SCRIPT.read_bytes()
    _, h = _entry(json.loads(settings_path.read_text()))
    assert h["command"].endswith(str(deployed)) and h["timeout"] == 10
    # and the deployed copy really runs as a hook: a non-leg command is allowed
    r = subprocess.run([ins.INTERPRETER if os.path.exists(ins.INTERPRETER) else sys.executable,
                        str(deployed)],
                       input=json.dumps({"tool_input": {"command": "ls"}}),
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr


def test_a_link_where_the_program_belongs_becomes_a_file_of_its_own():
    """Writing through the link changed somebody's checkout, and the hook died with that checkout: every Bash call blocked."""
    for text in ("# somebody's checkout\n", None, ins.SCRIPT.read_text(encoding="utf-8")):       # None: the link leads nowhere
        d = Path(tempfile.mkdtemp())
        settings_path, tools, theirs = d / "settings.json", d / "tools" / "leg-guard", d / "checkout.py"
        tools.mkdir(parents=True)
        if text is not None:
            theirs.write_text(text, encoding="utf-8")
        (tools / "leg_guard.py").symlink_to(theirs)
        assert _run("--settings", str(settings_path), "--deploy-dir", str(tools)).returncode == 0
        deployed = tools / "leg_guard.py"
        assert not deployed.is_symlink() and deployed.read_bytes() == ins.SCRIPT.read_bytes()
        assert (theirs.read_text(encoding="utf-8") if theirs.exists() else None) == text


def test_check_reports_a_stale_or_missing_copy_rather_than_the_source_file():
    d = Path(tempfile.mkdtemp())
    settings_path, tools = d / "settings.json", d / "tools" / "leg-guard"
    assert _run("--settings", str(settings_path), "--deploy-dir", str(tools)).returncode == 0
    ok = _run("--check", "--settings", str(settings_path), "--deploy-dir", str(tools))
    assert ok.stdout.startswith("CURRENT  "), ok.stdout
    (tools / "leg_guard.py").write_text("# an older version\n")
    stale = _run("--check", "--settings", str(settings_path), "--deploy-dir", str(tools))
    assert stale.stdout.startswith("STALE  ") and "compare before you replace it" in stale.stdout, stale.stdout
    (tools / "leg_guard.py").unlink()
    gone = _run("--check", "--settings", str(settings_path), "--deploy-dir", str(tools))
    assert gone.stdout.startswith("STALE  ") and "the program is missing" in gone.stdout, gone.stdout


def test_uninstall_removes_the_entry_and_leaves_the_copy():
    d = Path(tempfile.mkdtemp())
    settings_path, tools = d / "settings.json", d / "tools" / "leg-guard"
    assert _run("--settings", str(settings_path), "--deploy-dir", str(tools)).returncode == 0
    p = _run("--uninstall", "--settings", str(settings_path), "--deploy-dir", str(tools))
    assert p.returncode == 0, p.stderr
    s = json.loads(settings_path.read_text())
    assert s == {}, "nothing of ours stays, and no empty list"
    assert (tools / "leg_guard.py").exists() and "Delete it only when" in p.stdout, p.stdout


OTHER = {"type": "command", "command": "/usr/bin/true"}


def _installed():
    d = Path(tempfile.mkdtemp())
    args = ("--settings", str(d / "settings.json"), "--deploy-dir", str(d / "leg-guard"))
    assert _run(*args).returncode == 0
    return d, args


def test_uninstall_takes_itself_out_of_a_shared_group_and_says_so():
    """It used to say "was not installed" here, although it had removed itself."""
    d, args = _installed()
    s = json.loads((d / "settings.json").read_text())
    s["hooks"]["PreToolUse"][0]["hooks"].append(OTHER)
    s["theme"] = "dark"
    (d / "settings.json").write_text(json.dumps(s))
    p = _run("--uninstall", *args)
    assert p.returncode == 0 and p.stdout.startswith("removed: "), p.stdout + p.stderr
    assert json.loads((d / "settings.json").read_text()) == {
        "theme": "dark", "hooks": {"PreToolUse": [{"matcher": "^Bash$", "hooks": [OTHER]}]}}


def test_installing_over_a_shared_group_keeps_the_other_hook_and_its_matcher():
    d = Path(tempfile.mkdtemp())
    old = {"type": "command", "command": "python3 /old/leg_guard.py"}
    settings, _ = ins.install({"hooks": {"PreToolUse": [{"matcher": "Bash|Edit", "hooks": [old, OTHER]}]}}, d / "leg_guard.py")
    assert settings["hooks"]["PreToolUse"][0] == {"matcher": "Bash|Edit", "hooks": [OTHER]}
    assert settings["hooks"]["PreToolUse"][1]["matcher"] == "^Bash$" and len(settings["hooks"]["PreToolUse"]) == 2


def test_nothing_to_do_writes_nothing():
    d, args = _installed()
    stamp = (d / "settings.json").stat().st_mtime_ns
    assert "already installed, unchanged" in _run(*args).stdout
    assert (d / "settings.json").stat().st_mtime_ns == stamp
    (d / "settings.json").write_text('{"theme":   "dark"}')
    assert _run("--uninstall", *args).stdout.startswith("was not installed: ")
    assert (d / "settings.json").read_text() == '{"theme":   "dark"}'
    assert (d / "leg-guard" / "leg_guard.py").exists(), "another settings file may point at it"


def test_uninstalling_from_one_settings_file_does_not_break_another():
    """A hook whose file is gone makes Python exit 2, and that blocks every Bash call."""
    home = Path(tempfile.mkdtemp())
    project = home / "project.json"
    assert _run(home=str(home)).returncode == 0
    said = _run("--settings", str(project), home=str(home)).stdout
    assert "--uninstall --settings %s" % project in said, "the way back names the same file"
    assert "the program stays" in _run("--uninstall", home=str(home)).stdout
    assert _run("--check", "--settings", str(project), home=str(home)).stdout.startswith("CURRENT  ")


def _check_with(d, options, **changed):
    s = json.loads((d / "settings.json").read_text())
    group = s["hooks"]["PreToolUse"][0]
    group["matcher"] = changed.pop("matcher", group["matcher"])
    group["hooks"][0].update(changed)
    (d / "settings.json").write_text(json.dumps(s))
    return _run("--check", *options, home=str(d)).stdout


def test_check_knows_an_entry_that_claude_code_would_run():
    """Written another way, but it works: calling that STALE sends somebody to repair a sound hook."""
    for matcher in ("Bash", "Bash|Write", "Bash, Write", "*", "", "Bash.*", "(?<tool>Bash)"):
        d, args = _installed()
        assert _check_with(d, args, matcher=matcher).startswith("CURRENT  "), matcher
    d, args = _installed()
    assert _check_with(d, args, command="/usr/bin/python3 $HOME/leg-guard/leg_guard.py").startswith("CURRENT  ")
    d, args = _installed()
    said = _check_with(d, args, command="/usr/bin/python3 '%s'" % (d / "leg-guard" / "leg_guard.py"))
    assert said.startswith("CURRENT  ") and "started by" not in said, said
    d, args = _installed()
    assert _check_with(d, args, command="/usr/bin/python3", args=[str(d / "leg-guard" / "leg_guard.py")]).startswith("CURRENT  ")


def test_check_knows_an_entry_that_never_runs_or_cannot_refuse():
    for matcher in ("Bash(git *)", "^BashOutput$", "Write", "(", "(?i)^bash$", r"\ABash\Z"):
        d, args = _installed()
        said = _check_with(d, args, matcher=matcher)
        assert said.startswith("STALE  ") and "never lets it run" in said, matcher
    d, args = _installed()
    for key in ("async", "asyncRewake"):
        d, args = _installed()
        said = _check_with(d, args, **{key: True})
        assert said.startswith("STALE  ") and "cannot refuse anything" in said, key
    d, args = _installed()
    said = _check_with(d, args, args=[])            # the whole line in `command`: no such program
    assert said.startswith("STALE  ") and "must be one program" in said, said


def _really(d, command, args=None):
    """The exit status of an entry that Claude Code starts for a harmless call: 2 would block it."""
    start = [command] + args if args is not None else ["sh", "-c", command]
    return subprocess.run(start, input=json.dumps({"tool_input": {"command": "ls"}}), capture_output=True,
                          text=True, timeout=60, env=dict(os.environ, HOME=str(d))).returncode


def test_check_agrees_with_what_really_starts():
    """~ in quotes, or $HOME in '...' or in `args`, is no path. It read CURRENT, and blocked every call."""
    py, at = "/usr/bin/python3" if os.path.exists("/usr/bin/python3") else sys.executable, "/leg-guard/leg_guard.py"
    for command, args in ((py + ' "~%s"' % at, None), (py + " '~%s'" % at, None), (py + " '$HOME%s'" % at, None),
                          (py, ["~" + at]), (py, ["$HOME" + at]), (py + " '/gone folder/leg_guard.py'", None)):
        d, options = _installed()
        changed = {"command": command} if args is None else {"command": command, "args": args}
        said = _check_with(d, options, **changed)
        assert _really(d, command, args) == 2 and said.startswith("STALE  ") and "the program is missing" in said, (command, args, said)
    for command, args in ((py + " ~%s" % at, None), (py + ' "$HOME%s"' % at, None), (py + ' "$HOME"%s' % at, None),
                          (py + " -B $HOME" + at, None), (py + " $HOME" + at, None)):
        d, options = _installed()
        changed = {"command": command} if args is None else {"command": command, "args": args}
        said = _check_with(d, options, **changed)
        assert _really(d, command, args) == 0 and said.startswith("CURRENT  "), (command, args, said)


def test_check_calls_nothing_current_that_it_cannot_read():
    """All of these said CURRENT. Most block every call, never run, or lose the refusal; two are sound."""
    for command, args in (("sh -c 'python3 \"~%s\"'", None), ("python3 '%s' || true", None), ("python3 '%s'; exit 0", None), ("python3 '%s' | tee -a /dev/null", None),
                          ("python3 '%s' &", None), ("timeout 5 python3 '%s'", None), ("'%s'", None), ("python3", ["'%s'"]), ("python3", ["%s now"]),
                          ("test -f '%s' && python3 /gone/leg_guard.py", None), ("sh", ["-c", "python3 '%s'"]), ("env X=1 python3 '%s'", None), ("/usr/bin/true '%s'", None), ('python3 "$(echo \'%s\')"', None)):
        d, options = _installed()
        at = "/leg-guard/leg_guard.py" if "~" in command else str(d / "leg-guard" / "leg_guard.py")
        changed = {"command": command % at if "%s" in command else command}
        if args:
            changed["args"] = [a % at if "%s" in a else a for a in args]
        said = _check_with(d, options, **changed)
        assert said.startswith("CANNOT COMPARE  ") and "cannot tell from here" in said, (changed, said)
    d, options = _installed()
    sound = "[ -f '/old/leg_guard.py' ] && python3 /old/leg_guard.py || python3 '%s'" % (d / "leg-guard" / "leg_guard.py")
    said = _check_with(d, options, command=sound)
    assert said.startswith("CANNOT COMPARE  ") and "is missing" not in said, said


def test_check_reads_a_home_folder_with_a_blank_as_sh_does():
    d = Path(tempfile.mkdtemp()) / "a home"
    d.mkdir()
    assert _run(home=str(d)).returncode == 0
    settings, at = d / ".claude" / "settings.json", "/.claude/tools/leg-guard/leg_guard.py"
    before = json.loads(settings.read_text())
    for command, sound in (("python3 $HOME" + at, False), ('python3 ~"%s"' % at, False), ('python3 "$HOME%s"' % at, True), ("python3 ~" + at, True)):
        before["hooks"]["PreToolUse"][0]["hooks"][0]["command"] = command
        settings.write_text(json.dumps(before))
        said = _run("--check", home=str(d)).stdout
        assert (_really(d, command) == 0) == sound == said.startswith("CURRENT  "), (command, said)


def test_check_knows_an_interpreter_that_is_not_there_and_a_program_it_cannot_read():
    d, options = _installed()
    program = d / "leg-guard" / "leg_guard.py"
    said = _check_with(d, options, command="/usr/local/bin/python3.99 '%s'" % program)
    assert said.startswith("STALE  ") and "there is no /usr/local/bin/python3.99" in said, said
    d, options = _installed()
    program = d / "leg-guard" / "leg_guard.py"
    program.chmod(0)
    if not os.access(str(program), os.R_OK):
        p = _run("--check", *options)
        assert p.returncode == 0 and p.stdout.startswith("STALE  ") and "cannot be read" in p.stdout, p.stdout + p.stderr


def test_check_does_not_guess_a_path_it_cannot_follow():
    for command in ("cd ~/leg-guard && python3 leg_guard.py", 'python3 "$CLAUDE_PROJECT_DIR"/leg-guard/leg_guard.py'):
        d, options = _installed()
        said = _check_with(d, options, command=command)
        assert said.startswith("CANNOT COMPARE  ") and "cannot follow this path" in said, said


def test_installing_names_what_it_replaced():
    """An entry that started something else as well: that half was gone without a word."""
    d, options = _installed()
    both = "/usr/bin/true --log; /usr/bin/python3 %s" % (d / "leg-guard" / "leg_guard.py")
    _check_with(d, options, command=both, **{"if": "Bash(pytest:*)"})
    said = _run(*options).stdout
    assert "replaced these entries" in said and both in said and "Bash(pytest:*)" in said, said
    assert "replaced these entries" not in _run(*options).stdout


def test_an_if_and_a_wide_matcher_are_mentioned():
    d, options = _installed()
    said = _check_with(d, options, **{"if": "Bash(git push:*)"})
    assert said.startswith("CURRENT  ") and "A test run that does not fit is not guarded" in said, said
    d, options = _installed()
    assert "on other tools as well" in _check_with(d, options, matcher="*")


def test_another_config_folder_is_followed():
    d = Path(tempfile.mkdtemp())
    p = subprocess.run([sys.executable, "-B", str(HERE / "install.py"), "--check"], capture_output=True, text=True, timeout=60,
                       env=dict(os.environ, HOME=str(d), CLAUDE_CONFIG_DIR=str(d / "cfg")))
    assert p.stdout.startswith("NOT INSTALLED  %s" % (d / "cfg" / "settings.json")), p.stdout + p.stderr


def test_a_settings_file_that_somebody_locked_is_left_alone():
    d, args = _installed()
    settings = d / "settings.json"
    before = settings.read_text()
    settings.chmod(0o444)
    if os.access(str(settings), os.W_OK):
        return                              # root may write everything, so there is nothing to see
    for more in ((), ("--uninstall",)):
        p = _run(*args + more)
        assert p.returncode == 1 and "read-only" in p.stderr and settings.read_text() == before


def test_a_program_changed_on_this_machine_is_kept_before_it_is_replaced():
    d, args = _installed()
    (d / "leg-guard" / "leg_guard.py").write_text("# my own limit\n")
    p = _run(*args)
    kept = [f for f in (d / "leg-guard").iterdir() if f.name.startswith("leg_guard.before-")]
    assert p.returncode == 0 and len(kept) == 1 and kept[0].read_text() == "# my own limit\n", p.stdout
    assert str(kept[0]) in p.stdout and p.stdout.splitlines()[-1].strip().startswith(("watches", "none of these", "to name"))


def test_check_knows_the_hook_behind_a_wrapper():
    d, args = _installed()
    program = d / "leg-guard" / "leg_guard.py"
    (d / "settings.json").write_text(json.dumps({"hooks": {"PreToolUse": [{"matcher": "^Bash$", "hooks": [
        {"type": "command", "command": "/bin/sh /opt/hooks/launch.sh %s" % program, "timeout": 10}]}]}}))
    p = _run("--check", *args)
    assert p.stdout.startswith("CANNOT COMPARE  ") and "started by /bin/sh /opt/hooks/launch.sh" in p.stdout, p.stdout


def test_check_beside_the_installed_program_does_not_compare_it_with_itself():
    d, args = _installed()
    (d / "leg-guard" / "install.py").write_text((HERE / "install.py").read_text())
    p = _run("--check", *args, program=d / "leg-guard" / "install.py")
    assert p.stdout.startswith("CANNOT COMPARE  "), p.stdout + p.stderr


def test_check_says_not_installed_and_an_if_in_the_wrong_place():
    d = Path(tempfile.mkdtemp())
    assert _run("--check", "--settings", str(d / "none.json")).stdout.startswith("NOT INSTALLED  ")
    d, args = _installed()
    s = json.loads((d / "settings.json").read_text())
    s["hooks"]["PreToolUse"][0]["if"] = "Bash(git *)"
    (d / "settings.json").write_text(json.dumps(s))
    p = _run("--check", *args)
    assert p.stdout.startswith("STALE  ") and "where nothing reads it" in p.stdout


def test_it_prints_the_folders_it_will_really_watch():
    d, args = _installed()
    said = _run("--check", *args, cwd=str(d)).stdout
    assert "prototype, server" in said and "the author's list, not yours" in said and "here it guards nothing" in said
    assert '"env": { "LEG_GUARD_SUITES": "tests,e2e" }' in said
    s = json.loads((d / "settings.json").read_text())
    s["env"] = {"LEG_GUARD_SUITES": "tests, e2e"}
    (d / "settings.json").write_text(json.dumps(s))
    (d / "tests").mkdir()
    said = _run("--check", *args, cwd=str(d)).stdout
    assert "name: tests, e2e (your own list)" in said and "guards nothing" not in said and "to name your own" not in said


def test_a_file_of_another_shape_is_refused_before_anything_is_copied():
    d = Path(tempfile.mkdtemp())
    for broken in ("{", "[]", '{"hooks": []}', '{"hooks": {"PreToolUse": {}}}'):
        (d / "settings.json").write_text(broken)
        p = _run("--settings", str(d / "settings.json"), "--deploy-dir", str(d / "leg-guard"))
        assert p.returncode == 1 and "refusing to touch" in p.stderr, broken
        assert (d / "settings.json").read_text() == broken and not (d / "leg-guard").exists()
