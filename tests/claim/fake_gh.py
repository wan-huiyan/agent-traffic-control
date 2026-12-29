#!/usr/bin/env python3
"""A stand-in for `gh`, just enough for claim.py. State lives in one JSON file.

Environment:
  FAKE_GH_STATE    path to the state file (required)
  FAKE_GH_LOGIN    the signed-in account (default "octo")
  FAKE_GH_ROLE     what GitHub says about that account (default "OWNER"); "" leaves the field out,
                   as a very old gh does
  FAKE_GH_FAIL     name of a call that must fail: view, comment, edit or user
  FAKE_GH_BARRIER  folder; each view of an unclaimed issue waits there until two
                   sessions have read it, so both see it free before either writes
  FAKE_GH_ARRIVES  a comment as JSON that somebody else posts just before this session's own
  FAKE_GH_LOG      file that gets one line per call
"""
import fcntl
import json
import os
import sys
import time


def with_state(change=None):
    path = os.environ["FAKE_GH_STATE"]
    with open(path + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with open(path) as fh:
            state = json.load(fh)
        if change:
            change(state)
            with open(path, "w") as fh:
                json.dump(state, fh)
        return state


def fail_if(name):
    if os.environ.get("FAKE_GH_FAIL") == name:
        sys.exit("fake gh: %s failed (HTTP 502)" % name)


def values(args, flag):
    return [args[i + 1] for i, a in enumerate(args[:-1]) if a == flag]


def main(args):
    login = os.environ.get("FAKE_GH_LOGIN", "octo")
    role = os.environ.get("FAKE_GH_ROLE", "OWNER")
    if os.environ.get("FAKE_GH_LOG"):
        with open(os.environ["FAKE_GH_LOG"], "a") as fh:
            fh.write(" ".join(args[:2]) + "\n")
    if args[:2] == ["label", "create"]:
        return
    if args[:2] == ["api", "user"]:
        fail_if("user")
        print(login)
        return
    if args[:2] == ["issue", "view"]:
        fail_if("view")
        state = with_state()
        barrier = os.environ.get("FAKE_GH_BARRIER")
        if barrier and not state["comments"]:
            open(os.path.join(barrier, str(os.getpid())), "w").close()
            deadline = time.time() + 60
            while len(os.listdir(barrier)) < 2 and time.time() < deadline:
                time.sleep(0.01)
        if role:
            for c in state["comments"]:
                c["viewerDidAuthor"] = c["author"]["login"] == login
        print(json.dumps(state))
        return
    if args[:2] == ["issue", "comment"]:
        fail_if("comment")
        body = values(args, "--body")[0]
        comment = {"body": body, "author": {"login": login}, "createdAt": "2026-01-31T09:00:00Z"}
        if role:
            comment["authorAssociation"] = role
        early = [json.loads(os.environ["FAKE_GH_ARRIVES"])] if os.environ.get("FAKE_GH_ARRIVES") else []
        with_state(lambda s: s["comments"].extend(early + [comment]))
        return
    if args[:2] == ["issue", "edit"]:
        fail_if("edit")

        def change(s):
            for who in values(args, "--add-assignee"):
                who = login if who == "@me" else who
                if who not in [a["login"] for a in s["assignees"]]:
                    s["assignees"].append({"login": who})
            for name in values(args, "--add-label"):
                if name not in [l["name"] for l in s["labels"]]:
                    s["labels"].append({"name": name})
            for name in values(args, "--remove-label"):
                s["labels"] = [l for l in s["labels"] if l["name"] != name]

        with_state(change)
        return
    sys.exit("fake gh: unsupported call %r" % args)


main(sys.argv[1:])
