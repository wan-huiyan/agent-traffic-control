"""The symptom page: the check must fail when a hidden skill is not on it."""
import json
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import build_symptom_index as index  # noqa: E402

HIDDEN = ("---\nname: {n}\ndisable-model-invocation: true\nsymptom_area: git\n"
          'symptom: "You see `boom` on screen."\nfirst_step: "Read it."\n---\n'
          "The message is boom.\n")


class SymptomPage(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        self.skill("one", HIDDEN.format(n="one"))
        self.skill(index.INDEX_SKILL, "---\nname: %s\n---\n[page](SYMPTOMS.md)\n"
                   % index.INDEX_SKILL)
        self.moved([{"old": "gone", "link": "one/SKILL.md", "area": "git",
                     "symptom": "You see `boom` again.", "first_step": "Read it."}])
        self.build()

    def moved(self, rows):
        path = os.path.join(self.root, index.MOVED_REL)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            json.dump(rows, fh)

    def row(self, **change):
        row = {"old": "gone", "link": "one/SKILL.md", "area": "git",
               "symptom": "You see `boom` again.", "first_step": "Read it."}
        row.update(change)
        self.moved([row])
        self.build()
        return self.problems()

    def skill(self, name, text):
        folder = os.path.join(self.root, index.SKILLS_REL, name)
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "SKILL.md"), "w") as fh:
            fh.write(text)

    def build(self):
        with open(os.path.join(self.root, index.PAGE_REL), "w") as fh:
            fh.write(index.render(index.load(self.root), index.load_moved(self.root)[0]))

    def problems(self):
        return "\n".join(index.page_problems(self.root))

    def test_a_complete_current_page_passes(self):
        self.assertEqual(self.problems(), "")

    def test_a_new_hidden_skill_without_an_entry_fails(self):
        self.skill("two", "---\nname: two\ndisable-model-invocation: true\n---\nBody\n")
        self.build()
        self.assertIn("two is hidden and is not on the symptom page", self.problems())

    def test_a_page_that_was_not_rebuilt_fails(self):
        self.skill("two", HIDDEN.format(n="two"))
        self.assertIn("out of date", self.problems())
        self.assertIn("two is hidden and is not on the symptom page", self.problems())

    def test_a_quoted_message_the_skill_does_not_contain_fails(self):
        self.skill("one", HIDDEN.format(n="one").replace("`boom`", "`kaboom`"))
        self.build()
        self.assertIn("'kaboom', which the skill does not contain", self.problems())

    def test_a_moved_row_is_on_the_page(self):
        with open(os.path.join(self.root, index.PAGE_REL)) as fh:
            self.assertIn("You see `boom` again.", fh.read())

    def test_a_moved_row_pointing_nowhere_fails(self):
        self.assertIn("does not exist", self.row(link="one/references/none.md"))
        self.assertIn("does not exist", self.row(link="nobody/SKILL.md"))
        self.assertIn("no anchor #nope", self.row(link="one/SKILL.md#nope"))

    def test_a_moved_row_quoting_a_lost_message_fails(self):
        self.assertIn("'kaboom', which one does not contain",
                      self.row(symptom="You see `kaboom`."))

    def test_a_missing_or_empty_moved_file_is_not_a_pass(self):
        self.moved([])
        self.assertIn("holds no rows", self.problems())
        os.remove(os.path.join(self.root, index.MOVED_REL))
        self.assertIn("could not be read", self.problems())

    def test_every_real_hidden_skill_is_on_the_real_page(self):
        self.assertEqual(index.page_problems(ROOT), [])


if __name__ == "__main__":
    unittest.main()
