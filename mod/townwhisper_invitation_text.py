"""Recognize explicit invitations and bounded delays in player input."""
import re

_VISIT = re.compile(r"(?:приходи|заходи|зайди|загляни|приезжай|заезжай)(?: в гости)?|come over")
_HOME_MEETING = re.compile(r"(?:ну )?давай (?:познакомимся|встретимся|увидимся|поговорим)(?=$|[ ,!])")
_WAITING = re.compile(r"жду тебя(?=$|[ ,!])")
_ADDRESS = re.compile(r"^(?:(?:привет|здравствуй|здравствуйте|слушай|hey|hi)[,!] *)?"
                      r"(?:[а-яa-z-]+(?: [а-яa-z-]+)?[,!] *)?")
_HOME = r"(?:ко мне(?: домой)?(?: в гости)?|у (?:меня|себя)(?: (?:дома|в гостях))?|дома|домой)"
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


def calendar_delay(text, game_minute):
    day_names = "|".join(("сегодня", "завтра", *("в " + day for day in _WEEKDAYS)))
    match = re.fullmatch(r"(?:(%s) )?(?:(утром|днем|вечером|ночью)|в ([0-9]{1,2})(?::([0-9]{2}))?)" % day_names, text)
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
    match = re.fullmatch(r"через ([а-я]+|[0-9]{1,4})(?: (час|часа|часов|мин|минут[уы]?))?", text)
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


def parse_invitation(prompt, default_kind=None, game_minute=None):
    text = " ".join(prompt.casefold().replace("ё", "е").split()).strip(" .!?")
    if not (_VISIT.match(text) or _DATE.match(text) or _WAITING.match(text) or _HOME_MEETING.match(text)):
        text = text[_ADDRESS.match(text).end():]
    for candidate, unscheduled in ((_WAITING.match(text), None), (_HOME_MEETING.match(text), 0)):
        if candidate:
            suffix, home = home_visit_time(text[candidate.end():].strip(" ,!"))
            if home:
                return "visit", parse_delay(suffix, game_minute) if suffix else unscheduled
    for kind, prefix in (("visit", _VISIT), ("date", _DATE)):
        match = prefix.match(text)
        if match and (match.end() == len(text) or text[match.end()] in " ,!"):
            suffix = text[match.end():].strip(" ,!")
            if kind == "visit":
                suffix, _ = home_visit_time(suffix)
            if not suffix and default_kind == kind:
                return kind, None
            return kind, parse_delay(suffix, game_minute) if suffix else 0
    if default_kind:
        delay = parse_delay(text, game_minute)
        if delay is not None or text in _PARTS_OF_DAY or text.startswith(("через ", "in ", "в ", "сегодня", "завтра")):
            return default_kind, delay
    return None, None
