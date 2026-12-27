# An issue was closed, and the work is not done

## What closed it?

```bash
gh api --paginate repos/<owner>/<repo>/issues/<N>/timeline \
  --jq '.[] | select(.event=="closed") | {created_at, commit_id, actor: .actor.login}'
gh api repos/<owner>/<repo>/commits/<commit_id>/pulls --jq '.[] | {number, title, merged_at}'
gh pr view <M> --json files,title,body --jq '{title, files: [.files[].path]}'
git show -s --format=%B <commit_id>
```

- No `commit_id`: somebody may have closed it by hand. Look at the pull requests linked in the issue too.
- A closing word, and files that do not do the work: closed by mistake. Reopen it, and say which pull request closed it and
  what is still to do. If another merged pull request did the work, leave it closed.
- Close it again from the pull request that does the work: `fix(<area>): <what> (closes #N)`.
- A pull request that merges into another branch than the default one closes nothing.

## Is a check worth it?

Rarely. In 85 days with 449 merged pull requests, one search found no issue that was still wrongly closed: mostly the real
work had closed it earlier. It hurts when the plan lands **first**. If your repository merges by itself on green, nobody reads
the title, and then this check helps. It fails a pull request that changes only `docs/` and has a closing word:

```yaml
# .github/workflows/closing-word-lint.yml
on:
  pull_request:
    types: [opened, edited, reopened, synchronize]   # edited: the title or body changed
jobs:
  lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
      - env:
          # pass the text as variables: ${{ }} inside `run` would execute it
          PR_TITLE: ${{ github.event.pull_request.title }}
          PR_BODY: ${{ github.event.pull_request.body }}
          GH_TOKEN: ${{ github.token }}
        run: |
          CLOSING=$(printf '%s %s' "$PR_TITLE" "$PR_BODY" \
            | grep -Eio '\b(close[sd]?|fix(e[sd])?|resolve[sd]?)\b[ \t:]*#[0-9]+' || true)
          FILES=$(gh pr view ${{ github.event.pull_request.number }} --json files --jq '.files[].path')
          NOT_DOCS=$(echo "$FILES" | grep -vc '^docs/' || true)
          if [[ -n "$CLOSING" && "$NOT_DOCS" -eq 0 ]]; then
            echo "::error::'$CLOSING' would close an issue, but only docs changed. Write the bare number instead."
            exit 1
          fi
```
