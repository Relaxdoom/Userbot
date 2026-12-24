"""Определяет по тексту объявления, раздельные комнаты или проходные (RU + LV).

Идея: найти ключевое слово («изолированные», «caurstaigājamas»...), понять, к какому
существительному оно относится (комнаты или санузел/кухня/вход), и учесть отрицание.
Всё, что нельзя решить уверенно, получает вердикт UNKNOWN - это список «проверить вручную».
"""
import re
import unicodedata
from dataclasses import dataclass, field

GOOD, BAD, UNKNOWN = "good", "bad", "unknown"


def _fold_char(ch):
    low = ch.lower()
    if len(low) != 1:
        return ch
    if low == "ё":
        return "е"
    if low == "й":
        return low
    return unicodedata.normalize("NFD", low)[0]


def fold(text):
    """Нижний регистр без диакритики. Длина строки не меняется, позиции совпадают."""
    return "".join(_fold_char(c) for c in text)


TOKEN_RE = re.compile(r"[cс]\s?/\s?[уyu]\b|[^\W_]+")
# Точка после этих сокращений не заканчивает предложение.
ABBREV = {"комн", "ком", "к", "кв", "эт", "ул", "д", "т", "м", "ist", "dz", "dziv", "st", "m", "tel", "san", "сан"}

ISO_RE = re.compile(r"^(не|ne)?(изолир\w*|раздельн\w*|отдельн\w*|обособлен\w*|izolet\w*|atsevisk\w*)$")
PASS_RE = re.compile(r"^(не|ne)?(смежн\w*|проходн\w*|cau\w*staig\w*|staig\w*jam\w*|caur(?:e|ie)jam\w*)$")
# Эти слова без существительного рядом всё равно говорят о комнатах.
STANDALONE_RE = re.compile(r"^(не|ne)?(изолир|izolet|смежн|проходн|cau|staig)")

ROOM_RE = re.compile(r"^(комнат(а|ы|у|е|ой|ам|ами|ах)?|комн|ком|ist|\w*istab\w*|спальн\w*|гостин(ая|ой|ую|ые)|зал|gulamtelp\w*)$")
ROOM_PL_RE = re.compile(r"^(комнаты|комнат|комнатам|комнатами|комнатах|\w*istab(as|am|u)|спальни|gulamtelpas)$")
LAYOUT_RE = re.compile(r"^(планировк\w*|planojum\w*)$")
APT_RE = re.compile(r"^(квартир\w*|dzivokl\w*|\w*комнатн\w*|студи\w*|studij\w*|апартамент\w*)$")
OTHER_RE = re.compile(
    r"^([cс]\s?/\s?[уyu]|су|сан|санузел|санузл\w*|сантех\w*|туалет\w*|ванн\w*|душ\w*|кухн\w*|вход\w*|подъезд\w*|двор\w*|"
    r"балкон\w*|лоджи\w*|гардероб\w*|кладов\w*|парков\w*|стоянк\w*|счетчик\w*|дом\w{0,2}|здани\w*|отоплен\w*|"
    r"стен\w*|улиц\w*|договор\w*|\w*плат\w*|коммунал\w*|газ\w*|вод[аы]|помещени\w*|завод\w*|коридор\w*|"
    r"san|sanmezgl\w*|sanitar\w*|wc|tualet\w*|vann\w*|dus\w*|virtuv\w*|\w*ieej\w*|pagalm\w*|balkon\w*|lodzij\w*|"
    r"garderob\w*|pieliekam\w*|noliktav\w*|pagrab\w*|stavviet\w*|autostavviet\w*|skaititaj\w*|maja\w*|eka\w*|"
    r"apkur\w*|sien\w*|iela\w*|ligum\w*|\w*maks\w*|telp\w*|koridor\w*|gaz\w*|uden\w*)$"
)
# «vannas istaba», «ванная комната» - это санузел, а не жилая комната.
NOT_LIVING_RE = re.compile(r"^(vann\w*|dus\w*|garderob\w*|tualet\w*|ванн\w*|душев\w*|гардероб\w*|туалетн\w*)$")

NEG = {"не", "ни", "нет", "без", "nav", "ne", "bez", "nevis"}
NEG_FILLER = {"ir", "являются", "является", "savstarpeji", "совсем", "vispar", "nevienas", "neviena", "одной",
              "между", "собой", "pilnigi", "полностью"}
LINK = {"ir", "все", "обе", "abas", "visas", "tiek"}
SEVERAL = {"2", "3", "divas", "divam", "divu", "tris", "abas", "abam", "visas", "visam"}
EACH = {"каждая", "katra", "обе", "abas", "оба"}
MAYBE = {"можно", "возможно", "возможность", "var", "iespejams", "iespeja", "сделать", "izveidot", "partaisit"}
AND = {"и", "un", "с", "ar"}


