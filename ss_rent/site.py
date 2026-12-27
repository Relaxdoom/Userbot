"""Разбор страниц ss.lv. Структура изучена на живом сайте в декабре 2026.

Список:     /ru/real-estate/flats/riga/hand_over/ («Сдаю»), дальше page2.html, page3.html...
            30 объявлений на странице, строки <tr id="tr_ID">, колонки описаны в <tr id="head_line">.
            Номер больше последнего сайт молча перенаправляет на первую страницу, а «Следующие»
            на последней странице ведёт на первую - по этой ссылке и видно конец.
Объявление: текст в #msg_div_msg, параметры в ячейках #tdo_N, цена в #tdo_8.
            Текст в /ru/ и /lv/ одинаковый - такой, каким его написал автор.
"""
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

BASE_URL = "https://www.ss.lv"
RENT_URL = BASE_URL + "/ru/real-estate/flats/riga/hand_over/"
COLUMNS = ["Район", "К.", "м²", "Этаж", "Серия", "Цена, m2", "Цена"]


class StructureChanged(RuntimeError):
    """Страница выглядит не так, как ожидалось: лучше остановиться, чем собрать мусор."""


def parse_monthly_price(text):
    """«1,250 €/мес.» -> 1250; посуточно, понедельно и продажа -> None."""
    match = re.match(r"^\s*([\d,.\s]+?)\s*€\s*/\s*мес", text)
    if not match:
        return None
    digits = re.sub(r"[,\s]", "", match.group(1))
    return float(digits) if re.fullmatch(r"\d+(\.\d+)?", digits) else None


def parse_list(html, url):
    """Объявления со страницы списка и адрес следующей страницы (None, если это последняя)."""
    soup = BeautifulSoup(html, "lxml")
    head = soup.find("tr", id="head_line")
    names = [c.get_text(" ", strip=True) for c in head.find_all("td", recursive=False)] if head else []
    if names[-len(COLUMNS):] != COLUMNS:
        raise StructureChanged(f"Неожиданные колонки на {url}: {names}")
    ads = []
    for row in soup.select('tr[id^="tr_"]'):
        link = row.select_one("a.am[href]")
        if link is None:
            continue  # рекламная строка
        cells = row.find_all("td", recursive=False)[-len(COLUMNS):]
        place = list(cells[0].stripped_strings)
        rooms = cells[1].get_text(strip=True)
        ads.append({
            "id": row["id"].removeprefix("tr_"),
            "url": urljoin(BASE_URL, link["href"]),
            "district": place[0] if place else "",
            "street": " ".join(place[1:]),
            "rooms": int(rooms) if rooms.isdigit() else None,
            "area": cells[2].get_text(strip=True),
            "floor": cells[3].get_text(strip=True),
            "price_text": cells[6].get_text(" ", strip=True),
        })
    next_link = next((a for a in soup.select('a[rel~="next"]') if "Следующие" in a.get_text()), None)
    next_url = urljoin(BASE_URL, next_link["href"]) if next_link else None
    return ads, None if next_url == RENT_URL else next_url


def iter_ads(client, on_page=None):
    """Все объявления раздела аренды, постранично, без повторов."""
    url, seen, page = RENT_URL, set(), 1
    while url:
        html, final_url = client.get(url)
        if html is None or final_url != url:
            raise StructureChanged(f"{url} перенаправлен на {final_url}")
        ads, next_url = parse_list(html, url)
        if on_page:
            on_page(page, len(ads))
        for ad in ads:
            if ad["id"] not in seen:
                seen.add(ad["id"])
                yield ad
        if next_url and f"page{page + 1}.html" not in next_url:
            raise StructureChanged(f"После страницы {page} сайт предлагает {next_url}")
        url, page = next_url, page + 1


def _field(soup, number):
    cell = soup.find(id=f"tdo_{number}")
    if cell is None:
        return ""
    return re.sub(r"\s*\[.*?\]\s*$", "", cell.get_text(" ", strip=True))


def is_published(html):
    """Не снято ли объявление. Страница снятого ещё долго открывается, но контактов хозяина на ней уже нет."""
    contacts = BeautifulSoup(html, "lxml").select(".contacts_table")
    return any(re.search(r"Телефон:|E-mail:", block.get_text(" ")) for block in contacts)


def parse_ad(html):
    """Текст и параметры объявления; None, если на странице его нет."""
    soup = BeautifulSoup(html, "lxml")
    body = soup.find(id="msg_div_msg")
    if body is None:
        return None
    fields = {
        "street": _field(soup, 11),
        "district": _field(soup, 856),
        "area": _field(soup, 3).replace("м²", "").replace("m²", "").strip(),
        "floor": _field(soup, 4),
        "price_text": _field(soup, 8),
    }
    for table in body.find_all("table"):
        table.extract()
    fields["description"] = body.get_text("\n", strip=True)
    return fields
