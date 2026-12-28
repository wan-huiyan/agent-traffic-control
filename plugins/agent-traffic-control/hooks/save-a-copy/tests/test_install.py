"""install.py: only this hook's own entry changes, and the hook runs from a copy nothing
else can move. Everything here has a throwaway HOME; the real one is never named."""
import json
import os
import subprocess
import sys

import pytest

import install as ins
from conftest import HOOK

OTHERS = {
    "model": "x", "env": {"NAME": "é"}, "permissions": {"allow": ["Bash(ls:*)"]},
    "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "echo one"}]},
                             {"matcher": "Write", "hooks": [{"type": "command", "command": "echo two"}]}],
              "Stop": [{"hooks": [{"type": "command", "command": "echo stop"}]}]}}


@pytest.fixture
def home(tmp_path):
    h = tmp_path / "a home"
    (h / ".claude").mkdir(parents=True)

    def run(*args):
        p = subprocess.run([sys.executable, str(HOOK / "install.py")] + list(args), env=dict({k: v for k, v in os.environ.items() if k != "CLAUDE_CONFIG_DIR"}, HOME=str(h)),
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        run.rc, run.out = p.returncode, p.stdout.decode()
        return run.out
    run.settings = h / ".claude" / "settings.json"
    run.program = h / ".claude" / "tools" / "save-a-copy" / "save_a_copy.py"
    run.read = lambda: json.loads(run.settings.read_text(encoding="utf-8"))
    run.put = lambda value, **kw: run.settings.write_text(json.dumps(value, **kw) + "\n", encoding="utf-8")
    return run


def test_there_and_back_leaves_the_file_as_it_was(home):
    home.put(OTHERS, indent=4, ensure_ascii=False)
    os.chmod(str(home.settings), 0o640)
    before = home.settings.read_bytes()
    assert home("--check").startswith("NOT INSTALLED") and not home.program.exists()
    home()
    assert home.rc == 0 and home("--check").startswith("CURRENT")
    now = home.read()
    assert now["hooks"]["PreToolUse"][:2] == OTHERS["hooks"]["PreToolUse"] and len(now["hooks"]["PreToolUse"]) == 3
    assert now["hooks"]["Stop"] == OTHERS["hooks"]["Stop"]
    assert home.program.read_bytes() == ins.SCRIPT.read_bytes()
    assert oct(home.settings.stat().st_mode & 0o777) == "0o640"
    home("--uninstall")
    assert home.rc == 0 and home.settings.read_bytes() == before and not home.program.parent.exists()
    assert home("--check").startswith("NOT INSTALLED")


def test_the_entry(home, monkeypatch):
    home()
    (group,) = home.read()["hooks"]["PreToolUse"]
    assert group["matcher"] == "^Bash$" and "if" not in group
    (h,) = group["hooks"]
    assert h["timeout"] == 40 and str(home.program) in h["command"] and str(HOOK) not in h["command"]
    # Claude Code throws away what a hook says after its timeout, so the hook must give up sooner
    monkeypatch.setenv("SAVE_A_COPY_SECONDS", "999")
    p = subprocess.run([sys.executable, "-c", "import save_a_copy; print(save_a_copy.SECONDS)"], cwd=str(HOOK),
                       stdout=subprocess.PIPE)
    assert float(p.stdout) == 30 < h["timeout"] - 5


def test_what_changed_after_the_installation_stays(home):
    home.put(OTHERS)
    home()
    s = home.read()
    s["model"] = "y"
    s["hooks"]["PreToolUse"].insert(0, {"matcher": "Edit", "hooks": [{"type": "command", "command": "echo later"}]})
    s["hooks"]["PreToolUse"][-1]["hooks"].append({"type": "command", "command": "echo joined our group"})
    home.put(s)
    home("--uninstall")
    left = home.read()
    assert left["model"] == "y"
    commands = [h["command"] for g in left["hooks"]["PreToolUse"] for h in g["hooks"]]
    assert commands == ["echo later", "echo one", "echo two", "echo joined our group"]


def test_a_group_shared_with_others_keeps_its_matcher(home):
    home.put({"hooks": {"PreToolUse": [{"matcher": "Bash|Write", "hooks": [
        {"type": "command", "command": "echo one"},
        {"type": "command", "command": "python3 /old/checkout/save_a_copy.py"}]}]}})
    assert home("--check").startswith("STALE")
    home()
    first, second = home.read()["hooks"]["PreToolUse"]
    assert first == {"matcher": "Bash|Write", "hooks": [{"type": "command", "command": "echo one"}]}
    assert second["matcher"] == "^Bash$" and "/old/checkout" not in json.dumps(second)


def test_again_writes_nothing(home):
    home.put(OTHERS)
    home()
    stamp = home.settings.stat()
    assert "unchanged" in home() and home.settings.stat().st_ino == stamp.st_ino
    home("--uninstall")
    stamp = home.settings.stat()
    assert "was not installed" in home("--uninstall") and home.settings.stat().st_ino == stamp.st_ino


def test_check_looks_for_the_program_where_the_entry_points(home, tmp_path):
    """Installed with --deploy-dir and then deleted: --check spoke only of another place, and python blocks every matching call."""
    there = tmp_path / "a folder" / "save_a_copy.py"
    there.parent.mkdir()
    def entry(command):
        home("--uninstall")
        home.put({"hooks": {"PreToolUse": [{"matcher": "^Bash$", "hooks": [{"type": "command", "command": command}]}]}})
        return home("--check")
    for command in ("python3 /missing/custom/save_a_copy.py", "python3 '%s'" % there, 'python3 "$HOME/nowhere/save_a_copy.py"'):
        assert entry(command).startswith("STALE") and "the program is missing" in home.out, command
    there.write_text("print()")
    assert entry("python3 '%s'" % there).startswith("STALE") and "somewhere else" in home.out and "missing" not in home.out


def test_a_link_where_the_program_belongs_becomes_a_file_of_its_own(home, tmp_path):
    theirs = tmp_path / "checkout.py"
    theirs.write_text("# somebody's checkout")
    home.program.parent.mkdir(parents=True)
    home.program.symlink_to(theirs)
    assert home() and home.rc == 0
    assert not home.program.is_symlink() and theirs.read_text() == "# somebody's checkout"
    assert home("--check").startswith("CURRENT")


def test_an_entry_with_args_is_ours_too(home, tmp_path):
    """--check said NOT INSTALLED, and uninstalling another settings file deleted the program that this entry starts."""
    two = str(tmp_path / "two.json")
    home("--settings", two)
    home.put({"hooks": {"PreToolUse": [{"matcher": "^Bash$", "hooks": [
        {"type": "command", "command": "/usr/bin/python3", "args": [str(home.program)]}]}]}})
    assert home("--check").startswith("STALE") and "missing" not in home.out
    home("--uninstall", "--settings", two)
    assert home.program.exists()
    home()
    assert len(home.read()["hooks"]["PreToolUse"]) == 1


def test_what_is_taken_out_is_named_and_a_changed_program_is_kept(home):
    home()
    s = home.read()
    both = "/usr/bin/true --my-log; " + s["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
    for how in ((), ("--uninstall",)):
        home()
        s = home.read()
        s["hooks"]["PreToolUse"][0]["hooks"][0]["command"] = both
        home.put(s)
        assert "--my-log" in home(*how), home.out
    home()
    assert "--my-log" not in home() and "kept" not in home.out
    home.program.write_text("# my own limit\n")
    assert "kept the program that was there" in home()
    kept = [p for p in home.program.parent.iterdir() if p.name.startswith("save_a_copy.before-")]
    assert len(kept) == 1 and kept[0].read_text() == "# my own limit\n" and str(kept[0]) in home.out


def test_check_reads_the_path_as_sh_does(home):
    home()
    for command in ("python3 ~/%s", 'python3 "$HOME"/%s', 'python3 "$HOME/%s"', "sh -c '/usr/bin/python3 ~/%s'"):
        s = home.read()
        s["hooks"]["PreToolUse"][0]["hooks"][0]["command"] = command % home.program.relative_to(home.program.parents[3])
        home.put(s)
        assert home("--check").startswith("STALE") and "missing" not in home.out, home.out
        assert ("somewhere else" in home.out) == command.startswith("sh"), home.out


def test_check_tells_what_is_stale(home):
    home()
    home.program.write_text("# older\n")
    assert home("--check").startswith("STALE") and "differs" in home.out
    home.program.unlink()
    assert home("--check").startswith("STALE") and "missing" in home.out
    home()
    assert home("--check").startswith("CURRENT")
    s = home.read()
    s["hooks"]["PreToolUse"][0]["if"] = "Bash(git *)"       # there it disables the hook without a word
    home.put(s)
    assert home("--check").startswith("STALE")
    s = home.read()
    del s["hooks"]["PreToolUse"][0]["if"]
    s["disableAllHooks"] = True
    home.put(s)
    assert "WARNING" in home("--check") and home.out.startswith("CURRENT")


def test_other_settings_file_and_a_link(home, tmp_path):
    real = tmp_path / "dotfiles.json"
    real.write_text("{\n  \"model\": \"x\"\n}\n")
    link = tmp_path / "settings.json"
    link.symlink_to(real)
    home("--settings", str(link))
    assert home.rc == 0 and link.is_symlink() and "save_a_copy" in real.read_text()
    assert not home.settings.exists()
    home("--settings", str(link), "--uninstall")
    assert link.is_symlink() and json.loads(real.read_text()) == {"model": "x"}


@pytest.mark.parametrize("text", ["{not json", "[]", "{\"hooks\": []}", "{\"hooks\": {\"PreToolUse\": {}}}",
                                  "{\"hooks\": {\"PreToolUse\": [\"x\"]}}",
                                  "{\"model\": \"\\ud800\"}"])
def test_a_file_it_does_not_understand_is_left_alone(home, text):
    home.settings.write_text(text)
    for args in ((), ("--uninstall",), ("--check",)):
        home(*args)
        assert home.rc != 0 and "refusing" in home.out and "Traceback" not in home.out
    assert home.settings.read_text() == text and not home.program.exists()


def test_a_change_made_meanwhile_is_not_overwritten(tmp_path):
    p = tmp_path / "settings.json"
    p.write_text("{\"a\": 1}")
    settings, before = ins.read(p)
    p.write_text("{\"a\": 2}")
    with pytest.raises(SystemExit):
        ins.write(p, settings, before)
    assert p.read_text() == "{\"a\": 2}"


def test_a_failed_write_leaves_the_old_file(tmp_path, monkeypatch):
    p = tmp_path / "settings.json"
    p.write_text("{\"a\": 1}")

    def full(*a):
        raise OSError("disk full")
    monkeypatch.setattr(os, "replace", full)
    with pytest.raises(OSError):
        ins.replace(p, b"half")
    assert p.read_text() == "{\"a\": 1}" and os.listdir(str(tmp_path)) == ["settings.json"]


def test_uninstall_says_how_to_reach_copies_without_the_program(home):
    home()
    home("--uninstall")
    assert "git for-each-ref refs/save-a-copy" in home.out and "git show <ref>:<path>" in home.out


def test_the_program_stays_while_the_usual_settings_use_it(home, tmp_path):
    other = tmp_path / "other.json"
    other.write_text("{}")
    home()
    home("--uninstall", "--settings", str(other))
    assert home.rc == 0 and home.program.exists() and "stays" in home.out
    assert home("--check").startswith("CURRENT")
    home("--settings", str(other))
    home("--uninstall", "--settings", str(other))
    assert home("--check").startswith("CURRENT") and "save_a_copy" not in other.read_text()
    home("--settings", str(other))
    home.settings.write_text("{not json")                       # unreadable: it may use the program
    home("--uninstall", "--settings", str(other))
    assert home.rc == 0 and home.program.exists() and "Traceback" not in home.out
    assert "save_a_copy" not in other.read_text()


def test_the_program_stays_while_any_other_settings_file_uses_it(home, tmp_path):
    """Two files of --settings, or one beside the usual one: the first uninstall took the program from both."""
    one, two = str(tmp_path / "one.json"), str(tmp_path / "two.json")
    home("--settings", one)
    home("--settings", two)
    home("--uninstall", "--settings", one)
    assert home.program.exists() and "stays" in home.out
    assert home("--check", "--settings", two).startswith("CURRENT")
    home()
    home("--uninstall")
    assert home.program.exists() and home("--check", "--settings", two).startswith("CURRENT")
    home("--uninstall", "--settings", two)
    assert not home.program.parent.exists()


def test_the_program_stays_while_a_usual_entry_made_by_hand_uses_it(home, tmp_path):
    other = tmp_path / "other.json"
    home("--settings", str(other))
    home.settings.write_text(other.read_text())                 # the list beside the program does not know
    home("--uninstall", "--settings", str(other))
    assert home.program.exists() and home("--check").startswith("CURRENT")


def test_the_program_stays_if_nobody_wrote_down_who_uses_it(home):
    home()
    (home.program.parent / ins.USERS).unlink()
    home()                                                      # it cannot know the others afterwards either
    home("--uninstall")
    assert home.rc == 0 and home.program.exists() and "stays" in home.out


def test_a_hook_with_a_longer_name_is_somebody_elses(home):
    theirs = {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [
        {"type": "command", "command": "/x/autosave_a_copy.py --log"},
        {"type": "command", "command": "python3 /me/dont_save_a_copy.py"}]}]}}
    home.put(theirs)
    assert home("--check").startswith("NOT INSTALLED")
    home()
    assert home("--check").startswith("CURRENT") and home.read()["hooks"]["PreToolUse"][0] == theirs["hooks"]["PreToolUse"][0]
    home("--uninstall")
    assert home.read() == theirs
