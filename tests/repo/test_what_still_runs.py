"""what_still_runs.py: a made-up list of programs and made-up session files, nothing of this computer."""
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[2] / ("plugins/agent-traffic-control/skills/"
                                              "usage-limit-handoff-one-page-with-paste-in-starters/scripts/what_still_runs.py")
spec = importlib.util.spec_from_file_location("what_still_runs", HERE)
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)

PS = """
   10     1    02:00:00 /opt/tool/claude --args
   11    10    01:59:30 node /opt/server.js
   12    10       25:00 /bin/zsh -c source /x/snap.sh && eval './tests.sh all' && pwd
   13    12       25:00 /bin/bash /work/tests.sh all
   14    12       00:03 sleep 20
   20     1  1-01:00:00 /opt/tool/claude --args
   21    20  1-00:59:50 node /opt/server.js
   30     1    03:00:00 /opt/tool/claude --args
   31    30       10:00 /bin/zsh -c source /x/snap.sh && eval 'until grep -q done log; do sleep 9; done'
   32    31       00:02 sleep 9
   40     1    15:00:00 /usr/local/bin/python3 /work/feeder.py run
"""


NOW = 1_800_000_000


def run(tmp_path, states, ps=PS, also=(), own=999, **more):
    for pid, (name, status) in states.items():
        (tmp_path / f"{pid}.json").write_text(json.dumps(dict(pid=pid, name=name, status=status, cwd="/work", **more)))
    table, out = tool.programs(ps), io.StringIO()
    running, unread = tool.sessions(tmp_path, table)
    code = tool.report(table, running, unread, list(also), own, 150, out, NOW)
    return code, out.getvalue()


ALL = {10: ("Tests", "idle"), 20: ("Quiet", "idle"), 30: ("Waiter", "idle")}


