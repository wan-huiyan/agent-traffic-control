---
name: deploy-from-stale-worktree-silent-rollback
listing_tier: name-led
description: |
  Before any deploy. Or old bugs are back in production, a merge is not live, another session changed the live file, or a page or CLAUDE.md shows old text.
author: Claude Code
version: 2.0.0
date: 2026-12-26
symptom_area: deploy
symptom: "You deployed, and fixes that had already merged are broken again in production."
first_step: "Move traffic back to the last good revision, then deploy from an up-to-date checkout."
---
# May this folder be deployed?

A build packs the files of a folder, not a commit (`gcloud builds submit <dir>`, `docker build <dir>`,
`gcloud run deploy --source <dir>`). From an old folder it takes merged fixes out of production, and still ends green.

**Production is broken right now?** [Roll back first](#roll-back-first), then come back here.

## 1. Ask the guard

```bash
bash "${CLAUDE_SKILL_DIR}/scripts/deploy_guard.sh" --live <commit> "<the folder that the build packs>"
```

It fetches, prints what it finds and changes nothing else. **Deploy only on exit status 0.**

| It says | Do this |
|---|---|
| not at `origin/main`, or files in no commit | Deploy [from a new folder](#3-deploy-from-a-new-folder). Whatever is in the folder would go live, uncommitted files too |
| the live commit is not contained, or git does not know it | Your deploy would remove somebody's work. Read [step 2](#2-has-somebody-else-changed-what-is-live) |
| it could not read something | Do what the line says and run it again. Not knowing is not a yes |
| OK, and it names ignored files such as `.env` | They may be packed too. Check that they belong there |

**`<commit>`** is what the revision that serves traffic reports: its image tag, a label, a version address. After a
rollback that is not the newest revision. If nothing reports it, [prove it](references/which-commit-is-live.md), and
from now on tag each image with `$(git rev-parse --short HEAD)`: only `:latest` means that nobody can tell.

**Not everything live is a commit**: a table, a query file, a config, a pointer to a model, a first deploy. The guard
refuses when nobody says what is live, because then nobody looked. Compare by hand, then use
`--live-not-a-commit "<what you compared>"`.

### Put it into the deploy script

These are its first lines. `HERE` must be the folder that the build packs. Only bash, started with the script's path,
can tell which folder that is: with `sh` on some systems, `zsh` or `bash < deploy.sh` it would be the folder you stand in, so
the first line stops there. They call the installed copy: a copy inside the project is missing from every folder older
than itself, and those are the dangerous ones.

```bash
: "${BASH_SOURCE[0]:?run this script with bash}"; HERE="$(CDPATH= cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LIST="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/plugins/installed_plugins.json"
PLUGIN="$(sed -n 's|.*"installPath": *"\([^"]*/agent-traffic-control/[^"]*\)".*|\1|p' "$LIST" | tail -1)"
GUARD="$PLUGIN/skills/deploy-from-stale-worktree-silent-rollback/scripts/deploy_guard.sh"
LIVE="$(curl -fsS --max-time 20 "https://<your service>/version")"
bash "$GUARD" --live "$LIVE" "$HERE" || { echo "Not deployed: the guard refused, or is not at $GUARD" >&2; exit 1; }
```

The list names the version in use, so this survives updates. If the plugin is listed twice, the last one counts; if that
is a version without the guard, the deploy stops until you update it. No plugin, no list or no guard: nothing is deployed.
That includes a CI machine. If a workflow deploys, let it check out main itself and call a script without these lines.

**These lines have the same gap.** A folder older than them holds a deploy script that never asks. So run the guard by
hand before you deploy from any folder that you did not just make.

## 2. Has somebody else changed what is live?

A handoff or an issue says how things were when it was written. Another session may have fixed the same thing since.

- **Read what is live twice**: before you build, and again just before you deploy. Read the deployed file, config or
  revision itself (for a table, the query that is deployed), not `main`, and search it for text that only one of the
  two fixes has.
- An open issue does not prove that it is unfixed. If a related one closed, find out why:
  `gh pr list --state merged --search "<file or issue>"`.
- **Never put a second fix on top of a live one.** That undoes the first, or leaves two mechanisms doing one job. If
  the live one works, stand down, even when yours is finished and reviewed. Only if yours is clearly better at
  something the live one lacks, take that one out and put yours in as **one** change.
- **Standing down:** check that yours never reached production, push your branch as a record, say on the issue what
  replaced it and what that does not cover, and remove only the test infrastructure that you made.

**A verdict goes stale too** ("do not deploy", "safe to ship"), even if you built nothing. Write main's commit into your
notes when you start; a shell variable is gone in the next shell. When the last reviewer is done, just before you give the verdict:

```bash
git fetch origin main && git log --oneline <that commit>..origin/main && echo "checked"
```

No `checked` means that it did not run. Every commit listed is one your verdict has not seen: check again what it could
change. A fix that landed meanwhile does not undo the time when the fault was live. Report that time separately.

## 3. Deploy from a new folder

```bash
git fetch origin main && git worktree add --detach "<new folder>" origin/main
```

It is clean, current and disturbs nobody. It has no ignored files: copy in what the deploy script reads, such as `.env`.
Run the guard, then the deploy script **of the new folder**. Then prove it: the serving revision changed, it reports your
commit, and the change shows at the live address. If you may not deploy, give the user the exact commands.

- **Leave the old folder as it is.** The main checkout is often parked on somebody's branch. A worktree may be pinned to
  the commit that a measurement ran on, and moving it changes the code under the result.
- **Commits that are only here** ("ahead") must be merged first. Otherwise the next deploy from main removes them.
- **`git pull` printed `Updating X..Y`, and the folder is still old:** it failed, often on `index.lock`. Another session's git may hold
  that lock. Follow [these checks](../dispatched-bash-agent-git-checkout-clobbers-uncommitted-edit/references/another-session-switched-the-branch.md#unable-to-create-indexlock-file-exists)
  and remove that one file. **Never delete the locks of all worktrees.**

## Roll back first

Send traffic back to the last good revision. It takes seconds and needs no build; look for the cause afterwards.

```bash
gcloud run services update-traffic <service> --region <region> --project <project> --to-revisions <good revision>=100
```

**A rollback holds the traffic.** The next deploy ends green and serves nobody until you release it, after you have
checked the new revision:

```bash
gcloud run services update-traffic <service> --region <region> --project <project> --to-latest
```

**What broke production? Find out before the next deploy.** If an old folder was deployed, main is right: deploy
[from a new folder](#3-deploy-from-a-new-folder). If a commit on main broke it, main still holds that commit after the
rollback, and the guard says OK, because main contains the older live commit. Revert or fix it on main before anybody deploys.

## Merged or saved, and you still see the old version

| What you see | Cause | Go to |
|---|---|---|
| You deployed, and merged fixes are broken again | The build packed an old folder | [Roll back](#roll-back-first), then [which commit is live](references/which-commit-is-live.md) |
| Merged with green CI, the live service unchanged, the deploy run `skipped` or missing | A label or path filter stopped the deploy | [merged but not deployed](references/merged-but-not-deployed.md) |
| A docs pull request carries a deploy label nobody added | The opposite | [a deploy nobody wanted](references/merged-but-not-deployed.md#the-opposite-a-deploy-nobody-wanted) |
| A dev server, a `file://` page, Read or your CLAUDE.md shows old text | It reads another checkout | [old content from another checkout](references/old-content-from-another-checkout.md) |

Also covers: flask-debug-cross-worktree-edit-stale, harness-read-write-base-repo-path-in-worktree-stale-tree,
injected-claude-md-is-the-worktrees-copy-not-mains, merged-pr-not-deployed-gate-label-missing,
multi-worktree-file-url-stale-content, verify-live-prod-before-shipping-superseded-fix.
