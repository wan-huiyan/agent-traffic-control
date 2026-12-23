"""The README and docs: links resolve, transcripts are real, no hook state leaks."""
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HOOK = os.path.join(ROOT, "plugins/agent-traffic-control/hooks/resume-gate")
sys.path.insert(0, HOOK)
import resume_gate  # noqa: E402

PAGES = ("README.md", "docs/SKILLS.md", "docs/demo/hook-output.txt",
         "plugins/agent-traffic-control/skills/find-by-symptom/SYMPTOMS.md")
# Same construction as the hook's own guard test: never spell the string out.
NEEDLE = "".join(["PARTIAL output recovered from the ", "ag", "ent"])


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


class Docs(unittest.TestCase):
    def test_relative_links_resolve(self):
        for rel in PAGES[:2] + PAGES[3:]:
            text = re.sub(r"`[^`\n]*`", "", read(rel))
            for link in re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", text):
                if "://" in link:
                    continue
                target = os.path.normpath(os.path.join(ROOT, os.path.dirname(rel), link))
                self.assertTrue(os.path.exists(target), "%s -> %s" % (rel, link))

    def test_no_page_carries_the_hook_state(self):
        for rel in PAGES:
            text = read(rel)
            self.assertNotIn(NEEDLE, text, rel)
            self.assertIsNone(resume_gate._MARK_RE.search(text), rel)

    def test_readme_transcripts_come_from_the_recorded_run(self):
        recorded = " ".join(read("docs/demo/hook-output.txt").split())
        # fences with no language tag are the two terminal transcripts
        blocks = [body for lang, body in re.findall(
            r"^```(\w*)\n(.*?)^```$", read("README.md"), re.M | re.S) if not lang]
        self.assertEqual(len(blocks), 2)
        for block in blocks:
            for line in block.splitlines():
                said = line.split("[...]")[0].split("  # ")[0].strip()
                if said:
                    self.assertIn(" ".join(said.split()), recorded)


if __name__ == "__main__":
    unittest.main()
