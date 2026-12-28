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

From the first thing that looks like a password on, the rest of a line is hidden, because nobody can tell from outside
where a password ends. Read the lines all the same before you put them on a page. The shells above this program and
what its own output goes through are left out if they began within 10 seconds of it. It can't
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
IDLE = re.compile(r"^(\S*/)?(sleep(?=\s|$)|(tail|cat|cut|head)(\s+(-\S*|\d+|[^\s\d-]))*\s*$)")      # with a file to read it is work
WAITS = re.compile(r"^(\S*/)?sleep(?=\s|$)")
FILTER = re.compile(r"^(\S*/)?(grep|sed|awk|sort|wc|tee|less|jq)(?=\s|$)")
TOGETHER = 10              # seconds: what began this close to this program belongs to the same call
STATES = {"idle", "busy", "waiting"}
NAME = r"(?:token|secret|passw(?:or)?d|passphrase|credentials?|(?:api|access|private|secret)[-_]?key)"
SECRETS = [re.compile("(?i)" + pattern + r"(?=.*\S)") for pattern in (
    r"(?:" + NAME + r"|[-_](?:key|pass|pwd))\\*[\"']?\s*[=:]",                                   # NAME=value, "name": "value"
    r"(?<![\w-])--?(?:[\w-]{0,40}" + NAME + r"|(?:[\w-]{0,40}-)?(?:key|pass(?:in|out)?))[\s=]",    # --name value
    r"\bauthorization\\*[\"']?\s*:", r"\bbearer\s", r"\bsshpass\s+-p", r"\bmysql\w*\s(?:.*?\s)??-p(?=\S)",
    r"\b(?:curl|wget)\s(?:.*?\s)??(?:-u|--user)[\s=]*[^\s:]*:")]
ADDRESS = re.compile(r"(://[^\s/:@]*:)\S+@")                       # a password in an address ends at the last @
KEY = re.compile(r"\b(?:sk[-_]|gh[a-z]_|github_pat_|glpat-|xox[a-z]-|AKIA|AIza|eyJ)[\w.-]{8,}")


def seconds(age):
    """`ps` writes [[days-]hours:]minutes:seconds."""
    days, _, rest = age.rpartition("-")
    total = 0
    for part in rest.split(":"):
        total = total * 60 + int(part)
    return total + int(days or 0) * 86400


LINE = re.compile(r"\s*(\d+)\s+(\d+)\s+(?:(-?\d+)\s+)?((?:\d+-)?\d+:[\d:]+)\s+(.*)")      # the third number is the user


def programs(text):
    """{pid: (parent, seconds, command)}"""
    lines = filter(None, map(LINE.match, text.splitlines()))
    return {int(m[1]): (int(m[2]), seconds(m[4]), m[5]) for m in lines}


def of_others(text, user):
    """The programs of other users."""
    return {int(m[1]) for m in filter(None, map(LINE.match, text.splitlines())) if m[3] and int(m[3]) != user}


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


def telling(pid, table, children, above=(), own=None):
    """What goes on in this program or below this shell: (command, seconds) for each job, because one shell can hold several.
    `above` are the programs between this one and its session."""
    command, held = table[pid][2], children.get(pid, ())
    same_call = own in table and abs(table[pid][1] - table[own][1]) <= TOGETHER
    if pid == own or same_call and pid not in above and table[pid][0] in above and FILTER.match(command):
        return []
    shell = SHELL.match(command)
    if not shell and not (pid in above and same_call):
        return [] if IDLE.match(command) else [(command, table[pid][1])]
    jobs = [job for child in held for job in telling(child, table, children, above, own)]
    if pid in above and same_call:
        return jobs
    loop = "a shell that waits or goes on: " + script(command), table[pid][1]
    if not jobs or pid in above or any(WAITS.match(table[child][2]) for child in held):
        jobs.append(loop)
    return [job for n, job in enumerate(jobs) if job[0] != loop[0] or loop[0] not in [one[0] for one in jobs[:n]]]


