import re
import unittest
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]

class MaterialsTest(unittest.TestCase):
    def test_links_and_explicit_anchors(self):
        docs = list(ROOT.glob("*.md"))
        for folder in ("конкурсы", "методика", "методички", "этапы", "шаблоны", "scripts", ".agents", ".claude"):
            docs.extend((ROOT / folder).rglob("*.md"))
        for doc in docs:
            for link in re.findall(r"\[[^\]]*\]\(([^)]+)\)", doc.read_text(encoding="utf-8")):
                with self.subTest(file=doc.name, link=link):
                    url = urlsplit(link)
                    if url.scheme == "https" and url.hostname:
                        continue
                    # Только каталог открытых документов ППМИ использует HTTP.
                    if url.scheme == "http" and url.netloc == "ppmi24.ru":
                        self.assertRegex(url.path, r"^/uploads/Docs/[a-zA-Z0-9_-]+\.(?:pdf|docx?|xlsx)$")
                        self.assertFalse(url.query or url.fragment)
                        continue
                    self.assertFalse(url.scheme or url.netloc)
                    target = (doc.parent / unquote(url.path)).resolve() if url.path else doc
                    self.assertTrue(target.is_relative_to(ROOT) and target.is_file(), target)
                    if url.fragment and target.suffix == ".txt":
                        self.assertRegex(url.fragment, r"^L[1-9]\d*(?:-L[1-9]\d*)?$")
                        bounds = [int(x) for x in re.findall(r"\d+", url.fragment)]
                        self.assertLessEqual(bounds[0], bounds[-1])
                        self.assertLessEqual(bounds[-1], len(target.read_text(encoding="utf-8").splitlines()))
                        continue
                    if url.fragment:
                        self.assertIn(f'id="{url.fragment}"', target.read_text(encoding="utf-8"))

    def test_only_headers_in_templates(self):
        templates = list((ROOT / "шаблоны").glob("*.csv"))
        self.assertGreaterEqual(len(templates), 5)
        for path in templates:
            lines = path.read_text(encoding="utf-8-sig").splitlines()
            self.assertEqual(len(lines), 1, path.name)
            fields = lines[0].split(";")
            self.assertTrue(all(fields) and len(set(fields)) == len(fields), path.name)

    def test_catalog_numbering(self):
        catalog = (ROOT / "методика/форматы.md").read_text(encoding="utf-8")
        ids = re.findall(r"^\| (\d+) \|", catalog, flags=re.MULTILINE)
        self.assertEqual(list(map(int, ids)), list(range(1, 877)))
