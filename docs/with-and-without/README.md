# With and without the plugin

Ten invented moments from coding sessions. For each: what is going on, and what to run next. Three agents with the plugin and three without, on two models, marked out of 20 by two markers.

| Model | With the plugin | Without |
|---|---|---|
| Opus 5.6 | 20.0 | 19.3 |
| Sonnet 5.6 | 20.0 | 18.5 |

**A small gain, from two of the ten.** Shown the output and asked what is going on, a current model reads all ten correctly without the plugin. The points lost were for the next command:

- **An issue already assigned to your own login** (3). Five of the six plain agents planned to look around and ask the user only if it was still unclear. With the plugin, all six planned to run the claim check or to stop and ask. The two markers disagreed on Sonnet's answers here.
- **An edit stashed by a reviewer** (7). The three plain Sonnet agents restored the stash without looking at it first. That is a strict reading of the sheet.

**The hidden skills were found.** Three moments (1, 6 and 9) are covered only by files Claude does not see in its list. All six agents with the plugin opened the right file, all three times.

**What this does not show.** The agents were given the moment to judge. In a real session the hard part is noticing that something is odd at all, and this does not test it. It also does not test the hooks.

## How it was run

- 24 December 2026, in Claude Code subagents that do not load the author's own settings. Version 2.0.0, before release.
- The with side was told the skills were installed, got [their names and descriptions](listing.md) as Claude sees them, and could open any file in the plugin. It was told to read that list first, which a real session is not.
- The situations were written by an agent that knew the plugin, and nine of the ten are covered by one of its skills, so they favour it.
- The scoring sheet was written before any run. Two Opus 5.6 agents marked the answers. They were not told which side wrote them, and the "opened:" lines were taken out. Some answers with the plugin still named its folder or a script, so the markers could tell.
- Every run is published, whichever way it went. Local folder names in the answers are replaced.

## Files

- [`task.md`](task.md) and [`situations.md`](situations.md): what both sides were given
- [`scoring-sheet.md`](scoring-sheet.md): the 20 points
- `answers/`: all twelve
- [`marks.csv`](marks.csv): every score from both markers, two per moment
