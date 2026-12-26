# Check that the installed copy is the latest

Read this before you rely on this skill on a machine, or after a long gap. The one-line rules are in [lessons.md](lessons.md); this file has each rule in full, why it exists and how to check it. War stories are in [pitfalls.md](pitfalls.md).

<a id="lesson-62"></a>

### 62. A lesson written to the repo is not a lesson loaded: check the reader's copy

**Rule.** Before you rely on this skill, check that the copy your session loaded is the latest: compare the installed plugin's version with the version in the repo's `plugin.json`. If it is behind, refresh it, and turn on auto-update for its marketplace so it stays current. Check every machine where a coordinator runs, and name the loaded version in a session's first status tally.

**Why.** A marketplace added from a personal GitHub repo does not update by default. In one project the owner's main machine still ran a version installed four months earlier, from before this skill existed, because its marketplace had not refreshed since. Every lesson added in those months was written to the repo and never loaded on that machine, so the failures they describe kept happening there.

**How to check.**

```bash
# prints the plugin’s name, then the installed version
claude plugin details <plugin> | head -1
jq -r '.plugins["<plugin>@<marketplace>"][] | .version + "  " + .installPath' ~/.claude/plugins/installed_plugins.json
# the latest
gh api repos/<owner>/<repo>/contents/plugins/<plugin>/.claude-plugin/plugin.json -H 'Accept: application/vnd.github.raw' | jq -r .version
```

If they differ, refresh the marketplace's listing and then the plugin. Run both: the second is what updates the installed plugin.

```bash
claude plugin marketplace update <marketplace>
claude plugin update <plugin>@<marketplace>
```

Then turn on auto-update: run `/plugin`, open the Marketplaces tab, select the marketplace and switch auto-update on. An administrator can set the same thing for everyone, with `"autoUpdate": true` on the marketplace's `extraKnownMarketplaces` entry in managed settings:

```json
"extraKnownMarketplaces": {
  "<marketplace>": {
    "source": { "source": "github", "repo": "<owner>/<repo>" },
    "autoUpdate": true
  }
}
```

**The same gap inside a repository.** Rules in a repository's `.claude/rules` folder did not load for files in a worktree that lay outside the folder the session had started in: seen on one machine, with nothing to say so. If your sessions start in one folder and work in worktrees somewhere else, give them those rules through a hook, or name the rule files in each brief. To check your setup, put a marker sentence in one rule file, work on a matching file in such a worktree, and ask the session to quote the marker.

A refreshed plugin loads after `/reload-plugins` or in the next session. The same gap applies to any rule written down for an agent: one that is broken again after being written down belongs in a hook or a check, not in more words.
