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
    ad_id: str = ""
    first_seen: float = 0  # когда объявление появилось в списке (секунды Unix)
    messengers: str = ""  # «WhatsApp», если хозяин сам упомянул его в тексте
    others: list = field(default_factory=list)  # (км или None, ссылка на маршрут) до остальных мест


CSS = """
:root{color-scheme:light dark;--bg:#fff;--fg:#1c2024;--muted:#667;--line:#dde1e6;--head:#f4f6f8;--link:#0b62c4;--ok:#0b7a4b}
@media(prefers-color-scheme:dark){:root:not([data-theme=light]){--bg:#15181b;--fg:#e8eaed;--muted:#9aa3ad;--line:#30363d;--head:#1f2429;--link:#7ab7ff;--ok:#5ccf98}}
:root[data-theme=light]{color-scheme:light}
:root[data-theme=dark]{color-scheme:dark;--bg:#15181b;--fg:#e8eaed;--muted:#9aa3ad;--line:#30363d;--head:#1f2429;--link:#7ab7ff;--ok:#5ccf98}
body{margin:0 auto;padding:16px;max-width:1360px;background:var(--bg);color:var(--fg);font:15px/1.45 system-ui,sans-serif}
h1{font-size:22px;margin:0 0 4px}h2{font-size:18px;margin:28px 0 8px}p{color:var(--muted);margin:4px 0}
a{color:var(--link)}.wrap{overflow-x:auto}table{border-collapse:collapse;width:100%}
th,td{padding:8px 10px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
th{background:var(--head);white-space:nowrap}.num{white-space:nowrap;font-variant-numeric:tabular-nums}
small{color:var(--muted)}.phrase{min-width:200px}
[hidden]{display:none!important}
.chat{display:flex;flex-wrap:wrap;align-items:center;gap:6px 8px;min-width:150px}.chat small{flex-basis:100%}
.chat input{width:150px;min-height:44px;padding:0 10px;border:1px solid var(--line);border-radius:10px;background:var(--bg);color:var(--fg);font:16px system-ui,sans-serif}
.chat a{display:inline-flex;align-items:center;min-height:44px;padding:0 14px;border-radius:10px;background:#0b7a4b;color:#fff;text-decoration:none}
.chat .tag{color:var(--ok);font-weight:600}:focus-visible{outline:2px solid var(--link);outline-offset:2px}
tr.group td{padding:14px 10px 8px;font-weight:600;border-bottom:1px solid var(--line)}
.new{display:block;width:fit-content;margin-top:4px;padding:2px 8px;border-radius:8px;background:#0b7a4b;color:#fff;font-size:13px}
nav{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0}
nav a{padding:10px 14px;border:1px solid var(--line);border-radius:10px;background:var(--head);text-decoration:none}
@media(max-width:760px){
thead{display:none}table,tbody,tr,td{display:block;width:auto}
tr{border:1px solid var(--line);border-radius:10px;padding:8px 12px;margin:0 0 12px}
td{display:grid;grid-template-columns:92px 1fr;gap:8px;padding:4px 0;border:0}.phrase{min-width:0}
.new{display:inline;margin:0 0 0 6px}tr.group{border:0;padding:0;margin:20px 0 8px}tr.group td{display:block;padding:0;border:0;font-size:17px}tr.group td::before{content:none}
td::before{content:attr(data-label);color:var(--muted)}
}
"""
# Номер с ss.lv вставляет сам человек: сайт прячет его от программ. Номера остаются в браузере.
SCRIPT = """
{
const KEY = 'ss-rent-phones';
let phones = {};
try { phones = JSON.parse(localStorage.getItem(KEY)) || {}; } catch {}

// «27-73-12-34», «(+371) 27731234», «0037127731234» -> «37127731234»; неполный номер -> ''
function toWhatsApp(value) {
  const digits = value.replace(/\\D/g, '').replace(/^00/, '');
  if (digits.startsWith('371')) return digits.length === 11 ? digits : '';
  if (/^\\s*\\(?(\\+|00)/.test(value)) return digits.length >= 10 && digits.length <= 15 ? digits : '';
  return digits.length === 8 ? '371' + digits : '';
}

function show(input) {
  const number = toWhatsApp(input.value);
  const [link, hint] = [input.parentNode.querySelector('a'), input.parentNode.querySelector('.hint')];
  link.hidden = !number;
  if (number) link.href = `https://wa.me/${number}?text=${encodeURIComponent(input.dataset.text)}`;
  hint.hidden = Boolean(number) || !input.value.trim();
}

function restore() {
  for (const input of document.querySelectorAll('.chat input')) {
    input.value = phones[input.dataset.ad] || '';
    show(input);
  }
}

document.addEventListener('input', ({target}) => {
  if (!target.matches('.chat input')) return;
  if (target.value.trim()) phones[target.dataset.ad] = target.value;
  else delete phones[target.dataset.ad];
  show(target);
  try { localStorage.setItem(KEY, JSON.stringify(phones)); } catch {}
});
restore();
window.claude?.hot?.snapshot(() => ({phones}));
window.claude?.hot?.ready?.(data => { if (data?.phones) { phones = {...phones, ...data.phones}; restore(); } });
}
"""

ABOUT = ("Квартиры в аренду в Риге с сайта ss.lv: списки «Подходит» и «Проверить вручную» с ценой, площадью, этажом, "
         "улицей, расстояниями, маршрутами и ссылками на объявления. В карточку можно вставить номер хозяина и открыть "
         "чат в WhatsApp. На телефоне карточки, на компьютере таблица.")


