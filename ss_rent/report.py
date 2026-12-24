"""Модель объявления и отчёт results.html."""
from dataclasses import dataclass, field
from datetime import datetime
from html import escape
from zoneinfo import ZoneInfo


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
    others: list = field(default_factory=list)  # (км или None, ссылка на маршрут) до остальных мест


CSS = """
:root{color-scheme:light dark;--bg:#fff;--fg:#1c2024;--muted:#667;--line:#dde1e6;--head:#f4f6f8;--link:#0b62c4}
@media(prefers-color-scheme:dark){:root:not([data-theme=light]){--bg:#15181b;--fg:#e8eaed;--muted:#9aa3ad;--line:#30363d;--head:#1f2429;--link:#7ab7ff}}
:root[data-theme=light]{color-scheme:light}
:root[data-theme=dark]{color-scheme:dark;--bg:#15181b;--fg:#e8eaed;--muted:#9aa3ad;--line:#30363d;--head:#1f2429;--link:#7ab7ff}
body{margin:0 auto;padding:16px;max-width:1200px;background:var(--bg);color:var(--fg);font:15px/1.45 system-ui,sans-serif}
h1{font-size:22px;margin:0 0 4px}h2{font-size:18px;margin:28px 0 8px}p{color:var(--muted);margin:4px 0}
a{color:var(--link)}.wrap{overflow-x:auto}table{border-collapse:collapse;width:100%}
th,td{padding:8px 10px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
th{background:var(--head);white-space:nowrap}.num{white-space:nowrap;font-variant-numeric:tabular-nums}
small{color:var(--muted)}td.phrase{min-width:200px}
nav{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0}
nav a{padding:10px 14px;border:1px solid var(--line);border-radius:10px;background:var(--head);text-decoration:none}
@media(max-width:760px){
thead{display:none}table,tbody,tr,td{display:block;width:auto}
tr{border:1px solid var(--line);border-radius:10px;padding:8px 12px;margin:0 0 12px}
td,td.phrase{display:grid;grid-template-columns:92px 1fr;gap:8px;min-width:0;padding:4px 0;border:0}
td::before{content:attr(data-label);color:var(--muted)}
}
"""
ABOUT = ("Квартиры в аренду в Риге с сайта ss.lv: списки «Подходит» и «Проверить вручную» с ценой, площадью, этажом, "
         "улицей, расстояниями, маршрутами и ссылками на объявления. На телефоне карточки, на компьютере таблица.")


def headers(places):
    return ("Цена", "Комнаты", "Площадь", "Этаж", "Улица", "До работы", *(f"До {label}" for label, _ in places),
            "Фраза про комнаты", "Ссылка")


def sort_key(ad):
    return (ad.distance is None, ad.distance or 0, ad.price)


def _distance(km, route_url, approximate):
    if km is None:
        text = "расстояние неизвестно"
    else:
        text = f'<span class="num">{"≈ " if approximate else ""}{km:.1f} км</span>'.replace(".", ",")
    if route_url:
        text += f' <a href="{escape(route_url)}" target="_blank" rel="noopener">маршрут</a>'
    return text


def _row(ad, labels):
    phrase = f"«{escape(ad.phrase)}»" if ad.phrase else ""
    if ad.reason:
        phrase += f"{'<br>' if phrase else ''}<small>{escape(ad.reason)}</small>"
    cells = (
        ("num", f"{ad.price} €/мес."),
        ("", str(ad.rooms)),
        ("num", f"{escape(ad.area)} м²" if ad.area else "—"),
        ("num", escape(ad.floor) or "—"),
        ("", f"{escape(ad.street) or '—'}<br><small>{escape(ad.district)}</small>"),
        *(("", _distance(km, url, ad.approximate)) for km, url in [(ad.distance, ad.route_url), *ad.others]),
        ("phrase", phrase or "—"),
        ("", f'<a href="{escape(ad.url)}" target="_blank" rel="noopener">открыть</a>'),
    )
    return "<tr>" + "".join(
        f'<td class="{css}" data-label="{label}"><div>{html}</div></td>'
        for label, (css, html) in zip(labels, cells, strict=True)) + "</tr>"


def _table(anchor, title, ads, labels):
    if not ads:
        return f'<h2 id="{anchor}">{escape(title)}: 0</h2><p>Ничего не найдено.</p>'
    head = "".join(f"<th>{h}</th>" for h in labels)
    rows = "\n".join(_row(ad, labels) for ad in sorted(ads, key=sort_key))
    return (f"<h2 id=\"{anchor}\">{escape(title)}: {len(ads)}</h2><div class=\"wrap\"><table><thead><tr>{head}</tr></thead>"
            f"<tbody>\n{rows}\n</tbody></table></div>")


def render(suitable, manual, work_name, places=(), collected_at=None):
    """places: [(короткое название, найденный адрес)] в том же порядке, что Ad.others.

    collected_at: когда собраны объявления (секунды Unix), а не когда построен отчёт.
    """
    collected = datetime.fromtimestamp(collected_at, ZoneInfo("Europe/Riga")) if collected_at else None
    stamp = f"Объявления собраны {collected:%d.%m.%Y в %H:%M}. " if collected else ""
    labels = [escape(h) for h in headers(places)]
    targets = "".join(f"<p>{escape(label)}: {escape(name)}</p>" for label, name in [("Работа", work_name), *places])
    return (
        '<!DOCTYPE html>\n<html lang="ru"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>Аренда квартир в Риге</title><meta name="claude:search" content="{ABOUT}">'
        f"<style>{CSS}</style></head><body><h1>Аренда квартир в Риге</h1>"
        f"<p>{stamp}Сначала ближайшие к работе, расстояния по прямой.</p>{targets}"
        "<p>Знак ≈: точный дом не найден, расстояние до его улицы или соседнего корпуса.</p>"
        f'<nav><a href="#ok">Подходит: {len(suitable)}</a><a href="#manual">Проверить вручную: {len(manual)}</a></nav>'
        f"{_table('ok', 'Подходит', suitable, labels)}{_table('manual', 'Проверить вручную', manual, labels)}"
        "</body></html>\n"
    )
