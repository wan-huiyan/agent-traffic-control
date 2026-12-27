# Which commit is live, when nothing says so

Read this when production reports no commit. Short version: [../SKILL.md](../SKILL.md). The examples are for Google Cloud.

**1. Which revision serves, and who deployed it?** After a rollback it is not the newest one.

```bash
gcloud run services describe <service> --region <region> --project <project> --format="yaml(status.traffic)"
gcloud run revisions list --service <service> --region <region> --project <project> --limit 5 \
  --format="table(metadata.name,metadata.creationTimestamp,metadata.annotations['serving.knative.dev/creator'],spec.containers[0].image)"
```

**2. Get what was built.** Pick the build by its image and time: another session may have built since.

```bash
gcloud builds list --project <project> --limit 5 --format="table(id,createTime,status,images[0])"
gcloud builds describe <build> --project <project> --format="value(source.storageSource.bucket,source.storageSource.object)"
# a new empty folder, so that no older build is left in it
mktemp -d
gcloud storage cp "gs://<bucket>/<object>" "<new folder>/source.tgz" && tar -xzf "<new folder>/source.tgz" -C "<new folder>"
grep -n "<text that only the fix has>" "<new folder>/<file>"
```

Another builder: read the file out of the image, with `crane export <image> - | tar -xO <path without the first slash>`
or `docker run --rm --entrypoint cat <image> <path>`. `:latest` proves nothing: it is a fresh image of old files.

**3. Which commits hold exactly that file?** Do the same with a second file if several match.

```bash
git log --all --format=%H -- <file> | while read -r sha; do
  git show "$sha:<file>" 2>/dev/null | cmp -s - "<new folder>/<file>" && git log -1 --format="%h %cI %s" "$sha"
done
```

No match, also after `git fetch --all` and in every other clone: it was deployed with changes that are in no commit. Find
the folder before anybody cleans it up.

**4. Which folder was it?** Compare the file in each one that `git worktree list` prints, and in every other clone. The
right one has the same content and changed shortly before the build. Run the guard on it: how far behind it is tells you
which other fixes the deploy removed.
