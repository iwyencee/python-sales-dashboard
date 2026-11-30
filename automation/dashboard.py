"""Build sales metrics with explicit delivered/cancelled/returned semantics."""
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from .common import InputError, MONEY, PERCENT, Report, Table, integer, iso_date, issue, key_groups, money, read_rows, required, rounded, text

COLS = ["order_id", "date", "category", "channel", "quantity", "unit_price", "discount", "status"]
STATUSES = {"delivered", "cancelled", "returned"}


def build(path: Path) -> Report:
    raw_rows = read_rows(path, COLS)
    accepted, issues = [], []
    for identifier, group in key_groups(raw_rows, "order_id").items():
        for raw in group:
            try:
                required(identifier, "order_id")
                if len(group) != 1:
                    raise InputError("Здесь одна строка = один заказ; повтор order_id исключён")
                day = iso_date(raw["date"])
                category, channel = required(raw["category"], "category"), required(raw["channel"], "channel")
                units, price = integer(raw["quantity"], "quantity", 1), money(raw["unit_price"], "unit_price")
                discount = money(raw["discount"], "discount")
                if discount > units * price:
                    raise InputError("Скидка превышает стоимость заказа")
                status = text(raw["status"])
                if status not in STATUSES:
                    raise InputError("status: допустимы delivered, cancelled, returned")
                net = units * price - discount if status == "delivered" else Decimal(0)
                accepted.append([identifier, day, category, channel, units, price, discount, status, net, raw["_row"]])
            except InputError as exc:
                issues.append(issue(raw, str(exc)))
    revenue = sum((r[8] for r in accepted), Decimal(0))
    delivered = [r for r in accepted if r[7] == "delivered"]
    categories, channels, days = {}, {}, {}
    for row in accepted:
        for dictionary, key in ((categories, row[2]), (channels, row[3]), (days, row[1])):
            group = dictionary.setdefault(key, [0, 0, Decimal(0)])
            group[0] += 1
            group[1] += row[7] == "delivered"
            group[2] += row[8]
    def breakdown(name, dimension, groups):
        return Table(name, [dimension, "Всего заказов", "Доставлено", "Выручка, ₽", "Доля выручки"],
            [[k, *v, v[2] / revenue if revenue else None] for k, v in sorted(groups.items(), key=lambda x: (-x[1][2], x[0]))], {3: MONEY, 4: PERCENT})
    return Report("Отчёт по продажам интернет-магазина", "Одна строка = один заказ. Выручка только по доставленным заказам, после скидки.",
        {"Исходных заказов": len(raw_rows), "Принято заказов": len(accepted), "Доставлено": len(delivered),
         "Отменено": sum(r[7] == "cancelled" for r in accepted), "Возвращено": sum(r[7] == "returned" for r in accepted),
         "Выручка, ₽": revenue, "Средний чек, ₽": rounded(revenue / len(delivered)) if delivered else None, "На проверку": len(issues)},
        [breakdown("Категории", "Категория", categories), breakdown("Каналы", "Канал", channels),
         Table("По дням", ["Дата", "Всего заказов", "Доставлено", "Выручка, ₽"], [[k, *v] for k, v in sorted(days.items())], {0: "dd.mm.yyyy", 3: MONEY}),
         Table("Заказы", ["Заказ", "Дата", "Категория", "Канал", "Количество", "Цена, ₽", "Скидка, ₽", "Статус", "Выручка, ₽", "Строка файла"], accepted, {1: "dd.mm.yyyy", 5: MONEY, 6: MONEY, 8: MONEY})],
        issues, "6E43A3", ["Это отчёт по текущему статусу заказа, а не бухгалтерский отчёт о движении денег.",
        "Возвращённые и отменённые заказы дают нулевую выручку. Частичные возвраты не поддерживаются.",
        "Средний чек = выручка / количество доставленных заказов. При отсутствии доставленных заказов показатель недоступен."])
