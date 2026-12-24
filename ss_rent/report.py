"""Модель объявления и отчёт results.html."""
from dataclasses import dataclass
from datetime import datetime
from html import escape


@dataclass
class Ad:
    url: str
    price: int
    rooms: int
    area: str = ""
    floor: str = ""
    district: str = ""
    street: str = ""
    description: str = ""
    phrase: str = ""
    reason: str = ""
    distance: float | None = None
    approximate: bool = False  # Nominatim нашёл только улицу или соседний корпус
    route_url: str = ""


CSS = """
:root{color-scheme:light dark;--bg:#fff;--fg:#1c2024;--muted:#667;--line:#dde1e6;--head:#f4f6f8;--link:#0b62c4}
@media(prefers-color-scheme:dark){:root{--bg:#15181b;--fg:#e8eaed;--muted:#9aa3ad;--line:#30363d;--head:#1f2429;--link:#7ab7ff}}
body{margin:0 auto;padding:16px;max-width:1200px;background:var(--bg);color:var(--fg);font:15px/1.45 system-ui,sans-serif}
h1{font-size:22px;margin:0 0 4px}h2{font-size:18px;margin:28px 0 8px}p{color:var(--muted);margin:4px 0}
a{color:var(--link)}.wrap{overflow-x:auto}table{border-collapse:collapse;width:100%}
th,td{padding:8px 10px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
th{background:var(--head);white-space:nowrap}.num{white-space:nowrap;font-variant-numeric:tabular-nums}
small{color:var(--muted)}td.phrase{min-width:200px}
@media(max-width:760px){
thead{display:none}table,tbody,tr,td{display:block;width:auto}
tr{border:1px solid var(--line);border-radius:10px;padding:8px 12px;margin:0 0 12px}
td,td.phrase{display:grid;grid-template-columns:92px 1fr;gap:8px;min-width:0;padding:4px 0;border:0}
td::before{content:attr(data-label);color:var(--muted)}
}
"""
HEADERS = ("Цена", "Комнаты", "Площадь", "Этаж", "Улица", "До работы", "Фраза про комнаты", "Ссылка")


def sort_key(ad):
    return (ad.distance is None, ad.distance or 0, ad.price)


def _row(ad):
    if ad.distance is None:
        distance = "расстояние неизвестно"
    else:
        distance = f"{'≈ ' if ad.approximate else ''}{ad.distance:.1f} км".replace(".", ",")
    if ad.route_url:
        distance += f'<br><a href="{escape(ad.route_url)}" target="_blank" rel="noopener">маршрут</a>'
    phrase = f"«{escape(ad.phrase)}»" if ad.phrase else ""
    if ad.reason:
        phrase += f"{'<br>' if phrase else ''}<small>{escape(ad.reason)}</small>"
    cells = (
        ("num", f"{ad.price} €/мес."),
        ("", str(ad.rooms)),
        ("num", f"{escape(ad.area)} м²" if ad.area else "—"),
        ("num", escape(ad.floor) or "—"),
        ("", f"{escape(ad.street) or '—'}<br><small>{escape(ad.district)}</small>"),
        ("num", distance),
        ("phrase", phrase or "—"),
        ("", f'<a href="{escape(ad.url)}" target="_blank" rel="noopener">открыть</a>'),
    )
    return "<tr>" + "".join(
        f'<td class="{css}" data-label="{label}"><div>{html}</div></td>'
        for label, (css, html) in zip(HEADERS, cells)) + "</tr>"


def _table(title, ads):
    if not ads:
        return f"<h2>{escape(title)}: 0</h2><p>Ничего не найдено.</p>"
    head = "".join(f"<th>{h}</th>" for h in HEADERS)
    rows = "\n".join(_row(ad) for ad in sorted(ads, key=sort_key))
    return (f"<h2>{escape(title)}: {len(ads)}</h2><div class=\"wrap\"><table><thead><tr>{head}</tr></thead>"
            f"<tbody>\n{rows}\n</tbody></table></div>")


def render(suitable, manual, work_name, notes=()):
    stamp = datetime.now().strftime("%d.%m.%Y %H:%M")
    extra = "".join(f"<p>{escape(n)}</p>" for n in notes)
    return (
        '<!DOCTYPE html>\n<html lang="ru"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>Аренда квартир в Риге</title><style>{CSS}</style></head><body>"
        f"<h1>Аренда квартир в Риге</h1><p>Обновлено {stamp}. Расстояние по прямой до: {escape(work_name)}. "
        "Знак ≈: точный дом не найден, расстояние до его улицы или соседнего корпуса.</p>"
        f"{extra}{_table('Подходит', suitable)}{_table('Проверить вручную', manual)}</body></html>\n"
    )
