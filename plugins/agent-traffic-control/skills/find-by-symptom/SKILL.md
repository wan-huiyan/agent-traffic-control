---
name: find-by-symptom
listing_tier: short
description: |
  git, gh, a worktree, a subagent or a workflow did something odd and no listed skill names it:
  search this page by the error message or by what you see, then read the skill it points to.
  Use when running several sessions or agents on one repository.
---
# Find a skill by what you are seeing

Most skills in this plugin are hidden from the skill list, so the Skill tool cannot load them.
They are all listed on one page, [SYMPTOMS.md](SYMPTOMS.md), in this folder: what you might see,
what to do first, and which skill has the full story.

1. **Search the page**, do not read all of it. Use a few words of the exact message:
   ```bash
   grep -i "already used by worktree" "<this skill's folder>/SYMPTOMS.md"
   ```
   The folder is the "Base directory for this skill" shown when the skill loads.
2. **Nothing matches?** Search for the thing involved (`worktree`, `squash`, `stash`, `agent`), or read
   the one section of the page that fits.
3. **Open the linked `SKILL.md`** with Read and follow it. The one-line advice on the page is only the
   first step.

Running the pull request queue and shared machines for several sessions is a job of its own:
use `control-tower`.