@dataclass
class Token:
    text: str
    start: int
    end: int
    kind: str = ""  # room / layout / other / apt / ""
    plural: bool = False


@dataclass
class Hit:
    sign: str  # GOOD или BAD
    strong: bool
    phrase: str


@dataclass
class Verdict:
    status: str
    phrase: str
    reason: str
    hits: list = field(default_factory=list)


def _split(text):
    """Предложения -> части между запятыми -> слова."""
    folded = fold(text)
    sentences, clauses, tokens, last_end = [], [], [], 0

    def close_clause():
        nonlocal tokens
        if tokens:
            clauses.append(tokens)
            tokens = []

    def close_sentence():
        nonlocal clauses
        close_clause()
        if clauses:
            sentences.append(clauses)
            clauses = []

    for match in TOKEN_RE.finditer(folded):
        gap = folded[last_end:match.start()]
        prev = tokens[-1].text if tokens else ""
        if re.search(r"[!?;\n\r•*|]", gap) or ("." in gap and prev not in ABBREV):
            close_sentence()
        elif "," in gap:
            close_clause()
        tokens.append(Token(match.group(), match.start(), match.end()))
        last_end = match.end()
    close_sentence()

    for sentence in sentences:
        for clause in sentence:
            _mark_nouns(clause)
    return sentences


def _mark_nouns(clause):
    for i, tok in enumerate(clause):
        prev = clause[i - 1].text if i else ""
        nxt = clause[i + 1].text if i + 1 < len(clause) else ""
        if ROOM_RE.match(tok.text):
            if NOT_LIVING_RE.match(prev):
                tok.kind = "other"
            elif re.match(r"^(dzivokl|квартир)", nxt) and re.search(r"(istabu|ist|комн|ком)$", tok.text):
                tok.kind = "apt"  # «2-istabu dzīvoklis», «2-комн. квартира»
            else:
                tok.kind = "room"
                tok.plural = bool(ROOM_PL_RE.match(tok.text)) or tok.text in {"комн", "ком", "ist"}
        elif LAYOUT_RE.match(tok.text):
            tok.kind = "layout"
        elif APT_RE.match(tok.text):
            tok.kind = "apt"
        elif OTHER_RE.match(tok.text):
            tok.kind = "other"


def _number(word):
    """Форма прилагательного: pl (мн. число), f (ж. р. ед.), m (м. р. ед.), adv (наречие)."""
    if re.search(r"[а-я]", word):
        if re.search(r"(ые|ие|ых|их|ым|ими|ыми|ны)$", word):
            return "pl"
        if re.search(r"(ая|ую|ой|ою|на)$", word):
            return "f"
        if re.search(r"(о|ое)$", word):
            return "adv"
        return "m"
    if re.search(r"(as|am)$", word):
        return "pl"
    if re.search(r"(a|ai|u|o)$", word):
        return "f"
    if word.endswith("i"):
        return "adv"
    return "m"


def _find_noun(sentence, ci, k, number):
    """Существительное, к которому относится ключевое слово, или None."""
    clause = sentence[ci]
    best = None
    for i, tok in enumerate(clause):
        if not tok.kind or i == k or abs(i - k) > 5:
            continue
        distance = abs(i - k)
        coordinated = (i > k and i + 2 < len(clause) and clause[i + 1].text in {"и", "un"}
                       and clause[i + 2].kind == tok.kind)
        if number == "m" and tok.kind == "room":
            continue
        if not coordinated and (number == "pl") != tok.plural and number in {"pl", "f"}:
            distance += 1
        key = (distance, 0 if i > k else 1)  # при равенстве важнее слово справа
        if best is None or key < best[0]:
            best = (key, tok)
    if best:
        return best[1]
    # «изолированные, светлые комнаты»
    if k == len(clause) - 1 and ci + 1 < len(sentence):
        for i, tok in enumerate(sentence[ci + 1][:4]):
            if tok.kind:
                if tok.kind == "room" and i > 0 and number != "m":
                    return tok
                break
    # «комнаты большие, светлые, изолированные»
    for back in range(ci - 1, max(ci - 4, -1), -1):
        for tok in reversed(sentence[back]):
            if tok.kind:
                if number == "m" and tok.kind == "room":
                    return None
                return tok
    return None


