# You are asked to review a stack of dependent pull requests

Give the reviewer each one's diff against **its own base**. A diff against `main` also holds everything below it, so
findings land on the wrong author.

```bash
# is it really a stack?
gh pr list --state open --json number,headRefName,baseRefName
# outside the repository, so that no commit picks these up
d=$(mktemp -d)
for n in <bottom> <middle> <top>; do
  gh pr diff $n > "$d/pr-$n.diff"
  gh pr view $n --json baseRefName,body > "$d/pr-$n.json"
done
# an empty file means that gh failed
ls -l "$d"
```

- `gh pr diff` already compares with the base that the pull request names.
- Name each base in the prompt ("58, on top of 57's branch"), so that nobody reports code as missing that is in the one below.
- Commit review reports to the **bottom** branch, or as a small docs pull request on `main`. On the top branch they would
  travel with somebody's code. If the bottom one has merged, use the docs pull request.
- More than four deep: review the bottom two or three first.
