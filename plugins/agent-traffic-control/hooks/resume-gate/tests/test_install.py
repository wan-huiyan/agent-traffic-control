"""Tests for install.py: what it writes, takes out again, and says about an installation.

No test may touch the real ~/.claude/settings.json of the machine it runs on.
So main() is only ever run through installer(), as a program of its own, with
a throwaway home folder AND --settings; the other tests call pure functions
with a fake script path.
"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

import pytest

HOOK = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOOK))
import install


def _bash_groups(cfg):
    return [h for h in cfg["PreToolUse"] if h["matcher"] == install.BASH_MATCHER]


def _conditions(handler):
    return [inner.get("if") for inner in handler["hooks"]]


def test_bash_handler_matches_on_tool_name_not_command():
    """The top-level matcher is a regex on the tool name only - it cannot
    see the command. Writing matcher: "Bash(git *)" would silently match
    no tool name and the gate would never fire; this asserts the matcher
    stays the bare tool name."""
    cfg = install.build_config("/x/resume_gate.py", [])
    bash = _bash_groups(cfg)
    assert bash, "expected at least one handler matching the bare tool name Bash"
    for handler in bash:
        assert "Bash(" not in handler["matcher"], (
            "matcher must not carry a command pattern: %r" % handler["matcher"]
        )


def test_bash_matcher_is_anchored_so_it_does_not_also_match_bashoutput():
    """Plain letters are an exact name, but a matcher with any other character is an
    UNANCHORED pattern: "Bash.*" also matches BashOutput. "^Bash$" is one tool either way."""
    import re

    cfg = install.build_config("/x/resume_gate.py", [])
    bash = _bash_groups(cfg)
    assert bash
    for handler in bash:
        pattern = re.compile(handler["matcher"])
        assert pattern.search("Bash"), handler["matcher"]
        assert not pattern.search("BashOutput"), (
            "matcher %r also matches BashOutput - anchor it" % handler["matcher"]
        )


def test_if_is_a_handler_level_field_not_a_sibling_of_matcher():
    """`if` belongs INSIDE the inner hooks array, next to `type` and
    `command`. At the matcher-group level it is an unrecognised key and is
    dropped silently, leaving a condition-less handler that prompts on every
    Bash call, once per ship condition."""
    cfg = install.build_config("/x/resume_gate.py", ["Artifact"])
    for handler in cfg["PreToolUse"] + cfg["SessionStart"]:
        assert "if" not in handler, (
            "`if` sits at the matcher-group level, where it is ignored: %r" % handler
        )


def test_every_bash_handler_carries_an_if_condition_on_its_inner_handler():
    """A Bash-matched group whose inner handler has no `if` would ask on
    every single Bash call - fails if a group is ever added without one."""
    cfg = install.build_config("/x/resume_gate.py", [])
    bash = _bash_groups(cfg)
    assert bash
    for handler in bash:
        assert handler["hooks"], handler
        for inner in handler["hooks"]:
            assert inner.get("if"), "inner Bash handler %r has no if condition" % inner


def test_ship_conditions_cover_the_documented_merge_fallback():
    cfg = install.build_config("/x/resume_gate.py", [])
    joined = " ".join(
        inner.get("if", "") for h in cfg["PreToolUse"] for inner in h["hooks"]
    )
    for needed in ("git push", "gh pr merge", "gh pr create", "gh pr edit", "gh release create", "gh api"):
        assert needed in joined, "ship set misses %r" % needed


def test_ship_conditions_cover_git_dash_c_push():
    """`Bash(git push:*)` is prefix matching and does not cover
    `git -C <path> push`, which is how work happens in a worktree - and how
    resume_gate.py itself shells out."""
    cfg = install.build_config("/x/resume_gate.py", [])
    conditions = [inner.get("if") for h in cfg["PreToolUse"] for inner in h["hooks"]]
    assert "Bash(git -C * push:*)" in conditions, conditions


def test_ship_conditions_are_bash_scoped_patterns_not_bare_verbs():
    """Each condition must be a Bash(...) pattern - a bare verb string like
    "git push" with no Bash() wrapper would not be a valid hook `if` and
    would silently fail to gate anything."""
    cfg = install.build_config("/x/resume_gate.py", [])
    for handler in _bash_groups(cfg):
        for inner in handler["hooks"]:
            assert inner["if"].startswith("Bash("), inner["if"]


def test_publish_tools_are_injected_not_frozen():
    """build_config must take the publish-tool union as a parameter rather
    than hard-coding it, since a Python installer cannot enumerate the
    harness's live tool list at import time."""
    cfg = install.build_config("/x/resume_gate.py", ["Artifact", "mcp__x__y"])
    matchers = [h["matcher"] for h in cfg["PreToolUse"]]
    assert any("Artifact" in m and "mcp__x__y" in m for m in matchers)


