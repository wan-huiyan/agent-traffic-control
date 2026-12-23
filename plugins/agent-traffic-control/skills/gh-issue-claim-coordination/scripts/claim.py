#!/usr/bin/env python3
"""Claim a GitHub issue for ONE session, even when two sessions share a login.

    claim.py claim N              claim issue N, or say who holds it
    claim.py release N            give up your own claim (drops the `wip` label)
    claim.py release N --force    drop another session's claim, after the user says so

Exit 0 = go ahead.  Exit 3 = STOP, someone else holds it.  Exit 2 = could not tell;
do not start work.

Assignee and label cannot tell two sessions apart when both sign in as the same
account. So the claim is also a comment that names the session:

    <!-- atc-claim: SESSION_ID -->

GitHub keeps comments in the order they arrived. The holder is the first claim
since the holder last released. A session posts its claim, reads the comments
again, and goes on only if its own claim is that first one.

The session id is $CLAIM_SESSION_ID, else $CLAUDE_CODE_SESSION_ID. Subagents may
see their parent's id: give each one its own CLAIM_SESSION_ID.
"""
import json
import os
import re
import subprocess
import sys

MARKER = re.compile(r"<!-- atc-(claim|release): ([A-Za-z0-9._-]{4,}) -->")


class Unknown(Exception):
    """The state of the claim could not be read or written."""


def gh(*args):
    try:
        r = subprocess.run(("gh",) + args, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Unknown("gh %s: %s" % (" ".join(args[:2]), e))
    if r.returncode:
        raise Unknown("gh %s: %s" % (" ".join(args[:2]), r.stderr.strip()))
    return r.stdout


def view(issue):
    out = gh("issue", "view", issue, "--json", "state,assignees,labels,comments")
    try:
        data = json.loads(out)
        return (data["state"],
                [a["login"] for a in data["assignees"]],
                [l["name"].lower() for l in data["labels"]],
                [c["body"] for c in data["comments"]])
    except (ValueError, KeyError, TypeError) as e:
        raise Unknown("gh issue view returned something unreadable: %r" % e)


def holder(comments):
    """The session id that holds the claim, or None."""
    held = None
    for body in comments:
        # Only a comment that STARTS with the marker counts; a quoted one does not.
        m = MARKER.match(body)
        if not m:
            continue
        kind, sid = m.groups()
        if kind == "claim" and held is None:
            held = sid
        elif kind == "release" and sid == held:
            held = None
    return held


def stop(issue, why):
    print("STOP: do not start work on issue #%s. %s" % (issue, why))
    print("Tell the user, and let them choose: wait, take another issue, or "
          "clear the claim because that session is gone.")
    return 3


def claim(issue, me):
    state, assignees, labels, comments = view(issue)
    if state != "OPEN":
        return stop(issue, "It is %s." % state)
    held = holder(comments)
    if held and held != me:
        return stop(issue, "Session %s holds it (this session is %s)." % (held, me))
    if not held:
        login = gh("api", "user", "--jq", ".login").strip()
        others = [a for a in assignees if a != login]
        if others:
            return stop(issue, "It is assigned to %s." % ", ".join(others))
        if "wip" in labels:
            return stop(issue, "It is labelled `wip` but no comment names the session, "
                               "so it may belong to another session on this account.")
        gh("issue", "comment", issue, "--body",
           "<!-- atc-claim: %s -->\nClaimed by session `%s`." % (me, me))
        held = holder(view(issue)[3])
        if held != me:
            # Leave assignee and label alone: on a shared login they are the winner's.
            if held is None:
                raise Unknown("the claim comment was posted but does not show up")
            return stop(issue, "Session %s claimed it first." % held)
    try:
        gh("label", "create", "wip", "--color", "FBCA04", "--description",
           "Claimed by an active session - do not start parallel work")
    except Unknown:
        pass  # fails when the label exists; if it is really missing, the edit below fails
    gh("issue", "edit", issue, "--add-assignee", "@me", "--add-label", "wip")
    print("CLAIMED: issue #%s belongs to session %s. Go ahead." % (issue, me))
    return 0


def release(issue, me, force):
    held = holder(view(issue)[3])
    if held and held != me and not force:
        return stop(issue, "Session %s holds it, not this one (%s)." % (held, me))
    if held:
        gh("issue", "comment", issue, "--body",
           "<!-- atc-release: %s -->\nReleased by session `%s`." % (held, me))
    elif "wip" in view(issue)[2] and not force:
        return stop(issue, "It is labelled `wip` but no comment names the session.")
    if "wip" in view(issue)[2]:
        gh("issue", "edit", issue, "--remove-label", "wip")
    print("RELEASED: issue #%s is free. The assignee is left as history." % issue)
    return 0


def main(argv):
    force = "--force" in argv
    args = [a for a in argv if a != "--force"]
    if len(args) != 2 or args[0] not in ("claim", "release") or not args[1].isdigit():
        print(__doc__, file=sys.stderr)
        return 2
    me = os.environ.get("CLAIM_SESSION_ID") or os.environ.get("CLAUDE_CODE_SESSION_ID") or ""
    if not re.fullmatch(r"[A-Za-z0-9._-]{4,}", me):
        print("No usable session id, so do not start work. Make one once, and pass the "
              "same value on every call:\n  CLAIM_SESSION_ID=<your own id, 4+ letters, "
              "digits, . _ -> claim.py ...", file=sys.stderr)
        return 2
    try:
        if args[0] == "claim":
            return claim(args[1], me)
        return release(args[1], me, force)
    except Unknown as e:
        print("Could not check the claim, so do not start work: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
