"""Recognize explicit invitations and bounded delays in player input."""
import re

_VISIT = re.compile(r"(?:приходи|заходи|зайди|загляни|приезжай|заезжай)(?: в гости)?|come over")
_HOME_MEETING = re.compile(r"(?:ну )?давай (?:познакомимся|встретимся|увидимся|поговорим)(?=$|[ ,!])")
_WAITING = re.compile(r"жду тебя(?=$|[ ,!])")
_GREETING = re.compile(
    r"^(?:приветствую|привет|здравствуй(?:те)?|здарова|здорово|дарова|хай|слушай|hey|hi)(?=$|[ ,!.])[ ,!.]*"
)
_ADDRESS = re.compile(r"^(?:[а-яa-z-]+(?: [а-яa-z-]+)?[,!] *)?")
_COLLOQUIAL = {"тя": "тебя", "седня": "сегодня", "севодня": "сегодня", "завтро": "завтра"}
_COLLOQUIAL_PATTERN = re.compile(r"\b(?:" + "|".join(_COLLOQUIAL) + r")\b")
_HOME = (r"(?:ко мне(?: домой)?(?: в гости)?|у (?:меня|себя)(?: (?:дома|в гостях|на участке))?"
         r"|на (?:моем|своем) (?:домашнем )?участке|дома|домой)")
_HOME_FIRST = re.compile(r"^" + _HOME + r"(?=$|[ ,!])")
_HOME_LAST = re.compile(r"(?<!\S)" + _HOME + r"$")
_DATE = re.compile(r"(?:(?:пойдем|сходим|давай сходим|давай пойдем) )?на свидание|let's go on a date")
UNCONFIRMED_PHONE_ACTION = re.compile(
    r"(?<!не )\b(?:приду|приеду|зайду|загляну|заеду|подойду|захвачу|принесу|подарю|буду у тебя|"
    r"куплю (?:тебе|нам)|уже почти у тебя|уже (?:купил[а]?|прин[её]с(?:ла)?|приехал[а]? к тебе)|"
    r"i(?:['’]ll| will) (?:come|stop by|be there|bring|buy|give))\b",
    re.IGNORECASE,
)
MEETING_FOLLOWUP = re.compile(
    r"^(?:да[ ,]+)?жду(?: тебя)?$|^(?:и )?где ты\b|^(?:ты )?(?:придешь|приедешь|идешь|едешь|будешь|скоро)\b"
    r"|^(?:уже )?время\b|^(?:ну )?когда (?:ты |уже )?(?:придешь|будешь|приедешь)\b"
    r"|^(?:where are you|are you coming|i(?:['’]m| am) waiting)\b",
    re.IGNORECASE,
)
_NUMBERS = {
    "один": 1, "одну": 1, "два": 2, "две": 2, "три": 3, "четыре": 4,
    "пять": 5, "шесть": 6, "семь": 7, "восемь": 8, "девять": 9, "десять": 10,
}
_FIXED_DELAYS = {
    "сейчас": 0, "прямо сейчас": 0, "now": 0, "right now": 0,
    "позже": 60, "later": 60, "через час": 60, "через полчаса": 30,
    "через полтора часа": 90, "in an hour": 60, "in one hour": 60, "in two hours": 120,
}


