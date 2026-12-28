"""control-tower's wake_check.py against a stand-in `gh`, and proof that each test can fail."""
import contextlib
import datetime as dt
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = os.environ.get("WAKE_CHECK") or os.path.join(
    ROOT, "plugins/agent-traffic-control/skills/control-tower/scripts/wake_check.py")
HEAD, LIVE = "a" * 40, "b" * 40

# Answers come from one JSON file. {"fail": text} fails (after printing
# "half", as gh does when only part of an answer arrives), {"raw": text} prints text, a list under
# "prs" is one answer per call. "landed" is {pull request: the ones its last commit is in}.
FAKE_GH = """#!%s
import json, os, sys
a = sys.argv[1:]
with open(os.environ["FAKE_GH_STATE"]) as fh:
    state = json.load(fh)
key = {"pr list": "prs", "run list": "runs", "repo view": "repo", "issue view": "issue"}.get(" ".join(a[:2]))
if a[:2] == ["pr", "checks"]:
    key = "checks " + a[2]
elif a[0] == "api":
    key = "counts" if a[1] == "graphql" else "compare" if "/compare/" in a[-1] else "plugin"
text = " ".join(a)
if key == "counts" and "associatedPullRequests" in text:
    key = "landed"
elif key == "counts" and "wip" in text:
    key = "claims"
answer = state[key]
if key == "landed" and "fail" not in answer and "raw" not in answer:
    import re
    found = {}
    for number, oid in re.findall(r'p(\\d+):object\\(oid:"(\\w+)"\\)', text):
        nodes = answer.get(number, [])
        found["p" + number] = None if nodes is None else {"associatedPullRequests": {
            "totalCount": 99 if "more" in nodes else len(nodes), "nodes": [n for n in nodes if n != "more"]}}
    with open(os.environ["FAKE_GH_STATE"] + ".groups", "a") as fh:
        fh.write(str(len(found)) + "\\n")
    answer = {"data": {"repository": found}}
if key == "prs":
    log = os.environ["FAKE_GH_STATE"] + ".calls"
    with open(log, "a") as fh:
        fh.write("x")
    answer = answer[min(os.path.getsize(log), len(answer)) - 1]
if isinstance(answer, dict) and "fail" in answer:
    print(json.dumps(answer.get("half", "")))
    sys.exit(answer["fail"])
print(answer["raw"] if isinstance(answer, dict) and "raw" in answer else json.dumps(answer))
""" % sys.executable


