#!/usr/bin/env python3
"""The coordinator's wake-up checks that a program can answer. It only reads.

    python3 wake_check.py --since 2026-01-31T09:00:00Z --production-cmd '<prints the live commit>'

One line per check: OK, ACT or UNKNOWN, then what was read. What could not be read is UNKNOWN,
never OK, and an empty answer is not a zero. The last lines name what no program can answer, and
the --since value for the next wake: this program stores nothing.

Exit status: 0 every check it ran is OK, 3 at least one ACT, 4 no ACT but at least one UNKNOWN.
1 and 2 mean that the program itself failed or was called wrongly: it checked nothing.
"""
import argparse
import datetime as dt
import importlib.util
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

EXIT_OK, EXIT_ACT, EXIT_UNKNOWN = 0, 3, 4
WORKERS = 4          # calls at the same time: helpers use the shared machine's memory too (lesson 80)
CALL_SECONDS = 25    # the longest one call may take
TOTAL_SECONDS = 50   # after this no new call starts, and a running one is stopped
GROUP = 12           # commits asked about in one call: GitHub gives up on a hundred at once (HTTP 502)
PAGE = 500           # most pull requests or runs read in one call; a full page is not a count
RUN_HOURS = 6        # a run that began this long before the last wake may have finished after it
RUN_DAYS = 35        # GitHub stops a run after 35 days
RED = {"failure", "timed_out", "startup_failure", "action_required"}
MEMINFO = "/proc/meminfo"
SHA = re.compile(r"\b[0-9a-f]{7,40}\b")

NOT_ANSWERED = """\
jobs that finished outside GitHub Actions: test machine, laptop, agents, other runners (lesson 63)
an idle slot while work waits (lesson 27), and every few hours the bottleneck (lesson 77)
a step that is not moving: it moves when ___ does ___ (lesson 59)
a new variant: does the thing that makes the output aim at it, or only the judge (lesson 64)
a page that asks the owner something: can the answer be copied out (lesson 56)
a question or an order: did the owner already decide it (lesson 60)
a brief: did you measure its central claim yourself (lesson 15)
the guards' bypass logs: a named yes for each use (lesson 66)
what you tell the owner: did you open the thing each cause or number rests on (lesson 61)"""


class Unread(Exception):
    """Something could not be read, so the check that needed it is UNKNOWN."""


class Reader:
    def __init__(self):
        self.end = time.monotonic() + TOTAL_SECONDS

    def run(self, cmd, shell=False):
        """Return the output, or raise Unread. A timeout stops everything the command started."""
        name = "the production command" if shell else " ".join(cmd[:3])
        left = min(CALL_SECONDS, self.end - time.monotonic())
        if left <= 0:
            raise Unread("no time left for %s" % name)
        try:
            p = subprocess.Popen(cmd, shell=shell, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, start_new_session=True)
        except OSError as e:
            raise Unread("%s did not start: %s" % (name, e.strerror))
        try:
            out, err = p.communicate(timeout=left)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                p.kill()
            p.communicate()
            raise Unread("%s took longer than %d s" % (name, left))
        out, err = out.decode("utf-8", "replace").strip(), err.decode("utf-8", "replace").strip()
        if p.returncode != 0:
            raise Unread("%s failed: %s" % (name, (err or "exit %d" % p.returncode).splitlines()[0][:160]))
        if not out:
            raise Unread("%s printed nothing" % name)
        return out

    def json(self, cmd):
        try:
            return json.loads(self.run(cmd))
        except ValueError:
            raise Unread("%s did not print JSON" % " ".join(cmd[:3]))


def when(text):
    """A time such as 2026-01-31T09:00:00Z, or an age such as 45m, 3h, 2d."""
    age = re.match(r"^(\d+)([mhd])$", text)
    if age:
        unit = {"m": "minutes", "h": "hours", "d": "days"}[age.group(2)]
        return dt.datetime.now(dt.timezone.utc) - dt.timedelta(**{unit: int(age.group(1))})
    try:
        t = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        raise argparse.ArgumentTypeError("use 2026-01-31T09:00:00Z or an age such as 45m, 3h, 2d")
    if t.tzinfo is None:
        raise argparse.ArgumentTypeError("%r has no time zone: end it with Z or +00:00" % text)
    return t.astimezone(dt.timezone.utc)


