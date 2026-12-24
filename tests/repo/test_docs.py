"""The README and docs: links resolve, transcripts are real, no hook state leaks."""
import os
import re
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HOOK = os.path.join(ROOT, "plugins/agent-traffic-control/hooks/resume-gate")
sys.path.insert(0, HOOK)
import resume_gate  # noqa: E402

PAGES = ("README.md", "docs/SKILLS.md", "docs/demo/hook-output.txt",
         "plugins/agent-traffic-control/skills/find-by-symptom/SYMPTOMS.md",
         "docs/MOVED.md", "docs/demo/claim-output.txt")
# Same construction as the hook's own guard test: never spell the string out.
NEEDLE = "".join(["PARTIAL output recovered from the ", "ag", "ent"])


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


class Docs(unittest.TestCase):
    def test_relative_links_resolve(self):
        for rel in (p for p in PAGES if p.endswith(".md")):
            text = re.sub(r"`[^`\n]*`", "", read(rel))
            for link in re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", text):
                if "://" in link:
                    continue
                target = os.path.normpath(os.path.join(ROOT, os.path.dirname(rel), link))
                self.assertTrue(os.path.exists(target), "%s -> %s" % (rel, link))

    def test_the_table_of_old_names_matches_the_tree(self):
        moved = read("docs/MOVED.md")
        old = re.findall(r"(?m)^\| `([a-z0-9-]+)` \|", moved)
        live = set(os.listdir(os.path.join(ROOT, "plugins/agent-traffic-control/skills")))
        self.assertGreater(len(old), 90)
        self.assertEqual(len(old), len(set(old)), "a name is listed twice")
        self.assertEqual(set(old) & live, set(), "listed as gone, but still there")
        for name in os.listdir(os.path.join(ROOT, "archive")):
            self.assertIn(name, old, "in archive/ but not in docs/MOVED.md")

    def test_no_page_carries_the_hook_state(self):
        for rel in PAGES:
            text = read(rel)
            self.assertNotIn(NEEDLE, text, rel)
            self.assertIsNone(resume_gate._MARK_RE.search(text), rel)

    def test_readme_transcripts_come_from_the_recorded_run(self):
        recordings = [" ".join(read(rel).split()) for rel in
                      ("docs/demo/claim-output.txt", "docs/demo/hook-output.txt")]
        # fences with no language tag are the three terminal transcripts
        blocks = [body for lang, body in re.findall(
            r"^```(\w*)\n(.*?)^```$", read("README.md"), re.M | re.S) if not lang]
        self.assertEqual(len(blocks), 3)
        for block in blocks:
            said = [" ".join(line.split("[...]")[0].split("  # ")[0].split())
                    for line in block.splitlines()]
            # one block, one recording: lines from two runs cannot be spliced
            self.assertTrue(any(all(s in r for s in said if s) for r in recordings), block)

    def test_the_claim_race_still_runs_and_matches_its_recording(self):
        """Which session wins is timing, so compare with the two ids made one."""
        def shape(text):
            text = re.sub(r"session-(a1f3|9c2e)", "SESSION", text)
            return sorted(text.splitlines())
        run = subprocess.run([sys.executable, os.path.join(ROOT, "docs/demo/run_claim_race.py")],
                             capture_output=True, text=True, timeout=300)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(shape(run.stdout), shape(read("docs/demo/claim-output.txt")))


if __name__ == "__main__":
    unittest.main()
