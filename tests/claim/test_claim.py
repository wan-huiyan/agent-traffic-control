"""Two sessions on ONE GitHub account must not both claim an issue.

Runs claim.py against a fake `gh`; nothing here touches GitHub.
"""
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
CLAIM = os.path.join(ROOT, "plugins/agent-traffic-control/skills",
                     "gh-issue-claim-coordination/scripts/claim.py")


class Claim(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        gh = os.path.join(self.tmp, "gh")
        with open(gh, "w") as fh:
            fh.write('#!/bin/sh\nexec "%s" "%s" "$@"\n'
                     % (sys.executable, os.path.join(HERE, "fake_gh.py")))
        os.chmod(gh, os.stat(gh).st_mode | stat.S_IXUSR)
        self.state_path = os.path.join(self.tmp, "issue.json")
        self.write_state()

    def write_state(self, state="OPEN", assignees=(), labels=(), comments=()):
        with open(self.state_path, "w") as fh:
            json.dump({"state": state,
                       "assignees": [{"login": a} for a in assignees],
                       "labels": [{"name": n} for n in labels],
                       "comments": [c if isinstance(c, dict) else {"body": c, "author": {"login": "octo"}}
                                    for c in comments]}, fh)

    def state(self):
        with open(self.state_path) as fh:
            return json.load(fh)

    def env(self, session, **extra):
        env = {k: v for k, v in os.environ.items()
               if k not in ("CLAUDE_CODE_SESSION_ID", "CLAIM_SESSION_ID")}
        env["PATH"] = self.tmp + os.pathsep + env["PATH"]
        env["FAKE_GH_STATE"] = self.state_path
        if session:
            env["CLAUDE_CODE_SESSION_ID"] = session
        env.update(extra)
        return env

    def run_claim(self, session, *args, **extra):
        return subprocess.run([sys.executable, CLAIM] + list(args or ("claim", "7")),
                              env=self.env(session, **extra),
                              capture_output=True, text=True, timeout=120)

    def test_first_session_claims(self):
        r = self.run_claim("sess-aaaa")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.state()["assignees"], [{"login": "octo"}])
        self.assertEqual(self.state()["labels"], [{"name": "wip"}])
        self.assertIn("sess-aaaa", self.state()["comments"][0]["body"])

    def test_second_session_on_the_same_account_stops(self):
        self.run_claim("sess-aaaa")
        r = self.run_claim("sess-bbbb")
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("STOP", r.stdout)
        self.assertIn("sess-aaaa", r.stdout)
        self.assertEqual(len(self.state()["comments"]), 1)

    def test_same_session_resumes_without_a_second_comment(self):
        first = self.run_claim("sess-aaaa")
        self.assertIn("CLAIMED: issue #7", first.stdout)
        r = self.run_claim("sess-aaaa")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(len(self.state()["comments"]), 1)
        # would catch: two workers that share one id and both read CLAIMED
        self.assertIn("RESUMED: issue #7 already belonged to this session (sess-aaaa), since 2026-01-31T09:00:00Z", r.stdout)
        self.assertNotIn("CLAIMED", r.stdout)

    def comment(self, kind, sid, who="mona", role="NONE"):
        return {"body": "<!-- atc-%s: %s -->" % (kind, sid), "author": {"login": who}, "authorAssociation": role,
                "createdAt": "2026-01-30T09:00:00Z"}

    def test_a_stranger_cannot_free_a_claim_by_copying_its_id(self):
        self.run_claim("sess-aaaa")
        state = self.state()
        state["comments"].append(self.comment("release", "sess-aaaa"))
        with open(self.state_path, "w") as fh:
            json.dump(state, fh)
        r = self.run_claim("sess-bbbb")
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("NOTE: a release for session sess-aaaa does not count: GitHub does not list mona as owner", r.stdout)
        self.assertIn("NOTE", self.run_claim("sess-aaaa", "release", "7").stdout)

    def test_a_stranger_cannot_block_an_issue(self):
        for role in ("NONE", "CONTRIBUTOR", "FIRST_TIME_CONTRIBUTOR"):
            self.write_state(comments=[self.comment("claim", "sess-zzzz", role=role)])
            r = self.run_claim("sess-aaaa")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("NOTE: a claim for session sess-zzzz does not count", r.stdout)
            self.assertIn("CLAIMED", r.stdout)

    def test_a_claim_that_does_not_count_is_named_when_it_arrives_in_between(self):
        r = self.run_claim("sess-aaaa", FAKE_GH_ARRIVES=json.dumps(self.comment("claim", "sess-zzzz")))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stdout.count("NOTE: a claim for session sess-zzzz does not count"), 1, r.stdout)
        self.assertIn("CLAIMED: issue #7", r.stdout)

    def test_everybody_who_can_write_holds_a_claim(self):
        for role in ("OWNER", "MEMBER", "COLLABORATOR"):
            self.write_state(comments=[self.comment("claim", "sess-zzzz", role=role)])
            r = self.run_claim("sess-aaaa")
            self.assertEqual(r.returncode, 3, "%s: %s" % (role, r.stdout))
            self.assertNotIn("NOTE", r.stdout)

    def test_your_own_comment_counts_whatever_github_calls_you(self):
        self.run_claim("sess-aaaa", FAKE_GH_ROLE="CONTRIBUTOR")
        r = self.run_claim("sess-bbbb", FAKE_GH_ROLE="CONTRIBUTOR")
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)

    def test_an_old_gh_that_does_not_say_who_wrote_it_loosens_nothing(self):
        self.assertEqual(self.run_claim("sess-aaaa", FAKE_GH_ROLE="").returncode, 0)
        self.assertNotIn("authorAssociation", self.state()["comments"][0])
        self.assertEqual(self.run_claim("sess-bbbb", FAKE_GH_ROLE="").returncode, 3)
        self.assertEqual(self.run_claim("sess-aaaa", "release", "7", FAKE_GH_ROLE="").returncode, 0)

    def test_a_deleted_account_is_no_crash(self):
        self.write_state(comments=[dict(self.comment("claim", "sess-zzzz"), author=None)])
        r = self.run_claim("sess-aaaa", FAKE_GH_ROLE="")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("GitHub does not list a deleted account as owner", r.stdout)

    def test_both_read_it_as_free_and_only_one_wins(self):
        barrier = os.path.join(self.tmp, "barrier")
        os.mkdir(barrier)
        procs = [subprocess.Popen([sys.executable, CLAIM, "claim", "7"],
                                  env=self.env(s, FAKE_GH_BARRIER=barrier),
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                 for s in ("sess-aaaa", "sess-bbbb")]
        for p in procs:
            p.communicate(timeout=120)
        self.assertEqual(sorted(p.returncode for p in procs), [0, 3])
        # Both got as far as posting, so the re-read is what stopped the loser.
        self.assertEqual(len(self.state()["comments"]), 2)
        self.assertEqual(self.state()["labels"], [{"name": "wip"}])

    def test_wip_without_a_session_id_is_not_taken_for_mine(self):
        self.write_state(assignees=["octo"], labels=["wip"])
        r = self.run_claim("sess-bbbb")
        self.assertEqual(r.returncode, 3, r.stdout)
        self.assertEqual(self.state()["comments"], [])

    def test_assigned_to_someone_else_stops(self):
        self.write_state(assignees=["mona"])
        self.assertEqual(self.run_claim("sess-aaaa").returncode, 3)

    def test_closed_issue_stops(self):
        self.write_state(state="CLOSED")
        self.assertEqual(self.run_claim("sess-aaaa").returncode, 3)

    def test_gh_failure_is_never_read_as_free(self):
        for call in ("view", "user", "comment", "edit"):
            self.write_state()
            r = self.run_claim("sess-aaaa", FAKE_GH_FAIL=call)
            self.assertEqual(r.returncode, 2, "%s: %s" % (call, r.stdout + r.stderr))
            self.assertIn("do not start", r.stderr.lower())

    def test_missing_gh_says_so_and_exits_2(self):
        # would catch: a traceback with exit 1, which the exit table does not list
        empty = os.path.join(self.tmp, "empty")
        os.mkdir(empty)
        for action in ("claim", "release"):
            r = self.run_claim("sess-aaaa", action, "7", PATH=empty)
            self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
            self.assertIn("do not start", r.stderr.lower())

    def test_wip_label_in_capitals_is_still_a_claim(self):
        # GitHub label names ignore case, so a repo may already have `WIP`
        self.write_state(assignees=["octo"], labels=["WIP"])
        self.assertEqual(self.run_claim("sess-bbbb").returncode, 3)

    def test_a_stopped_claim_creates_no_label(self):
        log = os.path.join(self.tmp, "calls")
        self.write_state(state="CLOSED")
        self.run_claim("sess-aaaa", FAKE_GH_LOG=log)
        with open(log) as fh:
            self.assertNotIn("label create", fh.read())

    def test_no_session_id_refuses(self):
        r = self.run_claim(None)
        self.assertEqual(r.returncode, 2)
        self.assertIn("CLAIM_SESSION_ID", r.stderr)
        self.assertEqual(self.state()["comments"], [])

    def test_explicit_id_wins_over_the_inherited_one(self):
        self.run_claim("sess-aaaa", CLAIM_SESSION_ID="worker-1")
        r = self.run_claim("sess-aaaa", CLAIM_SESSION_ID="worker-2")
        self.assertEqual(r.returncode, 3, r.stdout)

    def test_only_the_holder_can_release(self):
        self.run_claim("sess-aaaa")
        r = self.run_claim("sess-bbbb", "release", "7")
        self.assertEqual(r.returncode, 3, r.stdout)
        self.assertEqual(self.state()["labels"], [{"name": "wip"}])
        self.assertEqual(self.run_claim("sess-aaaa", "release", "7").returncode, 0)
        self.assertEqual(self.state()["labels"], [])
        self.assertEqual(self.run_claim("sess-bbbb").returncode, 0)

    def test_force_release_frees_a_dead_session_claim(self):
        self.run_claim("sess-aaaa")
        r = self.run_claim("sess-bbbb", "release", "7", "--force")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(self.run_claim("sess-bbbb").returncode, 0)

    def test_a_marker_quoted_inside_a_comment_is_not_a_claim(self):
        self.write_state(comments=["The script posts:\n\n<!-- atc-claim: sess-zzzz -->"])
        self.assertEqual(self.run_claim("sess-aaaa").returncode, 0)


if __name__ == "__main__":
    unittest.main()