def test_publish_tools_differ_between_calls():
    """Calling build_config with two different tool lists must produce two
    different configs - if the union were frozen inside the function, both
    calls would return the same matcher regardless of the argument."""
    cfg_a = install.build_config("/x/resume_gate.py", ["Artifact"])
    cfg_b = install.build_config("/x/resume_gate.py", ["DesignSync"])
    matchers_a = [h["matcher"] for h in cfg_a["PreToolUse"]]
    matchers_b = [h["matcher"] for h in cfg_b["PreToolUse"]]
    assert matchers_a != matchers_b


def test_empty_publish_tools_adds_no_extra_handler():
    """Absent tools in a union are harmless (per DESIGN.md) - an empty list
    must not add a spurious handler with an empty or malformed matcher."""
    cfg = install.build_config("/x/resume_gate.py", [])
    non_bash = [h for h in cfg["PreToolUse"] if h["matcher"] != install.BASH_MATCHER]
    assert non_bash == []


def test_publish_tool_handler_has_no_if_condition():
    """Non-Bash publish tools are gated purely on tool name - there is no
    command to evaluate an `if` against, unlike the Bash handlers."""
    cfg = install.build_config("/x/resume_gate.py", ["Artifact"])
    non_bash = [h for h in cfg["PreToolUse"] if h["matcher"] != install.BASH_MATCHER]
    assert non_bash, "expected a publish-tool handler"
    for handler in non_bash:
        assert "if" not in handler
        for inner in handler["hooks"]:
            assert "if" not in inner


def test_session_start_handler_is_scoped_to_resume():
    cfg = install.build_config("/x/resume_gate.py", [])
    assert cfg["SessionStart"][0]["matcher"] == "resume"


def test_interpreter_is_absolute():
    """Hook PATH is not shell PATH - the installer must resolve the
    interpreter to an absolute path rather than relying on `python3` being
    found on whatever PATH the hook runs under."""
    cfg = install.build_config("/x/resume_gate.py", [])
    command = cfg["SessionStart"][0]["hooks"][0]["command"]
    assert command.startswith("/usr/bin/python3 "), command


def test_every_hook_command_invokes_the_given_script_path():
    """A stub that hard-coded some other script path, or dropped the mode
    argument, would still pass the interpreter-prefix test above - this
    checks the full command line for both entry points."""
    cfg = install.build_config("/x/resume_gate.py", [])
    session_start_cmd = cfg["SessionStart"][0]["hooks"][0]["command"]
    assert session_start_cmd == "/usr/bin/python3 /x/resume_gate.py session-start"
    for handler in cfg["PreToolUse"]:
        pre_cmd = handler["hooks"][0]["command"]
        assert pre_cmd == "/usr/bin/python3 /x/resume_gate.py pre-tool-use"


def test_install_from_the_plugin_cache_is_refused():
    """The path that ships this tool is the most dangerous one to install from.

    A plugin cache path carries a VERSION segment, so the next `/plugin
    update` replaces the directory and the hook's stored absolute path stops
    resolving. For PreToolUse, a hook that exits 2 blocks the tool call - so
    every push and merge in every project on the machine fails, with nothing
    in the error naming the cause. Whoever finds this tool will find it here
    first, which is exactly why the check has to exist rather than being a
    line in the README.
    """
    reason = install.unstable_install_reason(
        "/home/example/.claude/plugins/cache/some-marketplace/agent-traffic-control/"
        "1.16.0/plugins/agent-traffic-control/hooks/resume-gate/resume_gate.py",
        home="/home/example",
    )
    assert reason is not None
    assert install.OVERRIDE_FLAG in reason, "the refusal must name its own override"
    assert "~/.claude/tools" in reason, "the refusal must name where to put it instead"


