import csv
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RENT = {
    "Код": "M01", "Количество": "16", "Цена": "900",
    "Свой вклад": "0", "Вклад партнёров": "5400", "Запрос": "9000",
}


class ToolsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)

    def table(self, name, *rows):
        filename = name + ".csv"
        header = (ROOT / "шаблоны" / filename).read_text(encoding="utf-8-sig").strip()
        path = self.work / filename
        with path.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, header.split(";"), delimiter=";")
            writer.writeheader()
            writer.writerows(rows)
        return path

    def cli(self, *args, error=False):
        p = subprocess.run(
            [sys.executable, "-I", ROOT / "scripts/grants.py", *args],
            cwd=self.work, encoding="utf-8", capture_output=True, timeout=10,
        )
        self.assertEqual(p.returncode, 1 if error else 0, p.stderr)
        self.assertNotIn("Traceback", p.stderr)
        return p.stderr if error else p.stdout

    def test_budget_and_calendar(self):
        budget = self.table("смета", RENT)
        calendar = self.table("календарь", {"Код": "M01"})
        original = budget.read_bytes()
        report = self.cli("budget", budget, "--calendar", calendar)
        self.assertIn("14 400,00 ₽", report)
        self.assertIn("37,50%", report)
        self.assertEqual(original, budget.read_bytes())

    def test_round_each_row_with_same_code_before_adding(self):
        item = {**RENT, "Количество": "0,5", "Цена": "0.01",
                "Вклад партнёров": "0", "Запрос": "0,01"}
        report = self.cli("budget", self.table("смета", item, item))
        self.assertIn("Запрос 0,02 ₽", report)

    def test_declare_zero_cost(self):
        item = {**RENT, "Цена": "0", "Вклад партнёров": "0", "Запрос": "0"}
        self.assertIn("не определена", self.cli("budget", self.table("смета", item)))

    def test_report_mismatch_at_source_row(self):
        path = self.table("смета", RENT, {**RENT, "Запрос": "8999"})
        error = self.cli("budget", path, error=True)
        for value in ("строка 3", "14 400,00", "14 399,00"):
            self.assertIn(value, error)

    def test_missing_and_duplicate_codes(self):
        path = self.table("смета", RENT)
        for values, expected in [(["M02"], "нет кода"), (["M01", "M01"], "повторный код")]:
            with self.subTest(values=values):
                plan = self.table("календарь", *({"Код": x} for x in values))
                self.assertIn(expected, self.cli("budget", path, "--calendar", plan, error=True))

    def test_bad_numbers(self):
        for key, value in [("Количество", "0"), ("Цена", "NaN"), ("Цена", "1,001"),
                           ("Свой вклад", ""), ("Запрос", "-2")]:
            with self.subTest(key=key, value=value):
                path = self.table("смета", {**RENT, key: value})
                self.assertIn("строка 2", self.cli("budget", path, error=True))

    def test_empty_and_malformed_csv(self):
        path = self.table("смета")
        self.assertIn("нет строк", self.cli("budget", path, error=True))
        with path.open("a", encoding="utf-8") as f:
            f.write("A;B\n")
        self.assertIn("строка 2", self.cli("budget", path, error=True))
        self.assertIn("столбцов", self.cli("budget", self.table("источники"), error=True))

    def test_search_order_filters_and_limit(self):
        path = self.table(
            "аналоги",
            {"Название": "Пример А", "Описание": "Практика; наставник", "Регион": "Округ"},
            {"Название": "Пример Б", "Теги": "Практика", "Статус": "Подан", "Регион": "Округ"},
            {"Название": "Пример В", "Теги": "Практика", "Статус": "Подан", "Регион": "Село"},
        )
        output = self.cli("search", path, "практик", "наставн", "-n", "2")
        self.assertIn("Совпадений — 3", output)
        self.assertLess(output.index("Пример Б"), output.index("Пример В"))
        self.assertNotIn("Пример А", output)
        output = self.cli("search", path, "практ", "--region", " ОКРУГ ", "--status", "подан")
        self.assertIn("Совпадений — 1", output)
        self.assertIn("Пример Б", output)

    def test_search_normalization_and_empty_result(self):
        path = self.table("аналоги", {"Название": "Тренажёры"})
        self.assertIn("Тренажёры", self.cli("search", path, "ТРЕНАЖЕР"))
        self.assertIn("Совпадений — 0", self.cli("search", path, "фото"))
        self.assertIn("положительное", self.cli("search", path, "фото", "-n", "0", error=True))
