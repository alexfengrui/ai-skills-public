from pathlib import Path
import unittest

from tools.generate_catalog import OUTPUT, card, generate
from tools.validate import broken_links, frontmatter, privacy, validate

SOURCE = "---\nname: sample\ndescription: 'A: test'\n---\n"


class CatalogTests(unittest.TestCase):
    def test_flat_yaml(self):
        self.assertEqual(frontmatter(SOURCE)["description"], "A: test")
        for line in ("", "description:", "description: null", "description: [bad",
                     'description: "unfinished', "description: a: b", "name: again"):
            with self.subTest(line=line), self.assertRaises(ValueError):
                frontmatter("---\nname: sample\n" + line + "\n---\n")
        with self.assertRaises(ValueError):
            frontmatter(SOURCE.rstrip("-\n"))

    def test_generated_exemption_requires_exact_content(self):
        source = Path("skills/a/SKILL.md")
        copy = Path("distributions/b/SKILL.md")
        docs = {source: SOURCE, copy: SOURCE}
        self.assertEqual(list(validate(docs, {copy: SOURCE.encode()})), [])
        self.assertIn((source, "duplicate skill name"), validate(docs, {}))
        docs[copy] += "drift"
        self.assertIn((copy, "distribution drift"), validate(docs, {copy: SOURCE.encode()}))

    def test_relative_links(self):
        page = Path("sub/page.md")
        docs = {page: "[ok](../a%20b.md#one-two)", Path("a b.md"): "# One Two"}
        self.assertEqual(list(broken_links(page, docs)), [])
        for link in ("[bad](missing)", "![bad](../missing.png)", "[id]: <missing>",
                     "[bad](../../outside)", "[bad](../a%20b.md#wrong)"):
            docs[page] = link
            self.assertTrue(list(broken_links(page, docs)))
            docs[page] = "~~~\n" + link + "\n~~~"
            self.assertFalse(list(broken_links(page, docs)))

    def test_privacy(self):
        cases = [
            ("person" + "@example.invalid", "unexpected email"),
            ("+" + "2" * 2 + " (" + "3" * 3 + ") " + "4" * 7, "phone number"),
            ("/" + "Users" + "/demo", "home path"),
            ("C:" + chr(92) + "Users" + chr(92) + "demo", "home path"),
            ("sk-" + "x" * 24, "credential material"),
            ("api_" + "key = sample", "credential assignment"),
        ]
        for sample, reason in cases:
            self.assertIn(reason, privacy(Path("notes.md"), sample.encode()))

    def test_card_escapes_content(self):
        payload = '</script><img src=x onerror="bad()">'
        fields = {"name": payload, "description": payload}
        html = card(Path('skills/a"b/SKILL.md'), fields, payload, [payload])
        self.assertNotIn("<img", html)
        self.assertIn("a%22b", html)
        self.assertEqual(html.count("&lt;img"), 5)

    def test_reproducible_catalog(self):
        data = generate()
        self.assertEqual(data, OUTPUT.read_bytes())
        self.assertEqual(data, generate())
        self.assertNotIn(b"innerHTML", data)
        self.assertNotIn(b"<script src", data)