def test_install_from_a_worktree_is_refused():
    """The original failure: installed from a scratch worktree, verified live,
    then the worktree was removed and every push on the machine broke."""
    assert install.unstable_install_reason(
        "/home/example/code/project/.claude/worktrees/scratch/tools/resume_gate.py",
        home="/home/example",
    ) is not None


def test_install_from_tmp_is_refused():
    assert install.unstable_install_reason(
        "/tmp/resume-gate/resume_gate.py", home="/home/example") is not None


def test_a_missing_script_is_refused_and_the_refusal_is_not_overridable(tmp_path):
    """Installing a path that does not exist is the same disaster as
    installing one that later stops existing, arriving sooner: a PreToolUse
    hook whose script is missing exits 2, and exit 2 blocks the tool call.

    The remedy the installer prints is a two-file `cp`; copying only
    install.py is an easy miss. Unlike the stable-path check, this one has no
    override - where a file lives is a judgement call, whether it exists is
    not.
    """
    missing = tmp_path / "resume-gate" / "resume_gate.py"
    reason = install.missing_script_reason(str(missing))
    assert reason is not None
    assert "resume_gate.py install.py" in reason, "must show copying BOTH files"
    assert install.OVERRIDE_FLAG not in reason, "a missing script is not overridable"


def test_an_existing_script_passes_the_existence_check(tmp_path):
    """The check is worthless if it also refuses a real file."""
    present = tmp_path / "resume_gate.py"
    present.write_text("# stub\n", encoding="utf-8")
    assert install.missing_script_reason(str(present)) is None


def test_a_directory_is_not_mistaken_for_the_script(tmp_path):
    """os.path.exists() would accept a directory named resume_gate.py."""
    d = tmp_path / "resume_gate.py"
    d.mkdir()
    assert install.missing_script_reason(str(d)) is not None


def test_a_symlinked_home_does_not_refuse_the_correct_directory(tmp_path):
    """main() resolves symlinks when deriving the script path, so the check
    must resolve them too - otherwise, on any system where the home directory
    sits behind a symlink (ostree-based distributions ship exactly this), a
    user standing in the recommended directory is refused and told to copy
    the files into the directory they are already in."""
    real_home = tmp_path / "var" / "home" / "example"
    (real_home / ".claude" / "tools" / "resume-gate").mkdir(parents=True)
    script = real_home / ".claude" / "tools" / "resume-gate" / "resume_gate.py"
    script.write_text("# stub\n", encoding="utf-8")

    linked_home = tmp_path / "home-example"
    linked_home.symlink_to(real_home)

    assert install.unstable_install_reason(
        str(linked_home / ".claude" / "tools" / "resume-gate" / "resume_gate.py"),
        home=str(linked_home),
    ) is None


def test_install_from_the_stable_tools_directory_is_allowed():
    """The whole check is worthless if it also refuses the recommended path."""
    assert install.unstable_install_reason(
        "/home/example/.claude/tools/resume-gate/resume_gate.py",
        home="/home/example",
    ) is None


def test_a_sibling_directory_with_the_same_prefix_is_not_mistaken_for_the_stable_root():
    """`startswith` on a bare string would accept ~/.claude/tools-old/ and
    ~/.claude/toolsomething/. The check must compare path SEGMENTS."""
    for impostor in ("/home/example/.claude/tools-backup/resume_gate.py",
                     "/home/example/.claude/toolsmith/resume_gate.py"):
        assert install.unstable_install_reason(impostor, home="/home/example") is not None, impostor


def test_the_stable_root_is_resolved_against_the_given_home_not_a_fixed_string():
    """Two different homes must produce two different verdicts for the same
    path - otherwise the check is reading a baked-in path and would pass or
    fail identically for every user."""
    path = "/home/alice/.claude/tools/resume-gate/resume_gate.py"
    assert install.unstable_install_reason(path, home="/home/alice") is None
    assert install.unstable_install_reason(path, home="/home/bob") is not None


