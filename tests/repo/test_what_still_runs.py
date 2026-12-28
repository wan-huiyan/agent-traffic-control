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


def run(tmp_path, states, ps=PS, also=(), own=999):
    for pid, (name, status) in states.items():
        (tmp_path / f"{pid}.json").write_text(json.dumps(dict(pid=pid, name=name, status=status, cwd="/work")))
    table, out = tool.programs(ps), io.StringIO()
    running, unread = tool.sessions(tmp_path, table)
    code = tool.report(table, running, unread, list(also), own, 150, out)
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
        assert "Tests  (pid 10, /work, 1 tool servers)\n  RUNS           25 min  bash /work/tests.sh all\n" in said

    def test_a_waiting_loop_is_named_and_not_its_sleep(self):
        said = run(self.folder, ALL)[1]
        assert "a loop that waits: 'until grep -q done log" in said
        assert not any(line.split("min  ")[-1].startswith("sleep") for line in said.splitlines())

    def test_tool_servers_are_no_running_work(self):
        code, said = run(self.folder, {20: ("Quiet", "idle")})
        assert code == 0 and "Quiet" not in said and "1 sessions running, 0 lines above" in said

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
        assert code == 0 and "what_still_runs" not in said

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