_WEEKDAYS = ("воскресенье", "понедельник", "вторник", "среду", "четверг", "пятницу", "субботу")
_PARTS_OF_DAY = {"утром": 9 * 60, "днем": 14 * 60, "вечером": 18 * 60, "ночью": 22 * 60}
_DAY_NAMES = "|".join(("сегодня", "завтра", *("в " + day for day in _WEEKDAYS)))
_CLOCK_TIME = r"в ([0-9]{1,2})(?::([0-9]{2})| час(?:а|ов)?)?"
_CALENDAR_TIME = re.compile(r"(?:(%s) )?(?:(утром|днем|вечером|ночью)|%s)" % (_DAY_NAMES, _CLOCK_TIME))
_RELATIVE_TIME = re.compile(r"через ([а-я]+|[0-9]{1,4})(?: (час|часа|часов|мин|минут[уы]?))?")
_EXTRA_REQUEST = re.compile(r"[ ,]+(?:с|захвати|возьми|принеси)[ ,]+")
_COMPANION_INFLECTIONS = {
    "дочкой": "дочка", "дочерью": "дочка", "дочью": "дочка", "дочку": "дочка", "дочь": "дочка", "дочка": "дочка",
    "daughter": "daughter",
    "сыном": "сын", "сынком": "сын", "сына": "сын", "сын": "сын", "сынок": "сын", "son": "son",
    "женой": "жена", "жену": "жена", "жена": "жена", "wife": "wife",
    "мужем": "муж", "мужа": "муж", "муж": "муж", "husband": "husband",
    "супругой": "супруга", "супругом": "супруг", "spouse": "spouse", "partner": "partner",
    "семьей": "семья", "семью": "семья", "семья": "семья", "родными": "родные", "родные": "родные",
    "family": "family", "household": "household",
    "детьми": "дети", "детей": "дети", "дети": "дети", "ребенком": "ребенок", "ребенка": "ребенок", "ребенок": "ребенок",
    "kids": "kids", "child": "child",
    "мамой": "мама", "матерью": "мама", "мама": "мама", "mother": "mother",
    "папой": "папа", "отцом": "папа", "папа": "папа", "father": "father",
    "сестрой": "сестра", "сестру": "сестра", "сестра": "сестра", "sister": "sister",
    "братом": "брат", "брата": "брат", "брат": "брат", "brother": "brother",
    "парнем": "парень", "девушкой": "девушка",
}
_NON_COMPANION_WORDS = frozenset((
    "тобой", "собой", "нами", "вами", "ним", "ней", "ними",
    "утра", "вечера", "ночи", "дня", "понедельника", "вторника", "среды", "четверга", "пятницы", "субботы", "воскресенья",
    "тортиком", "тортом", "пирогом", "пиццей", "кофе", "чаем", "вином", "едой", "вкусняшками",
    "подарком", "подарками", "книгой", "фильмом", "ночевкой", "разговором",
))
_COMPANION_PHRASE = re.compile(r"(?:^|[ ,]+)с\s+([а-яa-z0-9-]+)(?:\s+и\s+([а-яa-z0-9-]+))?(?=$|[ ,!])")
_DAY_HINT = re.compile(r"\b(сегодня|завтра)\b")
_ALTERNATE_DETAILS = re.compile(
    r"^(?:нет|но|а|если|или|лучше|вместо|в|на|у|к|не)(?=$|\W)"
    r"|\b(?:" + _DAY_NAMES + r"|в \d{1,2}|через|сейчас)\b"
)


def calendar_delay(text, game_minute):
    match = _CALENDAR_TIME.fullmatch(text)
    if match is None:
        return None
    day, period, hour, minute = match.groups()
    if hour is not None and (int(hour) > 23 or int(minute or 0) > 59):
        return None
    target = _PARTS_OF_DAY[period] if period else int(hour) * 60 + int(minute or 0)
    today, now = divmod(game_minute, 1440)
    offset = 1 if day == "завтра" else 0
    if day and day.startswith("в "):
        offset = (_WEEKDAYS.index(day[2:]) - today) % 7
        if not offset and target < now:
            offset = 7
    if not day and target < now:
        offset = 1
    delay = offset * 1440 + target - now
    return delay if 0 <= delay <= 10080 else None


def parse_delay(text, game_minute=None):
    if text in _FIXED_DELAYS:
        return _FIXED_DELAYS[text]
    match = _RELATIVE_TIME.fullmatch(text)
    if match is None:
        return calendar_delay(text, game_minute) if game_minute is not None else None
    raw, unit = match.groups()
    count = int(raw) if raw.isascii() and raw.isdigit() else _NUMBERS.get(raw)
    if count is None:
        return None
    minutes = count if unit and unit.startswith("мин") else count * 60
    return minutes if 0 <= minutes <= 1440 else None



def home_visit_time(text):
    first = _HOME_FIRST.match(text)
    if first:
        return text[first.end():].strip(" ,!"), True
    last = _HOME_LAST.search(text)
    if last:
        return text[:last.start()].strip(" ,!"), True
    return text, False