def test_script_path_is_not_hardcoded():
    """build_config must use its script_path argument, not a baked-in path -
    calling it with a different path must change the emitted command."""
    cfg = install.build_config("/somewhere/else/resume_gate.py", [])
    command = cfg["SessionStart"][0]["hooks"][0]["command"]
    assert "/somewhere/else/resume_gate.py" in command
    assert "/x/resume_gate.py" not in command


# --- the installer as a program, in a throwaway home folder ----------------------------------------

@pytest.fixture
def home(tmp_path):
    """A home folder with the hook copied to where the README says, and somebody's settings."""
    tools = tmp_path / ".claude" / "tools" / "resume-gate"
    tools.mkdir(parents=True)
    for name in ("install.py", "resume_gate.py"):
        shutil.copy(str(HOOK / name), str(tools / name))
    return tmp_path


def installer(home, *args, **kw):
    folder = kw.get("folder", home / ".claude" / "tools" / "resume-gate")
    return subprocess.run([sys.executable, "-B", str(folder / "install.py"), "--settings",
                           str(home / ".claude" / "settings.json")] + list(args),
                          capture_output=True, text=True, timeout=60, env=dict({k: v for k, v in os.environ.items()
                          if k != "CLAUDE_CONFIG_DIR"}, HOME=str(home)))


def settings_of(home):
    return json.loads((home / ".claude" / "settings.json").read_text(encoding="utf-8"))


def first_words(run):
    assert run.returncode == 0, run.stderr
    return run.stdout.split("  ")[0]


OTHER = {"type": "command", "command": "/usr/bin/true", "timeout": 5}


def test_uninstalling_keeps_what_was_changed_since_the_installation(home):
    """The old way back was to copy last month's settings file over today's."""
    path = home / ".claude" / "settings.json"
    path.write_text('{\n    "model": "opus",\n    "note": "caf\u00e9"\n}\n', encoding="utf-8")
    assert installer(home).returncode == 0
    now = settings_of(home)
    now["theme"] = "dark"
    now["hooks"]["PreToolUse"][0]["hooks"].append(OTHER)            # a hook that shares our group
    now["hooks"]["Stop"] = [{"hooks": [OTHER]}]
    path.write_text(json.dumps(now, indent=4, ensure_ascii=False) + "\n", encoding="utf-8")
    run = installer(home, "--uninstall")
    assert run.returncode == 0 and "removed" in run.stdout, run.stderr
    assert settings_of(home) == {
        "model": "opus", "note": "caf\u00e9", "theme": "dark",
        "hooks": {"PreToolUse": [{"matcher": "^Bash$", "hooks": [OTHER]}], "Stop": [{"hooks": [OTHER]}]}}
    text = path.read_text(encoding="utf-8")
    assert '\n    "theme"' in text and "caf\u00e9" in text, "indentation and letters stay as they were"


def test_installing_and_uninstalling_leaves_an_untouched_file_byte_for_byte(home):
    path = home / ".claude" / "settings.json"
    for before in ('{\n  "model": "opus"\n}\n', '{\n\t"a": 1\n}\n', '{\n  "hooks": {\n    "Stop": []\n  }\n}\n'):
        path.write_text(before, encoding="utf-8")
        assert installer(home).returncode == 0
        assert installer(home, "--uninstall").returncode == 0
        assert path.read_text(encoding="utf-8") == before


def test_installing_again_keeps_another_hook_in_a_shared_group_and_doubles_nothing(home):
    assert installer(home).returncode == 0
    path = home / ".claude" / "settings.json"
    now = settings_of(home)
    count = len(now["hooks"]["PreToolUse"])
    now["hooks"]["PreToolUse"][1]["hooks"].insert(0, OTHER)
    path.write_text(json.dumps(now), encoding="utf-8")
    assert installer(home).returncode == 0
    after = settings_of(home)["hooks"]["PreToolUse"]
    assert {"matcher": "^Bash$", "hooks": [OTHER]} in after
    assert len(after) == count + 1 and len(settings_of(home)["hooks"]["SessionStart"]) == 1
    stamp = path.stat().st_mtime_ns
    run = installer(home)
    assert "already installed, unchanged" in run.stdout and path.stat().st_mtime_ns == stamp


