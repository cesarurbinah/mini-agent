"""The two READMEs (English and Spanish) must say the same thing.

Translations drift: someone updates a number or a command in one file and forgets the other. These
tests do not judge the wording; they check what can be checked mechanically:
the files link to each other, the same structure, the same commands, the same numbers, working anchors.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FILES = {"en": ROOT / "README.md", "es": ROOT / "README.es.md"}
FENCE = re.compile(r"```(\w*)\n(.*?)```", re.S)


def text(lang):
    return FILES[lang].read_text(encoding="utf-8")


def outside_fences(s):
    return FENCE.sub("", s)


def headings(s):
    return re.findall(r"^(#{1,6}) (.+)$", outside_fences(s), re.M)


def slug(heading):
    """GitHub's anchor for a heading: lowercase, punctuation out, spaces to hyphens (accents stay)."""
    return re.sub(r"[^\w\- ]", "", heading.lower().replace("`", "")).strip().replace(" ", "-")


def commands(s):
    """The bash blocks without comments: translating a comment must not count as a change."""
    out = []
    for lang, body in FENCE.findall(s):
        if lang == "bash":
            lines = [re.sub(r"\s+#.*$", "", l).rstrip() for l in body.splitlines() if not l.lstrip().startswith("#")]
            out.append([l for l in lines if l])
    return out


def numbers(s):
    s = outside_fences(s)
    s = re.sub(r"(?<=\d),(?=\d{3}\b)", "", s)  # 4,767 (English) and 4767 (Spanish) are the same number
    return sorted(re.findall(r"\d+(?:\.\d+)?", s))


class TestReadmes(unittest.TestCase):
    def test_both_exist_and_link_to_each_other(self):
        self.assertIn("(README.es.md)", text("en"))
        self.assertIn("(README.md)", text("es"))

    def test_same_structure(self):
        en, es = text("en"), text("es")
        self.assertEqual([len(h[0]) for h in headings(en)], [len(h[0]) for h in headings(es)],
                         "the heading levels differ: a section is missing or extra in one language")
        self.assertEqual(len(FENCE.findall(en)), len(FENCE.findall(es)))

    def test_same_commands(self):
        self.assertEqual(commands(text("en")), commands(text("es")))

    def test_same_numbers(self):
        """Results, counts and versions. If one README changes a number, the other must follow."""
        self.assertEqual(numbers(text("en")), numbers(text("es")))

    def test_internal_anchors_resolve_in_each_file(self):
        for lang in FILES:
            s = text(lang)
            anchors = {slug(h[1]) for h in headings(s)}
            for target in re.findall(r"\]\(#([^)]+)\)", s):
                self.assertIn(target, anchors, f"{FILES[lang].name}: broken anchor #{target}")

    def test_local_links_point_to_existing_files(self):
        for lang in FILES:
            for target in re.findall(r"\]\((?!https?://|#)([^)]+)\)", text(lang)):
                self.assertTrue((ROOT / target).exists(), f"{FILES[lang].name}: {target}")


if __name__ == "__main__":
    unittest.main()
