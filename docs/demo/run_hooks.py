#!/usr/bin/env python3
"""Run the three hooks for real and print what each one says when it acts.

    python3 docs/demo/run_hooks.py > docs/demo/hook-output.txt

Needs pytest (for the toy peer run). Changes nothing outside a temporary folder
and installs nothing: each hook script is run directly and fed the JSON that
Claude Code sends it on stdin. The peer test run is a toy that sleeps; the
interrupted session is the made-up fixture in the hook's own tests. For save-a-copy
the temporary folder is printed as /work.
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HOOKS = os.path.join(ROOT, "plugins/agent-traffic-control/hooks")
LEG = os.path.join(HOOKS, "leg-guard/leg_guard.py")
GATE = os.path.join(HOOKS, "resume-gate/resume_gate.py")
COPY = os.path.join(HOOKS, "save-a-copy/save_a_copy.py")
FIXTURE = os.path.join(HOOKS, "resume-gate/tests/fixtures/incident.jsonl")
HOOK_PYTHON = "/usr/bin/python3" if os.path.exists("/usr/bin/python3") else sys.executable


def hook(script, args, payload, env=None):
    return subprocess.run([HOOK_PYTHON, script] + args, input=json.dumps(payload),
                          capture_output=True, text=True, timeout=60, env=env)


def leg_guard(work):
    os.mkdir(os.path.join(work, "toy_suite"))
    with open(os.path.join(work, "toy_suite", "test_slow.py"), "w") as fh:
        fh.write("import time\n\ndef test_slow():\n    time.sleep(40)\n")
    env = dict(os.environ, LEG_GUARD_SUITES="toy_suite")
    command = "python3 -m pytest toy_suite -q"
    call = {"tool_name": "Bash", "tool_input": {"command": command}}

    print("=== leg-guard (LEG_GUARD_SUITES=toy_suite)")
    print("\n# Session A starts the suite, and it is still running:")
    print("$ %s &" % command)
    # Detached through a shell that exits at once, so the peer is not a child of
    # this script: the guard ignores its own process family, as it should.
    started = subprocess.run(
        ["/bin/sh", "-c", '"$0" -m pytest toy_suite -q >/dev/null 2>&1 & echo $!',
         sys.executable], cwd=work, capture_output=True, text=True, check=True)
    peer = int(started.stdout)
    try:
        time.sleep(3)
        r = hook(LEG, [], call, env)
        if r.returncode != 2:
            sys.exit("leg-guard did not block (exit %d); is pytest installed?" % r.returncode)
        print("\n# Session B asks to run the same command. The hook answers:")
        sys.stdout.write(r.stderr)
        print("(hook exit code %d: Claude Code does not run the command)" % r.returncode)
    finally:
        try:
            os.kill(peer, signal.SIGKILL)
        except ProcessLookupError:
            pass
        time.sleep(1)
    r = hook(LEG, [], call, env)
    print("\n# After session A ends, the same request: exit code %d, %s"
          % (r.returncode, "allowed" if r.returncode == 0 else "BLOCKED"))


def resume_gate(work):
    repo = os.path.join(work, "repo")
    subprocess.run(["git", "init", "-q", repo], check=True)
    with open(os.path.join(repo, "half_done.py"), "w") as fh:
        fh.write("# written by a subagent that was killed\n")
    transcript = os.path.join(work, "session.jsonl")
    shutil.copy(FIXTURE, transcript)
    base = {"transcript_path": transcript, "cwd": repo}

    print("\n=== resume-gate")
    print("\n# A session that was interrupted while subagents ran is resumed. The hook adds:")
    r = hook(GATE, ["session-start"], dict(base, source="resume"))
    context = json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]
    body = context.rstrip("\n").split("\n")
    # The last line is the hook's own state mark. A file that quoted it would be
    # read back as state, so it is left out here.
    print("\n".join(body[:-1]).rstrip())
    print("(one more line, the hook's own state mark, is left out)")
    with open(transcript, "a") as fh:           # Claude Code records the added text
        fh.write(json.dumps({"type": "user", "content": context}) + "\n")

    for command in ("git status", "git push origin feature/example-branch"):
        r = hook(GATE, ["pre-tool-use"],
                 dict(base, tool_name="Bash", tool_input={"command": command}))
        print("\n$ %s" % command)
        if not r.stdout:
            if "push" in command:
                sys.exit("resume-gate let the push through")
            print("(the hook says nothing: exit code %d)" % r.returncode)
            continue
        out = json.loads(r.stdout)["hookSpecificOutput"]
        if out["permissionDecision"] != "ask":
            sys.exit("resume-gate did not ask")
        print("permissionDecision: %s" % out["permissionDecision"])
        print("reason: %s" % out["permissionDecisionReason"])
        print("(Claude Code stops and waits for a person to approve the push)")


def save_a_copy(work):
    work = os.path.realpath(work)
    shop, tools = os.path.join(work, "shop"), os.path.join(work, "tools")
    os.mkdir(tools)
    program = shutil.copy(COPY, tools)
    env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_AUTHOR_NAME="demo", GIT_AUTHOR_EMAIL="demo@invalid",
               GIT_COMMITTER_NAME="demo", GIT_COMMITTER_EMAIL="demo@invalid")

    def sh(command, show=True):
        r = subprocess.run(["/bin/sh", "-c", command], cwd=shop, env=env, capture_output=True, text=True)
        if show:
            print(("$ %s\n%s" % (command, r.stdout + r.stderr)).replace(work, "/work").rstrip())
        return r

    def write(name, text):
        with open(os.path.join(shop, name), "w") as fh:
            fh.write(text)

    print("\n=== save-a-copy")
    subprocess.run(["git", "init", "-q", shop], check=True)
    write("price.py", "PRICE = 1\n")
    write("stock.py", "STOCK = 1\n")
    write(".gitignore", ".env\n")
    sh("git add . && git commit -q -m first", show=False)
    write("price.py", "PRICE = 2\n")
    write("stock.py", "STOCK = 2\n")
    write(".env", "TOKEN=x\n")
    print("\n# Two files hold edits that nobody has committed:")
    sh("git status --short")
    print("\n# A helper wants to compare with the last commit. Before its command runs, the hook adds:")
    out = json.loads(hook(program, [], {"cwd": shop, "tool_input": {"command": "git checkout -- ."}}, env).stdout)
    said = out["hookSpecificOutput"]
    if "permissionDecision" in said:
        sys.exit("save-a-copy asked, although it could copy everything")
    sh("git checkout -- .")
    print(said["additionalContext"].replace(work, "/work"))
    print("\n# The edits are gone (the first command prints nothing), and the second one brings them back:")
    sh("git status --short")
    back = sh(said["additionalContext"].split("newer edits: ")[1])
    sh("git status --short")
    if back.returncode or open(os.path.join(shop, "price.py")).read() != "PRICE = 2\n":
        sys.exit("save-a-copy did not bring the edits back")

    print("\n# Something it does not copy: the hook asks.")
    print("$ git clean -fdx")
    out = json.loads(hook(program, [], {"cwd": shop, "tool_input": {"command": "git clean -fdx"}}, env).stdout)
    print("permissionDecision: %s" % out["hookSpecificOutput"]["permissionDecision"])
    print("reason: %s" % out["hookSpecificOutput"]["permissionDecisionReason"].replace(work, "/work"))


def main():
    work = tempfile.mkdtemp(prefix="hook-demo-")
    try:
        leg_guard(work)
        resume_gate(work)
        save_a_copy(work)
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