def test_uninstalling_what_is_not_there_writes_nothing(home):
    path = home / ".claude" / "settings.json"
    path.write_text('{"model":   "opus"}', encoding="utf-8")
    run = installer(home, "--uninstall")
    assert run.returncode == 0 and "was not installed" in run.stdout
    assert path.read_text(encoding="utf-8") == '{"model":   "opus"}'
    path.unlink()
    assert installer(home, "--uninstall").returncode == 0 and not path.exists()


def test_a_settings_file_it_cannot_read_is_refused_and_left_alone(home):
    path = home / ".claude" / "settings.json"
    for broken in ("{", "[]", '{"hooks": []}', '{"hooks": {"PreToolUse": {}}}', '{"hooks": {"PreToolUse": ["x"]}}'):
        path.write_text(broken, encoding="utf-8")
        for args in ((), ("--uninstall",)):
            run = installer(home, *args)
            assert run.returncode == 1 and "refusing to touch" in run.stderr, (broken, args, run.stdout, run.stderr)
            assert path.read_text(encoding="utf-8") == broken


def test_a_link_stays_a_link_and_the_permissions_stay(home):
    real = home / "dotfiles.json"
    real.write_text("{}\n", encoding="utf-8")
    real.chmod(0o640)
    path = home / ".claude" / "settings.json"
    path.symlink_to(real)
    assert installer(home).returncode == 0
    assert path.is_symlink() and "resume_gate.py" in real.read_text(encoding="utf-8")
    assert real.stat().st_mode & 0o777 == 0o640


