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

It is three hooks you can install and 20 skills written from failures met while doing this.

## See it work: two sessions, one issue

Two sessions signed in to the same GitHub account look identical to an assignee and a label. The claim
skill's script also writes the session's id in a comment and reads the comments back, so only one of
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

This is the real script against a stand-in for `gh`, with made-up session ids; it has not been run
against GitHub itself. `python3 docs/demo/run_claim_race.py` reruns it, and
[claim-output.txt](docs/demo/claim-output.txt) is the full output of one run, including a count: one
winner and one stop in 20 of 20 races. Which session wins is down to timing.
[The tests](tests/claim/test_claim.py) check the same thing on every change.

The hooks are shown at work further down. `python3 docs/demo/run_hooks.py` reruns that
(needs pytest, installs nothing), and [hook-output.txt](docs/demo/hook-output.txt) is the full output
of one run. The other session and the interrupted session in it are toys made for the demo.

Claude Code's own [worktrees](https://code.claude.com/docs/en/worktrees.md) keep sessions' files apart.
This is about what is left over: the shared machine, the pull request queue, and what agents report.
If you only ever run one session, you will get little from it.

<img src="docs/readme/paper-plane.svg" width="100%" alt=""/>

## Hook 1: `leg-guard`, one heavy test run at a time

**Stops:** a session starting a heavy `pytest` run while another session's is still running.

```
$ python3 -m pytest toy_suite -q          # while another session runs the same suite

BLOCKED by leg-guard: 1 peer test leg(s) are already running on this machine.

  85398   00:03     python -m pytest toy_suite -q
  [...]
(hook exit code 2: Claude Code does not run the command)
```

**Install** (no plugin needed):

```bash
git clone --depth 1 https://github.com/wan-huiyan/agent-traffic-control.git /tmp/agent-traffic-control
python3 /tmp/agent-traffic-control/plugins/agent-traffic-control/hooks/leg-guard/install.py
```

**Then name your test folders**, or it may do nothing: the built-in list is the author's own. Use
bare names with no slash, in `~/.claude/settings.json`:

```json
{ "env": { "LEG_GUARD_SUITES": "tests,e2e" } }
```

It only sees `pytest` runs that name one of those folders, a single file inside one included (and a
`gate_receipt.py run` script). This setting has not been tried from a live Claude Code session. Add the
comment `# DR_LEG_FORCE=1` to run anyway. If the hook itself fails, the command is allowed.
Remove it with `install.py --uninstall`. More: [leg-guard](plugins/agent-traffic-control/hooks/leg-guard/README.md).

## Hook 2: `resume-gate`, no push on unreviewed agent work

**Stops:** after an interrupted session is resumed, a `git push`, or a tool on its publishing list, while
subagent work from before the interruption was never checked. It asks for your approval; it does not
refuse outright. A merge (`gh pr merge`) does not ask.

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

**Install.** It edits your global `~/.claude/settings.json`; `install.py --uninstall` takes out only its own
entries. It must be run from a folder that will not disappear, so copy it first:

```bash
git clone --depth 1 https://github.com/wan-huiyan/agent-traffic-control.git /tmp/agent-traffic-control
mkdir -p ~/.claude/tools/resume-gate
cp /tmp/agent-traffic-control/plugins/agent-traffic-control/hooks/resume-gate/{resume_gate.py,install.py} ~/.claude/tools/resume-gate/
python3 ~/.claude/tools/resume-gate/install.py
```

Commits are not gated. The condition for `git -C <path> push` has not been confirmed to fire.
More, including how to uninstall: [resume-gate](plugins/agent-traffic-control/hooks/resume-gate/README.md).

## Hook 3: `save-a-copy`, unsaved edits survive a stray `git checkout`

**Saves:** edits nobody has committed, just before a git command that would wipe them: `checkout` or
`restore` of files, `reset --hard`, `stash`, `clean -f`, `worktree remove --force` and others. It refuses
nothing. It asks for your approval only when something would be wiped that it could not copy.

```
$ git checkout -- .          # by a helper that wants to compare with the last commit
save-a-copy: Before `git checkout`, the unsaved edits in /work/shop were copied (2 changed files): refs/[...]
This brings them back, all or only the files named after it, and never overwrites newer edits: [...]

$ /usr/bin/python3 /work/tools/save_a_copy.py restore /work/shop refs/save-a-copy/[...]
save-a-copy: put back 2 files: price.py, stock.py
```

