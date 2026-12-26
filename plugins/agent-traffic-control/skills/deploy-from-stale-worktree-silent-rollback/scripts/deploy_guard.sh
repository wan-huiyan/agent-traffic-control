#!/usr/bin/env bash
# May this folder be deployed? It must be clean, at current main, and contain what is live now.
#
#   deploy_guard.sh --live <commit> <folder>
#   deploy_guard.sh --live-not-a-commit "<why, and what you compared instead>" <folder>
#
#   <folder>            the folder that the build packs. There is no default: the folder you stand in is
#                       often another one
#   --live <commit>     the commit that production runs now, as production reports it. An empty value is
#                       refused, because that is what a failed command leaves behind
#   --live-not-a-commit when git can't compare: a table, a config, a first deploy. It needs a reason. It
#                       skips this one check only
#   --main <branch>     the branch that goes live. Default: the remote's own default branch
#   --remote <name>     default: origin
#   --seconds <n>       how long one call to the remote may take. Default: 60
#
# Exit status: 0 go ahead, 1 refused, 2 a wrong call. Deploy only on 0.
# It changes nothing except what a fetch changes, and never prints what is in a file.
#
# What it can't see: what changes after it has looked; files that git calls clean although a filter strips
# something on commit, such as notebook outputs; ignored files inside a submodule. If a commit on main
# broke production, main still holds it after a rollback, and this program does not refuse.
set -u -o pipefail
export LC_ALL=C

CHILD="" TMP=""

wrong_call() { printf 'WRONG CALL: %s. Nothing was checked; see the first lines of %s.\n' "$1" "$0" >&2; exit 2; }
refuse() { printf 'REFUSED: %s\n' "$1" >&2; exit 1; }
fact() { printf '%-18s %s\n' "$1:" "$2"; }

# At most $2 lines of $1, each with a dash, then how many more there are.
some() {
  printf '%s\n' "$1" | awk -v most="$2" 'NR <= most {print "  - " $0} END {if (NR > most) print "  - and " NR - most " more"}'
}

stop_child() {
  [ -n "$CHILD" ] || return 0
  # CONT, because a stopped process does not end on TERM. KILL, for one that ignores TERM
  kill -TERM -- "-$CHILD"; kill -CONT -- "-$CHILD"; sleep 0.5; kill -KILL -- "-$CHILD"
  wait "$CHILD"; CHILD=""
} 2>/dev/null
clean_up() { stop_child; [ -z "$TMP" ] || rm -f "$TMP"; }
trap clean_up EXIT
trap 'exit 130' INT
trap 'exit 143' TERM HUP

# Runs a command for at most $SECONDS_ALLOWED. macOS has no `timeout`. `set -m` gives the command a process
# group of its own, so that the ssh or the helper which git started is ended with it.
limited() {
  local end=$((SECONDS + SECONDS_ALLOWED)) status
  # macOS's bash now and then prints "child setpgid ... not permitted" here, without harm. Hide that, not what
  # the command says
  set -m; { "$@" </dev/null 2>&3 3>&- & CHILD=$!; } 3>&2 2>/dev/null; set +m
  while kill -0 "$CHILD" 2>/dev/null; do
    if [ "$SECONDS" -gt "$end" ]; then stop_child; return 124; fi
    sleep 0.1
  done
  wait "$CHILD" 2>/dev/null; status=$?; CHILD=""
  return "$status"
}

ask_remote() {
  limited git -c gc.auto=0 -c maintenance.auto=false "$@" && return 0
  [ $? -ne 124 ] || refuse "$REMOTE did not answer within $SECONDS_ALLOWED seconds, so nobody knows what main is now: run \`git fetch $REMOTE\` in $HERE yourself and see what it waits for."
  refuse "$REMOTE could not be read (git says why above), so nobody knows what main is now: get \`git fetch $REMOTE\` to work in $HERE first."
}