def headers(places):
    return ("Цена", "Комнаты", "Площадь", "Этаж", "Улица", "До работы", *(f"До {label}" for label, _ in places),
            "Фраза про комнаты", "Ссылка", "WhatsApp")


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


def _chat(ad):
    where = f"{ad.street}, " if ad.street else ""
    message = f"Здравствуйте! Ваше объявление на ss.lv ещё актуально? Квартира: {where}{ad.price} €/мес."
    tag = f'<small class="tag">хозяин указал {escape(ad.messengers)}</small>' if ad.messengers else ""
    return (f'{tag}<input type="tel" id="tel-{escape(ad.ad_id)}" data-ad="{escape(ad.ad_id)}" data-text="{escape(message)}" '
            f'placeholder="номер с ss.lv" autocomplete="off" aria-label="Номер хозяина: {escape(where)}{ad.price} €">'
            '<a hidden target="_blank" rel="noopener">Открыть чат</a>'
            '<small class="hint" hidden>Нужен номер целиком: 8 цифр</small>')


def _groups(ads, collected_at):
    """[(заголовок, объявления, новые ли)]: сначала найденные в последнем обходе, потом прежние по дням."""
    if len({ad.first_seen for ad in ads} | {collected_at}) == 1:
        return [("", sorted(ads, key=sort_key), False)]  # самый первый обход: всё одинаково новое
    fresh = [ad for ad in ads if ad.first_seen == collected_at]
    days = {}
    for ad in sorted((ad for ad in ads if ad.first_seen != collected_at), key=lambda ad: -ad.first_seen):
        days.setdefault(f"{_riga_time(ad.first_seen):%d.%m.%Y}", []).append(ad)
    groups = [("Новые", fresh, True)] if fresh else []
    groups += [(f"Добавлены {day}", old, False) for day, old in days.items()]
    return [(f"{title}: {len(group)}", sorted(group, key=sort_key), new) for title, group, new in groups]


def _riga_time(seconds):
    return datetime.fromtimestamp(seconds, ZoneInfo("Europe/Riga"))


def _row(ad, labels, new=False):
    phrase = f"«{escape(ad.phrase)}»" if ad.phrase else ""
    if ad.reason:
        phrase += f"{'<br>' if phrase else ''}<small>{escape(ad.reason)}</small>"
    cells = (
        ("num", f"{ad.price} €/мес." + ('<span class="new">новое</span>' if new else "")),
        ("", str(ad.rooms)),
        ("num", f"{escape(ad.area)} м²" if ad.area else "—"),
        ("num", escape(ad.floor) or "—"),
        ("", f"{escape(ad.street) or '—'}<br><small>{escape(ad.district)}</small>"),
        *(("", _distance(km, url, ad.approximate)) for km, url in [(ad.distance, ad.route_url), *ad.others]),
        ("phrase", phrase or "—"),
        ("", f'<a href="{escape(ad.url)}" target="_blank" rel="noopener">открыть</a>'),
        ("chat", _chat(ad)),
    )
    return "<tr>" + "".join(
        f'<td data-label="{label}"><div class="{css}">{html}</div></td>'
        for label, (css, html) in zip(labels, cells, strict=True)) + "</tr>"


def _table(anchor, title, ads, labels, collected_at):
    if not ads:
        return f'<h2 id="{anchor}">{escape(title)}: 0</h2><p>Ничего не найдено.</p>'
    head = "".join(f"<th>{h}</th>" for h in labels)
    rows = "\n".join(
        (f'<tr class="group"><td colspan="{len(labels)}">{heading}</td></tr>\n' if heading else "")
        + "\n".join(_row(ad, labels, new) for ad in group)
        for heading, group, new in _groups(ads, collected_at))
    return (f"<h2 id=\"{anchor}\">{escape(title)}: {len(ads)}</h2><div class=\"wrap\"><table><thead><tr>{head}</tr></thead>"
            f"<tbody>\n{rows}\n</tbody></table></div>")


def render(suitable, manual, work_name, places=(), collected_at=None):
    """places: [(короткое название, найденный адрес)] в том же порядке, что Ad.others.

    collected_at: когда собраны объявления (секунды Unix), а не когда построен отчёт.
    """
    stamp = f"Обновлено {_riga_time(collected_at):%d.%m.%Y в %H:%M}. " if collected_at else ""
    lists = [("ok", "Подходит", suitable), ("manual", "Проверить вручную", manual)]
    links = []
    for anchor, title, ads in lists:
        new = sum(len(group) for _, group, is_new in _groups(ads, collected_at) if is_new)
        links.append(f'<a href="#{anchor}">{title}: {len(ads)}{f", новых {new}" if new else ""}</a>')
    labels = [escape(h) for h in headers(places)]
    targets = "".join(f"<p>{escape(label)}: {escape(name)}</p>" for label, name in [("Работа", work_name), *places])
    return (
        '<!DOCTYPE html>\n<html lang="ru"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>Аренда квартир в Риге</title><meta name="claude:search" content="{ABOUT}">'
        f"<style>{CSS}</style></head><body><h1>Аренда квартир в Риге</h1>"
        f"<p>{stamp}Сверху новые, дальше прежние; в каждой группе сначала ближайшие к работе. Расстояния по прямой.</p>{targets}"
        "<p>Знак ≈: точный дом не найден, расстояние до его улицы или соседнего корпуса.</p>"
        "<p>Чтобы написать хозяину: «открыть», на ss.lv «Показать номер», вставьте номер в поле WhatsApp.</p>"
        f"<nav>{''.join(links)}</nav>"
        f"{''.join(_table(anchor, title, ads, labels, collected_at) for anchor, title, ads in lists)}"
        f"<script>{SCRIPT}</script></body></html>\n"
    )
