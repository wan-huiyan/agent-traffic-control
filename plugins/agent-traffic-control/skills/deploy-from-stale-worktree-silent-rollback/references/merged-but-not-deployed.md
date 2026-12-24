# Merged, green, and not live: the deploy never ran

Read this when a pull request merged with green CI but the live service has not changed, or when a docs or config pull request carries a deploy label nobody added. The short version is in [../SKILL.md](../SKILL.md).

## Find out whether a deploy ran

Many repos deploy from a workflow on `pull_request: types: [closed]`, behind a label (`auto-deploy`, `deploy`, `ship-it`), a path filter, or both. If the pull request did not satisfy it, the run ends as `skipped`, which is easy to read as success, and nothing on the pull request says the deploy did not happen.

```bash
gh run list --workflow=<deploy workflow>.yml --branch <merged branch> --limit 5 --json status,conclusion,createdAt,headSha,event
# what is the condition?
grep -nE -A6 "^on:|paths:|^ *if:|workflow_dispatch" .github/workflows/<deploy workflow>.yml
gh run list --workflow=<deploy workflow>.yml --status success --limit 3 --json createdAt,headBranch,headSha
```

| Newest run for your branch | Meaning |
|---|---|
| `skipped` | The condition kept your pull request out. A label condition: it lacked the label when it merged. A path filter: none of its files matched. |
| no row at all | The workflow's `on:` did not match: event type, base branch or paths |
| `failure` | An ordinary failure. If this is the first time the condition was ever met, suspect a missing permission in the deploy step |
| `success` | The deploy ran. If the old version is still live, the build may have packed old files: [../SKILL.md](../SKILL.md) |

Compare with a pull request that did deploy: which label or path does it have that yours lacks?

## Ship it now

- **The workflow has `workflow_dispatch`:** `gh workflow run <deploy workflow>.yml --ref main`.
- **It does not:** run the project's deploy script by hand, after the preflight in [../SKILL.md](../SKILL.md). The script packs local files, so an old checkout undoes merged work.
- Adding the label after the merge changes the record only. The `closed` event does not fire again.

Then confirm it is live: the serving revision changed (`gcloud run services describe <service> --region <region> --format='yaml(status.traffic)'`), its build came from your merge commit, and the change shows at the live address. Re-running a daily data job does not help when the change is in the service's own image, such as a template or a route.

### From a worktree, or for a Cloud Run job

`main` is usually checked out elsewhere, so deploy from a new folder at the current tip of main:

```bash
git fetch origin --quiet && git worktree add --detach "<new folder>" origin/main && cd "<new folder>" \
  && git merge-base --is-ancestor <merge commit> HEAD && echo "safe to deploy" || echo "STOP"
```

The folder has no ignored files such as `.env`: copy in what the deploy script needs.

- **Read the deploy script before setting `CI=1`.** In some scripts it skips the script's own check of the checkout, which you have just done by hand, and also skips the manual-only steps that set the schedule and permissions again. Without it, one such script failed on a scheduler permission after the image was already out. In another script `CI=1` may mean something else.
- **A Cloud Run job is not live when its image is deployed.** It uses the new image on its next run. Start one: `gcloud run jobs execute <job> --region <region> --project <project> --wait`. Read its log too: a job that finds today's data missing may exit 0 and do nothing. If the job has a flag for the latest date available (one had `--args="--target-date=max"`), use it. Then check the output's build time and one value your change controls, not just the exit code.
- **Do not blame the deploy for old alarms.** Look for the same alert in the runs before yours: `gcloud logging read '<the same filter>' --project <project> --freshness 3d --limit 15 --format='value(timestamp,textPayload)'`. If it was there already, report it separately.

## Stop it happening again

1. **Label automatically** with `actions/labeler` on the deployable paths. People can still remove the label. In `.github/labeler.yml`:

   ```yaml
   auto-deploy:
     - changed-files:
         - any-glob-to-any-file: ['<service folder>/**']
   ```

   and a workflow on `pull_request: types: [opened, synchronize, reopened]`, with `contents: read` and `pull-requests: write`, that runs `actions/labeler@v6` with `sync-labels: false`, so it never takes off a label a person added. Use the same paths as the deploy workflow's filter.
2. Say it in the pull request template and in every brief for an agent that ships code: "add the `auto-deploy` label before merging, or the deploy skips silently".
3. If it keeps happening, a required check that fails when the label is missing on service code.

## The opposite: a deploy nobody wanted

An automatic label covers the whole service folder, including files the image never uses: monitoring config, a README, a decision record. Merging one of those deploys whatever else is on main.

```bash
gh pr view <n> --json labels
# do this before merging. A new push puts the label back
gh pr edit <n> --remove-label auto-deploy
# after merging: skipped
gh run list --workflow=<deploy workflow>.yml --limit 2 --json conclusion,displayTitle
```

If such pull requests are common, exclude those folders in the deploy workflow's path filter and in the labeler, so that a labelled one is kept out too.
