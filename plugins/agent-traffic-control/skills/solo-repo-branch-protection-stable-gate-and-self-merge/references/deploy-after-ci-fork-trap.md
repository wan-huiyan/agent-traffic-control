# Deploy after CI: a fork can be called `main` too

Short version in [../SKILL.md](../SKILL.md). For any job started by `on: workflow_run` that holds secrets
or cloud credentials: deploy, publish, release, image push, `id-token: write`.

## The trap

```yaml
on:
  workflow_run: { workflows: ["CI"], types: [completed] }
jobs:
  deploy:
    if: >-
      github.event.workflow_run.conclusion == 'success' &&
      github.event.workflow_run.head_branch == 'main'      # a NAME, not proof of origin
    permissions: { contents: read, id-token: write }
```

1. Someone forks a public repo and opens a pull request from the fork's own `main`.
2. CI runs on that pull request, without secrets, and passes. Its `head_branch` is `main`.
3. The deploy job starts in **your** repository with **your** credentials. If it checks out
   `workflow_run.head_sha`, it builds and ships the fork's code.

"CI on a fork cannot read secrets" is true of the CI job. The deploy is another job.

## The fix

```yaml
    if: >-
      github.event_name == 'workflow_dispatch' ||
      (github.event.workflow_run.conclusion == 'success' &&
       github.event.workflow_run.head_branch == 'main' &&
       github.event.workflow_run.event == 'push' &&
       github.event.workflow_run.head_repository.full_name == github.repository)
```

(Drop the first line if the workflow cannot be started by hand.)

- `event == 'push'` closes the fork path: a fork's pull request gives `pull_request`, and only someone
  with write access can push to your `main`.
- The repository check is a second lock on the same door.
- Deploy the commit CI tested, `workflow_run.head_sha`, not whatever `main` is by then.
- The workflow file itself always comes from your default branch, so a pull request cannot change the
  condition. What starts it is not protected; the condition has to be.

On a private repo without outside forks nobody can reach this today. Fix it anyway: it is two lines, and
the repo may become public.

## Check it

- A run started by CI on a pull request shows the deploy job as **skipped**.
- A real merge to `main` starts CI by `push`, and the deploy job runs.
- A deploy started by hand proves nothing about this condition.

The same kind of mistake exists with `pull_request_target`. GitHub's page "Security hardening for GitHub
Actions" covers both.
