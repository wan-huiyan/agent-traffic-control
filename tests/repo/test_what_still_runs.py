"""what_still_runs.py: a made-up list of programs and made-up session files, nothing of this computer."""
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import time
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
   14    13       00:03 sleep 20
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
        assert "a shell that waits or goes on: 'until grep -q done log" in said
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

    def test_nothing_after_a_password_is_printed(self):
        """Where a password ends depends on the quoting, and ps drops quotes. So the rest of the line goes with it."""
        for command in ("run --api-key %s x", "run --token=%s x", "X_TOKEN=%s run x", "curl -H 'Authorization: Bearer %s' x", "run '{\"password\": \"%s\"}' x",
                        "gpg --passphrase %s x", "run --pass %s", "run --db-pass %s", "run --passwd %s", "run --credentials %s", "run -passphrase %s", "openssl -passin pass:%s",
                        "SECRET_KEY=%s run", "OPENAI_KEY=%s run", "DB_PASS=%s run", "run '{\"secret_key\": \"%s\"}'", "run '{\"apiKey\":\"%s\"}'", "curl -H 'X-Api-Key: %s'",
                        "curl -H 'Authorization: token %s' x", "curl -H 'Authorization: ApiKey %s' x", "curl -u me:%s https://h/x", "curl --user me:%s x", "mysql -u root -p%s x",
                        "sshpass -p %s ssh h x", "run --use-token --password %s x", "TOKEN= PASSWORD=%s run", "curl --token \\\\012  %s x", "docker run -e \"DB_PASSWORD=%s\" x",
                        "ssh h \"run '{\\\\\\\"password\\\\\\\": \\\\\\\"%s\\\\\\\"}'\" x"):
            for value in ("hunter2hunter2", "p@hunter-long", "ahunter", "\"correct hunter\"", "'correct hunter'", "$'hunter2'", "correct\\ hunter", "cor'rect hunter'", "correct hunter"):
                said = tool.short(command % value, 300)
                assert "hunter" not in said and "***" in said, said
        assert "hunt" not in tool.short("run --token hunter2hunter2", 20), "cut first, half of it would stay"

    def test_the_first_of_several_passwords_ends_the_line(self):
        for command in ("curl -u alice:hunter2 https://one --next -u bob:other https://two", "curl --token hunter2 -u bob:other https://two",
                        "mysql -phunter2 -e 1; mysql -pother", "curl -H 'Authorization: hunter2' -u bob:other https://two"):
            assert "hunter" not in tool.short(command, 300), tool.short(command, 300)

    def test_a_key_is_known_by_its_look_and_a_password_in_an_address(self):
        made_up = "hunter2" * 3
        for command in ("run gh" + "p_%s x", "run s" + "k-%s x", "run s" + "k_live_%s x", "cat <<EOF\\012s" + "k-%s\\012EOF\\012 x", "psql postgres://me:%s@host/x", "psql postgres://me:p@%s@host/x"):
            said = tool.short(command % made_up, 150)
            assert "hunter" not in said and "***" in said and said.endswith("x"), said

    def test_ordinary_commands_stay_whole(self):
        for command in ("python3 count_tokens.py --all", "pytest tests/test_key_holder.py", "git push origin key-colours", "make --bypass everything", "run --passes 1000000",
                        "run --monkey business.py", "pytest -k basic tests/test_one.py", "curl http://localhost:8080/health", "run --max-tokens 1000 job.py", "PWD=/work run", "curl -u x"):
            assert tool.short(command, 150) == command

    def test_a_very_long_command_takes_no_time_and_shows_no_half_key(self):
        began = time.monotonic()
        for text in ("-" * 100_000, "a-" * 50_000, "://a:" * 20_000, "mysql " * 20_000, "token " * 20_000):
            tool.short("run " + text, 150)
        assert not tool.IDLE.match("cut " + "1 " * 50_000 + "file") and tool.IDLE.match("cut " + "1 " * 50_000)
        assert time.monotonic() - began < 5
        assert "hunter" not in tool.short("psql postgres://me:" + "hunter" * 900 + "@host", 150), "cut before the @ that tells it is one"

    def test_two_jobs_below_one_shell_are_two_lines(self):
        ps = PS + "   33    30       08:00 /bin/zsh -c source /x/snap.sh && eval 'python3 watcher.py & python3 feeder.py & wait'\n" \
                  "   34    33       08:00 python3 watcher.py\n   35    33       08:00 python3 feeder.py\n"
        code, said = run(self.folder, {30: ("Waiter", "idle")}, ps=ps)
        assert code == 3 and "8 min  python3 watcher.py\n" in said and "8 min  python3 feeder.py\n" in said

    def test_a_waiting_part_beside_a_job_is_not_lost(self):
        script = "/bin/zsh -c source /x/snap.sh && eval '(sleep 900; ./later.sh) & python3 now.py'"
        ps = PS + f"   33    30       08:00 {script}\n   34    33       08:00 {script}\n   35    34       08:00 sleep 900\n   36    33       08:00 python3 now.py\n"
        said = run(self.folder, {30: ("Waiter", "idle")}, ps=ps)[1]
        assert "python3 now.py\n" in said and "a shell that waits or goes on: '(sleep 900; ./later.sh)" in said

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

    WRAP = "/bin/zsh -c source /x/snap.sh && eval '%s'"

    def inventory(self, rows, own, states=None, **more):
        """`rows` hang below session 20, or stand on their own; this program is number `own`."""
        return run(self.folder, states or {20: ("Quiet", "idle")}, ps=PS + rows, own=own, **more)

    def test_a_filter_is_left_out_only_when_it_belongs_to_this_call(self):
        rows = f"  50 20 30:00 {self.WRAP % 'awk -f simulate.awk & sort-photos all & python3 what_still_runs.py'}\n" \
               "  51 50 30:00 awk -f simulate.awk\n  52 50 00:01 sort-photos all\n  53 50 00:01 python3 what_still_runs.py\n"
        said = self.inventory(rows, 53)[1]
        assert "awk -f simulate.awk\n" in said and "sort-photos all\n" in said, said

    def test_a_filter_of_another_session_is_never_left_out(self):
        rows = f"  50 20 00:02 {self.WRAP % 'python3 what_still_runs.py | grep RUNS'}\n  51 50 00:01 python3 what_still_runs.py\n  52 50 00:01 grep RUNS\n" \
               f"  60 30 00:03 {self.WRAP % 'awk -f simulate.awk & python3 worker.py & wait'}\n  61 60 00:03 awk -f simulate.awk\n  62 60 00:03 python3 worker.py\n"
        said = self.inventory(rows, 51, {20: ("Quiet", "busy"), 30: ("Waiter", "idle")})[1]
        assert "awk -f simulate.awk\n" in said and "python3 worker.py\n" in said and "grep RUNS" not in said, said

    def test_a_program_that_calls_this_one_is_shown(self):
        for keeper in ("python3 keeper.py", "bash ./nightly.sh"):
            rows = f"  50 20 01:30:00 {self.WRAP % keeper}\n  51 50 01:30:00 {keeper}\n  52 51 00:01 python3 what_still_runs.py\n"
            code, said = self.inventory(rows, 52)
            assert code == 3 and f"1 h 30 min  {keeper}\n" in said, said
        rows = f"  50 20 01:30:00 {self.WRAP % 'while true; do python3 what_still_runs.py; ./step.sh; done'}\n  52 50 00:01 python3 what_still_runs.py\n"
        assert "./step.sh" in self.inventory(rows, 52)[1]

    def test_run_inside_an_inner_session_the_outer_one_is_shown_as_it_is(self):
        rows = f"  50 20 01:00:00 {self.WRAP % 'claude -p go'}\n  60 50 01:00:00 claude -p go\n" \
               f"  61 60 30:00 {self.WRAP % 'python3 job.py & python3 what_still_runs.py'}\n  62 61 30:00 python3 job.py\n  63 61 00:01 python3 what_still_runs.py\n"
        said = self.inventory(rows, 63, {20: ("Outer", "busy"), 60: ("Inner", "busy")})[1]
        assert said.count("BUSY") == 1 and "1 h 00 min  claude -p go\n" in said and said.count("  python3 job.py\n") == 1, said

    def test_a_shell_that_waits_beside_its_job_is_two_lines(self):
        for script in ("python3 now.py & while true; do ./later.sh; sleep 60; done", "python3 now.py & sleep 900; ./later.sh"):
            rows = f"  50 20 30:00 {self.WRAP % script}\n  51 50 30:00 python3 now.py\n  52 50 00:20 sleep 60\n"
            said = self.inventory(rows, 999)[1]
            assert "  python3 now.py\n" in said and "./later.sh" in said, said

    def test_a_name_that_only_begins_like_a_small_tool_is_work(self):
        for name in ("cut-video --all", "./tail-uploader", "tail -f app.log", "cat events.fifo", "cut -d , -f 2 huge.csv"):
            rows = f"  50 20 30:00 {self.WRAP % (name + ' & python3 now.py & wait')}\n  51 50 30:00 {name}\n  52 50 30:00 python3 now.py\n"
            said = self.inventory(rows, 999)[1]
            assert f"min  {name}\n" in said and "min  python3 now.py\n" in said, said

    def test_what_only_passes_text_on_is_no_job(self):
        for name in ("tail -5", "head -n 50", "cat", "cut -d , -f 2", "cut -c1-200", "tail -f"):
            rows = f"  50 20 30:00 {self.WRAP % ('python3 now.py | ' + name)}\n  51 50 30:00 python3 now.py\n  52 50 30:00 {name}\n"
            said = self.inventory(rows, 999)[1]
            assert said.count("RUNS  ") == 1 and "min  python3 now.py\n" in said, said

    def test_each_job_has_its_own_age(self):
        rows = f"  50 20 20:00:00 {self.WRAP % 'while true; do python3 checkpoint.py; sleep 60; done'}\n  51 50 02:10 python3 checkpoint.py\n"
        assert " 2 min  python3 checkpoint.py\n" in self.inventory(rows, 999)[1]

    def test_a_word_finds_the_loop_that_keeps_starting_sessions(self):
        rows = "  50 1 05:00:00 bash -c while true; do claude -p harvest; sleep 60; done\n  60 50 10:00 claude -p harvest\n"
        said = self.inventory(rows, 999, {20: ("Quiet", "idle"), 60: ("Inner", "idle")}, also=["harvest"])[1]
        assert "no session above it  (pid 50)" in said, said

    def test_a_word_finds_the_program_that_started_this_session(self):
        rows = f"  50 1 05:00:00 /bin/bash /work/overnight.sh\n  60 50 02:00:00 claude -p go\n  61 60 00:02 {self.WRAP % 'python3 what_still_runs.py --also overnight'}\n" \
               "  62 61 00:01 python3 what_still_runs.py --also overnight\n"
        code, said = self.inventory(rows, 62, {60: ("Inner", "busy")}, also=["overnight"])
        assert code == 3 and "bash /work/overnight.sh\n" in said and "what_still_runs" not in said, said

    def test_a_word_finds_an_old_program_that_this_one_runs_below(self):
        rows = "  50 1 05:00:00 tmux new -s harvest\n  51 50 05:00:00 -zsh\n  52 51 00:01 python3 what_still_runs.py --also harvest\n"
        code, said = self.inventory(rows, 52, also=["harvest"])
        assert code == 3 and "tmux new -s harvest\n" in said and "what_still_runs" not in said, said

    def test_the_text_of_a_loop_is_not_cut_inside_a_word(self):
        rows = "  50 20 30:00 /bin/bash -c until ./retrieval check; do sleep 5; done\n  51 50 00:01 sleep 5\n"
        assert "until ./retrieval check; do sleep 5; done" in self.inventory(rows, 999)[1]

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
        listed = subprocess.run(["ps", "-Awwo", "pid=,ppid=,uid=,etime=,command="], capture_output=True, text=True, timeout=60, check=True)
        table = tool.programs(listed.stdout)
        parent, age, command = table[child.pid]
        assert parent == os.getpid() and age < 60 and "time.sleep(60)" in command
        assert len(table) == len(listed.stdout.splitlines()), "a line of ps was not understood"
        assert child.pid not in tool.of_others(listed.stdout, os.getuid())

    def test_every_session_with_the_same_early_program_is_named(self):
        ps = PS + "".join(f"  {n} 1 01:00:00 claude\n  {n + 1} {n} 59:50 python3 keeper.py\n" for n in (60, 70, 80))
        said = run(self.folder, {60: ("Alpha", "idle"), 70: ("Beta", "idle"), 80: ("Gamma", "idle")}, ps=ps)[1]
        assert "3 x  python3 keeper.py  (Alpha, Beta, Gamma)" in said, said

    def test_a_word_does_not_find_programs_of_other_users(self):
        ps = "  10 1 501 02:00:00 claude\n  50 1 502 05:00:00 python3 feeder.py theirs\n  51 1 501 05:00:00 python3 feeder.py mine\n"
        table, out = tool.programs(ps), io.StringIO()
        (self.folder / "10.json").write_text(json.dumps(dict(pid=10, name="A", status="idle")))
        tool.report(table, tool.sessions(self.folder, table)[0], [], ["feeder"], 999, 150, out, NOW, tool.of_others(ps, 501))
        assert "feeder.py mine" in out.getvalue() and "theirs" not in out.getvalue()

    def test_it_can_change_nothing(self):
        text = HERE.read_text()
        assert text.count("subprocess.run(") == 1 and '"ps", "-Awwo"' in text
        for word in ("os.kill", "write_text", "unlink", "open("):
            assert word not in text


if __name__ == "__main__":
    unittest.main()
