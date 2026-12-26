"""control-tower's lessons: the list, the full texts and the map in SKILL.md name the same numbers."""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HOME = os.path.join(ROOT, "plugins/agent-traffic-control/skills/control-tower")
# Claude Code keeps the first 5,000 tokens of a skill after it compacts a conversation
# (https://code.claude.com/docs/en/skills). At three to four bytes a token this stays inside that.
MOST_BYTES = 12000


def read(rel):
    with open(os.path.join(HOME, rel), encoding="utf-8") as fh:
        return fh.read()


def problems(skill, listing, texts):
    """What does not match. texts is {file name: text} for the topic files."""
    bad = ["list: entry %s has no check, so its end is gone" % n
           for n, text in re.findall(r"(?m)^- \*\*\[Lesson (\d+)\](.*)$", listing) if not re.search(r" Check: \S.*[.?]$", text)]
    entries = re.findall(r"(?m)^- \*\*\[Lesson (\d+)\]\(([\w-]+\.md)#lesson-(\d+)\)\.\*\* \S", listing)
    full = [(n, name) for name, text in texts.items()
            for n, title in re.findall(r'<a id="lesson-(\d+)"></a>\n\n### (\d+)\. ', text) if n == title]
    mapped = [(n, name) for ns, name in re.findall(r"(?m)^\| .* \| ([\d, ]+) \| \[([\w-]+\.md)\]", skill)
              for n in ns.split(", ")]
    listed = [(n, name) for n, name, anchor in entries if n == anchor]
    for what, rows in (("list", listed), ("full texts", full), ("map in SKILL.md", mapped)):
        if sorted(int(n) for n, _ in rows) != list(range(1, len(full) + 1)):
            bad.append("%s: a number is missing or stands twice" % what)
        if set(rows) != set(full):
            bad.append("%s: differs from the full texts: %s" % (what, sorted(set(rows) ^ set(full))))
    return bad


class LessonList(unittest.TestCase):
    def setUp(self):
        names = [n for n in os.listdir(os.path.join(HOME, "references")) if n not in ("lessons.md", "pitfalls.md")]
        self.texts = {n: read("references/" + n) for n in names}
        self.skill, self.listing = read("SKILL.md"), read("references/lessons.md")

    def test_every_lesson_is_in_the_list_the_map_and_its_file(self):
        self.assertEqual(problems(self.skill, self.listing, self.texts), [])
        self.assertIn("has all %d, one line each" % self.listing.count("- **[Lesson "), self.skill)

    def test_a_lesson_missing_from_any_of_the_three_is_caught(self):
        listing = re.sub(r"(?m)^- \*\*\[Lesson 24\].*\n", "", self.listing)
        self.assertIn("list:", problems(self.skill, listing, self.texts)[0])
        cut = re.sub(r"(?m)^(- \*\*\[Lesson 24\].*?) Check: .*$", r"\1", self.listing)
        self.assertEqual(problems(self.skill, cut, self.texts), ["list: entry 24 has no check, so its end is gone"])
        self.assertIn("map in SKILL.md:", problems(self.skill.replace("21, 24,", "21,"), self.listing, self.texts)[0])
        texts = dict(self.texts, **{"landing.md": self.texts["landing.md"].replace('id="lesson-24"', 'id="gone"')})
        self.assertTrue(problems(self.skill, self.listing, texts))

    def test_skill_md_survives_a_compaction_whole(self):
        self.assertLessEqual(len(self.skill.encode("utf-8")), MOST_BYTES)


if __name__ == "__main__":
    unittest.main()
