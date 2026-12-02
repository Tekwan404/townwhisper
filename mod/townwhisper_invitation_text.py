"""Recognize explicit invitations and bounded delays in player input."""
import re

_VISIT = re.compile(r"(?:приходи|заходи|зайди|загляни)(?: ко мне)?(?: в гости)?|come over")
_DATE = re.compile(r"(?:пойдем|сходим|давай сходим|давай пойдем) на свидание|let's go on a date")
_NUMBERS = {
    "один": 1, "одну": 1, "два": 2, "две": 2, "три": 3, "четыре": 4,
    "пять": 5, "шесть": 6, "семь": 7, "восемь": 8, "девять": 9, "десять": 10,
}
_FIXED_DELAYS = {
    "сейчас": 0, "прямо сейчас": 0, "now": 0, "right now": 0,
    "позже": 60, "later": 60, "через час": 60, "через полчаса": 30,
    "через полтора часа": 90, "in an hour": 60, "in one hour": 60, "in two hours": 120,
}


def parse_delay(text):
    if text in _FIXED_DELAYS:
        return _FIXED_DELAYS[text]
    match = re.fullmatch(r"через ([а-я]+|[0-9]{1,4})(?: (час|часа|часов|мин|минут[уы]?))?", text)
    if match is None:
        return None
    raw, unit = match.groups()
    count = int(raw) if raw.isascii() and raw.isdigit() else _NUMBERS.get(raw)
    if count is None:
        return None
    minutes = count if unit and unit.startswith("мин") else count * 60
    return minutes if 0 <= minutes <= 1440 else None


def parse_invitation(prompt, default_kind=None):
    text = " ".join(prompt.casefold().replace("ё", "е").split()).strip(" .!?")
    for kind, prefix in (("visit", _VISIT), ("date", _DATE)):
        match = prefix.match(text)
        if match and (match.end() == len(text) or text[match.end()] in " ,!"):
            suffix = text[match.end():].strip(" ,!")
            if not suffix and default_kind == kind:
                return kind, None
            return kind, parse_delay(suffix) if suffix else 0
    if default_kind and (text in _FIXED_DELAYS or text.startswith(("через ", "in "))):
        return default_kind, parse_delay(text)
    return None, None
