#!/usr/bin/env python3
"""Race two sessions on one GitHub login for one issue, and print what each is told.

    python3 docs/demo/run_claim_race.py > docs/demo/claim-output.txt

Runs the real claim script. `gh` is the stand-in the tests use
(tests/claim/fake_gh.py): GitHub is not contacted and nothing outside a temporary
folder is changed. The two session ids are made up. Both sessions are held after
they read the issue until the other has read it too, so both see it free before
either writes. Which of the two wins is down to timing.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CLAIM = os.path.join(ROOT, "plugins/agent-traffic-control/skills/"
                           "gh-issue-claim-coordination/scripts/claim.py")
FAKE = os.path.join(ROOT, "tests/claim/fake_gh.py")
SESSIONS = ("session-a1f3", "session-9c2e")
ISSUE, RACES = "7", 20


def race(work):
    state = os.path.join(work, "state.json")
    barrier = os.path.join(work, "barrier")
    shutil.rmtree(barrier, ignore_errors=True)
    os.mkdir(barrier)
    with open(state, "w") as fh:
        json.dump({"state": "OPEN", "assignees": [], "labels": [], "comments": []}, fh)
    env = dict(os.environ, PATH=work + os.pathsep + os.environ["PATH"],
               FAKE_GH_STATE=state, FAKE_GH_BARRIER=barrier, FAKE_GH_LOGIN="octo")
    env.pop("CLAIM_SESSION_ID", None)
    running = {s: subprocess.Popen([sys.executable, CLAIM, "claim", ISSUE],
                                   env=dict(env, CLAUDE_CODE_SESSION_ID=s), text=True,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
               for s in SESSIONS}
    told = {s: (p.communicate(timeout=120), p.returncode) for s, p in running.items()}
    with open(state) as fh:
        return told, json.load(fh)


def main():
    work = tempfile.mkdtemp()
    try:
        gh = os.path.join(work, "gh")
        with open(gh, "w") as fh:
            fh.write('#!/bin/sh\nexec "%s" "%s" "$@"\n' % (sys.executable, FAKE))
        os.chmod(gh, 0o755)
        good = 0
        for n in range(RACES):
            told, state = race(work)
            codes = sorted(code for _, code in told.values())
            good += codes == [0, 3]
            if n == 0:
                first = told, state
        told, state = first
        print("=== Two sessions, one GitHub login (octo), one issue")
        for session, ((out, err), code) in sorted(told.items(), key=lambda kv: kv[1][1]):
            print("\n# In %s:" % session)
            print("$ claim.py claim %s" % ISSUE)
            sys.stdout.write(out + err)
            print("(exit code %d)" % code)
        print("\n# What the assignee and label show afterwards, the same to both sessions:")
        print("assignees: %s   labels: %s" % (
            ", ".join(a["login"] for a in state["assignees"]),
            ", ".join(label["name"] for label in state["labels"])))
        print("\n# The same race run %d times: exactly one CLAIMED and one STOP in %d of %d."
              % (RACES, good, RACES))
        return 0 if good == RACES else 1
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
