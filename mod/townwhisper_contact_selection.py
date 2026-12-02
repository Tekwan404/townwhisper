"""Resolve only choices issued for the currently displayed contacts."""
import re

if __package__:
    from .townwhisper_speech_wire import CONTACTS_PER_PAGE
else:
    from townwhisper_speech_wire import CONTACTS_PER_PAGE

_SELECTION = re.compile(r"(c[0-9a-f]{32})x(message|visit|date)xr([0-9]{1,6})")
_PAGE = re.compile(r"(c[0-9a-f]{32})x(back|next)")


def resolve_choice(token, page, contacts, command):
    match = _SELECTION.fullmatch(command)
    if not match:
        return None, "malformed"
    key, action, row = match.groups()
    if key != token:
        return None, "session"
    index = int(row)
    start = page * CONTACTS_PER_PAGE
    if not start <= index < min(start + CONTACTS_PER_PAGE, len(contacts)):
        return None, "row"
    return (contacts[index][0], action), None


def resolve_page(token, page, contacts, command):
    match = _PAGE.fullmatch(command)
    if not match or match[1] != token:
        return None
    target = page + (1 if match[2] == "next" else -1)
    return target if 0 <= target and target * CONTACTS_PER_PAGE < len(contacts) else None