def stamp(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def names(items, most=6):
    items = list(items)
    more = "" if len(items) <= most else " and %d more" % (len(items) - most)
    return ", ".join(items[:most]) + more


def numbers(prs):
    return names(("#%d" % p["number"] for p in prs), 60)


# --- what several checks read ------------------------------------------------------------------

def read_counts(read, a):
    since = stamp(a.now - dt.timedelta(days=a.days))
    owner, name = a.repo.split("/")
    query = """query($o:String!,$n:String!,$opened:String!,$closed:String!,$found:String!){
      repository(owner:$o,name:$n){ open:pullRequests(states:OPEN){totalCount}
        all:pullRequests{totalCount} defaultBranchRef{name target{oid}} }
      opened:search(type:ISSUE,query:$opened){issueCount}
      closed:search(type:ISSUE,query:$closed){issueCount}
      found:search(type:ISSUE,query:$found){issueCount} }"""
    d = read.json(["gh", "api", "graphql", "-f", "query=" + query, "-f", "o=" + owner, "-f", "n=" + name,
                   "-f", "opened=repo:%s is:pr created:>=%s" % (a.repo, since),
                   "-f", "closed=repo:%s is:pr closed:>=%s" % (a.repo, since),
                   "-f", "found=repo:%s is:pr" % a.repo])["data"]
    r = d["repository"]
    return {"open": r["open"]["totalCount"], "all": r["all"]["totalCount"],
            "head": r["defaultBranchRef"]["target"]["oid"], "branch": r["defaultBranchRef"]["name"],
            "opened": d["opened"]["issueCount"], "closed": d["closed"]["issueCount"],
            "found": d["found"]["issueCount"]}


def read_open(read, a):
    cmd = ["gh", "pr", "list", "--repo", a.repo, "--state", "open", "--limit", str(PAGE),
           "--json", "number,isDraft,mergeable,mergeStateStatus,autoMergeRequest,headRefOid,headRefName,baseRefName"]
    prs = read.json(cmd)
    if any(p["mergeable"] == "UNKNOWN" for p in prs):
        # GitHub works this out only when asked, so the second answer knows more than the first
        time.sleep(a.retry_wait)
        prs = read.json(cmd)
    return prs


# --- the checks: each returns (state, what it read) ----------------------------------------------

def check_open(read, a, counts, prs):
    n = counts()["open"]
    text = "%d open (limit %d)" % (n, a.max_open)
    return ("ACT" if n > a.max_open else "OK"), text


def check_flow(read, a, counts, prs):
    c = counts()
    if c["all"] and not c["found"]:
        # search answers 0, not an error, for a repository that it cannot see
        return "UNKNOWN", "search finds no pull request at all, but the repository has %d" % c["all"]
    text = "%.1f opened and %.1f closed per day (%d and %d in %d days)" % (
        c["opened"] / a.days, c["closed"] / a.days, c["opened"], c["closed"], a.days)
    return ("ACT" if c["opened"] > c["closed"] else "OK"), text


def not_all_read(counts, prs):
    """Why the list is not every open pull request, or nothing."""
    if len(prs) >= PAGE:
        return "only %d of %d open pull requests read" % (len(prs), counts()["open"])
    if not prs and counts()["open"]:
        return "the list is empty but GitHub counts %d open" % counts()["open"]
    return ""


def graphql(read, a, query, *more):
    owner, name = a.repo.split("/")
    return read.json(["gh", "api", "graphql", "-f", "query=" + query, "-f", "o=" + owner, "-f", "n=" + name]
                     + list(more))["data"]["repository"]


def check_landed(read, a, counts, prs):
    """Open pull requests whose last commit is part of a pull request that was merged into the default branch.

    That is not yet "landed": the merge can have been reverted, or a later commit of the batch dropped the work.
    And a release, main into production, has main's last commit, so it always looks like this. A member that is
    stacked on another member aims at that one's branch, so a base that is itself an open pull request counts.
    """
    seen, main = prs(), counts()["branch"]
    ask = "query($o:String!,$n:String!){repository(owner:$o,name:$n){%s}}"
    one = ('p%d:object(oid:"%s"){... on Commit{associatedPullRequests(first:30){totalCount '
           'nodes{number state baseRefName}}}}')

    def look(group):
        try:
            return group, graphql(read, a, ask % " ".join(one % (p["number"], p["headRefOid"]) for p in group))
        except Unread as e:
            return group, str(e)

    landed, elsewhere, unread, why = [], [], [], ""
    stacked_on = {p["headRefName"] for p in seen} - {main}
    with ThreadPoolExecutor(WORKERS) as pool:
        for group, answer in pool.map(look, [seen[i:i + GROUP] for i in range(0, len(seen), GROUP)]):
            for p in group:
                about = None if isinstance(answer, str) else answer.get("p%d" % p["number"])
                if not about:
                    unread.append(p)
                    why = answer if isinstance(answer, str) else "GitHub does not know its last commit"
                    continue
                about = about["associatedPullRequests"]
                into = [x["number"] for x in about["nodes"]
                        if x["state"] == "MERGED" and x["baseRefName"] == main and x["number"] != p["number"]]
                stacked = p["baseRefName"] in stacked_on and p["headRefName"] != main     # from main: a release
                if into and (stacked or p["baseRefName"] == main):
                    landed.append("#%d (in #%d)" % (p["number"], into[0]))
                elif into:
                    elsewhere.append("#%d (in #%d, aims at %s)" % (p["number"], into[0], p["baseRefName"]))
                elif about["totalCount"] > len(about["nodes"]):
                    unread.append(p)
                    why = "its last commit is in more pull requests than were read"
    text = ["%d open whose last commit is inside a merged one%s" % (len(landed), ": " + names(landed, 60) if landed else "")]
    if elsewhere:
        text.append("not counted, because they aim at another branch, and closing a release would stop it: %s" % names(elsewhere, 10))
    if unread:
        text.append("not read for %s: %s" % (numbers(unread), why))
    missing = not_all_read(counts, seen)
    if missing:
        text.append(missing)
    text.append("one that was copied into a batch, not merged into it, is not found")
    return ("ACT" if landed else "UNKNOWN" if unread or missing else "OK"), "; ".join(text)


def check_conflicts(read, a, counts, prs):
    seen = prs()
    conflict = [p for p in seen if p["mergeable"] == "CONFLICTING"]
    behind = [p for p in seen if p["mergeStateStatus"] == "BEHIND" and not p["isDraft"]]
    unsure = [p for p in seen if p["mergeable"] not in ("CONFLICTING", "MERGEABLE")]
    text = ["%d in conflict%s" % (len(conflict), ": " + numbers(conflict) if conflict else ""),
            "%d ready and behind%s" % (len(behind), ": " + numbers(behind) if behind else "")]
    if unsure:
        text.append("not worked out by GitHub yet for %s" % numbers(unsure))
    missing = not_all_read(counts, seen)
    if missing:
        text.append(missing)
    state = "ACT" if conflict or behind else "UNKNOWN" if unsure or missing else "OK"
    return state, "; ".join(text)


def check_armed(read, a, counts, prs):
    seen = prs()
    armed = [p for p in seen if p["autoMergeRequest"]]
    bad, unread, designed = [], [], 0

    def look(p):
        try:
            return p, read.json(["gh", "pr", "checks", str(p["number"]), "--repo", a.repo, "--json", "name,bucket"])
        except Unread as e:
            return p, str(e)

    with ThreadPoolExecutor(WORKERS) as pool:
        for p, rows in pool.map(look, armed):
            if isinstance(rows, str) or not rows:
                unread.append("#%d (%s)" % (p["number"], rows or "no check has started, lesson 21"))
                continue
            red = sorted({r["name"] for r in rows if r["bucket"] in ("fail", "cancel")})
            designed += len([r for r in red if r in a.by_design])
            red = [r for r in red if r not in a.by_design]
            if red:
                bad.append("#%d (%s)" % (p["number"], names(red, 3)))
    text = ["%d armed, %d with a failed or cancelled check%s" % (len(armed), len(bad), ": " + names(bad) if bad else "")]
    if designed:
        text.append("%d red by design" % designed)
    if unread:
        text.append("checks not read for %s" % names(unread, 3))
    missing = not_all_read(counts, seen)
    if missing:
        text.append(missing)
    return ("ACT" if bad else "UNKNOWN" if unread or missing else "OK"), "; ".join(text)


def check_runs(read, a, counts, prs):
    # Newest first by the time each run was created, so a full page must reach back RUN_HOURS before
    # the last wake. A run that took longer, or an old one started again, can still be missed.
    runs = read.json(["gh", "run", "list", "--repo", a.repo, "--limit", str(PAGE), "--json",
                      "databaseId,conclusion,createdAt,startedAt,updatedAt,headBranch,status,workflowName"])
    if not runs:
        return "UNKNOWN", "GitHub Actions lists no run at all, so nothing says that CI runs here"
    since = stamp(a.since)
    # GitHub changes updatedAt again months later, long after the run ended: that is not a new result
    longest = stamp(a.since - dt.timedelta(days=RUN_DAYS))
    done = [r for r in runs if r["status"] == "completed" and r["updatedAt"] >= since and r["startedAt"] >= longest]
    going = [r for r in runs if r["status"] != "completed"]
    red = [r for r in done if r["conclusion"] in RED and r["workflowName"] not in a.by_design]
    designed = [r for r in done if r["conclusion"] in RED and r["workflowName"] in a.by_design]
    cancelled = [r for r in done if r["conclusion"] == "cancelled"]
    text = ["%d red%s" % (len(red), ": " + names(
        ("%s on %s (run %d)" % (r["workflowName"], r["headBranch"], r["databaseId"]) for r in red), 20) if red else "")]
    if designed:
        text.append("%d red by design" % len(designed))
    text += ["%d cancelled, which is no verdict" % len(cancelled),
             "%d finished since %s%s" % (len(done), since, " (assumed: no --since)" if a.assumed else ""),
             "%d still going" % len(going)]
    oldest = min(r["createdAt"] for r in runs)
    reach = stamp(a.since - dt.timedelta(hours=RUN_HOURS))
    short = len(runs) >= PAGE and oldest > reach
    a.runs_read = not short
    if short:
        text.append("the %d runs read go back only to %s: read the rest with `gh run list --repo %s --limit 1000 "
                    "--created %s..%s` (GitHub gives at most 1000: if 1000 come back, repeat with the end set to the "
                    "oldest row's createdAt, until fewer do), then pass --since %s" % (len(runs), oldest, a.repo, reach, oldest, stamp(a.now)))
    if len(runs) >= PAGE:
        text.append("a run that took over %d hours, or an old one started again, can be missing" % RUN_HOURS)
    return ("ACT" if red else "UNKNOWN" if short else "OK"), "; ".join(text)


def version(text):
    if not re.match(r"^\d+(\.\d+)+$", text or ""):
        raise Unread("%r is not a version" % text)
    return tuple(int(x) for x in text.split("."))


# The copy this file sits in is the copy that the session loaded.
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))