def _negated(clause, k, word):
    if re.match(r"^(не|ne)(изолир|раздельн|отдельн|обособлен|смежн|проходн|izolet|atsevisk|cau|staig)", word):
        return True
    for j in range(k - 1, max(k - 5, -1), -1):
        if clause[j].text in NEG:
            return True
        if clause[j].text not in NEG_FILLER:
            break
    # «проходных комнат нет», «caurstaigājamu istabu nav»
    if re.search(r"(ых|u)$", word) and k + 2 < len(clause):
        if clause[k + 1].kind == "room" and clause[k + 2].text in {"нет", "nav"} and k + 3 == len(clause):
            return True
    return False


def _phrase(text, sentence, ci, k, noun):
    clause = sentence[ci]
    start, end = clause[max(0, k - 4)].start, clause[min(len(clause) - 1, k + 4)].end
    if noun is not None:
        start, end = min(start, noun.start), max(end, noun.end)
    snippet = re.sub(r"\s+", " ", text[start:end]).strip()
    return snippet if len(snippet) <= 140 else snippet[:137] + "..."


def find_hits(text):
    text = unicodedata.normalize("NFC", text or "")
    hits = []
    for sentence in _split(text):
        for ci, clause in enumerate(sentence):
            words = {t.text for t in clause}
            before = " ".join(t.text for t in sentence[ci - 1]) if ci else ""
            # «var būt gan izolētas, gan viena caurstaigājama»
            uncertain = bool(words & MAYBE) or re.search(r"\b(var but|может быть|могут быть)\b", before)
            for k, tok in enumerate(clause):
                iso, passing = ISO_RE.match(tok.text), PASS_RE.match(tok.text)
                if not iso and not passing:
                    continue
                number = _number(tok.text)
                if (tok.text.endswith("u") and k and clause[k - 1].text in SEVERAL and k + 1 < len(clause)
                        and clause[k + 1].text == "istabu"):
                    # «2 izolētu istabu dzīvoklis» - квартира с двумя изолированными комнатами
                    hits.append(Hit(GOOD if bool(iso) != _negated(clause, k, tok.text) else BAD, True,
                                    _phrase(text, sentence, ci, k, clause[k + 1])))
                    continue
                noun = _find_noun(sentence, ci, k, number)
                strong = True
                if noun is not None and noun.kind == "apt" and number == "pl":
                    noun = None  # «квартира, изолированные»: квартира тут ни при чём
                if noun is None:
                    # «atsevišķas mēbeles»: без комнат рядом слово «отдельный» ничего не значит
                    if number in {"m", "adv"} or not STANDALONE_RE.match(tok.text):
                        continue
                    strong = number == "pl"
                elif noun.kind in {"other", "apt"}:
                    continue
                elif number == "adv":
                    # «комнаты раздельно» - да, «комнаты сдаются отдельно» - нет
                    between = [t.text for t in clause[min(k, clause.index(noun)) + 1:max(k, clause.index(noun))]] \
                        if noun in clause else ["?"]
                    if any(w not in LINK for w in between):
                        if not (passing and "смежно" in tok.text):
                            continue
                    strong = noun.plural

                negated = _negated(clause, k, tok.text)
                sign = GOOD if bool(iso) != negated else BAD
                each = bool(words & EACH) or (negated and noun is not None and noun.text == "istabu"
                                              and tok.text.endswith("u"))
                is_layout = noun is not None and noun.kind == "layout"
                if number == "f" and not is_layout and not each and not (passing and not negated):
                    strong = False  # изолирована одна комната: про вторую неизвестно
                if sign == GOOD and noun is not None and re.match(r"^\w+istabas$", noun.text) and not words & SEVERAL:
                    strong = False  # «sastāv no izolētas guļamistabas» - это одна спальня в родительном падеже
                if passing and "смежн" in tok.text and k + 2 < len(clause) \
                        and clause[k + 1].text in {"с", "со"} and clause[k + 2].kind == "other":
                    strong = False  # «гостиная смежная с кухней»
                if uncertain:
                    strong = False  # «можно сделать раздельные комнаты»
                hits.append(Hit(sign, strong, _phrase(text, sentence, ci, k, noun)))
    return hits


def classify(text):
    """Вердикт для 2-комнатной квартиры."""
    hits = find_hits(text)
    good = [h for h in hits if h.strong and h.sign == GOOD]
    bad = [h for h in hits if h.strong and h.sign == BAD]
    if good and bad:
        return Verdict(UNKNOWN, f"{good[0].phrase} / {bad[0].phrase}", "в тексте есть противоречие", hits)
    if good:
        return Verdict(GOOD, good[0].phrase, "комнаты раздельные", hits)
    if bad:
        return Verdict(BAD, bad[0].phrase, "комнаты проходные или смежные", hits)
    if hits:
        return Verdict(UNKNOWN, hits[0].phrase, "формулировка неоднозначна", hits)
    return Verdict(UNKNOWN, "", "про комнаты ничего не сказано", hits)