main() {
  local LIVE="" REASON="" HAVE_LIVE="" HAVE_REASON="" FOLDER="" HAVE_FOLDER="" MAIN="" REMOTE=origin SECONDS_ALLOWED=60
  while [ $# -gt 0 ]; do
    case "$1" in
      -h|--help) awk 'NR > 1 && /^#/ {sub(/^# ?/, ""); print; next} NR > 1 {exit}' "$0"; exit 2 ;;
      --live|--live-not-a-commit|--main|--remote|--seconds)
        [ $# -ge 2 ] || wrong_call "$1 needs a value"
        case "$1" in
          --live) LIVE=$2 HAVE_LIVE=1 ;;
          --live-not-a-commit) REASON=$2 HAVE_REASON=1 ;;
          --main) MAIN=$2; [ -n "$MAIN" ] || wrong_call "--main is empty" ;;
          --remote) REMOTE=$2; [ -n "$REMOTE" ] || wrong_call "--remote is empty" ;;
          --seconds) SECONDS_ALLOWED=$2 ;;
        esac
        shift 2 ;;
      -*) wrong_call "unknown option $1" ;;
      *) [ -z "$HAVE_FOLDER" ] || wrong_call "two folders: $FOLDER and $1"
         FOLDER=$1 HAVE_FOLDER=1; shift ;;
    esac
  done
  [ -n "$FOLDER" ] || wrong_call "name the folder that the build packs"
  case "$SECONDS_ALLOWED" in ""|0*|*[!0-9]*|?????*) wrong_call "--seconds needs a whole number from 1 to 9999" ;; esac
  [ -z "$HAVE_LIVE" ] || [ -z "$HAVE_REASON" ] || wrong_call "--live and --live-not-a-commit exclude each other"
  case "$REASON" in *[![:space:]]*) ;; *) [ -z "$HAVE_REASON" ] || wrong_call "--live-not-a-commit needs a reason" ;; esac

  [ -z "$HAVE_LIVE" ] || case "$LIVE" in
    "") refuse "the live commit is empty, so the command that reads it failed: run that command by itself and repair it." ;;
    *[!0-9a-fA-F]*|?|??|???|????|?????|??????)
      refuse "\"$LIVE\" is not a commit id: give what production reports, at least 7 characters. If it reports no commit, compare by hand and use --live-not-a-commit." ;;
  esac

  # Which folder, and is it the one git talks about? A hook leaves GIT_DIR and others behind
  local names HERE TOP COMMIT out status
  names=$(git rev-parse --local-env-vars) || refuse "git does not run here, so nothing can be checked: repair git first."
  unset $names GIT_NAMESPACE GIT_CEILING_DIRECTORIES
  # Replaced objects and grafts can make a commit look contained that is not. A graft file at plain /dev/null
  # would bring a hint from git, and that would count as a change
  export GIT_TERMINAL_PROMPT=0 GIT_NO_REPLACE_OBJECTS=1 GIT_GRAFT_FILE=/dev/null/none GIT_NO_LAZY_FETCH=1
  # with ./ in front, because CDPATH can send a bare name elsewhere
  case "$FOLDER" in /*) ;; *) FOLDER=./$FOLDER ;; esac
  cd "$FOLDER" 2>/dev/null || refuse "there is no folder $FOLDER that can be opened: name the folder that the build packs."
  HERE=$(pwd -P)
  fact "folder" "$HERE"
  [ "$(git rev-parse --is-inside-work-tree)" = true ] && TOP=$(git rev-parse --show-toplevel) ||
    refuse "git can't read $HERE as a checkout: deploy from a clone or a worktree of the project."
  COMMIT=$(git rev-parse --verify --quiet 'HEAD^{commit}') || refuse "$HERE has no commit yet: deploy from a checkout of main."
  fact "its commit" "$(git log -1 --date=short --format='%H %cd %s') ($(git symbolic-ref --quiet --short HEAD || echo 'on no branch'))"
  [ -n "$(git ls-tree HEAD)" ] ||
    refuse "no commit holds anything in $HERE, so git can't say what is in it: name the folder that holds the source."
  [ "$(git rev-parse --is-shallow-repository)" = false ] ||
    refuse "this clone has only a part of the history (shallow), so it can't show what is contained in what: run \`git fetch --unshallow $REMOTE\` first."

  # Main, as the remote has it now. The clone's own idea of it may be weeks old
  if [ -z "$MAIN" ]; then
    TMP=$(mktemp "${TMPDIR:-/tmp}/deploy-guard.XXXXXX") || refuse "no temporary file could be made: free some disk space first."
    ask_remote ls-remote --symref "$REMOTE" HEAD >"$TMP"
    MAIN=$(sed -n 's|^ref: refs/heads/\(.*\)[[:space:]]HEAD$|\1|p' "$TMP")
    [ -n "$MAIN" ] || refuse "$REMOTE does not say which branch is its main one: name the branch with --main."
  fi
  local ref="refs/remotes/$REMOTE/$MAIN" tip behind ahead
  ask_remote fetch --quiet --no-tags --no-recurse-submodules "$REMOTE" "+refs/heads/$MAIN:$ref"
  tip=$(git rev-parse --verify --quiet "$ref^{commit}") && behind=$(git rev-list --count "HEAD..$tip") &&
    ahead=$(git rev-list --count "$tip..HEAD") || refuse "$REMOTE/$MAIN could not be compared with this folder: deploy from a new clone."
  fact "$REMOTE/$MAIN" "$(git log -1 --date=short --format='%H %cd %s' "$tip")"
  fact "compared with it" "$behind behind, $ahead ahead"

  # Files that are in no commit. Any warning counts too: git exits 0 when it could not open a folder.
  # The settings are given with -c, because only those reach the submodules too
  local changed hidden sub ignored
  changed=$(git --no-optional-locks -c core.fsmonitor=false -c core.untrackedCache=false -c core.trustctime=true -c core.checkStat=default \
    -c status.showUntrackedFiles=normal status --porcelain --ignore-submodules=none 2>&1) || refuse "git can't tell which files changed ($changed): deploy from a new folder."
  if [ -z "$changed" ]; then fact "uncommitted files" "none"; else
    fact "uncommitted files" "$(printf '%s\n' "$changed" | wc -l | tr -d ' ')"; some "$changed" 10; fi
  hidden=$(git -C "$TOP" ls-files -v | sed -n 's/^[a-zS] //p') || refuse "git can't list the files of $TOP: deploy from a new folder."
  [ -z "$hidden" ] || { fact "not watched by git" "their changes stay hidden"; some "$hidden" 10; }
  sub=$(git -C "$TOP" submodule status --recursive 2>&1) || refuse "the submodules can't be read ($sub): repair them, or deploy from a new folder."
  [ -z "$sub" ] || fact "submodules" "$(printf '%s\n' "$sub" | wc -l | tr -d ' '). NOT COVERED: ignored files and unwatched changes inside them"

  # Ignored files stay out of git and may still be packed. Names only, likely secrets first
  ignored=$(git ls-files --others --ignored --exclude-standard --directory 2>&1) || refuse "git can't list the ignored files ($ignored): deploy from a new folder."
  if [ -n "$ignored" ]; then
    fact "ignored files" "may be packed too, unless .dockerignore or .gcloudignore leaves them out"
    out='(^|/)"?\.env|\.(pem|key|p12|tfvars)"?$|secret|credential'
    some "$(printf '%s\n' "$ignored" | grep -iE "$out"; printf '%s\n' "$ignored" | grep -ivE "$out")" 10
  fi

  # What is live
  local live="" newer=""
  if [ -n "$HAVE_REASON" ]; then
    fact "live commit" "NOT COMPARED, because: $REASON"
  elif [ -z "$HAVE_LIVE" ]; then
    fact "live commit" "not given"
  else
    live=$(git rev-parse --verify --quiet "$LIVE^{commit}") ||
      refuse "git does not know the live commit $LIVE, although $REMOTE/$MAIN was just fetched: somebody deployed work that is not on $MAIN, so find that commit (\`git fetch --all\`) before you replace it."
    # a branch or a tag may have a name that looks like a commit id
    case "$live" in "$(printf '%s' "$LIVE" | tr A-F a-f)"*) ;; *) refuse "$LIVE is the name of a branch or tag here: give the full commit id." ;; esac
    git merge-base --is-ancestor "$live" HEAD; status=$?
    case "$status" in
      0) newer=$(git rev-list --count "$live..HEAD") || refuse "git can't compare the live commit with this folder: deploy from a new clone."
         fact "live commit" "$live is contained. Newer commits that would go live: $newer (after a rollback, perhaps also the one that broke it)" ;;
      1) fact "live commit" "$live is NOT contained: $(git log -1 --date=short --format='%cd %s' "$live")" ;;
      *) refuse "git can't tell whether the live commit $live is contained: deploy from a new clone." ;;
    esac
  fi

  # The answer
  [ "$COMMIT" = "$tip" ] ||
    refuse "this folder is not at $REMOTE/$MAIN. Leave it as it is, somebody may use it, and deploy from a new one: git -C \"$HERE\" worktree add --detach \"<new folder>\" $REMOTE/$MAIN"
  [ -z "$changed" ] || refuse "files that are in no commit would be deployed: commit and merge them, or deploy from a new folder at $REMOTE/$MAIN."
  [ -z "$hidden" ] || refuse "git was told not to watch some files, so changes in them stay hidden: deploy from a new folder at $REMOTE/$MAIN."
  [ -z "$(printf '%s\n' "$sub" | grep -v '^ ')" ] || refuse "a submodule is missing or at another commit than $MAIN wants: run \`git submodule update --init --recursive\` first."
  [ -n "$HAVE_LIVE$HAVE_REASON" ] ||
    refuse "nobody said what is live now: give the commit that production reports with --live, or say with --live-not-a-commit what you compared instead."
  [ -n "$HAVE_REASON" ] || [ "$newer" != "" ] ||
    refuse "$MAIN does not contain the live commit $live, so this deploy would take that work out of production: merge it into $MAIN first, or, if it was squash merged, compare the content and use --live-not-a-commit."
  if [ -n "$HAVE_REASON" ]; then echo "OK: clean and at current $REMOTE/$MAIN. Nobody compared it with what is live."
  else echo "OK: clean, at current $REMOTE/$MAIN, and it contains what is live."; fi
  exit 0
}

main "$@"