def script(command):
    """What somebody typed, without what the Bash tool puts around it."""
    tool = re.search(r"\bsource \S+.*?&& (?:\\?builtin )?eval ", command)
    return re.sub(r"( < /dev/null)? && pwd( -P)?( >\| \S+)?$", "", command[tool.end():]) if tool else command


def short(command, width):
    most = 10 * width + 1000                                       # a pattern over a very long command takes long
    if len(command) > most:
        command = re.sub(r"\S*$", "...", command[:most])           # no half key at the end
    command = re.sub(r"\\*\\01[12]", " ", command)                # how ps on a Mac writes a new line and a tab
    command = KEY.sub("***", ADDRESS.sub(r"\1***@", command))
    ends = [found.end() for found in (secret.search(command) for secret in SECRETS) if found]
    if ends:                                                       # where the first of them begins
        command = command[:min(ends)] + "*** (the rest is hidden)"
    command = re.sub(r"^/\S*/(?=[^\s/]+(\s|$))", "", command)      # python3 script.py, not the whole way to python3
    command = " ".join(command.replace(str(Path.home()), "~").split())
    return command if len(command) <= width else command[: width - 3] + "..."


def age(total):
    hours, minutes = total // 3600, total % 3600 // 60
    return f"{hours} h {minutes:02d} min" if hours else f"{minutes} min"


def report(table, running, unread, also, own, width, out, now, others=()):
    children = defaultdict(list)
    for pid, (parent, _, _) in table.items():
        children[parent].append(pid)
    above, one = [], own                                   # what stands between this program and its session
    while one in table and one not in running and one not in above:
        above.append(one)
        one = table[one][0]
    inside = one if one in running else None
    this_call = {one for one in above if table[one][1] - table[own][1] <= TOGETHER}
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
            jobs = telling(child, table, children, above, own) or ([] if child in above else [(table[child][2], table[child][1])])
            if table[pid][1] - table[child][1] <= WITH_THE_SESSION and OWN_SHELL not in table[child][2]:
                for command, _ in jobs:
                    early[short(command, width)].append(str(name))
                continue
            for command, ran in jobs:
                lines.append(f"  RUNS     {age(ran):>12}  {short(command, width)}")
        if state not in STATES:
            unread.append(f"{name}: state {state!r}")
        elif state == "busy" and pid != inside:
            lines.insert(0, "  BUSY     in the middle of a turn")
        if lines:
            runs += len(lines)
            print(f"{name}  (pid {pid}, {str(data.get('cwd', '?')).replace(str(Path.home()), '~')})", file=out)
            print("\n".join(lines), file=out)
    asked = {pid for pid, (_, _, command) in table.items() if any(w in command for w in also)} - under - set(running) - this_call - set(others)
    for pid in sorted(asked):
        _, ran, command = table[pid]
        # a shell is left out if the program with the word is listed itself, unless the shell also waits for something
        if not SHELL.match(command) or not asked.intersection(below(pid, children)) or any(WAITS.match(table[c][2]) for c in children.get(pid, ())):
            runs += 1
            print(f"no session above it  (pid {pid})\n  RUNS     {age(ran):>12}  {short(command, width)}", file=out)
    if early:
        print("began with their session: tool servers, or work?", file=out)
    for command, held in sorted(early.items(), key=lambda item: (len(item[1]), item[0])):
        print(f"  EARLY    {len(held):>3} x  {command}  ({', '.join(dict.fromkeys(held))})", file=out)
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
        listed = subprocess.run(["ps", "-Awwo", "pid=,ppid=,uid=,etime=,command="], capture_output=True, text=True,
                                errors="replace", timeout=30, check=True).stdout
    except (OSError, subprocess.SubprocessError) as error:
        print(f"UNKNOWN  the list of programs: {type(error).__name__}")
        return 4
    table = programs(listed)
    running, unread = sessions(args.sessions, table)
    return report(table, running, [f"{name}: not readable" for name in unread], args.also, os.getpid(),
                  max(args.width, 20), sys.stdout, time.time(), of_others(listed, os.getuid()))


if __name__ == "__main__":
    sys.exit(main())