**Install.** Off by default, like the other two:

```bash
git clone --depth 1 https://github.com/wan-huiyan/agent-traffic-control.git /tmp/agent-traffic-control
python3 /tmp/agent-traffic-control/plugins/agent-traffic-control/hooks/save-a-copy/install.py
```

The copies stay in your repository for 14 days, outside your branches. A normal push does not send them,
but `git push --mirror` would. It does not see `rm`, scripts that call git inside, or edits made earlier
in the same command. It has not been tried in a live Claude Code session yet. Remove it with
`install.py --uninstall`. More: [save-a-copy](plugins/agent-traffic-control/hooks/save-a-copy/README.md).

<img src="docs/readme/paper-plane.svg" width="100%" alt=""/>

## The skills

```bash
/plugin marketplace add wan-huiyan/agent-traffic-control
```

```bash
/plugin install agent-traffic-control@wan-huiyan-agent-traffic-control
```

The plugin does **not** install the hooks; they run only if you install them as above.

**Check that the installed copy is the latest.** A marketplace added from a personal GitHub repo, like this one, does not update by default, so an install can sit months behind while new lessons land here. Compare `claude plugin details agent-traffic-control | head -1` with the `version` in [`plugin.json`](plugins/agent-traffic-control/.claude-plugin/plugin.json). If it is behind, run `claude plugin marketplace update wan-huiyan-agent-traffic-control` and then `claude plugin update agent-traffic-control@wan-huiyan-agent-traffic-control`. To keep it current, run `/plugin`, open the Marketplaces tab, select this marketplace and switch auto-update on (an administrator can set `"autoUpdate": true` on its `extraKnownMarketplaces` entry in managed settings).

Of the skills, 18 are listed for Claude, so it can pick them up by itself. The other 2 are hidden to
keep the skill list short. One page, which you can search by error message or by what you see, leads to
the hidden ones and to single parts of the longer ones:
**[What are you seeing?](plugins/agent-traffic-control/skills/find-by-symptom/SYMPTOMS.md)**.
Claude reaches it through the `find-by-symptom` skill.

**Version 2.0.0 removed and renamed skills.** Many short notes are now part of a longer skill, some
moved to [`archive/`](archive/) (readable, not installed), and two moved to a second plugin that has since
been retired to `archive/` as well.
[docs/MOVED.md](docs/MOVED.md) says where every old name is, and the
[changelog](docs/CHANGELOG.md) says how to get the old set back.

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

### Does it help?

A little. We gave ten invented moments to agents with and without the plugin, on two models, and had the
answers marked without saying which was which. Out of 20: Opus 5.6 scored 20.0 with it and 19.3 without,
Sonnet 5.6 20.0 and 18.5. Shown the output, a current model already reads most of these correctly. The test
gave them the moment to judge; it does not show whether they would notice it in a real session, and it does
not test the hooks. [Situations, answers and scores](docs/with-and-without/).

<img src="docs/readme/paper-plane.svg" width="100%" alt=""/>

## Check it yourself

```bash
# the issue claim
python3 -m unittest discover -s tests/claim
# the symptom page and these docs
python3 -m unittest discover -s tests/repo
# every hidden skill can be reached, no dead link
python3 scripts/check_skill_routes.py .
python3 -m pytest plugins/agent-traffic-control/hooks/leg-guard/tests -q
python3 -m pytest plugins/agent-traffic-control/hooks/resume-gate/tests -q
python3 -m pytest plugins/agent-traffic-control/hooks/save-a-copy/tests -q
```

## More

- [All skills, grouped by moment](docs/SKILLS.md)
- [Changelog](docs/CHANGELOG.md)
- [Contributing](CONTRIBUTING.md)

The retired `git-worktree` page and its script, in [`archive/git-worktree`](archive/git-worktree/SKILL.md),
come from [EveryInc/compound-engineering-plugin](https://github.com/EveryInc/compound-engineering-plugin),
MIT, copyright (c) 2025 Every ([notice](archive/git-worktree/LICENSE)).

## License

MIT — see [LICENSE](LICENSE). The `archive/git-worktree` folder carries its authors' notice as well.
