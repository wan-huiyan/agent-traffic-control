#!/usr/bin/env python3
"""What do ALL sessions on this computer still have running? It reads only: it stops, starts and changes nothing.

    python3 what_still_runs.py                    # every Claude Code session of this user
    python3 what_still_runs.py --also WORD        # and programs without a session whose command holds WORD

A session that says "finished" has only finished its turn: tests, watchers and queue keepers it started go on.
One line for each program a session started, with how long it has run:

  RUNS     a program or script, or a loop that waits for something. Say for each: is what it has found so far
           saved, what is lost if it stops, how is it started again?
  BUSY     the session itself is in the middle of a turn
  EARLY    began within 90 seconds of its session: one of its tool servers, or work. Only you can say which. The
           same command in several sessions is one line, because that is what tool servers look like
  UNKNOWN  something could not be read, so nothing is known about it

What looks like a password or a key is printed as ***, but read the lines before you put them on a page: `ps` drops
quotes, so a password with a blank in it can stay half visible. It can't
see other computers, other users, cloud jobs, timers of the system, reminders set inside a session, or a program
that has left its session (nohup, tmux, a service); use --also for the last.

Exit status: 0 nothing runs, 3 something runs, 4 something could not be read or told apart, 2 a wrong call.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

WITH_THE_SESSION = 90      # seconds: what began this soon after the session may be one of its tool servers
CLOCKS = 300               # seconds that two ways of reading a session's start may differ
OWN_SHELL = "/shell-snapshots/"      # only the shell of Claude Code's own Bash tool reads such a file: always work
SHELL = re.compile(r"^(\S*/)?-?(ba|z|da)?sh\s+(-\w+\s+)*-\w*c\b")
IDLE = re.compile(r"^(\S*/)?(sleep|tail|cat|cut|head)\b")
STATES = {"idle", "busy", "waiting"}
FILTER = re.compile(r"^(\S*/)?(grep|sed|awk|sort|wc|tee|less|jq)\b")      # what this program's own lines may go through
OPTION = r"--?(?:[\w-]*(?:token|secret|passw(?:or)?d|passphrase|credentials?|key)|(?:[\w-]*-)?pass)"
QUOTE = r"""(?P<q>'"'"'|'\\''|\\"|["'])"""      # also the ways a quote is written inside another quote
SECRET = re.compile(r"""(?ixs) ( (?:token|secret|passw(?:or)?d|passphrase|credentials?|(?:api|access|private)[-_]?key)\\?['"]?\s*[=:]\s*
                              | """ + OPTION + r"""(?:\s+|=) | \b(?:bearer|basic)\s+ | ://[^\s/:@]*: )
                        (?: """ + QUOTE + r"""(?:(?!(?P=q))(?:\\.|.))+ (?P=q)? | [^\s'"@]{6,} )""")
WHOLE = re.compile(r"""(?is)(["'])(""" + OPTION + r"""=)(?:(?!\1)(?:\\.|.))+""")      # "--password=two words"
KEY = re.compile(r"\b(?:sk-|gh[a-z]_|github_pat_|xox[a-z]-|AKIA|eyJ)[\w.-]{8,}")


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


def telling(pid, table, children, mine=()):
    """What goes on in this program or below this wrapper shell: one command for each job, because one shell can hold several."""
    command = table[pid][2]
    if pid in mine:                                        # a shell above this program: only what else it started
        return [job for child in children.get(pid, ()) for job in telling(child, table, children, mine) if not FILTER.match(job)]
    if not SHELL.match(command):
        return [] if IDLE.match(command) else [command]
    jobs = [job for child in children.get(pid, ()) for job in telling(child, table, children)]
    loop = "a loop that waits: " + (command.partition("eval ")[2] or command)
    return list(dict.fromkeys(jobs)) if set(jobs) == {loop} else jobs or [loop]


def short(command, width):
    command = KEY.sub("***", SECRET.sub(r"\1***", WHOLE.sub(r"\1\2***", command)))       # before it is cut, or half a key would stay
    command = re.sub(r"^/\S*/(?=[^\s/]+(\s|$))", "", command)      # python3 script.py, not the whole way to python3
    command = " ".join(command.replace(str(Path.home()), "~").split())
    return command if len(command) <= width else command[: width - 3] + "..."


def age(total):
    hours, minutes = total // 3600, total % 3600 // 60
    return f"{hours} h {minutes:02d} min" if hours else f"{minutes} min"


def report(table, running, unread, also, own, width, out, now):
    children = defaultdict(list)
    for pid, (parent, _, _) in table.items():
        children[parent].append(pid)
    children.pop(own, None)                                # the `ps` that it started
    mine = {own}
    while own in table and table[own][0] not in mine:      # this program and the shells above it
        own = table[own][0]
        mine.add(own)
    runs = 0
    under, early = set(), defaultdict(list)
    for pid, data in sorted(running.items(), key=lambda item: str(item[1].get("name"))):
        if pid not in table:
            continue                                       # a file left behind by a session that has ended
        name = data.get("name") or data.get("sessionId") or "?"
        began = data.get("startedAt")
        if isinstance(began, (int, float)) and abs(now - began / 1000 - table[pid][1]) > CLOCKS:
            unread.append(f"{name}: program {pid} did not begin when this session did, so it may be another one")
        state = data.get("status")
        under.update(below(pid, children))
        lines = []
        for child in children.get(pid, ()):
            jobs = telling(child, table, children, mine) or ([] if child in mine else [table[child][2]])
            if table[pid][1] - table[child][1] <= WITH_THE_SESSION and OWN_SHELL not in table[child][2]:
                for command in jobs:
                    early[short(command, width)].append(str(name))
                continue
            for command in jobs:
                lines.append(f"  RUNS     {age(table[child][1]):>12}  {short(command, width)}")
        if state not in STATES:
            unread.append(f"{name}: state {state!r}")
        elif state == "busy" and pid not in mine:
            lines.insert(0, "  BUSY     in the middle of a turn")
        if lines:
            runs += len(lines)
            print(f"{name}  (pid {pid}, {str(data.get('cwd', '?')).replace(str(Path.home()), '~')})", file=out)
            print("\n".join(lines), file=out)
    for pid, (parent, ran, command) in sorted(table.items()):
        asked = any(w in command for w in also) and pid not in under and pid not in running and pid not in mine
        if asked and not (SHELL.match(command) and any(w in table[b][2] for b in below(pid, children) for w in also)):
            runs += 1
            print(f"no session above it  (pid {pid})\n  RUNS     {age(ran):>12}  {short(command, width)}", file=out)
    if early:
        print("began with their session: tool servers, or work?", file=out)
    for command, held in sorted(early.items(), key=lambda item: (len(item[1]), item[0])):
        print(f"  EARLY    {len(held):>3} x  {command}  ({', '.join(held[:2])}{', ...' if len(held) > 2 else ''})", file=out)
    for one in unread:
        print(f"UNKNOWN  {one}", file=out)
    alive = sum(pid in table for pid in running)
    print(f"{alive} sessions running, {runs} lines that run or are busy, {len(early)} early, {len(unread)} unknown. Not looked at: other computers, cloud "
          "jobs, system timers, reminders inside a session" + ("" if also else ", programs without a session (--also WORD)") + ".", file=out)
    if not alive:
        print("UNKNOWN  no running session found, though this may be one: nothing is proved.", file=out)
        return 4
    return 4 if unread or (early and not runs) else 3 if runs else 0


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
                  max(args.width, 20), sys.stdout, time.time())


if __name__ == "__main__":
    sys.exit(main())