def sessions_here(folder):
    """The ids of the Claude Code sessions whose program runs on this computer."""
    found = set()
    try:
        files = [f for f in os.listdir(folder) if f.endswith(".json")]
    except OSError:
        return found
    for f in files:
        try:
            with open(os.path.join(folder, f), encoding="utf-8") as fh:
                data = json.load(fh)
            os.kill(int(data["pid"]), 0)      # signal 0 changes nothing: it only asks whether the program is there
            found.add(data["sessionId"])
        except (OSError, ValueError, KeyError, TypeError):
            pass
    return found


def check_claims(read, a, counts, prs):
    """Issues that a session claimed, where nothing has moved for a while and no pull request is linked."""
    path = os.path.join(ROOT, "skills", "gh-issue-claim-coordination", "scripts", "claim.py")
    try:
        spec = importlib.util.spec_from_file_location("claim", path)
        claim = importlib.util.module_from_spec(spec)
        sys.dont_write_bytecode = True
        spec.loader.exec_module(claim)
    except OSError:
        raise Unread("claim.py is missing from this plugin")
    issues = graphql(read, a, """query($o:String!,$n:String!){repository(owner:$o,name:$n){
      issues(states:OPEN,labels:["wip"],first:100){totalCount nodes{number updatedAt
        closedByPullRequestsReferences(first:10){nodes{number state}}
        comments(last:100){totalCount nodes{body createdAt authorAssociation viewerDidAuthor author{login}}}}}}}""")["issues"]
    before, here, stale = stamp(a.now - dt.timedelta(hours=a.claim_hours)), sessions_here(a.sessions), []
    for i in issues["nodes"]:
        if i["updatedAt"] >= before or any(p["state"] == "OPEN" for p in i["closedByPullRequestsReferences"]["nodes"]):
            continue
        said = i["comments"]["nodes"]
        try:
            if i["comments"]["totalCount"] > len(said):         # the claim itself can be older than these
                said = read.json(["gh", "issue", "view", str(i["number"]), "--repo", a.repo, "--json", "comments"])["comments"]
            held, since = claim.holder([claim.Comment(c) for c in said])
            who = "no session named" if not held else "session %s since %s, %s" % (
                held, since[:10], "running on this computer" if held in here else "not seen on this computer")
        except Unread as e:
            who = "holder not read: %s" % e
        stale.append("#%d (%s)" % (i["number"], who))
    text = ["%d claimed" % issues["totalCount"], "%d without a sign for %d hours and without a linked open pull request%s" % (
        len(stale), a.claim_hours, ": " + names(stale, 10) if stale else "")]
    short = issues["totalCount"] > len(issues["nodes"])
    if short:
        text.append("only %d read" % len(issues["nodes"]))
    return ("ACT" if stale else "UNKNOWN" if short else "OK"), "; ".join(text)


