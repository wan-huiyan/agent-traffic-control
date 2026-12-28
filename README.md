<h1 align="center"><img src="docs/readme/banner.svg" width="100%" alt="Agent Traffic Control"/></h1>

<p align="center">
  <img src="docs/readme/how-it-works.svg" width="720" alt="A small film. Two robots, one in a scarf and one in a beanie, stand for two Claude sessions on one project. Both run for issue 7. A penguin with headphones and a flag, the traffic controller, lets the one in the scarf have it: Claimed, go ahead. The other hears: Stop, number 7 is taken. Then their test runs go one after the other. Last, after a crash, a box of work nobody checked waits while the penguin asks you: push it anyway? You choose yes or not yet."/>
  <br/><sub>A drawn story of three real parts: the issue claim, then two of the three hooks. Their real output is below.</sub>
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/github/license/wan-huiyan/agent-traffic-control" alt="license"/></a>
  <a href="https://github.com/wan-huiyan/agent-traffic-control/commits"><img src="https://img.shields.io/github/last-commit/wan-huiyan/agent-traffic-control" alt="last commit"/></a>
  <a href="https://claude.com/claude-code"><img src="https://img.shields.io/badge/Claude_Code-plugin-orange" alt="Claude Code plugin"/></a>
</p>

> **Run several [Claude Code](https://claude.com/claude-code) sessions on one repository without them colliding:** two test runs at once, a push on
> work nobody reviewed, two sessions taking one issue, work lost in a squash merge.

It is 19 skills written from failures met while doing this, six small programs that they use, and three
hooks. **The hooks are off until you install them.** Claude Code's own
[worktrees](https://code.claude.com/docs/en/worktrees.md) keep sessions' files apart; this is about what is
left over: the shared machine, the pull request queue, and what agents report. If you only ever run one
session, you will get little from it.

## Install

Type these two lines in Claude Code, not in a terminal:

```bash
/plugin marketplace add wan-huiyan/agent-traffic-control
```

```bash
/plugin install agent-traffic-control@wan-huiyan-agent-traffic-control
```

This installs the skills and their programs. It does **not** install the hooks; each needs its own step, below.

## Three things to try today

Say them to Claude:

1. **"Which of these worktrees and branches can go? Only list them."** The answer for each one is SAFE, KEEP,
   ASK or CANNOT READ, with the reason. The program deletes nothing.
2. **"Before you merge pull request 12, check that it does not undo newer work."** An old branch can merge
   without a conflict and still put old files back. The program merges it on trial, in a scratch folder, and
   names the landed work that it finds would be gone. It can't see every case, such as a new value written over
   somebody's landed one.
3. **"Claim issue 7 before you start."** A second session that claims the same issue is told to stop, even when
   both use the same GitHub login. This writes to the issue (a comment, a `wip` label, you as assignee), and so
   far it has only been run against a stand-in for GitHub.

They need git 2.38 or later and `gh`, logged in. Two habits cost nothing: give each session a worktree of its
own, and open the thing itself before you repeat what an agent reported about it.

## See it work: two sessions, one issue

Two sessions signed in to the same GitHub account look identical to an assignee and a label. The claim
program also writes the session's id in a comment and reads the comments back, so only one of
two sessions that race for an issue goes on:

```
$ claim.py claim 7                  # in session-9c2e
CLAIMED: issue #7 belongs to session session-9c2e. Go ahead.
(exit code 0)

$ claim.py claim 7                  # in session-a1f3, same GitHub login, at the same time
STOP: do not start work on issue #7. Session session-9c2e claimed it first.
[...]
(exit code 3)
```

This is the real program against a stand-in for `gh`, with made-up session ids; it has not been run
against GitHub itself. In a copy of this repository, `python3 docs/demo/run_claim_race.py` reruns it: one winner
and one stop in 20 of 20 races ([full output](docs/demo/claim-output.txt)). Which session wins is down to timing.
[The tests](tests/claim/test_claim.py) check the same thing on every change.

<img src="docs/readme/paper-plane.svg" width="100%" alt=""/>

## Three hooks, all off until you install them

| Hook | What it does | You must set | What it costs |
|---|---|---|---|
| `leg-guard` | refuses to start a heavy `pytest` run while another session's `python -m pytest` run is going | the names of your test folders, or it may do nothing | about 28 ms on each shell command, 90 ms on a heavy run |
| `resume-gate` | after an interrupted session is resumed, asks you before a `git push` if a helper was cut off before the interruption | nothing | it reads the chat once for each such call |
| `save-a-copy` | keeps a copy of unsaved edits before a git command that would wipe them | nothing | about 14 ms on most commands, 60 ms with `git` in them, 0.3 s to copy one small edit, seconds for large files |

They change your global `~/.claude/settings.json`, so they apply to every project on the computer. Each has
an `install.py` with two more words. `--check` compares the installed hook with the copy beside that `install.py`.
`--uninstall` takes out its own entries and leaves your other settings alone. **Use it before you delete a hook's
file:** while the settings still point at a file that is gone, `leg-guard` blocks every shell command and
`resume-gate` every push. All three have limits, named below and on their pages. The examples come from
[one recorded run](docs/demo/hook-output.txt) with toy sessions; in a copy of this repository,
`python3 docs/demo/run_hooks.py` reruns it (it needs pytest and installs nothing).

You do not need the plugin for this. For any of them, get the files first:

```bash
git clone --depth 1 https://github.com/wan-huiyan/agent-traffic-control.git /tmp/agent-traffic-control
```

### `leg-guard`: one heavy test run at a time

```
$ python3 -m pytest toy_suite -q          # while another session runs the same suite

BLOCKED by leg-guard: 1 peer test leg(s) are already running on this machine.

  85398   00:03     python -m pytest toy_suite -q
  [...]
(hook exit code 2: Claude Code does not run the command)
```

```bash
python3 /tmp/agent-traffic-control/plugins/agent-traffic-control/hooks/leg-guard/install.py
```

**Then name your test folders.** The built-in list is the author's own. Use bare names with no slash, in
`~/.claude/settings.json`:

```json
{ "env": { "LEG_GUARD_SUITES": "tests,e2e" } }
```

It only stops `pytest` runs that name one of those folders, a single file inside one included (and a
`gate_receipt.py run` script). A run that is already going is seen only if it was started as
`python -m pytest <folder>`; one started as plain `pytest <folder>` is missed. This setting has not been tried
from a live Claude Code session. Add the comment `# DR_LEG_FORCE=1` to run anyway. If the hook's code hits an
error, the command is allowed.
[More](plugins/agent-traffic-control/hooks/leg-guard/README.md).

### `resume-gate`: asks before a push after a helper was cut off

```
This session is resuming after an interruption. The following subagent work was produced but never
assessed by the session that started it:

  - Fix three disclosure defects
  - Review the readability commit
  [...]

$ git push origin feature/example-branch
permissionDecision: ask
reason: This session resumed after an interruption and has unreviewed subagent work outstanding: [...]
(Claude Code stops and waits for a person to approve the push)
```

It must be installed from a folder that will not disappear:

```bash
mkdir -p ~/.claude/tools/resume-gate
cp /tmp/agent-traffic-control/plugins/agent-traffic-control/hooks/resume-gate/{resume_gate.py,install.py} ~/.claude/tools/resume-gate/
python3 ~/.claude/tools/resume-gate/install.py
```

It asks; it does not refuse, unless the gate itself fails: then it blocks the call. It asks before the publishing
tools on its list as well. **Nothing asks before a merge (`gh pr merge`)**, a commit or another `gh` command. A
helper that finished but was never reviewed is not flagged. It keeps asking until a later resume, even after you
have checked the work. The condition for `git -C <path> push` has not been confirmed to fire. [More](plugins/agent-traffic-control/hooks/resume-gate/README.md).

### `save-a-copy`: unsaved edits survive a stray `git checkout`

```
$ git checkout -- .          # by a helper that wants to compare with the last commit
save-a-copy: Before `git checkout`, the unsaved edits in /work/shop were copied (2 changed files): refs/[...]
This brings them back, all or only the files named after it, and never overwrites newer edits: [...]

$ /usr/bin/python3 /work/tools/save_a_copy.py restore /work/shop refs/save-a-copy/[...]
save-a-copy: put back 2 files: price.py, stock.py
```

```bash
python3 /tmp/agent-traffic-control/plugins/agent-traffic-control/hooks/save-a-copy/install.py
```

It acts before `checkout` or `restore` of files, `reset --hard`, `stash`, `clean -f`, `worktree remove --force` and
others. It asks only when something would be wiped that it could not copy; in a run with nobody to ask, that
question denies the command. The copies stay in your repository, outside your branches, for at least 14 days:
old ones go only when a new copy is made, and the newest of each worktree stays. A new file with a password that
git does not ignore is copied too. A normal push does not send the copies, but `git push --mirror` would. It does
not see `rm`, scripts that call git inside, or edits made earlier in the same command. `--uninstall` also removes
its program, and with it the restore command, but not the copies. It has not been tried in a live Claude Code
session yet. [More](plugins/agent-traffic-control/hooks/save-a-copy/README.md).

<img src="docs/readme/paper-plane.svg" width="100%" alt=""/>

## The skills

Claude reads the name and a short description of each at the start of every session, about 1,700 tokens in all.
Of the skills, 18 are listed for Claude, so it can pick them up by itself. The other 1 is hidden to keep that list short. One
page, which you can search by error message or by what you see, leads to it and to single parts of the longer
ones: **[What are you seeing?](plugins/agent-traffic-control/skills/find-by-symptom/SYMPTOMS.md)**.
Claude reaches it through the `find-by-symptom` skill.

| Listed skill | Reach for it when |
|---|---|
| `find-by-symptom` | something odd happened and no name below fits |
| `control-tower` | one session runs the pull request queue and shared machines for the others |
| `overnight-multi-issue-implementation` | a group of issues should become reviewed pull requests while you sleep |
| `gh-issue-claim-coordination` | another session might take the same issue |
| `pre-dispatch-agent-isolation-parameter-not-prompt` | you are about to send agents that will commit |
| `design-subagent-with-plan-schema-executes-and-deploys-live-infra` | an agent with cloud access is asked only to decide |
| `dispatched-bash-agent-git-checkout-clobbers-uncommitted-edit` | a review agent says your edit is missing |
| `parallel-impl-agent-dies-mid-stream-verify-working-tree` | an agent stalled, or says it is done: what did it really leave? |
| `check-a-stale-branch-is-not-undoing-newer-main-work` | an old branch may undo newer work on `main`, or git says squash-merged work is missing |
| `stacked-pr-base-branch-deletion-auto-closes-dependent` | you are about to merge with `gh` or delete a branch, or something closed by itself |
| `pr-conflict-from-mid-flight-merges` | a clean pull request now has conflicts, or two branches took the same number |
| `solo-repo-branch-protection-stable-gate-and-self-merge` | something broken reached `main` on a solo repo |
| `safe-bulk-worktree-branch-cleanup` | dozens of old worktrees and branches |
| `worktree-does-not-isolate-shared-installed-artefacts` | a worktree test result cannot be right |
| `deploy-from-stale-worktree-silent-rollback` | you are about to deploy, a deploy brought back old bugs, or another session changed what is live |
| `poll-loop-treats-an-unreadable-status-as-finished` | a watch loop says a job is done |
| `recover-killed-session-from-transcript-and-worktree` | a session crashed partway |
| `usage-limit-handoff-one-page-with-paste-in-starters` | your usage limit is near and work is live |

**A name that is not here?** Version 2.0.0 and later ones merged and renamed skills, and moved some to
[`archive/`](archive/) (readable, not installed). [docs/MOVED.md](docs/MOVED.md) says where every old name is, and
the [changelog](docs/CHANGELOG.md) says how to get the old set back.

### Does it help?

A little. We gave ten invented moments to agents with and without the plugin, on two models, and had the
answers marked without saying which was which. Out of 20: Opus 5.6 scored 20.0 with it and 19.3 without,
Sonnet 5.6 20.0 and 18.5. Shown the output, a current model reads all ten correctly without the plugin; the points
lost were for the next command. The test gave them the moment to judge; it does not show whether they would notice
it in a real session, and it does not test the hooks. Most skills have been rewritten since, and the test has not
been run again. [Situations, answers and scores](docs/with-and-without/).

## Keep it current

A marketplace added from a personal GitHub repo, like this one, does not update by default, so an install can sit
months behind. Compare `claude plugin details agent-traffic-control | head -1` with the `version` in
[`plugin.json`](plugins/agent-traffic-control/.claude-plugin/plugin.json). If it is behind:

```bash
claude plugin marketplace update wan-huiyan-agent-traffic-control
claude plugin update agent-traffic-control@wan-huiyan-agent-traffic-control
```

To keep it current, run `/plugin`, open the Marketplaces tab, select this marketplace and switch auto-update on (an
administrator can set `"autoUpdate": true` on its `extraKnownMarketplaces` entry in managed settings). An update
needs a restart of Claude Code.

A plugin update does not touch an installed hook. To check one, fetch a fresh copy first, here for `leg-guard`:

```bash
new=$(mktemp -d) && git clone --depth 1 https://github.com/wan-huiyan/agent-traffic-control.git "$new" && python3 "$new"/plugins/agent-traffic-control/hooks/leg-guard/install.py --check
```

## Check it yourself

```bash
# the issue claim
python3 -m unittest discover -s tests/claim
# the programs, the symptom page and these docs
python3 -m unittest discover -s tests/repo
# every hidden skill can be reached, no dead link
python3 scripts/check_skill_routes.py .
python3 -m pytest plugins/agent-traffic-control/hooks/leg-guard/tests -q
python3 -m pytest plugins/agent-traffic-control/hooks/resume-gate/tests -q
python3 -m pytest plugins/agent-traffic-control/hooks/save-a-copy/tests -q
```

[All skills, grouped by moment](docs/SKILLS.md) · [Changelog](docs/CHANGELOG.md) · [Contributing](CONTRIBUTING.md)

## License

MIT, see [LICENSE](LICENSE). The retired `git-worktree` page and its script, in
[`archive/git-worktree`](archive/git-worktree/SKILL.md), come from
[EveryInc/compound-engineering-plugin](https://github.com/EveryInc/compound-engineering-plugin),
MIT, copyright (c) 2025 Every ([notice](archive/git-worktree/LICENSE)).
