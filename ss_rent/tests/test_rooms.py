import unittest

from ss_rent.rooms import BAD, GOOD, UNKNOWN, classify

CASES = {
    GOOD: [
        "Сдаётся квартира. Раздельные комнаты, санузел совмещённый.",
        "2 изолированные комнаты, кухня, балкон",
        "Комнаты изолированные, санузел раздельный",
        "комнаты изолированы",
        "Комнаты большие, светлые, изолированные, кухня новая",
        "Изолированные, светлые комнаты",
        "Комнаты не смежные",
        "Комнаты непроходные",
        "комнаты не являются проходными",
        "Проходных комнат нет",
        "Квартира без проходных комнат",
        "Санузел раздельный комнаты изолированные",
        "Каждая комната изолирована",
        "Комнаты раздельно, с/у вместе",
        "Удобная изолированная планировка",
        "Divas izolētas istabas, virtuve, vannas istaba",
        "Istabas izolētas, tualete un vanna atsevišķi",
        "Istabas ir izoletas",
        "Dzīvoklis ar izolētām istabām",
        "2 atsevišķas istabas",
        "Atsevišķas, gaišas istabas",
        "Necaurstaigājamas istabas",
        "Istabas nav caurstaigājamas",
        "istabas nav savstarpēji caurstaigājamas",
        "Caurstaigājamu istabu nav",
        "2-istabu dzīvoklis, izolētas, pēc remonta",
        "Животных нет комнаты изолированные",
        "nav mēbeļu istabas izolētas",
        "Izīrē 2 izolētu istabu dzīvokli centrā",
        "Divas izolētas guļamistabas un virtuve",
    ],
    BAD: [
        "Комнаты смежные, санузел раздельный",
        "Одна комната проходная",
        "Проходная гостиная и спальня",
        "Комнаты не изолированные",
        "комнаты неизолированные",
        "Istabas caurstaigājamas, atsevišķa tualete",
        "Caurstaigajamas istabas",
        "Istabas ir staigājamas",
        "Viena istaba caurstaigājama",
        "Istabas nav izolētas",
        "Neizolētas istabas",
        "Не агентство, комнаты проходные",
        "Istabas caurejamas",
        "2 istabas: viena caurstaigama un viena izolēta",
        "одна комната изолированная, вторая проходная",
        "Izolēta guļamistaba + caurstaigājama viesistaba",
    ],
    UNKNOWN: [
        "",
        "Уютная квартира после ремонта, рядом парк.",
        "Раздельный санузел",
        "Санузел раздельный, комнаты светлые",
        "Комнаты большие, с/у раздельные",
        "Туалет и ванна раздельные",
        "Комнаты просторные, ванна и туалет раздельные",
        "Раздельная ванная комната и туалет",
        "Atsevišķa vannas istaba",
        "Atsevišķs sanmezgls, plašas istabas",
        "Vannas istaba un tualete ir atsevišķas",
        "Izolēta virtuve, 2 istabas",
        "Кухня изолированная, комнаты большие",
        "Отдельный вход, проходной двор",
        "Caurstaigājams pagalms",
        "Изолированная 2-комн. квартира",
        "Izolēts 2-istabu dzīvoklis",
        "Комнаты сдаются отдельно",
        "Счета оплачиваются отдельно",
        "Komunālie maksājumi atsevišķi",
        "Izolēta guļamistaba",
        "Plānojums sastāv no koridora, izolētas guļamistabas, viesistabas",
        "Izīrē izolētu 2-istabu dzīvokli",
        "Можно сделать раздельные комнаты",
        "Комнаты смежно-изолированные",
        "Istabas izolētas. Viena istaba caurstaigājama.",
        "Гостиная смежная с кухней",
        "2 istabas, var būt gan izolētas, gan viena caurstaigājama",
        "Dzīvojamā istaba apvienota ar virtuvi + izolēta guļamistaba",
        "Plānojums - izolēta virtuve, dzīvojamā istaba, guļamistaba",
    ],
}


class RoomsTest(unittest.TestCase):
    def test_cases(self):
        for expected, texts in CASES.items():
            for text in texts:
                with self.subTest(text=text):
                    verdict = classify(text)
                    self.assertEqual(verdict.status, expected, verdict)

    def test_unrelated_word_is_not_a_phrase(self):
        self.assertEqual(classify("Varam izvākt atsevišķas mēbeles").phrase, "")

    def test_phrase_is_original_text(self):
        self.assertIn("Izolētas istabas", classify("Labs. Izolētas istabas, balkons").phrase)


if __name__ == "__main__":
    unittest.main()
