"""Поиск аренды квартир в Риге на ss.lv. Запуск: python -m ss_rent --work "Улица 1, Rīga" """
import argparse
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

from . import geo, report, rooms, site
from .http_client import PoliteClient, RobotsForbidden, SiteBlocked

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
CONFIG = HERE / "config.json"
ADS_CACHE = DATA / "ads_cache.json"  # тексты объявлений: на ss.lv их нельзя менять после публикации (п. 6.1)
CURRENT = DATA / "current.json"  # что подошло по цене и комнатам и ещё не снято с сайта

PRICE_MIN, PRICE_MAX = 200, 400
ROOMS = (2, 3)
# Меньше этой площади 2-3 комнаты не бывает: скорее всего, сдают одну комнату.
MIN_AREA = {2: 22, 3: 35}

# Сокращения в латышских адресах ss.lv -> как улица называется в OpenStreetMap.
LV_STREET_TYPES = (
    (r"^M\. ?", "Mazā "), (r"^[A-ZĀČĒĢĪĶĻŅŠŪŽ]\. ?", ""),  # «J. Vācieša» OSM знает как «Jukuma Vācieša»
    (r"\bpr\.", "prospekts"), (r"\bbulv\.", "bulvāris"), (r"\blauk\.", "laukums"), (r"\bg\.", "gatve"),
    (r"\bd\.", "dambis"), (r"(\d+)\.? ?šķ?\.? ?l\.", r"\1. šķērslīnija"), (r"(\d+)\.? ?l\.", r"\1. līnija"),
)
LOOKALIKES = str.maketrans("авсекАВСЕК", "abcekABCEK")  # кириллица в номере дома: «4а»