class WhatStillRuns(unittest.TestCase):
    def setUp(self):
        held = tempfile.TemporaryDirectory()
        self.addCleanup(held.cleanup)
        self.folder = Path(held.name)

    def test_a_session_whose_turn_is_over_still_shows_its_program(self):
        code, said = run(self.folder, ALL)
        assert code == 3
        assert "Tests  (pid 10, /work)\n  RUNS           25 min  bash /work/tests.sh all\n" in said

    def test_a_waiting_loop_is_named_and_not_its_sleep(self):
        said = run(self.folder, ALL)[1]
        assert "a loop that waits: 'until grep -q done log" in said
        assert not any(line.split("min  ")[-1].startswith("sleep") for line in said.splitlines())

    def test_what_began_with_the_session_is_shown_and_never_all_clear(self):
        """The first version only counted these. On a busy computer all seven it hid were work, not tool servers."""
        code, said = run(self.folder, {20: ("Quiet", "idle")})
        assert code == 4 and "  EARLY      1 x  node /opt/server.js  (Quiet)" in said

    def test_the_same_tool_server_in_many_sessions_is_one_line(self):
        code, said = run(self.folder, ALL)
        assert code == 3 and said.count("node /opt/server.js") == 1 and "2 x  node /opt/server.js  (Quiet, Tests)" in said

    def test_a_command_of_the_bash_tool_is_work_even_in_the_first_seconds(self):
        ps = PS + "   22    20  1-00:59:55 /bin/zsh -c source /h/.claude/shell-snapshots/s.sh && eval './long.sh' && pwd\n" \
                  "   23    22  1-00:59:55 /bin/bash ./long.sh\n"
        code, said = run(self.folder, {20: ("Quiet", "idle")}, ps=ps)
        assert code == 3 and "RUNS      24 h 59 min  bash ./long.sh\n" in said

    def test_nothing_at_all_is_the_only_all_clear(self):
        code, said = run(self.folder, {40: ("Alone", "idle")})
        assert code == 0 and "1 sessions running, 0 lines that run or are busy, 0 early, 0 unknown" in said

    def test_a_number_that_went_to_another_program_is_unknown(self):
        began = (NOW - 15 * 3600) * 1000
        assert run(self.folder, {40: ("Alone", "idle")}, startedAt=began)[0] == 0
        code, said = run(self.folder, {40: ("Alone", "idle")}, startedAt=began - 86400_000)
        assert code == 4 and "UNKNOWN  Alone: program 40 did not begin when this session did" in said

    def test_passwords_and_keys_are_not_printed(self):
        made_up = "hunter" + "2hunter2"
        for command in ("run --api-key %s x", "run --token=%s x", "X_TOKEN=%s run x", "curl -H 'Authorization: Bearer %s' x",
                        "psql postgres://me:%s@host/x", "run '{\"password\": \"%s\"}' x", "run gh" + "p_%s x", "run s" + "k-%s x"):
            said = tool.short(command % made_up, 150)
            assert "hunter" not in said and "***" in said and said.endswith("x"), said
        for command in ("python3 count_tokens.py --all", "pytest tests/test_key_holder.py", "git push origin key-colours"):
            assert tool.short(command, 150) == command
        assert "hunt" not in tool.short("run --token " + made_up, 20), "cut first, half of it would stay"

    def test_a_quoted_password_with_spaces_is_hidden_whole(self):
        for command in ('run --password "correct horse battery" x', "run --password 'correct horse battery' x", 'run --password="correct horse battery" x',
                        'run "--password=correct horse battery" x', """run '{"password": "correct horse battery"}' x""", 'run --password "correct \\"horse\\" battery" x',
                        """eval 'run --password '"'"'correct horse battery'"'"' x""", """eval 'run --password '\\''correct horse battery'\\'' x""",
                        'run "{\\"password\\": \\"correct horse battery\\"}" x'):
            said = tool.short(command, 150)
            assert not any(w in said for w in ("correct", "horse", "battery")) and "***" in said and said.endswith("x"), said
        assert "battery" not in tool.short('run --password "correct horse battery', 150), "a quote that never closes"

    def test_each_name_for_a_password_is_known_as_an_option_too(self):
        for name in ("--passphrase", "--passwd", "--password", "--pass", "--db-pass", "--credentials", "--api-key", "--auth-token", "-passphrase"):
            for command in ("gpg %s correct-horse x", 'gpg %s "correct horse" x', "gpg %s=correct-horse x", 'gpg "%s=correct horse" x'):
                said = tool.short(command % name, 150)
                assert "horse" not in said and said.endswith("x"), said
        for command in ("make --bypass everything", "run --passes 1000000"):
            assert tool.short(command, 150) == command

    def test_two_jobs_below_one_shell_are_two_lines(self):
        ps = PS + "   33    30       08:00 /bin/zsh -c source /x/snap.sh && eval 'python3 watcher.py & python3 feeder.py & wait'\n" \
                  "   34    33       08:00 python3 watcher.py\n   35    33       08:00 python3 feeder.py\n"
        code, said = run(self.folder, {30: ("Waiter", "idle")}, ps=ps)
        assert code == 3 and "8 min  python3 watcher.py\n" in said and "8 min  python3 feeder.py\n" in said

    def test_a_waiting_part_beside_a_job_is_not_lost(self):
        script = "/bin/zsh -c source /x/snap.sh && eval '(sleep 900; ./later.sh) & python3 now.py'"
        ps = PS + f"   33    30       08:00 {script}\n   34    33       08:00 {script}\n   35    34       08:00 sleep 900\n   36    33       08:00 python3 now.py\n"
        said = run(self.folder, {30: ("Waiter", "idle")}, ps=ps)[1]
        assert "python3 now.py\n" in said and "a loop that waits: '(sleep 900; ./later.sh)" in said

    def test_a_program_inside_tmux_is_found_by_its_word(self):
        ps = PS + "   60     1    05:00:00 tmux new -d\n   61    60    05:00:00 -bash\n   62    61    04:00:00 python3 /work/harvest.py\n"
        code, said = run(self.folder, {40: ("Alone", "idle")}, ps=ps, also=["harvest"])
        assert code == 3 and "no session above it  (pid 62)" in said

    def test_what_a_session_started_is_not_shown_twice_for_its_word(self):
        said = run(self.folder, ALL, also=["tests.sh"])[1]
        assert said.count("tests.sh") == 1 and "no session above it" not in said

    def test_asking_for_a_word_does_not_find_the_question(self):
        ps = PS + "   70     1    05:00:00 -zsh\n   71    70       00:01 python3 what_still_runs.py --also harvest\n"
        code, said = run(self.folder, {40: ("Alone", "idle")}, ps=ps, also=["harvest"], own=71)
        assert code == 0 and "what_still_runs" not in said

    def test_a_long_command_is_cut_to_the_width(self):
        assert tool.short("run " + "x" * 90, 40) == "run " + "x" * 33 + "..."

    def test_a_session_in_a_turn_is_busy_even_with_no_program(self):
        code, said = run(self.folder, {20: ("Quiet", "busy")})
        assert code == 3 and "BUSY     in the middle of a turn" in said

    def test_a_state_it_does_not_know_is_unknown_and_not_finished(self):
        code, said = run(self.folder, {20: ("Quiet", "compacting")})
        assert code == 4 and "UNKNOWN  Quiet: state 'compacting'" in said

    def test_a_damaged_file_counts_only_while_its_program_runs(self):
        (self.folder / "20.json").write_text('{"pid": 20, "name')
        (self.folder / "77.json").write_text('{"pid": 77, "name')
        code, said = run(self.folder, {10: ("Tests", "idle")})
        assert code == 4 and "20.json" in said and "77.json" not in said

    def test_the_file_of_an_ended_session_is_no_session(self):
        code, said = run(self.folder, {88: ("Gone", "busy")})
        assert code == 4 and "Gone" not in said and "nothing is proved" in said

    def test_no_session_at_all_is_not_all_clear(self):
        assert run(self.folder, {})[0] == 4

    def test_a_program_without_a_session_shows_only_when_asked_for(self):
        quiet = {20: ("Quiet", "idle")}
        assert "--also WORD" in run(self.folder, quiet)[1]
        code, said = run(self.folder, quiet, also=["feeder"])
        assert code == 3 and "no session above it  (pid 40)" in said and "python3 /work/feeder.py run" in said

    def test_it_does_not_report_itself(self):
        ps = PS + "   50    20       00:01 /bin/zsh -c eval 'python3 what_still_runs.py'\n   51    50       00:01 python3 what_still_runs.py\n"
        code, said = run(self.folder, {20: ("Quiet", "busy")}, ps=ps, own=51)
        assert code == 4 and "what_still_runs" not in said

    def test_a_job_beside_this_program_in_the_same_command_is_shown(self):
        ps = PS + "   50    20       00:09 /bin/zsh -c source /x/snap.sh && eval 'python3 watcher.py & python3 what_still_runs.py | grep RUNS'\n" \
                  "   51    50       00:01 python3 what_still_runs.py\n   52    50       00:09 python3 watcher.py\n" \
                  "   53    51       00:00 ps -Awwo pid=\n   54    50       00:01 grep RUNS\n"
        code, said = run(self.folder, {20: ("Quiet", "busy")}, ps=ps, own=51)
        assert code == 3 and said.count("RUNS  ") == 1 and "python3 watcher.py\n" in said, said

    def test_the_age_is_read_with_days_and_without(self):
        assert [tool.seconds(a) for a in ("00:07", "02:03", "1:00:00", "2-01:00:00")] == [7, 123, 3600, 176400]

    def test_the_real_list_of_programs_shows_a_child_of_this_one(self):
        """The rest uses a made-up list. This one asks the real `ps`, so GitHub's Linux and a Mac both prove it."""
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.addCleanup(child.wait)
        self.addCleanup(child.kill)
        (self.folder / "own.json").write_text(json.dumps(dict(pid=os.getpid(), name="Tests", status="busy", cwd="/work")))
        done = subprocess.run([sys.executable, str(HERE), "--sessions", str(self.folder)], capture_output=True, text=True, timeout=60)
        assert "1 sessions running" in done.stdout and "UNKNOWN" not in done.stdout, done.stdout + done.stderr
        listed = subprocess.run(["ps", "-Awwo", "pid=,ppid=,etime=,command="], capture_output=True, text=True, timeout=60, check=True)
        table = tool.programs(listed.stdout)
        parent, age, command = table[child.pid]
        assert parent == os.getpid() and age < 60 and "time.sleep(60)" in command
        assert len(table) == len(listed.stdout.splitlines()), "a line of ps was not understood"

    def test_it_can_change_nothing(self):
        text = HERE.read_text()
        assert text.count("subprocess.run(") == 1 and '"ps", "-Awwo"' in text
        for word in ("os.kill", "write_text", "unlink", "open("):
            assert word not in text


if __name__ == "__main__":
    unittest.main()
