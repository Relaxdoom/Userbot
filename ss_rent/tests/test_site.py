import unittest
from unittest import mock

from ss_rent import __main__ as app
from ss_rent import geo, report, site
from ss_rent.http_client import RobotsRules

HEAD = '<tr id="head_line"><td colspan="3">Объявления дата</td>' + "".join(
    f"<td>{c}</td>" for c in site.COLUMNS) + "</tr>"


def row(ad_id, rooms, price, street="Тестовая 1"):
    return (f'<tr id="tr_{ad_id}"><td></td><td></td><td><a class="am" href="/msg/ru/x/{ad_id}.html">t</a></td>'
            f"<td>центр<br>{street}</td><td>{rooms}</td><td>50</td><td>2/5</td><td>Нов.</td><td>8 €</td>"
            f"<td><span>{price}</span></td></tr>")


def page(rows, next_href):
    return (f'<table>{HEAD}{"".join(rows)}<tr id="tr_bnr_712"><td></td></tr></table>'
            f'<a rel="next" href="{next_href}">Следующие</a>')


class FakeClient:
    def __init__(self, pages):
        self.pages = pages

    def get(self, url):
        return self.pages[url], url


class SiteTest(unittest.TestCase):
    def test_price(self):
        cases = {"450 €/мес.": 450, "1,250 €/мес.": 1250, "40 €/день": None, "69,200 €": None, "90 €/нед.": None}
        for text, expected in cases.items():
            self.assertEqual(site.parse_monthly_price(text), expected, text)

    def test_filter(self):
        def ad(price, rooms):
            return app.matches({"price_text": price, "rooms": rooms})
        self.assertTrue(ad("200 €/мес.", 2) and ad("400 €/мес.", 3))
        for price, rooms in (("199 €/мес.", 2), ("401 €/мес.", 2), ("300 €/мес.", 1), ("300 €/мес.", 4),
                             ("300 €/день", 2), ("300 €", 2), ("300 €/мес.", None)):
            self.assertFalse(ad(price, rooms), (price, rooms))

    def test_pagination_stops_after_last_page(self):
        path = "/ru/real-estate/flats/riga/hand_over/"
        client = FakeClient({
            site.RENT_URL: page([row(1, 2, "300 €/мес."), row(2, "-", "300 €/мес.")], path + "page2.html"),
            site.RENT_URL + "page2.html": page([row(2, 3, "300 €/мес."), row(3, 3, "300 €/мес.")], path),
        })
        self.assertEqual([a["id"] for a in site.iter_ads(client)], ["1", "2", "3"])

    def test_changed_structure_is_an_error(self):
        with self.assertRaises(site.StructureChanged):
            site.parse_list("<html></html>", "x")

    def test_robots_wildcards(self):
        rules = RobotsRules("User-agent: Other\nDisallow: /\n\nUser-agent: *\nDisallow: /*/photo/\nDisallow: /go/\n")
        self.assertTrue(rules.allowed("https://www.ss.lv/ru/flats/"))
        self.assertFalse(rules.allowed("https://www.ss.lv/ru/flats/photo/"))
        self.assertFalse(rules.allowed("https://www.ss.lv/go/1"))


class GeoTest(unittest.TestCase):
    def test_latvian_query(self):
        cases = {"Viestura pr. 49": "Viestura prospekts 49, Rīga", "Dzelzavas 75": "Dzelzavas iela 75, Rīga",
                 "Viestura pr. 33 k-1": "Viestura prospekts 33 k-1, Rīga", "Brīvības gatve 358": "Brīvības gatve 358, Rīga",
                 "Prūšu 21/2": "Prūšu iela 21 k-2, Rīga", "Zolitūdes 36k. 2": "Zolitūdes iela 36 k-2, Rīga",
                 "Čiekurkalna 4. šķ l. 24": "Čiekurkalna 4. šķērslīnija 24, Rīga",
                 "Vecmīlgrāvja 1. l. 26": "Vecmīlgrāvja 1. līnija 26, Rīga", "Struktoru 4а": "Struktoru iela 4a, Rīga",
                 "J. Vācieša 4": "Vācieša iela 4, Rīga", "Stabu 46/48": "Stabu iela 46/48, Rīga", "M. Nometņu 19": "Mazā Nometņu iela 19, Rīga"}
        for street, expected in cases.items():
            self.assertEqual(app.latvian_query(*app.split_street(street)), expected)

    def test_other_house_is_not_accepted(self):
        geocoder = mock.Mock()
        geocoder.lookup.return_value = {"lat": 1, "lon": 2, "name": "Višķu iela, Rīga", "house_number": "14 k-1"}
        self.assertIsNone(app.locate_russian(geocoder, "Вишкю 1"))
        self.assertEqual(app.locate_latvian(geocoder, "Višķu 1"), (None, False))

    def test_street_only_is_approximate(self):
        geocoder = mock.Mock()
        point = {"lat": 1, "lon": 2, "name": "Elvīras iela, Rīga", "house_number": None}
        geocoder.lookup.return_value = point
        self.assertEqual(app.locate_latvian(geocoder, "Elvīras 9c"), (point, True))

    def test_distance(self):
        self.assertAlmostEqual(geo.distance_km({"lat": 56, "lon": 24}, {"lat": 57, "lon": 24}), 111.2, delta=0.1)


