"""The overnight skill merges only what the user allowed, and still answers to its phrases."""
import pathlib
import unittest

SKILL = (pathlib.Path(__file__).resolve().parents[2]
         / "plugins/agent-traffic-control/skills/overnight-multi-issue-implementation/SKILL.md")
RULE = "merges only what the user said it may merge at the start"


class OvernightSkill(unittest.TestCase):
    def setUp(self):
        self.text = SKILL.read_text(encoding="utf-8")
        self.flat = " ".join(self.text.replace("**", "").split())

    def test_the_rule_is_stated(self):
        self.assertIn(RULE, self.flat)

    def test_nothing_promises_or_assumes_merging(self):
        for claim in ("ships them to merged", "Auto-merge is authorized", "own PR + auto-merge cycle"):
            self.assertNotIn(claim, self.flat)

    def test_trigger_phrases_stay(self):
        front = " ".join(self.text.split("---")[1].split())
        for phrase in ("implement these issues overnight", "autonomously", "wake up to merged PRs",
                       "two-PR overnight plan", "triage this backlog first", "some of these might be stale",
                       "apply the owner's rulings", "Merges only what the user allowed at the start"):
            self.assertIn(phrase, front)


if __name__ == "__main__":
    unittest.main()
