"""The two gates a second plugin could have slipped past: versions and dead links."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MAIN = "plugins/agent-traffic-control/skills/find-by-symptom/SKILL.md"
OLD_NAME = "git-diff-2dot-vs-3dot-merge-safety"  # listed in docs/MOVED.md


class Gates(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.root = os.path.join(self.tmp, "repo")
        shutil.copytree(ROOT, self.root, ignore=shutil.ignore_patterns(".git", "__pycache__"))

    def run_gate(self, script):
        r = subprocess.run([sys.executable, os.path.join(self.root, script), self.root],
                           cwd=self.root, capture_output=True, text=True, timeout=120)
        return r.returncode, r.stdout + r.stderr

    def append(self, rel, text):
        with open(os.path.join(self.root, rel), "a") as fh:
            fh.write(text)

    def edit_json(self, rel, change):
        path = os.path.join(self.root, rel)
        with open(path) as fh:
            data = json.load(fh)
        change(data)
        with open(path, "w") as fh:
            json.dump(data, fh)

    def add_second_plugin(self):
        """A small, valid second plugin. The repository ships one; the gates must hold for two."""
        with open(os.path.join(self.root, "VERSION")) as fh:
            version = fh.read().strip()
        home = os.path.join(self.root, "plugins", "second-plugin")
        os.makedirs(os.path.join(home, ".claude-plugin"))
        os.makedirs(os.path.join(home, "skills", "small-example"))
        with open(os.path.join(home, ".claude-plugin", "plugin.json"), "w") as fh:
            json.dump({"name": "second-plugin", "version": version}, fh)
        with open(os.path.join(home, "skills", "small-example", "SKILL.md"), "w") as fh:
            fh.write("---\nname: small-example\ndescription: An example.\n---\n# Example\n")
        self.edit_json(".claude-plugin/marketplace.json", lambda market: market["plugins"].append(
            {"name": "second-plugin", "source": "./plugins/second-plugin", "version": version}))

    def test_the_untouched_copy_passes(self):
        for script in (".github/scripts/validate_plugins.py", "scripts/check_skill_routes.py"):
            code, out = self.run_gate(script)
            self.assertEqual(code, 0, out)

    def test_a_second_plugin_cannot_drift_from_VERSION(self):
        self.add_second_plugin()
        code, out = self.run_gate(".github/scripts/validate_plugins.py")
        self.assertEqual(code, 0, out)

        def bump(market):
            for p in market["plugins"]:
                if p["name"] == "second-plugin":
                    p["version"] = "9.9.9"
        self.edit_json(".claude-plugin/marketplace.json", bump)
        self.edit_json("plugins/second-plugin/.claude-plugin/plugin.json",
                       lambda pj: pj.update(version="9.9.9"))
        code, out = self.run_gate(".github/scripts/validate_plugins.py")
        self.assertNotEqual(code, 0, out)
        self.assertIn("`second-plugin` plugin version (9.9.9)", out)

    def test_links_that_would_be_dead_after_an_install_fail(self):
        self.add_second_plugin()
        code, out = self.run_gate("scripts/check_skill_routes.py")
        self.assertEqual(code, 0, out)
        for link in ("../../../second-plugin/skills/small-example/SKILL.md",
                     "../../../../docs/MOVED.md"):
            path = os.path.join(self.root, MAIN)
            with open(path) as fh:
                before = fh.read()
            self.append(MAIN, "\n[there](%s)\n" % link)
            # the file is there in the repository: only the install would lose it
            self.assertTrue(os.path.exists(os.path.join(os.path.dirname(path), link)))
            code, out = self.run_gate("scripts/check_skill_routes.py")
            self.assertNotEqual(code, 0, out)
            self.assertIn(link, out)
            with open(path, "w") as fh:
                fh.write(before)

    def test_an_old_name_is_allowed_only_in_history_files(self):
        self.append("docs/CHANGELOG.md", "\n`%s`\n" % OLD_NAME)
        code, out = self.run_gate("scripts/check_skill_routes.py")
        self.assertEqual(code, 0, out)
        self.append("README.md", "\n`%s`\n" % OLD_NAME)
        code, out = self.run_gate("scripts/check_skill_routes.py")
        self.assertNotEqual(code, 0, out)
        self.assertIn(OLD_NAME, out)

    def test_the_copied_description_checker_is_not_edited_here(self):
        with open(os.path.join(ROOT, "scripts/check_skill_descriptions.py"), encoding="utf-8") as fh:
            text = fh.read()
        note = re.search(r"\n--8<-- vendoring note.*?--8<-- end vendoring note --8<--\n", text, re.S)
        pinned = re.search(r"upstream sha256\s+([0-9a-f]{64})", note.group()).group(1)
        rest = text[:note.start()] + text[note.end():]
        self.assertEqual(hashlib.sha256(rest.encode()).hexdigest(), pinned)


if __name__ == "__main__":
    unittest.main()
