"""The three hooks are installed as single files, so their installers repeat a few functions.

A mend in one copy that never reaches the others is how a settings file gets lost, so this
fails when they drift apart. It also holds every hook to one first word for `--check`, which
a program reads.
"""
import ast
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOKS = Path(__file__).resolve().parents[2] / "plugins/agent-traffic-control/hooks"
FILES = {p.parent.name: p.read_text(encoding="utf-8") for p in sorted(HOOKS.glob("*/install.py"))}
ALIKE = {"read": set(FILES), "replace": set(FILES), "write": set(FILES), "script_of": {"leg-guard", "resume-gate"},
         "as_sh_reads": set(FILES), "plain": {"leg-guard", "resume-gate"}, "sure_of_path": {"leg-guard", "resume-gate"},
         "reaches": {"leg-guard", "resume-gate"}}


def body(text, name):
    """The source of one function, without what is meant to differ: the hook's name and how Path is imported."""
    for node in ast.parse(text).body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            source = ast.get_source_segment(text, node)
            return re.sub(r'prefix="[^"]*"', "prefix=NAME", source.replace("pathlib.Path", "Path"))
    raise AssertionError("no function %s" % name)


class HookInstallers(unittest.TestCase):
    def test_there_are_three(self):
        self.assertEqual(set(FILES), {"leg-guard", "resume-gate", "save-a-copy"})

    def test_what_they_repeat_is_the_same(self):
        for name, hooks in ALIKE.items():
            first, *others = sorted(hooks)
            for other in others:
                self.assertEqual(body(FILES[first], name), body(FILES[other], name), "%s: %s and %s" % (name, first, other))

    def test_a_changed_copy_is_noticed(self):
        changed = FILES["leg-guard"].replace("os.chmod(tmp, mode)", "pass")
        self.assertNotEqual(body(changed, "replace"), body(FILES["resume-gate"], "replace"))

    def test_check_starts_with_the_same_word_everywhere(self):
        with tempfile.TemporaryDirectory() as folder:
            settings = Path(folder, "settings.json")
            for hook in FILES:
                done = subprocess.run([sys.executable, "-B", str(HOOKS / hook / "install.py"), "--check", "--settings", str(settings)],
                                      capture_output=True, text=True, timeout=60)
                self.assertEqual((done.returncode, done.stdout.splitlines()[0]), (0, "NOT INSTALLED  %s" % settings), hook)
            self.assertFalse(settings.exists())


if __name__ == "__main__":
    unittest.main()