def load(path):
    spec = importlib.util.spec_from_file_location("wake_check", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def pr(number, **change):
    row = {"number": number, "isDraft": False, "mergeable": "MERGEABLE", "mergeStateStatus": "CLEAN",
           "autoMergeRequest": None, "headRefOid": "%040x" % number,
           "headRefName": "branch-%d" % number, "baseRefName": "main"}
    row.update(change)
    return row


def run(number, conclusion="success", **change):
    row = {"databaseId": number, "conclusion": conclusion, "createdAt": "2026-01-01T07:00:00Z", "startedAt": "2026-01-01T07:00:00Z",
           "updatedAt": "2026-01-01T10:00:00Z", "headBranch": "main", "status": "completed", "workflowName": "CI"}
    row.update(change)
    return row


def counts(opened=3, closed=4, still_open=1, total=50, found=50):
    return {"data": {"repository": {"open": {"totalCount": still_open}, "all": {"totalCount": total},
                                    "defaultBranchRef": {"name": "main", "target": {"oid": HEAD}}},
                     "opened": {"issueCount": opened}, "closed": {"issueCount": closed},
                     "found": {"issueCount": found}}}


def inside(number, state="MERGED", base="main"):
    return {"number": number, "state": state, "baseRefName": base}


def claims(*issues, total=None):
    return {"data": {"repository": {"issues": {"totalCount": len(issues) if total is None else total, "nodes": list(issues)}}}}


def claimed(number, sid="sess-aaaa", days=3, pulls=(), role="OWNER"):
    when = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    body = "<!-- atc-claim: %s -->" % sid if sid else "I take this"
    return {"number": number, "updatedAt": when, "closedByPullRequestsReferences": {"nodes": [{"number": 5, "state": s} for s in pulls]},
            "comments": {"totalCount": 1, "nodes": [{"body": body, "createdAt": when, "authorAssociation": role, "viewerDidAuthor": False,
                                    "author": {"login": "mona"}}]}}


class WakeCheck(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        plugin = os.path.join(self.tmp, "toolkit")
        folder = os.path.join(plugin, "skills/control-tower/scripts")
        os.makedirs(folder)
        os.makedirs(os.path.join(plugin, ".claude-plugin"))
        with open(os.path.join(plugin, ".claude-plugin/plugin.json"), "w") as fh:
            json.dump({"name": "toolkit", "version": "1.9.0", "repository": "https://github.com/octo/toolkit"}, fh)
        self.script = shutil.copy(SCRIPT, folder)
        claim = os.path.join(plugin, "skills/gh-issue-claim-coordination/scripts")
        os.makedirs(claim)
        shutil.copy(os.path.join(ROOT, "plugins/agent-traffic-control/skills/gh-issue-claim-coordination/scripts/claim.py"), claim)
        self.hooks = os.path.join(plugin, "hooks")
        self.hook("one-hook", "CURRENT")
        self.hook("other-hook", "NOT INSTALLED")
        self.sessions = os.path.join(self.tmp, "sessions")
        os.makedirs(self.sessions)
        self.bin = os.path.join(self.tmp, "bin")
        os.makedirs(self.bin)
        self.tool("gh", FAKE_GH)
        self.memory(80)
        self.state_file = os.path.join(self.tmp, "state.json")
        self.state = {"repo": {"nameWithOwner": "octo/app"}, "counts": counts(), "prs": [[pr(1)]], "runs": [run(9)], "landed": {}, "claims": claims(),
                      "plugin": {"version": "1.9.0"}, "compare": {"status": "identical", "behind_by": 0}}
        env = {"PATH": self.bin + os.pathsep + os.environ["PATH"], "FAKE_GH_STATE": self.state_file}
        patch = mock.patch.dict(os.environ, env)
        patch.start()
        self.addCleanup(patch.stop)

    def tool(self, name, text):
        path = os.path.join(self.bin, name)
        with open(path, "w") as fh:
            fh.write(text)
        os.chmod(path, 0o755)

    def hook(self, name, word, note="a note"):
        os.makedirs(os.path.join(self.hooks, name), exist_ok=True)
        with open(os.path.join(self.hooks, name, "install.py"), "w") as fh:
            fh.write("import sys\nassert sys.argv[1:3] == ['--check', '--settings']\nprint(%r + '  ' + sys.argv[3] + '\\n  ' + %r)\n" % (word, note))

    def memory(self, percent):
        self.tool("memory_pressure", "#!/bin/sh\necho 'System-wide memory free percentage: %d%%'\n" % percent)
        self.tool("sysctl", "#!/bin/sh\necho 'total = 2048.00M  used = 411.19M  free = 1636.81M'\n")

    def wake(self, *args, **change):
        """Run it; return the exit status, {check: (state, text)} and everything printed."""
        self.state.update(change)
        with open(self.state_file, "w") as fh:
            json.dump(self.state, fh)
        for ending in (".calls", ".groups"):
            with contextlib.suppress(FileNotFoundError):
                os.remove(self.state_file + ending)
        module, out = load(self.script), io.StringIO()
        module.CALL_SECONDS = getattr(self, "call_seconds", module.CALL_SECONDS)
        module.MEMINFO = os.path.join(self.tmp, "meminfo")
        with mock.patch.object(sys, "platform", getattr(self, "platform", "darwin")), contextlib.redirect_stdout(out):
            code = module.main(["--repo", "octo/app", "--since", "2026-01-01T09:00:00Z", "--retry-wait", "0",
                                "--min-disk-gb", "0", "--sessions", self.sessions] + list(args))
        lines = re.findall(r"(?m)^(OK|ACT|UNKNOWN) +([^:]+): (.*)$", out.getvalue())
        return code, {name: (state, text) for state, name, text in lines}, out.getvalue()

    def one(self, name, *args, **change):
        code, lines, _ = self.wake(*args, **change)
        state, text = lines.pop(name)
        self.assertEqual({s for s, _ in lines.values()}, {"OK"}, lines)
        self.assertEqual(code, {"OK": 0, "ACT": 3, "UNKNOWN": 4}[state])
        self.assertNotIn("the check itself failed", text)
        return state, text

    def test_all_good_is_exit_0_with_a_line_for_every_check(self):
        code, lines, out = self.wake("--production-cmd", "echo " + LIVE)
        self.assertEqual(code, 0, out)
        self.assertEqual(len(lines), 12)
        self.assertIn("No program answered these", out)
        self.assertIn("finished outside GitHub Actions", out)
        self.assertRegex(out, r"Next wake: --since 20\d\d-\d\d-\d\dT\d\d:\d\d:\d\dZ\n$")

    def test_a_long_queue(self):
        self.assertEqual(self.one("open pull requests", "--max-open", "5", counts=counts(still_open=6))[0], "ACT")

    def test_more_opened_than_closed(self):
        state, text = self.one("opened against closed", counts=counts(opened=14, closed=7))
        self.assertEqual(state, "ACT")
        self.assertIn("2.0 opened and 1.0 closed per day", text)

    def test_a_search_that_cannot_see_the_repository_is_not_a_quiet_week(self):
        self.assertEqual(self.one("opened against closed", counts=counts(0, 0, found=0))[0], "UNKNOWN")

    def test_conflicts_and_behind(self):
        for change, want in (({"mergeable": "CONFLICTING"}, "ACT"), ({"mergeStateStatus": "BEHIND"}, "ACT"),
                             ({"mergeStateStatus": "BEHIND", "isDraft": True}, "OK"),
                             ({"mergeable": "UNKNOWN"}, "UNKNOWN")):
            state, text = self.one("conflicts and behind", prs=[[pr(1, **change)]])
            self.assertEqual(state, want, text)

    def test_a_conflict_answer_github_had_not_worked_out_is_asked_again(self):
        late = [[pr(1, mergeable="UNKNOWN")], [pr(1, mergeable="CONFLICTING")]]
        self.assertEqual(self.one("conflicts and behind", prs=late)[0], "ACT")

    def test_an_empty_list_that_github_contradicts_is_unknown(self):
        code, lines, _ = self.wake(prs=[[]])
        self.assertEqual((code, lines["conflicts and behind"][0], lines["armed auto-merge"][0]), (4, "UNKNOWN", "UNKNOWN"))
        self.assertEqual(self.wake(prs=[[]], counts=counts(still_open=0))[0], 0)

    def test_landed_members_that_are_still_open(self):
        prs = [pr(n) for n in range(1, 31)]
        name = "landed but still open"
        state, text = self.one(name, prs=[prs], counts=counts(still_open=20), landed={
            "3": [inside(3, "OPEN"), inside(9)], "29": [inside(9)],
            "4": [inside(8, "OPEN")], "5": [inside(8, "CLOSED")]})
        self.assertEqual(state, "ACT")
        self.assertIn("2 open whose last commit is inside a merged one: #3 (in #9), #29 (in #9);", text)
        with open(self.state_file + ".groups") as fh:
            self.assertEqual(sorted(int(x) for x in fh), [6, 12, 12], "a hundred at once is more than GitHub answers")

        self.assertEqual(self.one(name, landed={"3": [inside(3)]})[0], "OK")
        # merged into somebody's branch is not on main yet
        self.assertEqual(self.one(name, landed={"3": [inside(9, base="stack-1")]})[0], "OK")
        # a release, main into production: its last commit is main's, and closing it stops the release
        state, text = self.one(name, prs=[[pr(3, baseRefName="production")]], landed={"3": [inside(9)]})
        self.assertEqual(state, "OK")
        self.assertIn("0 open whose", text)
        self.assertIn("not counted, because they aim at another branch, and closing a release would stop it: #3 (in #9, aims at production)", text)
        # a member stacked on another member is no release: when the batch lands, both are to be closed
        state, text = self.one(name, prs=[[pr(3), pr(4, baseRefName="branch-3")]], landed={"3": [inside(9)], "4": [inside(9)]})
        self.assertEqual(state, "ACT", text)
        self.assertIn("#3 (in #9), #4 (in #9)", text)
        # ... and a release stays one while production itself is on its way back into main
        both = [pr(3, headRefName="main", baseRefName="production"), pr(4, headRefName="production")]
        self.assertEqual(self.one(name, prs=[both], landed={"3": [inside(9)]})[0], "OK")

    def test_a_member_whose_commit_could_not_be_looked_up_is_unknown(self):
        for landed in ({"1": None}, {"1": ["more"]}, {"fail": "HTTP 502"}):
            state, text = self.one("landed but still open", prs=[[pr(1)]], landed=landed)
            self.assertEqual(state, "UNKNOWN", text)
            self.assertIn("not read for #1", text)

    def test_stale_claims(self):
        with open(os.path.join(self.sessions, "1.json"), "w") as fh:
            json.dump({"pid": os.getpid(), "sessionId": "sess-here"}, fh)
        state, text = self.one("claims", claims=claims(
            claimed(1), claimed(2, days=0), claimed(3, pulls=["OPEN"]), claimed(4, pulls=["CLOSED"], sid="sess-here"),
            claimed(5, sid=None), claimed(6, role="NONE")))
        self.assertEqual(state, "ACT")
        self.assertIn("6 claimed; 4 without a sign for 24 hours", text)
        self.assertRegex(text, r"#1 \(session sess-aaaa since 20\d\d-\d\d-\d\d, not seen on this computer\)")
        self.assertRegex(text, r"#4 \(session sess-here since [\d-]+, running on this computer\)")
        self.assertIn("#5 (no session named), #6 (no session named)", text)

        self.assertEqual(self.one("claims", "--claim-hours", "99", claims=claims(claimed(1)))[0], "OK")

    def test_a_long_talk_after_the_claim_hides_nobody(self):
        """Only the last 100 comments come with the list. The claim can be older than they are."""
        talk = claimed(7, sid=None)
        talk["comments"]["totalCount"] = 121
        whole = claimed(7)["comments"]["nodes"] + talk["comments"]["nodes"] * 120
        state, text = self.one("claims", claims=claims(talk), issue={"comments": whole})
        self.assertEqual(state, "ACT")
        self.assertIn("#7 (session sess-aaaa since ", text)
        state, text = self.one("claims", claims=claims(talk), issue={"fail": "HTTP 502"})
        self.assertIn("#7 (holder not read: gh issue view failed: HTTP 502)", text)

    def test_more_claims_than_were_read_is_unknown(self):
        self.assertEqual(self.one("claims", claims=claims(claimed(1, days=0), total=140))[0], "UNKNOWN")

    def test_hooks_that_differ_from_this_plugin(self):
        where = " (in %s)" % os.path.join(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude"), "settings.json")
        self.assertEqual(self.wake()[1]["installed hooks"], ("OK", "one-hook current, other-hook not installed" + where))
        self.hook("other-hook", "STALE")
        self.assertEqual(self.one("installed hooks"), ("ACT", "one-hook current, other-hook STALE" + where))
        self.assertEqual(self.one("installed hooks", "--by-design", "other-hook")[0], "OK")
        self.hook("other-hook", "CANNOT COMPARE")
        self.assertEqual(self.one("installed hooks", "--by-design", "other-hook")[0], "UNKNOWN")
        self.hook("other-hook", "CANNOT COMPARE", "written another way than this installer does")
        self.assertEqual(self.one("installed hooks")[0], "UNKNOWN")
        self.assertEqual(self.one("installed hooks", "--by-design", "other-hook")[0], "OK")
        with open(os.path.join(self.hooks, "other-hook", "install.py"), "w") as fh:
            fh.write("raise SystemExit('refusing to touch it')")
        state, text = self.one("installed hooks")
        self.assertEqual(state, "UNKNOWN")
        self.assertIn("other-hook not read (refusing to touch it)", text)
        shutil.rmtree(self.hooks)
        self.assertEqual(self.one("installed hooks")[0], "UNKNOWN")

    def test_a_hook_that_blocks_everything_or_does_nothing_is_never_ok(self):
        self.hook("other-hook", "STALE", "the program is missing: /gone/x.py")
        state, text = self.one("installed hooks", "--by-design", "other-hook")
        self.assertEqual(state, "ACT")
        self.assertIn("other-hook STALE, its program is missing", text)
        self.hook("other-hook", "NOT INSTALLED", "WARNING: disableAllHooks is on, so no hook runs at all")
        self.assertEqual(self.one("installed hooks")[0], "OK")
        self.hook("one-hook", "CURRENT", "WARNING: disableAllHooks is on, so no hook runs at all")
        state, text = self.one("installed hooks")
        self.assertEqual((state, text.split(",")[0]), ("ACT", "one-hook switched off: disableAllHooks is on"))

    def test_the_hooks_are_looked_for_in_the_config_folder_that_claude_code_uses(self):
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": "/elsewhere/cfg"}):
            self.assertIn("(in /elsewhere/cfg/settings.json)", self.one("installed hooks")[1])

    def test_armed_auto_merge(self):
        armed = [[pr(7, autoMergeRequest={"mergeMethod": "SQUASH"})]]
        for rows, args, want in (([{"name": "unit", "bucket": "pass"}], (), "OK"),
                                 ([{"name": "unit", "bucket": "fail"}], (), "ACT"),
                                 ([{"name": "unit", "bucket": "cancel"}], (), "ACT"),
                                 ([{"name": "gate", "bucket": "fail"}], ("--by-design", "gate"), "OK"),
                                 ({"fail": "no checks reported"}, (), "UNKNOWN")):
            state, text = self.one("armed auto-merge", *args, **{"prs": armed, "checks 7": rows})
            self.assertEqual(state, want, text)

    def test_red_runs_since_the_last_wake(self):
        state, text = self.one("GitHub Actions runs", runs=[run(9), run(8, "failure"), run(7, "cancelled")])
        self.assertEqual(state, "ACT")
        self.assertRegex(text, r"^1 red: CI on main \(run 8\); 1 cancelled, .*; 3 finished since")
        old = run(6, "failure", updatedAt="2026-01-01T08:00:00Z")
        self.assertEqual(self.one("GitHub Actions runs", runs=[run(9), old])[0], "OK")
        self.assertEqual(self.one("GitHub Actions runs", "--by-design", "CI", runs=[run(8, "failure")])[0], "OK")

    def test_an_old_run_that_github_touched_again_is_not_a_new_result(self):
        months = {"createdAt": "2025-09-20T07:00:00Z", "startedAt": "2025-09-20T07:00:00Z"}
        state, text = self.one("GitHub Actions runs", runs=[run(9), run(8, "failure", **months)])
        self.assertEqual((state, "; 1 finished since" in text), ("OK", True), text)
        long = {"createdAt": "2025-11-28T09:00:00Z", "startedAt": "2025-11-28T09:00:00Z"}  # it ran for 34 days
        self.assertEqual(self.one("GitHub Actions runs", runs=[run(9), run(8, "failure", **long)])[0], "ACT")
        again = dict(months, startedAt="2026-01-01T09:30:00Z")  # the same old run, started again
        self.assertEqual(self.one("GitHub Actions runs", runs=[run(9), run(8, "failure", **again)])[0], "ACT")

    def test_a_run_list_that_does_not_reach_back_to_the_last_wake_is_unknown(self):
        late = [run(i, createdAt="2026-01-01T09:30:00Z") for i in range(500)]
        state, text = self.one("GitHub Actions runs", runs=late)
        self.assertEqual(state, "UNKNOWN")
        self.assertIn("--created 2026-01-01T03:00:00Z..2026-01-01T09:30:00Z` (GitHub gives at most 1000: if 1000 come back, "
                      "repeat with the end set to the oldest row's createdAt, until fewer do), then pass --since 20", text)
        # a run that began before the last wake may have finished after it, so just reaching it is not enough
        self.assertEqual(self.one("GitHub Actions runs", runs=late[1:] + [run(0)])[0], "UNKNOWN")
        early = run(0, createdAt="2026-01-01T03:00:00Z", updatedAt="2026-01-01T03:10:00Z")
        state, text = self.one("GitHub Actions runs", runs=late[1:] + [early])
        self.assertEqual((state, "or an old one started again, can be missing" in text), ("OK", True), text)

    def test_a_repository_with_no_run_at_all_is_unknown(self):
        self.assertEqual(self.one("GitHub Actions runs", runs=[])[0], "UNKNOWN")

    def test_the_version_is_compared_as_numbers(self):
        for latest, want in (("1.10.0", "ACT"), ("1.8.9", "OK"), (None, "UNKNOWN")):
            self.assertEqual(self.one("this plugin's version", plugin={"version": latest})[0], want)

    def test_production(self):
        for status, want in (("identical", "OK"), ("ahead", "OK"), ("behind", "ACT"), ("diverged", "ACT"), ("", "UNKNOWN")):
            state, text = self.one("production", "--production-cmd", "echo " + LIVE, compare={"status": status, "behind_by": 2})
            self.assertEqual(state, want, text)
        for command in ("true", "exit 1", "echo no commit here", "echo %s %s" % (HEAD, LIVE)):
            self.assertEqual(self.one("production", "--production-cmd", command, compare={"status": "identical"})[0], "UNKNOWN", command)

    def test_production_without_a_command_is_listed_as_not_checked(self):
        _, lines, out = self.wake()
        self.assertNotIn("production", lines)
        self.assertIn("- whether main is live: pass --production-cmd", out)

    def test_a_command_that_hangs_is_stopped_with_everything_it_started(self):
        self.call_seconds = 3  # 1 was too short for the other checks on a busy machine
        pid, started = os.path.join(self.tmp, "pid"), time.monotonic()
        state, text = self.one("production", "--production-cmd", "sleep 14 & echo $! > %s; wait" % pid)
        self.assertEqual(state, "UNKNOWN")
        self.assertIn("took longer than", text)
        self.assertLess(time.monotonic() - started, 11)
        with open(pid) as fh:
            left = subprocess.run(["ps", "-o", "stat=", "-p", fh.read().strip()], capture_output=True, text=True).stdout
        self.assertIn(left.strip()[:1], ("", "Z"))

    def test_disk_and_memory_floors(self):
        self.assertEqual(self.one("free disk", "--min-disk-gb", "1e9")[0], "ACT")
        self.memory(12)
        state, text = self.one("free memory")
        self.assertEqual((state, text), ("ACT", "12% free (floor 30%), 411.19M swap used"))
        self.tool("memory_pressure", "#!/bin/sh\necho something else\n")
        self.assertEqual(self.one("free memory")[0], "UNKNOWN")

    def test_memory_on_linux(self):
        self.platform = "linux"
        with open(os.path.join(self.tmp, "meminfo"), "w") as fh:
            fh.write("MemTotal: 1000 kB\nMemFree: 10 kB\nMemAvailable: 250 kB\nSwapTotal: 4096 kB\nSwapFree: 1024 kB\n")
        self.assertEqual(self.one("free memory"), ("ACT", "25% free (floor 30%), 3M swap used"))

    def test_runs_that_could_not_be_read_are_still_new_at_the_next_wake(self):
        same = "Next wake: --since 2026-01-01T09:00:00Z"
        self.assertNotIn(same, self.wake()[2])
        late = [run(i, createdAt="2026-01-01T09:30:00Z") for i in range(500)]
        for runs in ({"fail": "HTTP 502"}, None, [], late, [run(500, "failure")] + late[1:]):
            self.assertIn(same, self.wake(runs=runs)[2])

    def test_a_failed_or_silent_gh_is_never_ok(self):
        for broken in ({"fail": "HTTP 502"}, {"raw": ""}, {"raw": "<html>"}, {"raw": "null"}):
            change = {k: broken for k in ("counts", "runs", "plugin", "landed", "claims")}
            code, lines, out = self.wake(prs=[broken], **change)
            self.assertEqual(code, 4, out)
            self.assertEqual({s for n, (s, _) in lines.items() if not n.startswith(("free", "installed"))}, {"UNKNOWN"}, out)

        half = {"fail": "HTTP 502", "half": [run(9)]}
        self.assertEqual(self.one("GitHub Actions runs", plugin={"version": "1.9.0"}, counts=counts(), prs=[[pr(1)]],
                                  landed={}, claims=claims(),
                                  runs=half)[0], "UNKNOWN")

    def test_act_wins_over_unknown_and_both_are_counted(self):
        code, _, out = self.wake(counts={"fail": "HTTP 502"}, prs=[[pr(1, mergeable="CONFLICTING")]])
        self.assertEqual(code, 3)
        self.assertRegex(out, r"\d OK, 1 ACT, 3 UNKNOWN")

    def test_a_wrong_call_does_not_look_like_an_answer(self):
        for args in (["--since", "yesterday"], ["--since", "2026-01-01T09:00:00"],
                     ["--since", "2099-01-01T09:00:00Z", "--repo", "octo/app"], ["--repo", "octo"]):
            r = subprocess.run([sys.executable, self.script] + args, capture_output=True, text=True, timeout=60)
            self.assertEqual((r.returncode, r.stdout), (2, ""), r.stderr)


# (text in the program, what replaces it, the test that must then fail)
MUTATIONS = [
    ("No program answered these.", "Done.", "all_good_is_exit_0"),
    ("n > a.max_open", "n > 99999", "a_long_queue"),
    ('c["opened"] > c["closed"]', "False", "more_opened_than_closed"),
    ('c["all"] and not c["found"]', "False", "a_search_that_cannot_see"),
    ('"ACT" if conflict or behind', '"ACT" if conflict', "conflicts_and_behind"),
    ("        time.sleep(a.retry_wait)\n        prs = read.json(cmd)\n", "        pass\n", "a_conflict_answer_github_had_not"),
    ('not prs and counts()["open"]', "False", "an_empty_list_that_github"),
    ('("fail", "cancel")', '("fail",)', "armed_auto_merge"),
    ('r["updatedAt"] >= since', 'r["createdAt"] >= since', "red_runs_since"),
    (' and r["startedAt"] >= longest', "", "an_old_run_that_github"),
    ('r["startedAt"] >= longest', 'r["createdAt"] >= longest', "an_old_run_that_github"),
    ("RUN_DAYS = 35 ", "RUN_DAYS = 1 ", "an_old_run_that_github"),
    ("len(runs) >= PAGE and oldest > reach", "False", "a_run_list_that_does_not_reach"),
    ("len(runs) >= PAGE and oldest > reach", "len(runs) >= PAGE and oldest > since", "a_run_list_that_does_not_reach"),
    ("    if len(runs) >= PAGE:\n", "    if False:\n", "a_run_list_that_does_not_reach"),
    (" (GitHub gives at most 1000: ", " (", "a_run_list_that_does_not_reach"),
    ("    a.runs_read = not short\n", "    a.runs_read = True\n", "runs_that_could_not"),
    ("    if not runs:\n", "    a.runs_read = True\n    if not runs:\n", "runs_that_could_not"),
    ("    if not runs:\n", "    if runs is None:\n", "a_repository_with_no_run"),
    (' and x["number"] != p["number"]]', "]", "landed_members"),
    (' and x["baseRefName"] == main', "", "landed_members"),
    ("GROUP = 12 ", "GROUP = 100 ", "landed_members"),
    ('if into and (stacked or p["baseRefName"] == main):', "if into:", "landed_members"),
    ("(stacked or ", "(", "landed_members"),
    (' and p["headRefName"] != main ', " ", "landed_members"),
    ('state, word = "ACT", "switched off', 'state, word = "OK", "switched off', "a_hook_that_blocks"),
    ('os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude"), "settings.json")', 'os.path.expanduser("~/.claude"), "settings.json")', "the_hooks_are_looked_for"),
    ('if i["comments"]["totalCount"] > len(said):', "if False:", "a_long_talk"),
    ('if "the program is missing" in said:', "if False:", "a_hook_that_blocks"),
    ('if "disableAllHooks is on" in said and', "if False and", "a_hook_that_blocks"),
    (' and word != "NOT INSTALLED":', ":", "a_hook_that_blocks"),
    ('elif about["totalCount"] > len(about["nodes"]):', "elif False:", "a_member_whose_commit"),
    ('"ACT" if landed else "UNKNOWN" if unread or missing else "OK"', '"ACT" if landed else "OK"', "a_member_whose_commit"),
    ('any(p["state"] == "OPEN" for p in i["closedByPullRequestsReferences"]["nodes"])', "False", "stale_claims"),
    ('i["updatedAt"] >= before or', "", "stale_claims"),
    ('issues["totalCount"] > len(issues["nodes"])', "False", "more_claims_than"),
    ('"STALE": "ACT"}.get(word, "UNKNOWN")', '"STALE": "ACT"}.get(word, "OK")', "hooks_that_differ"),
    ('elif h in a.by_design and (state == "ACT" or "written another way" in said):', "elif h in a.by_design:", "hooks_that_differ"),
    (' or "written another way" in said):', "):", "hooks_that_differ"),
    ("tuple(int(x) for x in text.split(\".\"))", "text", "the_version_is_compared"),
    ('("behind", "diverged")', '("behind",)', "production"),
    ("if len(found) != 1", "if not found", "production"),
    ("    if not a.production_cmd:\n", "    if False:\n", "production_without_a_command"),
    ("os.killpg(p.pid, signal.SIGKILL)", "p.kill()", "a_command_that_hangs"),
    ("free < a.min_memory", "False", "disk_and_memory_floors"),
    ('kb["MemAvailable"]', 'kb["MemFree"]', "memory_on_linux"),
    ("a.now if a.runs_read else a.since", "a.now", "runs_that_could_not"),
    ("if p.returncode != 0:", "if False:", "a_failed_or_silent_gh"),
    ('            return "UNKNOWN", "the check itself failed', '            return "OK", "the check itself failed', "a_failed_or_silent_gh"),
    ("EXIT_OK, EXIT_ACT, EXIT_UNKNOWN = 0, 3, 4", "EXIT_OK, EXIT_ACT, EXIT_UNKNOWN = 0, 4, 3", "act_wins_over_unknown"),
    ("if t.tzinfo is None:", "if False:", "a_wrong_call"),
    ("    if a.since > a.now:\n", "    if False:\n", "a_wrong_call"),
]


@unittest.skipIf(os.environ.get("WAKE_CHECK"), "already running on a broken copy")
class EachTestCanFail(unittest.TestCase):
    def test_breaking_the_program_turns_the_named_test_red(self):
        with open(SCRIPT, encoding="utf-8") as fh:
            text = fh.read()
        tests = [t for t in dir(WakeCheck) if t.startswith("test_")]
        named = set()
        with tempfile.TemporaryDirectory() as tmp:
            for old, new, prefix in MUTATIONS:
                self.assertEqual(text.count(old), 1, old)
                test = next(t for t in sorted(tests, key=len) if t.startswith("test_" + prefix))
                named.add(test)
                broken = os.path.join(tmp, "wake_check.py")
                with open(broken, "w", encoding="utf-8") as fh:
                    fh.write(text.replace(old, new))
                r = subprocess.run([sys.executable, os.path.abspath(__file__), "WakeCheck." + test], capture_output=True,
                                   text=True, timeout=120, env=dict(os.environ, WAKE_CHECK=broken))
                self.assertNotEqual(r.returncode, 0, "%s still passes with %r" % (test, new))
                self.assertIn("Ran 1 test", r.stderr)
                self.assertNotIn("SyntaxError", r.stderr)
        self.assertEqual(sorted(set(tests) - named), [], "no mutation proves that these can fail")


if __name__ == "__main__":
    unittest.main()
