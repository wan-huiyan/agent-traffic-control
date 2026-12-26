# Merged, green, and not live: the deploy never ran

Read this when a pull request merged with green CI and the live service has not changed, or when a docs or config pull
request carries a deploy label nobody added. Short version: [../SKILL.md](../SKILL.md).

## Find out whether a deploy ran

Many repos deploy when a pull request closes, behind a label (`auto-deploy`), a path filter, or both. If yours did not
satisfy it, the run ends as `skipped`, which looks like success, and the pull request says nothing.

```bash
gh run list --workflow=<deploy workflow>.yml --branch <merged branch> --limit 5 --json status,conclusion,createdAt,headSha,event
# what is the condition?
grep -nE -A6 "^on:|paths:|^ *if:|workflow_dispatch" .github/workflows/<deploy workflow>.yml
```

| Newest run for your branch | Meaning |
|---|---|
| `skipped` | It lacked the label when it merged, or none of its files matched the path filter |
| no row at all | The workflow's `on:` did not match: event, base branch or paths |
| `failure` | An ordinary failure. If the condition was never met before, suspect a missing permission |
| `success` | It ran. If the old version is still live, it packed old files, or a rollback [holds the traffic](../SKILL.md#roll-back-first) |

## Ship it now

- **The workflow has `workflow_dispatch`:** `gh workflow run <deploy workflow>.yml --ref main`.
- **It does not:** run the deploy script by hand [from a new folder](../SKILL.md#3-deploy-from-a-new-folder), after the
  guard, because an old folder undoes merged work.
- Adding the label now does nothing: the `closed` event does not fire again.
- Running a daily data job again does not help when the change is in the service's own image.
- **Read the deploy script before you set `CI=1`.** In one it skipped the script's own check of the folder, and the steps
  that set the schedule and permissions again; without it, that script failed on a permission after the image was already
  out. In another it may mean something else.
- **A Cloud Run job uses the new image on its next run.** Start one: `gcloud run jobs execute <job> --region <region>
  --project <project> --wait`. Then read its log and output: a job that finds no data for today may exit 0 and do nothing.
  If it has a flag for the latest date with data, use that.
- An alarm after the deploy may be older than it. Look for it in earlier runs before you blame the deploy.

## Stop it happening again

Let `actions/labeler` add the label from the deploy workflow's own paths, with `sync-labels: false`, so that it never
takes off a label a person added. Say it in every brief for an agent that ships code. A person can still remove the
label; if that keeps happening, make a missing label a failing check.

## The opposite: a deploy nobody wanted

An automatic label covers the whole service folder, also files the image never uses, such as a README. Merging one of
those deploys whatever else is on main.

```bash
gh pr view <n> --json labels
# before you merge. A new push puts the label back
gh pr edit <n> --remove-label auto-deploy
# after the merge it must say skipped
gh run list --workflow=<deploy workflow>.yml --limit 2 --json conclusion,displayTitle
```

If it happens often, leave those folders out of both path filters.
