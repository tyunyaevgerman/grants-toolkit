"""Проверки публичных методических материалов без обращения к сети."""
import json
import re
import unittest
from decimal import Decimal
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]

class PublicationTest(unittest.TestCase):
    def test_public_sources_and_templates(self):
        sections = ["конкурсы", "методика", "методички", "шаблоны", "этапы", ".agents", ".claude", "scripts"]
        docs = [*ROOT.glob("*.md")]
        for section in sections:
            docs.extend((ROOT / section).rglob("*"))
        forbidden = re.compile(
            r"(?:docs|drive|sheets|forms|script)\.google\.|forms\.gle/|"
            r"(?<!\w)file:/+|/Users/|[A-Z]:[\\/]Users[\\/]|"
            r"(?<!\w)github_pat_|ghp_\w{20,}|-----BEGIN [\w ]*PRIVATE KEY|"
            r"(?<!\w)gid=\d+(?:&range=|$)|[?&](?:access_token|authkey)=",
            flags=re.I,
        )
        for path in docs:
            if not path.is_file() or path.suffix not in {".md", ".txt", ".jsonl", ".csv", ".yaml", ".py"}:
                continue
            with self.subTest(path=path.relative_to(ROOT)):
                text = unquote(path.read_text(encoding="utf-8-sig"))
                self.assertIsNone(forbidden.search(text), f"Проверьте ссылку в {path.name}")
                if path.suffix == ".jsonl":
                    for line in text.splitlines():
                        self.assertNotIn("заметка", json.loads(line))

    def test_navigation(self):
        stages = sorted((ROOT / "этапы").glob("*.md"))
        self.assertEqual([x.name[:2] for x in stages], [f"{i:02}" for i in range(1, 9)])
        for p in stages:
            self.assertTrue((p.parent / "проверка" / p.name).is_file())
            for index in ("README.md", "AGENTS.md"):
                self.assertIn(f"(этапы/{p.name})", (ROOT / index).read_text(encoding="utf-8"))
        catalog = (ROOT / "методички/README.md").read_text(encoding="utf-8")
        for p in (ROOT / "методички").glob("*.md"):
            if p.name != "README.md":
                self.assertIn(f"({p.name})", catalog, p.name)

    def test_fpg_coefficients(self):
        text = (ROOT / "конкурсы/фпг/шкалы-оценки.md").read_text(encoding="utf-8")
        rows = [s for s in text.splitlines() if re.match(r"^\| \d+ \| .*\]\(#k\d+\) \|", s)]
        self.assertEqual(len(rows), 10)
        values = [[Decimal(c.strip().replace(",", ".")) for c in r.split("|")[3:-1]] for r in rows]
        self.assertTrue(all(len(r) == 5 for r in values))
        for column in zip(*values):
            self.assertEqual(sum(column) * 10, 100)
        self.assertEqual(values[5][0], 0)
        self.assertEqual(values[2][-1], 0)