def check_hooks(read, a, counts, prs):
    """Each hook's own `install.py --check` compares what is installed with this plugin's copy."""
    # the installers follow the same variable, so this is the file that they read
    own = os.path.join(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude"), "settings.json")
    folder = os.path.join(ROOT, "hooks")
    try:
        hooks = [h for h in sorted(os.listdir(folder)) if os.path.isfile(os.path.join(folder, h, "install.py"))]
    except OSError:
        hooks = []
    if not hooks:
        raise Unread("no hooks in this plugin's folder")
    text, states = [], set()
    for h in hooks:
        said = ""
        try:
            said = read.run([sys.executable, "-B", os.path.join(folder, h, "install.py"), "--check", "--settings", own])
            word = said.split("  ")[0].splitlines()[0]
        except Unread as e:
            word = "not read (%s)" % str(e).split("failed: ")[-1][:120]
        # off is fine, because every hook is off until somebody installs it
        state = {"CURRENT": "OK", "NOT INSTALLED": "OK", "STALE": "ACT"}.get(word, "UNKNOWN")
        if "the program is missing" in said:        # nobody means that, and it can block every call
            state, word = "ACT", "STALE, its program is missing"
        elif h in a.by_design and (state == "ACT" or "written another way" in said):       # a wrapper, on purpose
            state, word = "OK", "different by design"
        if "disableAllHooks is on" in said and state != "ACT" and word != "NOT INSTALLED":
            state, word = "ACT", "switched off: disableAllHooks is on"
        states.add(state)
        text.append("%s %s" % (h, word.lower() if word in ("CURRENT", "NOT INSTALLED") else word))
    return next(s for s in ("ACT", "UNKNOWN", "OK") if s in states), ", ".join(text) + " (in %s)" % own


def check_plugin(read, a, counts, prs):
    try:
        with open(os.path.join(ROOT, ".claude-plugin", "plugin.json"), encoding="utf-8") as fh:
            here = json.load(fh)
        slug = re.search(r"github\.com/([^/]+/[^/]+?)(?:\.git)?/?$", here["repository"]).group(1)
        mine, name = here["version"], here["name"]
    except (OSError, ValueError, KeyError, AttributeError):
        raise Unread("no plugin.json with a version and a GitHub repository above this file")
    latest = read.json(["gh", "api", "-H", "Accept: application/vnd.github.raw",
                        "repos/%s/contents/plugins/%s/.claude-plugin/plugin.json" % (slug, name)]).get("version")
    text = "%s: this copy is %s, the repository has %s" % (name, mine, latest)
    return ("ACT" if version(mine) < version(latest) else "OK"), text


def check_production(read, a, counts, prs):
    out = read.run(a.production_cmd, shell=True)
    found = sorted(set(SHA.findall(out)))
    if len(found) != 1:
        return "UNKNOWN", "the production command must print one commit; it printed %d" % len(found)
    head, branch = counts()["head"], counts()["branch"]
    # base is main's head: "ahead" or "identical" means that production contains it
    c = read.json(["gh", "api", "repos/%s/compare/%s...%s" % (a.repo, head, found[0])])
    text = "production reports %s, %s is at %s" % (found[0][:10], branch, head[:10])
    if c.get("status") in ("identical", "ahead"):
        return "OK", text
    if c.get("status") in ("behind", "diverged"):
        return "ACT", text + ": %s commit(s) of %s are not live" % (c.get("behind_by", "?"), branch)
    return "UNKNOWN", text + ", and GitHub could not compare them"


def check_disk(read, a, counts, prs):
    free = shutil.disk_usage(os.path.expanduser(a.disk_path)).free / 1e9
    return ("ACT" if free < a.min_disk_gb else "OK"), "%.0f GB free (floor %g GB)" % (free, a.min_disk_gb)


def check_memory(read, a, counts, prs):
    if sys.platform == "darwin":
        m = re.search(r"free percentage:\s*(\d+)%", read.run(["memory_pressure", "-Q"]))
        s = re.search(r"used = (\S+)", read.run(["sysctl", "-n", "vm.swapusage"]))
        if not (m and s):
            raise Unread("memory_pressure or sysctl printed something new")
        free, swap = int(m.group(1)), s.group(1)
    elif sys.platform.startswith("linux"):
        with open(MEMINFO, encoding="ascii") as fh:
            kb = {k: int(v.split()[0]) for k, v in (line.split(":", 1) for line in fh)}
        free = round(100 * kb["MemAvailable"] / kb["MemTotal"])
        swap = "%.0fM" % ((kb["SwapTotal"] - kb["SwapFree"]) / 1024)
    else:
        return "UNKNOWN", "no way to read it on %s" % sys.platform
    # the percentage alone can look fine while swap fills up (lesson 74), so print both
    return ("ACT" if free < a.min_memory else "OK"), "%d%% free (floor %d%%), %s swap used" % (free, a.min_memory, swap)


CHECKS = [("open pull requests", check_open), ("opened against closed", check_flow),
          ("landed but still open", check_landed), ("claims", check_claims),
          ("conflicts and behind", check_conflicts), ("armed auto-merge", check_armed),
          ("GitHub Actions runs", check_runs), ("this plugin's version", check_plugin),
          ("installed hooks", check_hooks),
          ("production", check_production), ("free disk", check_disk), ("free memory", check_memory)]


def arguments(argv):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--repo", help="owner/name (default: the repository of this folder)")
    p.add_argument("--since", type=when, help="the last wake: a time ending in Z, or 45m, 3h, 2d (default 2h, and it says so)")
    p.add_argument("--production-cmd", help="a command of yours that prints the commit production runs; it is run in a shell")
    p.add_argument("--by-design", action="append", default=[], metavar="NAME",
                   help="a check or workflow that is red on purpose (lesson 71), or a hook that differs here on purpose; repeat it for more")
    p.add_argument("--days", type=int, default=7, help="window for opened against closed (default 7)")
    p.add_argument("--max-open", type=int, default=20, help="more open pull requests than this is ACT (default 20)")
    p.add_argument("--claim-hours", type=int, default=24, help="a claim without a sign for this long is stale (default 24)")
    p.add_argument("--min-disk-gb", type=float, default=20, help="default 20")
    p.add_argument("--min-memory", type=int, default=30, help="percent (default 30)")
    p.add_argument("--disk-path", default="~", help="where to measure free disk (default: your home folder)")
    p.add_argument("--retry-wait", type=float, default=3, help=argparse.SUPPRESS)
    p.add_argument("--sessions", help=argparse.SUPPRESS,
                   default=os.path.join(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude"), "sessions"))
    a = p.parse_args(argv)
    if a.days < 1:
        p.error("--days must be 1 or more")
    if a.repo and not re.match(r"^[\w.-]+/[\w.-]+$", a.repo):
        p.error("--repo must look like owner/name")
    a.now = dt.datetime.now(dt.timezone.utc)
    a.assumed = a.since is None
    a.runs_read = False
    a.since = a.since or a.now - dt.timedelta(hours=2)
    if a.since > a.now:
        p.error("--since is in the future")
    return a


def main(argv=None):
    a = arguments(argv)
    read = Reader()
    no_repo = ""
    if not a.repo:
        try:
            a.repo = read.json(["gh", "repo", "view", "--json", "nameWithOwner"])["nameWithOwner"]
        except Unread as e:
            no_repo = "%s; pass --repo owner/name" % e
    todo = [(n, f) for n, f in CHECKS if f is not check_production or a.production_cmd]
    local = (check_plugin, check_hooks, check_disk, check_memory)

    def one(check, counts, prs):
        try:
            if no_repo and check not in local:
                raise Unread(no_repo)
            return check(read, a, counts, prs)
        except Unread as e:
            return "UNKNOWN", str(e)
        except Exception as e:  # one broken check must not hide the others, nor pass as OK
            return "UNKNOWN", "the check itself failed: %s: %s" % (type(e).__name__, str(e)[:120])

    # Two pools, so that a check waiting for a shared answer never holds the place that answer needs.
    with ThreadPoolExecutor(2) as shared, ThreadPoolExecutor(WORKERS) as pool:
        counts = prs = lambda: None
        if not no_repo:
            counts, prs = shared.submit(read_counts, read, a).result, shared.submit(read_open, read, a).result
        jobs = [(n, pool.submit(one, f, counts, prs)) for n, f in todo]
        results = [(n,) + j.result() for n, j in jobs]

    print("%s, read %s" % (a.repo or "no repository", stamp(a.now)))
    for name, state, text in results:
        print("%-8s %s: %s" % (state, name, " ".join(text.split())))
    print("\nNo program answered these. Answer them yourself, each wake:")
    if not a.production_cmd:
        print("- whether main is live: pass --production-cmd (lesson 65)")
    for line in NOT_ANSWERED.splitlines():
        print("- " + line)
    states = [s for _, s, _ in results]
    print("\n%d OK, %d ACT, %d UNKNOWN. Next wake: --since %s" % (
        states.count("OK"), states.count("ACT"), states.count("UNKNOWN"),
        # unless every run since the last wake was read, they must still be new the next time
        stamp(a.now if a.runs_read else a.since)))
    return EXIT_ACT if "ACT" in states else EXIT_UNKNOWN if "UNKNOWN" in states else EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