def normalize_invitation_text(prompt):
    text = " ".join(prompt.casefold().replace("ё", "е").split()).strip(" .!?")
    return _COLLOQUIAL_PATTERN.sub(lambda match: _COLLOQUIAL[match[0]], text)


def invitation_day_hint(prompt):
    match = _DAY_HINT.search(normalize_invitation_text(prompt or ""))
    return match[1] if match else None


def time_request(text):
    return (text in _FIXED_DELAYS or _CALENDAR_TIME.fullmatch(text) or _RELATIVE_TIME.fullmatch(text)
            or re.fullmatch(_DAY_NAMES, text))


def extract_companions(prompt):
    """Extract companion specs from Russian/English visit phrases without touching unrelated items."""
    text = normalize_invitation_text(prompt or "")
    companions = []
    for match in _COMPANION_PHRASE.finditer(text):
        for token in match.groups():
            if not token or token in _NON_COMPANION_WORDS:
                continue
            mapped = _COMPANION_INFLECTIONS.get(token)
            if mapped and mapped not in companions:
                companions.append(mapped)
    return companions[:3]


def _strip_companion_phrases(text):
    def repl(match):
        tokens = [t for t in match.groups() if t]
        if any(t in _COMPANION_INFLECTIONS for t in tokens):
            return ""
        return match.group(0)

    return " ".join(_COMPANION_PHRASE.sub(repl, text).split()).strip(" ,!")


def separately_requested_items(text):
    text = _strip_companion_phrases(text)
    extra = _EXTRA_REQUEST.search(text)
    if extra:
        before = text[:extra.start()].strip(" ,!")
        if time_request(home_visit_time(before)[0]):
            return before
    return text


def visit_details(suffix):
    suffix = separately_requested_items(suffix)
    details, separator, comment = suffix.partition(",")
    if separator and not _ALTERNATE_DETAILS.search(comment.lstrip()):
        time, home = home_visit_time(details)
        if home and time_request(time):
            return time, home
    return home_visit_time(suffix)


def scheduled_delay(text, game_minute, default_day=None):
    clock = _CALENDAR_TIME.fullmatch(text)
    if default_day and clock and not clock[1]:
        text = default_day + " " + text
    return parse_delay(text, game_minute)

def parse_invitation(prompt, default_kind=None, game_minute=None, default_day=None):
    kind, delay, _ = parse_invitation_with_companions(
        prompt, default_kind=default_kind, game_minute=game_minute, default_day=default_day
    )
    return kind, delay


def parse_invitation_with_companions(prompt, default_kind=None, game_minute=None, default_day=None):
    companions = extract_companions(prompt)
    text = _GREETING.sub("", normalize_invitation_text(prompt), count=1)
    if not (_VISIT.match(text) or _DATE.match(text) or _WAITING.match(text) or _HOME_MEETING.match(text)):
        text = text[_ADDRESS.match(text).end():]
    waiting, home_meeting = _WAITING.match(text), _HOME_MEETING.match(text)
    candidate = waiting or home_meeting
    if candidate:
        suffix, home = visit_details(text[candidate.end():].strip(" ,!"))
        if home or (waiting and time_request(suffix)):
            delay = scheduled_delay(suffix, game_minute, "сегодня") if suffix else (None if waiting else 0)
            return "visit", delay, companions
    for kind, prefix in (("visit", _VISIT), ("date", _DATE)):
        match = prefix.match(text)
        if match and (match.end() == len(text) or text[match.end()] in " ,!"):
            suffix = text[match.end():].strip(" ,!")
            if kind == "visit":
                suffix, _ = visit_details(suffix)
            if not suffix and default_kind == kind:
                if kind == "visit" and companions:
                    return kind, 0, companions
                return kind, None, (companions if kind == "visit" else [])
            return kind, parse_delay(suffix, game_minute) if suffix else 0, (companions if kind == "visit" else [])
    if default_kind:
        if time_request(text):
            return default_kind, scheduled_delay(text, game_minute, default_day), (companions if default_kind == "visit" else [])
    return None, None, []