def load(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


# --- адреса -----------------------------------------------------------------

# «75», «5a», «21/2», «13k1», «33 k-1», «36k. 2»
HOUSE_RE = re.compile(r"\s(\d+[^\s.,]*?(?:\s*k[-.]?\s*\d+)?)\s*$", re.I)


def split_street(street):
    """«Prūšu 21/2» -> («Prūšu», «21 k-2»): так корпус пишет OSM. «46/48» - двойной номер, он не меняется."""
    match = HOUSE_RE.search(street)
    if not match:
        return street.strip(), ""
    number = match.group(1).translate(LOOKALIKES)
    parts = re.match(r"^(\d+)\s*(/|k[-.]?)\s*(\d+)$", number, re.I)
    if parts and (parts.group(2) != "/" or int(parts.group(3)) < int(parts.group(1))):
        number = f"{parts.group(1)} k-{parts.group(3)}"
    return street[:match.start()].strip(), number


def latvian_query(name, number=""):
    """«Viestura pr.», «49» -> «Viestura prospekts 49, Rīga»; «Dzelzavas», «75» -> «Dzelzavas iela 75, Rīga»."""
    full = name
    for short, kind in LV_STREET_TYPES:
        full = re.sub(short, kind, full)
    if not re.search(r"(iela|gatve|prospekts|bulvāris|dambis|laukums|šoseja|ceļš|krastmala|aleja|līnija)$", full, re.I):
        full += " iela"
    return f"{full} {number}".strip() + ", Rīga"


def geocode(geocoder, query, number):
    """(точка, точность): house - тот самый дом, block - другой корпус этого дома, street - только улица."""
    point = geocoder.lookup(query)
    if point is None or "Rīga" not in point["name"]:
        return None, None
    found = (point["house_number"] or "").lower()
    if not found:
        return point, "street"
    if re.sub(r"\W", "", found) == re.sub(r"\W", "", number.lower()):
        return point, "house"
    if number and re.match(r"\d+", found).group() == re.match(r"\d+", number).group():
        return point, "block"
    return None, None  # OSM подставил другой дом


def locate_russian(geocoder, street):
    name, number = split_street(street)
    if not number or "." in name:
        return None  # сокращения («пр.», «Г.») надёжнее искать по-латышски
    for query in (f"{name} {number}, Рига", f"улица {name} {number}, Рига"):
        point, precision = geocode(geocoder, query, number)
        if precision == "house":
            return point
    return None


def locate_latvian(geocoder, street):
    """(точка, приблизительно ли)."""
    name, number = split_street(street)
    base = re.match(r"\d*", number).group()
    for candidate in dict.fromkeys((number, base, "")):
        point, precision = geocode(geocoder, latvian_query(name, candidate), candidate)
        if point:
            return point, not (precision == "house" and candidate == number)
    return None, False


def locate(geocoder, ad):
    point = locate_russian(geocoder, ad["street"])
    if point:
        return point, False
    return locate_latvian(geocoder, ad["street_lv"]) if ad.get("street_lv") else (None, False)


def load_current():
    """{"collected_at": время обхода, "ads": [...]}, у каждого объявления first_seen - когда оно появилось в списке."""
    data = load(CURRENT, None)
    if isinstance(data, list):  # старый формат: без дат
        stamp = CURRENT.stat().st_mtime
        data = {"collected_at": stamp, "ads": [{**ad, "first_seen": stamp} for ad in data]}
    return data


def merge(previous, fresh, now, still_published):
    """Новые получают дату now, прежние хранят свою. Пропавшее из списка убираем, только если оно снято на сайте."""
    known = {ad["id"]: ad for ad in previous["ads"]} if previous else {}
    ads = [{**ad, "first_seen": known.get(ad["id"], {}).get("first_seen", now)} for ad in fresh]
    listed = {ad["id"] for ad in fresh}
    missing = [ad for ad in known.values() if ad["id"] not in listed]
    kept = [ad for ad in missing if still_published(ad)]
    if previous:
        print(f"Новых: {len(listed - known.keys())}, снято с сайта: {len(missing) - len(kept)}", flush=True)
    return {"collected_at": now, "ads": ads + kept}


def still_published(client):
    def check(ad):
        html, _ = client.get(ad["url"])
        return bool(html) and site.is_published(html)
    return check


# --- сбор -------------------------------------------------------------------

def matches(ad):
    price = site.parse_monthly_price(ad["price_text"])
    return price is not None and PRICE_MIN <= price <= PRICE_MAX and ad["rooms"] in ROOMS


def collect(geocoder):
    client, started = PoliteClient(site.BASE_URL), time.time()
    found, total = [], 0
    for ad in site.iter_ads(client, lambda page, n: print(f"  страница {page}: {n}", flush=True)):
        total += 1
        if matches(ad):
            found.append(ad)
    print(f"Всего в аренде: {total}; {PRICE_MIN}-{PRICE_MAX} €/мес. и {ROOMS} комнаты: {len(found)}", flush=True)

    cache = load(ADS_CACHE, {})
    with ThreadPoolExecutor(max_workers=1) as geo_thread:  # один поток = запросы к Nominatim по одному
        geo_jobs = []
        for i, ad in enumerate(found, 1):
            if ad["id"] not in cache:
                html, _ = client.get(ad["url"])
                details = site.parse_ad(html) if html else None
                if details is None:
                    print(f"  объявление уже снято: {ad['url']}", flush=True)
                    continue
                cache[ad["id"]] = details
                save(ADS_CACHE, cache)
            street = cache[ad["id"]]["street"] or ad["street"]
            geo_jobs.append((ad, geo_thread.submit(locate_russian, geocoder, street)))
            if i % 20 == 0:
                print(f"  открыто объявлений: {i} из {len(found)}", flush=True)

    current = []
    for ad, job in geo_jobs:
        details = cache[ad["id"]]
        if job.result() is None and details["street"] and "street_lv" not in details:
            # Nominatim не узнал русское написание: берём латышское из /lv/ версии того же объявления.
            html, _ = client.get(ad["url"].replace("/msg/ru/", "/msg/lv/"))
            lv = site.parse_ad(html) if html else None
            details["street_lv"] = lv["street"] if lv else ""
            save(ADS_CACHE, cache)
        current.append({**ad, **details})
    current = merge(load_current(), current, started, still_published(client))
    save(CURRENT, current)
    print(f"Запросов к ss.lv: {client.requests_made}", flush=True)
    return current


# --- отчёт ------------------------------------------------------------------

def area_value(text):
    match = re.match(r"\d+([.,]\d+)?", text)
    return float(match.group().replace(",", ".")) if match else None


def messengers(text):
    """«WhatsApp», «Viber» или оба, если хозяин пишет, что ими пользуется."""
    found = []
    for name, pattern in (("WhatsApp", r"whats\s?-?a[pр]+|ват+сап\w*|вотсап\w*|вац+ап\w*"), ("Viber", r"viber|вайбер\w*")):
        if re.search(rf"(?<!\bнет )(?<!\bбез )(?<!\bnav )(?<!\bbez )\b(?:{pattern})\b(?!\s+(?:nav|нет)\b)", text, re.I):
            found.append(name)
    return " и ".join(found)


def judge(raw):
    """(список, фраза, пояснение): список - ok / manual / rejected."""
    verdict = rooms.classify(raw["description"])
    status = {rooms.GOOD: "ok", rooms.BAD: "rejected", rooms.UNKNOWN: "manual"}[verdict.status]
    phrase, reason = verdict.phrase, verdict.reason
    if raw["rooms"] == 3:
        status = "ok"
        reason = "3 комнаты" + (f"; {reason}" if verdict.status != rooms.UNKNOWN else "")
    area = area_value(raw["area"])
    if status == "ok" and area is not None and area < MIN_AREA[raw["rooms"]]:
        status, reason = "manual", f"всего {raw['area']} м²: возможно, сдают только комнату"
    return status, phrase, reason


def build(current, work, geocoder, places=()):
    """places: точки, до которых ещё нужны расстояния."""
    lists = {"ok": [], "manual": [], "rejected": []}
    for raw in current["ads"]:
        status, phrase, reason = judge(raw)
        point, approximate = locate(geocoder, raw)
        origin = f"{point['lat']},{point['lon']}" if point else f"{raw['street']}, Рига" if raw["street"] else ""
        (distance, route_url), *others = [
            (geo.distance_km(point, target) if point else None,
             geo.transit_url(origin, f"{target['lat']},{target['lon']}") if origin else "")
            for target in (work, *places)]
        lists[status].append(report.Ad(
            url=raw["url"], price=int(site.parse_monthly_price(raw["price_text"])), rooms=raw["rooms"],
            area=raw["area"], floor=raw["floor"], district=raw["district"], street=raw["street"],
            description=raw["description"], phrase=phrase, reason=reason,
            distance=distance, approximate=approximate, route_url=route_url, others=others,
            ad_id=raw["id"], messengers=messengers(raw["description"]),
            first_seen=raw["first_seen"],
        ))
    return lists


def print_samples(lists):
    """5 объявлений, чтобы глазами проверить фильтр: разные вердикты, сначала с найденной фразой."""
    def pick(name, n):
        two_rooms = [a for a in lists[name] if a.rooms == 2]
        return sorted(two_rooms, key=lambda a: (not a.phrase, *report.sort_key(a)))[:n]

    print("\n5 объявлений для проверки фильтра:")
    for title, ads in (("ПОДХОДИТ", pick("ok", 2)), ("НЕ ПОДХОДИТ", pick("rejected", 2)),
                       ("ПРОВЕРИТЬ ВРУЧНУЮ", pick("manual", 1))):
        for ad in ads:
            print(f"- {title}: {ad.price} €, {ad.rooms} комн., {ad.street} ({ad.district})\n"
                  f"  фраза: {ad.phrase or '—'} [{ad.reason}]\n  {ad.url}")


def resolve_work(address, geocoder):
    """Адрес работы: из --work, из config.json или вопросом в терминале."""
    address = address or load(CONFIG, {}).get("work_address")
    while True:
        if address:
            point = geocoder.lookup(address)
            if point:
                save(CONFIG, {**load(CONFIG, {}), "work_address": address})
                if re.search(r"\d", address) and not point["house_number"]:
                    print("Внимание: найден не дом, а только улица работы.")
                print(f"Работа: {point['name']}")
                return point
            print(f"Адрес работы не найден в OpenStreetMap: {address}")
        if not sys.stdin.isatty():
            sys.exit('Укажите адрес работы: python -m ss_rent --work "Улица 1, Rīga"')
        address = input("Адрес работы (улица, дом, город): ").strip()


def resolve_places(options, geocoder):
    """[(название, точка)] из --place и config.json. «Вуз=адрес» добавляет место, «Вуз=» убирает."""
    config = load(CONFIG, {})
    addresses = dict(config.get("places", {}))
    for option in options:
        label, separator, address = (part.strip() for part in option.partition("="))
        if not label or not separator:
            sys.exit(f'Место задаётся так: --place "Название=Улица 1, Rīga", а не «{option}»')
        addresses[label] = address
    addresses = {label: address for label, address in addresses.items() if address}
    places = []
    for label, address in addresses.items():
        point = geocoder.lookup(address)
        if point is None:
            sys.exit(f"Адрес «{label}» не найден в OpenStreetMap: {address}")
        print(f"{label}: {point['name']}")
        places.append((label, point))
    if options:
        save(CONFIG, {**config, "places": addresses})
    return places


def main():
    parser = argparse.ArgumentParser(prog="python -m ss_rent", description="Аренда квартир в Риге с ss.lv")
    parser.add_argument("--work", help="адрес работы; запоминается в config.json")
    parser.add_argument("--place", action="append", default=[], metavar="НАЗВАНИЕ=АДРЕС",
                        help="ещё одно место для расстояний, можно несколько; запоминается")
    parser.add_argument("--collect-only", action="store_true", help="только собрать объявления")
    parser.add_argument("--report-only", action="store_true", help="пересобрать results.html без обхода сайта")
    parser.add_argument("--out", type=Path, default=HERE / "results.html")
    args = parser.parse_args()

    geocoder = geo.Geocoder(DATA / "geocode_cache.json")
    try:
        work = None if args.collect_only else resolve_work(args.work, geocoder)
        places = [] if args.collect_only else resolve_places(args.place, geocoder)
        current = load_current() if args.report_only else collect(geocoder)
    except (RobotsForbidden, SiteBlocked) as error:
        sys.exit(f"СТОП: сайт не разрешает сбор. {error}\nОграничение не обхожу; уже скачанное сохранено в кэше.")
    except site.StructureChanged as error:
        sys.exit(f"СТОП: структура сайта изменилась. {error}")
    except requests.RequestException as error:
        sys.exit(f"Ошибка сети: {error}\nЗапустите ещё раз: скачанные объявления возьмутся из кэша.")
    if args.collect_only:
        return
    if current is None:
        sys.exit("Нет сохранённых данных: сначала запустите без --report-only.")

    lists = build(current, work, geocoder, [point for _, point in places])
    args.out.write_text(report.render(
        lists["ok"], lists["manual"], work["name"], [(label, point["name"]) for label, point in places],
        collected_at=current["collected_at"]), encoding="utf-8")
    print(f"\nПодходит: {len(lists['ok'])}, проверить вручную: {len(lists['manual'])}, "
          f"отсеяно (смежные/проходные): {len(lists['rejected'])}\nОтчёт: {args.out}")
    print_samples(lists)


if __name__ == "__main__":
    main()
