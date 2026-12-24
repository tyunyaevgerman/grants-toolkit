"""Локальная проверка сметы и поиск по таблице аналогов."""

import argparse
import csv
import re
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

MONEY = ("Свой вклад", "Вклад партнёров", "Запрос")
FIELDS = {"Название": 3, "Теги": 3, "Аудитория": 2, "Направление": 2, "Описание": 1}
CENT = Decimal("0.01")


def rows(path, required):
    """Читаем CSV с заголовком, сохраняя номера строк для исправлений."""
    with path.open(encoding="utf-8-sig", newline="") as stream:
        data = csv.reader(stream, delimiter=";", strict=True)
        header = [s.strip() for s in next(data, [])]
        missing = [key for key in required if key not in header]
        if missing:
            raise ValueError(f"{path.name} — нет столбцов «{'», «'.join(missing)}»")
        if "" in header or len(header) != len(set(header)):
            raise ValueError(f"{path.name} — пустой или повторяющийся заголовок")
        count = 0
        for values in data:
            if not values:
                continue
            at = f"{path.name}, строка {data.line_num}"
            if len(values) != len(header):
                raise ValueError(f"{at} — ожидалось {len(header)} ячеек, получено {len(values)}")
            count += 1
            yield at, dict(zip(header, (s.strip() for s in values)))
        if not count:
            raise ValueError(f"{path.name} — нет строк данных")


def codes(path):
    seen = set()
    for at, row in rows(path, ["Код"]):
        code = row["Код"]
        if not code:
            raise ValueError(f"{at} — укажите код мероприятия")
        if code in seen:
            raise ValueError(f"{at} — повторный код «{code}»")
        seen.add(code)
    return seen


def number(row, key, at):
    places = 6 if key == "Количество" else 2
    value = row[key].replace(",", ".")
    if not re.fullmatch(rf"[0-9]{{1,10}}(\.[0-9]{{1,{places}}})?", value):
        raise ValueError(
            f"{at} — «{key}» требует неотрицательного числа без пробелов "
            f"(до 10 цифр в целой части и до {places} после запятой)"
        )
    result = Decimal(value)
    if key == "Количество" and not result:
        raise ValueError(f"{at} — количество должно быть больше нуля")
    return result


def rub(value):
    return f"{value:,.2f}".replace(",", " ").replace(".", ",") + " ₽"


def budget(args):
    calendar = codes(args.calendar) if args.calendar else None
    totals = dict.fromkeys(MONEY, Decimal(0))
    for at, row in rows(args.file, ["Код", "Количество", "Цена", *MONEY]):
        code = row["Код"]
        if not code:
            raise ValueError(f"{at} — укажите код мероприятия")
        if calendar is not None and code not in calendar:
            raise ValueError(f"{at} — в календаре нет кода «{code}»")
        cost = number(row, "Количество", at) * number(row, "Цена", at)
        cost = cost.quantize(CENT, rounding=ROUND_HALF_UP)
        amounts = {key: number(row, key, at) for key in MONEY}
        funding = sum(amounts.values())
        if funding != cost:
            raise ValueError(f"{at} — стоимость {rub(cost)}, сумма источников {rub(funding)}")
        for key, amount in amounts.items():
            totals[key] += amount
    total = sum(totals.values())
    print("Полная стоимость", rub(total))
    for key, amount in totals.items():
        print(key, rub(amount))
    if total:
        share = (total - totals["Запрос"]) * 100 / total
        percent = str(share.quantize(CENT, rounding=ROUND_HALF_UP)).replace(".", ",")
        print(f"Доля софинансирования {percent}%")
    else:
        print("При нулевой стоимости доля софинансирования не определена")


def normalize(text):
    return " ".join(text.casefold().replace("ё", "е").split())


def search(args):
    terms = set(normalize(" ".join(args.words)).split())
    if not terms or args.limit < 1:
        raise ValueError("Укажите слова для поиска и положительное число результатов")
    matches = []
    for at, row in rows(args.file, [*FIELDS, "Регион", "Год", "Статус", "Источник"]):
        if not row["Название"]:
            raise ValueError(f"{at} — укажите название")
        if args.region and normalize(args.region) != normalize(row["Регион"]):
            continue
        if args.status and normalize(args.status) != normalize(row["Статус"]):
            continue
        score = 0
        for key, weight in FIELDS.items():
            text = normalize(row[key])
            score += weight * sum(term in text for term in terms)
        if score:
            matches.append((score, row))
    print(f"Совпадений — {len(matches)}")
    matches.sort(key=lambda pair: pair[0], reverse=True)
    for _, row in matches[:args.limit]:
        print(" · ".join(row[key] for key in ("Название", "Регион", "Год", "Статус", "Источник") if row[key]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("budget", help="проверить расчёты в смете")
    check.add_argument("file", type=Path, help="смета CSV")
    check.add_argument("--calendar", type=Path, help="проверить коды по календарю CSV")
    check.set_defaults(run=budget)
    find = commands.add_parser("search", help="найти аналоги по словам и их частям")
    find.add_argument("file", type=Path, help="таблица аналогов CSV")
    find.add_argument("words", nargs="+", help="слова для поиска")
    find.add_argument("--region", help="полное название региона")
    find.add_argument("--status", help="статус в таблице")
    find.add_argument("-n", "--limit", type=int, default=10, help="сколько строк вывести")
    find.set_defaults(run=search)
    args = parser.parse_args()
    try:
        args.run(args)
    except (OSError, ValueError, csv.Error) as error:
        parser.exit(1, f"Ошибка — {error}\n")


if __name__ == "__main__":
    main()
