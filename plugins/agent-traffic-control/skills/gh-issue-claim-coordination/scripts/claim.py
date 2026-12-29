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
again, and goes on only if its own claim is that first one. The same session
claiming again gets RESUMED instead of CLAIMED.

Anybody can comment on a public issue, and the session id stands there for all to
copy. So a claim or release counts only from somebody whom GitHub lists as OWNER,
MEMBER or COLLABORATOR, or from your own account. An app is listed as none of them.
One that does not count is named in the output. An edited comment counts
like any other: whoever can edit it could also have written a new one.

The session id is $CLAIM_SESSION_ID, else $CLAUDE_CODE_SESSION_ID. Subagents may
see their parent's id: give each one its own CLAIM_SESSION_ID.
"""
import json
import os
import re
import subprocess
import sys

MARKER = re.compile(r"<!-- atc-(claim|release): ([A-Za-z0-9._-]{4,}) -->")
WRITERS = ("OWNER", "MEMBER", "COLLABORATOR")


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
                [Comment(c) for c in data["comments"]])
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise Unknown("gh issue view returned something unreadable: %r" % e)


class Comment:
    def __init__(self, data):
        self.body = data["body"]
        self.when = data.get("createdAt") or ""
        self.author = (data.get("author") or {}).get("login") or "a deleted account"
        # A very old gh leaves this field out. Then every comment counts, as before 2.13.0:
        # a claim too many only makes somebody ask, a claim too few starts the work twice.
        role = data.get("authorAssociation")
        self.counts = role is None or role in WRITERS or bool(data.get("viewerDidAuthor"))


def holder(comments, told=None):
    """(the session id that holds the claim, when it claimed), or (None, "").

    `told` collects a sentence for each claim or release that did not count.
    """
    held, since = None, ""
    for c in comments:
        # Only a comment that STARTS with the marker counts; a quoted one does not.
        m = MARKER.match(c.body)
        if not m:
            continue
        kind, sid = m.groups()
        if not c.counts:
            if told is not None:
                told.append("NOTE: a %s for session %s does not count: GitHub does not list %s as owner, "
                            "member or collaborator here." % (kind, sid, c.author))
        elif kind == "claim" and held is None:
            held, since = sid, c.when
        elif kind == "release" and sid == held:
            held, since = None, ""
    return held, since


def say(told):
    for line in dict.fromkeys(told):
        print(line)


def stop(issue, why):
    print("STOP: do not start work on issue #%s. %s" % (issue, why))
    print("Tell the user, and let them choose: wait, take another issue, or "
          "clear the claim because that session is gone.")
    return 3


def claim(issue, me):
    state, assignees, labels, comments = view(issue)
    if state != "OPEN":
        return stop(issue, "It is %s." % state)
    told = []
    held, since = holder(comments, told)
    say(told)
    if held and held != me:
        return stop(issue, "Session %s holds it (this session is %s)." % (held, me))
    resumed = held == me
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
        late = []
        held = holder(view(issue)[3], late)[0]
        say([line for line in late if line not in told])      # one that arrived in between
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
    if resumed:
        print("RESUMED: issue #%s already belonged to this session (%s)%s. Go ahead."
              % (issue, me, ", since " + since if since else ""))
    else:
        print("CLAIMED: issue #%s belongs to session %s. Go ahead." % (issue, me))
    return 0


def release(issue, me, force):
    told = []
    held = holder(view(issue)[3], told)[0]
    say(told)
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
