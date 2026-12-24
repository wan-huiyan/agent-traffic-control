# Searching the process list on a shared machine

Short version in [../SKILL.md](../SKILL.md).

| Search (macOS 27.2, tested 2026-12-23) | Your own wrapper shell | Another shell that mentions the words |
|---|---|---|
| `pgrep -f`, `pgrep -fl`, also inside `$( )`, a pipe or a loop | not matched | matched |
| `pgrep -a -f` | matched | matched |
| `ps ... \| grep` | matched | matched |

On Linux `pgrep` leaves out only itself unless you pass `-A` (`--ignore-ancestors`). That is from the
manual and was not tested.

What a wrong "busy" does: a waiter never ends, a clean-up skips a folder whose owner is long gone, you
decline to start work because "another session is running it". Nothing corrects it, because a waiter
that still waits looks like a job that still runs.

- **The bracket trick covers one word.** `grep -E "[x]codebuild|pytest"` still finds itself through
  `pytest`. `| grep -v pgrep` removes `pgrep`, not the wrapper shell.
- **Filter on `args`, not `comm`.** `comm` is cut short for long paths, so a filter on it can find
  nothing while five real jobs run.
- **The order of options does not show whose job it is.** The working folder does. A process that
  started when you started nothing is not yours.
- **Nothing found is not "finished".** It can also mean killed, or never started.
- **A slow test run on a shared machine is usually load.** One run took 6.8 times as long with the same
  pass counts while another session was testing. Read `uptime` before you blame your change.