def test_a_file_that_changed_meanwhile_is_not_written_over(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{}", encoding="utf-8")
    settings, before = install.read(path)
    path.write_text('{"theme": "dark"}', encoding="utf-8")       # another program was faster
    with pytest.raises(SystemExit) as stop:
        install.write(path, dict(settings, mine=1), before)
    assert "changed while this ran" in str(stop.value)
    assert path.read_text(encoding="utf-8") == '{"theme": "dark"}'


def test_a_folder_with_a_blank_in_its_name_is_one_word(tmp_path):
    folder = tmp_path / "a b" / ".claude" / "tools" / "resume-gate"
    folder.mkdir(parents=True)
    for name in ("install.py", "resume_gate.py"):
        shutil.copy(str(HOOK / name), str(folder / name))
    assert installer(tmp_path / "a b").returncode == 0
    handler = settings_of(tmp_path / "a b")["hooks"]["PreToolUse"][-1]["hooks"][0]
    assert install.script_of(handler) == str(folder.resolve() / "resume_gate.py")
    done = subprocess.run(["sh", "-c", handler["command"]], input="not json", capture_output=True, text=True, timeout=60)
    assert "unreadable hook payload" in done.stderr, "the program itself was started"


def test_check_says_not_installed_current_and_changes_nothing(home):
    assert first_words(installer(home, "--check", folder=HOOK)) == "NOT INSTALLED"
    assert not (home / ".claude" / "settings.json").exists()
    assert installer(home).returncode == 0
    before = (home / ".claude" / "settings.json").read_bytes()
    run = installer(home, "--check", folder=HOOK)
    assert first_words(run) == "CURRENT", run.stdout
    assert (home / ".claude" / "settings.json").read_bytes() == before


def test_check_beside_the_installed_program_does_not_compare_it_with_itself(home):
    assert installer(home).returncode == 0
    run = installer(home, "--check")
    assert first_words(run) == "CANNOT COMPARE" and "plugin's own folder" in run.stdout


def test_check_sees_a_program_that_differs_and_does_not_advise_to_overwrite_it(home):
    assert installer(home).returncode == 0
    program = home / ".claude" / "tools" / "resume-gate" / "resume_gate.py"
    program.write_text(program.read_text(encoding="utf-8") + "# changed on this machine\n", encoding="utf-8")
    run = installer(home, "--check", folder=HOOK)
    assert first_words(run) == "STALE" and "compare before you replace it" in run.stdout
    line = [l.strip() for l in run.stdout.splitlines() if l.strip().startswith("diff ")][0]
    done = subprocess.run(["sh", "-c", line], capture_output=True, text=True, timeout=60)
    assert done.stdout.strip().splitlines()[-1] == "< # changed on this machine", "the printed command works"


def test_check_sees_a_missing_program(home):
    assert installer(home).returncode == 0
    (home / ".claude" / "tools" / "resume-gate" / "resume_gate.py").unlink()
    run = installer(home, "--check", folder=HOOK)
    assert first_words(run) == "STALE" and "the program is missing" in run.stdout


def test_check_knows_the_hook_behind_a_wrapper_and_names_what_was_taken_out(home):
    """A real set-up: another interpreter, a wrapper script, and only some of the entries."""
    program = str(home / ".claude" / "tools" / "resume-gate" / "resume_gate.py")
    full = install.build_config(program, install.DEFAULT_PUBLISH_TOOLS)
    for start in ("/bin/sh /opt/hooks/launch.sh %s", "/opt/hooks/hook-python '%s'", "sh -c 'exec python3 %s \"$@\"' _"):
        ours = [{"matcher": full["PreToolUse"][-1]["matcher"],
                 "hooks": [{"type": "command", "command": start % program + " pre-tool-use"}]}]
        (home / ".claude" / "settings.json").write_text(json.dumps({"hooks": {
            "SessionStart": full["SessionStart"], "PreToolUse": ours}}), encoding="utf-8")
        run = installer(home, "--check", folder=HOOK)
        assert first_words(run) == "STALE", run.stdout
        assert "not in the settings as this installer writes them: Bash(git push:*)" in run.stdout and "on purpose" in run.stdout
        assert "started by" in run.stdout and "list of publishing tools" not in run.stdout, run.stdout
        assert "is not started with" not in run.stdout, run.stdout
        assert "cannot tell from here" in run.stdout, run.stdout
        assert "removed" in installer(home, "--uninstall").stdout
        assert settings_of(home) == {}


def changed(home, change):
    """What --check says after `change(settings)` on a fresh installation."""
    path = home / ".claude" / "settings.json"
    if not path.exists():
        assert installer(home).returncode == 0
        (home / "as-installed.json").write_text(path.read_text())
    settings = json.loads((home / "as-installed.json").read_text())
    change(settings)
    path.write_text(json.dumps(settings))
    return installer(home, "--check", folder=HOOK).stdout


def every(settings, **values):
    for groups in settings["hooks"].values():
        for g in groups:
            for h in g["hooks"]:
                for key, value in values.items():
                    h[key] = value(h) if callable(value) else value


def test_check_knows_entries_that_claude_code_would_run(home):
    """Written another way, but they work: calling that STALE sends somebody to repair a sound hook."""
    def matcher(text):
        def change(s):
            for g in s["hooks"]["PreToolUse"][:-1]:
                g["matcher"] = text
        return change
    for text in ("Bash", "Bash|Write", "Bash, Write", "*", "Bash.*"):
        assert changed(home, matcher(text)).startswith("CURRENT  "), text
    said = changed(home, lambda s: every(s, command=lambda h: h["command"].replace(str(home), "$HOME")))
    assert said.startswith("CURRENT  ") and "missing" not in said, said
    said = changed(home, lambda s: every(s, args=lambda h: h["command"].split()[1:], command="/usr/bin/python3"))
    assert said.startswith("CURRENT  "), said


def test_quotes_around_the_path_are_no_other_way_to_start_it(home):
    """A folder with a blank in its name: --check said "started by /usr/bin/python3 '"."""
    program = str(home / ".claude" / "tools" / "resume-gate" / "resume_gate.py")
    said = changed(home, lambda s: every(s, command=lambda h: h["command"].replace(program, "'%s'" % program)))
    assert said.startswith("CURRENT  ") and "started by" not in said, said


def test_check_knows_entries_that_never_run_or_cannot_ask(home):
    def first(**values):
        return lambda s: s["hooks"]["PreToolUse"][0].update(values)
    for text in ("Bash(git *)", "^BashOutput$", "Write", "(", "(?i)^bash$", r"\ABash\Z"):
        said = changed(home, first(matcher=text))
        assert said.startswith("STALE  ") and "Bash(git push:*): the matcher" in said, text
    said = changed(home, lambda s: s["hooks"]["SessionStart"][0].update(matcher="startup"))
    assert said.startswith("STALE  ") and "SessionStart: the matcher 'startup' never lets it run" in said
    said = changed(home, lambda s: s["hooks"].update(PostToolUse=s["hooks"].pop("PreToolUse")))
    assert said.startswith("STALE  ") and "it stands under PostToolUse" in said
    for mode in ("", "session-start"):              # no mode makes the program exit 2, which blocks every call
        said = changed(home, lambda s: every(s, command=lambda h: h["command"].replace("pre-tool-use", mode)))
        assert said.startswith("STALE  ") and "is not started with pre-tool-use" in said, mode
    program = str(home / ".claude" / "tools" / "resume-gate" / "resume_gate.py")
    said = changed(home, lambda s: s["hooks"]["PreToolUse"][0]["hooks"][0].update(command="/usr/bin/python3 pre-tool-use " + program))
    assert said.startswith("CANNOT COMPARE  ") and "cannot tell from here" in said, said
    for good in ("sh -c 'python3 %s' MODE", "python3 '%s' MODE || echo 'resume_gate.py failed' >&2", "python3 '%s' MODE 2>>$HOME/resume_gate.py.log",
                 "M=MODE; python3 '%s' $M", "/opt/launch.sh MODE '%s'"):              # the first never gets its mode, the others do
        said = changed(home, lambda s: every(s, command=lambda h: (good % program).replace("MODE", h["command"].split()[-1])))
        assert said.startswith("CANNOT COMPARE  ") and "is not started with" not in said, said
    said = changed(home, lambda s: every(s, args=lambda h: [program, "'%s'" % h["command"].split()[-1]], command="/usr/bin/python3"))
    assert said.startswith("STALE  ") and "is not started with pre-tool-use" in said, said
    for extra in ("--mode pre-tool-use", "x pre-tool-use", "pre-tool-use-now"):     # the program reads its first word and no other
        said = changed(home, lambda s: every(s, command=lambda h: h["command"].replace("pre-tool-use", extra)))
        assert said.startswith("STALE  ") and "is not started with pre-tool-use" in said, said
        said = changed(home, lambda s: every(s, args=lambda h: [program] + (extra.split() if h["command"].endswith("use") else ["session-start"]),
                                             command="/usr/bin/python3"))
        assert said.startswith("STALE  ") and "is not started with pre-tool-use" in said, said
    for good in ("'pre-tool-use'", '"pre-tool-use"', "pre-tool-use || true", "pre-tool-use; true"):
        said = changed(home, lambda s: every(s, command=lambda h: h["command"].replace("pre-tool-use", good)))
        assert "is not started with" not in said, said
    for key in ("async", "asyncRewake"):
        said = changed(home, lambda s: every(s, **{key: True}))
        assert said.startswith("STALE  ") and "cannot ask" in said, key
    said = changed(home, lambda s: s["hooks"]["SessionStart"][0]["hooks"][0].update({"if": "Bash(git push:*)"}))
    assert said.startswith("STALE  ") and "never runs such an entry" in said, said
    for text in ('"~/.claude/tools/resume-gate/resume_gate.py"', "'$HOME/.claude/tools/resume-gate/resume_gate.py'"):
        said = changed(home, lambda s: every(s, command=lambda h: h["command"].replace(program, text)))
        assert said.startswith("STALE  ") and "the program is missing" in said, said
    said = changed(home, lambda s: every(s, args=lambda h: ["~/.claude/tools/resume-gate/resume_gate.py", h["command"].split()[-1]],
                                         command="/usr/bin/python3"))           # no shell, so nothing expands ~
    assert said.startswith("STALE  ") and "the program is missing" in said, said
    said = changed(home, lambda s: every(s, args=[]))       # the whole line in `command`: no such program
    assert said.startswith("STALE  ") and "must be one program" in said, said
    said = changed(home, lambda s: every(s, command=lambda h: h["command"].replace(program, '"$CLAUDE_PROJECT_DIR"/resume_gate.py')))
    assert said.startswith("CANNOT COMPARE  ") and "cannot follow this path" in said, said


def test_installing_names_what_it_replaced(home):
    program = str(home / ".claude" / "tools" / "resume-gate" / "resume_gate.py")
    both = "/usr/bin/true --greet; /usr/bin/python3 %s session-start" % program
    changed(home, lambda s: s["hooks"]["SessionStart"][0]["hooks"][0].update(command=both))
    said = installer(home).stdout
    assert "replaced these entries" in said and both in said, said
    assert "replaced these entries" not in installer(home).stdout


def test_a_settings_file_that_somebody_locked_is_left_alone(home):
    assert installer(home).returncode == 0
    path = home / ".claude" / "settings.json"
    before = path.read_text()
    path.chmod(0o444)
    if os.access(str(path), os.W_OK):
        pytest.skip("this user may write everything")
    for args in ((), ("--uninstall",)):
        run = installer(home, *args)
        assert run.returncode == 1 and "read-only" in run.stderr and path.read_text() == before


def test_it_names_what_it_took_out_and_the_way_back_for_another_settings_file(home):
    other = str(home / "project settings.json")
    said = installer(home, "--settings", other).stdout
    assert "--uninstall --settings '%s'" % other in said, said
    assert "resume_gate.py session-start" in installer(home, "--uninstall", "--settings", other).stdout


def test_somebody_elses_hook_with_a_similar_name_is_not_ours():
    for command in ("python3 /x/my_resume_gate.py", "python3 /x/resume_gate.pyc", "echo resume_gate", ""):
        assert install.script_of({"type": "command", "command": command}) is None, command
    for odd in (None, "resume_gate.py", 7, {}):
        assert install.script_of(odd) is None


# --- publishing tools, by pattern -----------------------------------------------------------------

ID = "0b1c2d3e-1111-4222-8333-444455556666"        # made up
PUBLISHES = (["Artifact", "ShareOnboardingGuide", "DesignSync",
              "mcp__claude_ai_Atlassian__createConfluencePage", "mcp__claude_ai_Atlassian__updateConfluencePage",
              "mcp__claude_ai_Google_Drive__create_file", "mcp__claude_ai_Gmail__create_draft"] +
             ["mcp__%s__%s" % (ID, end) for end in install.CONNECTOR_PUBLISH_TOOLS] +
             ["mcp__some-artifacts__publish_files", "mcp__plugin_mail_mail__send_message", "mcp__a__b__reply"])
STAYS_SILENT = (["mcp__%s__%s" % (ID, end) for end in (
                    "get_draft", "list_drafts", "delete_draft", "search_threads", "get_thread", "read_artifact",
                    "list_files", "list_events", "slack_search_channels", "reply_all_settings", "create_drafts_folder")] +
                ["mcp__ccd_session_mgmt__send_message", "mcp__ccd_session__start_session", "SendMessage",
                 "mcp__claude-code-remote__send_message", "mcp__terminal__run_in_terminal", "ArtifactData",
                 "mcp__some_browser__computer", "Bash", "BashOutput", "Edit", "Read", "Agent", "send_message"])


def test_the_pattern_finds_what_publishes_and_nothing_that_only_reads():
    matcher = install.build_config("/x/resume_gate.py", install.DEFAULT_PUBLISH_TOOLS)["PreToolUse"][-1]["matcher"]
    assert re.search(r"[^\w\-, |]", matcher), "Claude Code would read it as a list of exact names"
    for name in PUBLISHES:
        assert re.search(matcher, name), name
    for name in STAYS_SILENT:
        assert not re.search(matcher, name), name


def test_the_pattern_means_the_same_in_javascript():
    """Claude Code tests a matcher with RegExp.prototype.test, not with Python's re."""
    node = shutil.which("node")
    if not node:
        pytest.skip("no node here; GitHub's runner has it")
    matcher = install.build_config("/x/resume_gate.py", install.DEFAULT_PUBLISH_TOOLS)["PreToolUse"][-1]["matcher"]
    code = "const [m, ...n] = JSON.parse(process.argv[1]); const r = new RegExp(m); console.log(JSON.stringify(n.map(x => r.test(x))))"
    done = subprocess.run([node, "-e", code, json.dumps([matcher] + PUBLISHES + STAYS_SILENT)],
                          capture_output=True, text=True, timeout=60, check=True)
    assert json.loads(done.stdout) == [True] * len(PUBLISHES) + [False] * len(STAYS_SILENT)


def test_the_list_is_printed_before_it_is_written(home):
    run = installer(home)
    for name in install.OWN_PUBLISH_TOOLS + install.CONNECTOR_PUBLISH_TOOLS:
        assert name in run.stdout, name
    assert "--uninstall" in run.stdout and ".bak" not in run.stdout