class ReportTest(unittest.TestCase):
    def test_unknown_distance_goes_last_and_html_is_escaped(self):
        ads = [report.Ad("u1", 300, 2, street="ДАЛЬШЕ"), report.Ad("u2", 300, 2, street="<b>", distance=2.0)]
        html = report.render(ads, [], "Работа")
        self.assertLess(html.index("&lt;b&gt;"), html.index("ДАЛЬШЕ"))
        self.assertIn("расстояние неизвестно", html)

    def test_merge_keeps_old_until_removed_from_site(self):
        previous = {"collected_at": 1, "ads": [{"id": i, "first_seen": 1} for i in ("old", "hidden", "removed")]}
        result = app.merge(previous, [{"id": "new"}, {"id": "old"}], 5, lambda ad: ad["id"] == "hidden")
        self.assertEqual({ad["id"]: ad["first_seen"] for ad in result["ads"]}, {"new": 5, "old": 1, "hidden": 1})
        self.assertEqual(result["collected_at"], 5)

    def test_published(self):
        table = '<table class="contacts_table"><tr><td>{}</td></tr></table>'
        self.assertTrue(site.is_published(table.format("Телефон: (+371) 20-00-***")))
        self.assertFalse(site.is_published(table.format("Место: Рига")))

    def test_new_ads_go_first(self):
        day = 1798095600
        ads = [report.Ad("u", 300, 2, street="СТАРОЕ", distance=1.0, first_seen=day),
               report.Ad("u", 300, 2, street="НОВОЕ", distance=9.0, first_seen=day + 3 * 86400)]
        html = report.render(ads, [], "Работа", collected_at=day + 3 * 86400)
        order = [html.index(x) for x in (">Новые: 1<", "<div class=\"\">НОВОЕ", ">Добавлены 24.12.2026: 1<", "<div class=\"\">СТАРОЕ")]
        self.assertEqual(order, sorted(order))
        self.assertIn("Подходит: 2, новых 1", html)
        self.assertEqual(html.count('class="new">новое'), 1)

    def test_first_run_has_no_new_label(self):
        html = report.render([report.Ad("u", 300, 2, first_seen=5)], [], "Работа", collected_at=5)
        self.assertNotIn(">Новые", html)

    def test_messengers(self):
        cases = {"Lūdzu, rakstiet WhatsApp.": "WhatsApp", "лучше пишите на whatsapр": "WhatsApp", "Ватсап, Viber": "WhatsApp и Viber",
                 "WhatsApp нет, только звонки": "", "Без WhatsApp": "", "Звоните": ""}
        for text, expected in cases.items():
            self.assertEqual(app.messengers(text), expected, text)

    def test_chat_field(self):
        ad = report.Ad("u", 270, 2, street='Тест "1"', ad_id="7", messengers="WhatsApp")
        html = report.render([ad], [], "Работа")
        self.assertIn('data-ad="7"', html)
        self.assertIn("ещё актуально? Квартира: Тест &quot;1&quot;, 270 €/мес.", html)
        self.assertIn("хозяин указал WhatsApp", html)
        self.assertNotIn("wa.me/371", html)

    def test_distances_to_other_places(self):
        raw = {"id": "1", "first_seen": 0, "url": "u", "price_text": "300 €/мес.", "rooms": 3, "area": "60", "floor": "2/5", "district": "центр",
               "street": "Тестовая 1", "description": ""}
        home, work, school = ({"lat": lat, "lon": 24, "name": "Rīga", "house_number": "1"} for lat in (56, 56.1, 57))
        geocoder = mock.Mock()
        geocoder.lookup.return_value = home
        ad = app.build({"ads": [raw]}, work, geocoder, [school])["ok"][0]
        self.assertAlmostEqual(ad.distance, 11.1, delta=0.1)
        self.assertAlmostEqual(ad.others[0][0], 111.2, delta=0.1)
        self.assertIn("destination=57%2C24", ad.others[0][1])
        html = report.render([ad], [], "Работа", [("Вуз", "адрес")], collected_at=1798095600)
        self.assertIn('data-label="До Вуз"><div class=""><span class="num">111,2 км</span>', html)
        self.assertIn("Обновлено 24.12.2026 в 09:00", html)


if __name__ == "__main__":
    unittest.main()
