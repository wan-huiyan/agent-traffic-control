#!/usr/bin/env python3
"""What do ALL sessions on this computer still have running? It reads only: it stops, starts and changes nothing.

    python3 what_still_runs.py                    # every Claude Code session of this user
    python3 what_still_runs.py --also WORD        # and programs without a session whose command holds WORD

A session that says "finished" has only finished its turn: tests, watchers and queue keepers it started go on.
One line for each program a session started, with how long it has run:

  RUNS     a program or script, or a loop that waits for something. Say for each: is what it has found so far
           saved, what is lost if it stops, how is it started again?
  BUSY     the session itself is in the middle of a turn
  UNKNOWN  something could not be read, so nothing is known about it

Programs that began together with the session (its tool servers) are only counted. It can't see other computers,
other users, cloud jobs, timers of the system, reminders set inside a session, or a program that has left its
session; use --also for the last.

Exit status: 0 nothing runs, 3 something runs, 4 something could not be read, 2 a wrong call.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

WITH_THE_SESSION = 90      # seconds: what began this soon after the session is one of its tool servers
SHELL = re.compile(r"^(\S*/)?-?(ba|z|da)?sh\s+(-\w+\s+)*-\w*c\b")
IDLE = re.compile(r"^(\S*/)?(sleep|tail|cat|cut|head)\b")
STATES = {"idle", "busy", "waiting"}


def seconds(age):
    """`ps` writes [[days-]hours:]minutes:seconds."""
    days, _, rest = age.rpartition("-")
    total = 0
    for part in rest.split(":"):
        total = total * 60 + int(part)
    return total + int(days or 0) * 86400


def programs(text):
    found = {}
    for line in text.splitlines():
        m = re.match(r"\s*(\d+)\s+(\d+)\s+((?:\d+-)?[\d:]+)\s+(.*)", line)
        if m:
            found[int(m[1])] = (int(m[2]), seconds(m[3]), m[4])
    return found


def sessions(folder, table):
    """Claude Code keeps one <pid>.json for each running session. Returns them and the ones it could not read."""
    good, bad = {}, []
    for path in sorted(folder.glob("*.json")):
        if path.stem.isdigit() and int(path.stem) not in table:
            continue                                       # left behind by a session that has ended
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            good[int(data["pid"])] = data
        except (OSError, ValueError, KeyError, TypeError):
            bad.append(path.name)
    return good, bad


def below(pid, children):
    for child in children.get(pid, ()):
        yield child
        yield from below(child, children)


def telling(pid, table, children):
    """The first program below a wrapper shell that says what is going on."""
    for one in (pid, *below(pid, children)):
        command = table[one][2]
        if not SHELL.match(command) and not IDLE.match(command):
            return command
    script = table[pid][2].partition("eval ")[2] or table[pid][2]
    return "a loop that waits: " + script


def short(command, width):
    command = re.sub(r"^/\S*/(?=[^\s/]+(\s|$))", "", command)      # python3 script.py, not the whole way to python3
    command = " ".join(command.replace(str(Path.home()), "~").split())
    return command if len(command) <= width else command[: width - 3] + "..."


def age(total):
    hours, minutes = total // 3600, total % 3600 // 60
    return f"{hours} h {minutes:02d} min" if hours else f"{minutes} min"


def report(table, running, unread, also, own, width, out):
    children = defaultdict(list)
    for pid, (parent, _, _) in table.items():
        children[parent].append(pid)
    mine = {own}
    while own in table and table[own][0] not in mine:      # this program and the shells above it
        own = table[own][0]
        mine.add(own)
    runs = 0
    under = set()
    for pid, data in sorted(running.items(), key=lambda item: str(item[1].get("name"))):
        if pid not in table:
            continue                                       # a file left behind by a session that has ended
        name = data.get("name") or data.get("sessionId") or "?"
        state = data.get("status")
        under.update(below(pid, children))
        tools, lines = 0, []
        for child in children.get(pid, ()):
            if child in mine:
                continue
            if table[pid][1] - table[child][1] <= WITH_THE_SESSION:
                tools += 1
                continue
            lines.append(f"  RUNS     {age(table[child][1]):>12}  {short(telling(child, table, children), width)}")
        if state not in STATES:
            unread.append(f"{name}: state {state!r}")
        elif state == "busy" and pid not in mine:
            lines.insert(0, "  BUSY     in the middle of a turn")
        if lines:
            runs += len(lines)
            print(f"{name}  (pid {pid}, {str(data.get('cwd', '?')).replace(str(Path.home()), '~')}, {tools} tool servers)", file=out)
            print("\n".join(lines), file=out)
    for pid, (parent, ran, command) in sorted(table.items()):
        if also and parent == 1 and pid not in under and pid not in running and any(w in command for w in also):
            runs += 1
            print(f"no session above it  (pid {pid})\n  RUNS     {age(ran):>12}  {short(command, width)}", file=out)
    for one in unread:
        print(f"UNKNOWN  {one}", file=out)
    alive = sum(pid in table for pid in running)
    print(f"{alive} sessions running, {runs} lines above, {len(unread)} unknown. Not looked at: other computers, cloud "
          "jobs, system timers, reminders inside a session" + ("" if also else ", programs without a session (--also WORD)") + ".", file=out)
    if not alive:
        print("UNKNOWN  no running session found, though this may be one: nothing is proved.", file=out)
        return 4
    return 4 if unread else 3 if runs else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--also", action="append", default=[], metavar="WORD")
    parser.add_argument("--width", type=int, default=150)
    parser.add_argument("--sessions", type=Path, metavar="FOLDER",
                        default=Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "sessions")
    args = parser.parse_args(argv)
    try:
        listed = subprocess.run(["ps", "-Awwo", "pid=,ppid=,etime=,command="], capture_output=True, text=True,
                                errors="replace", timeout=30, check=True).stdout
    except (OSError, subprocess.SubprocessError) as error:
        print(f"UNKNOWN  the list of programs: {type(error).__name__}")
        return 4
    table = programs(listed)
    running, unread = sessions(args.sessions, table)
    return report(table, running, [f"{name}: not readable" for name in unread], args.also, os.getpid(),
                  max(args.width, 20), sys.stdout)


if __name__ == "__main__":
    sys.exit(main())
