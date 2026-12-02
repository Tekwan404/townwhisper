import json
import re


EMOTIONS = {"joy", "sadness", "anger", "flirt", "embarrassment", "fear", "boredom", "surprise", "neutral"}
PREFIX = "TownwhisperSpeech"
HUD_PHONE_PREFIX = "TownwhisperHudPhone"
HUD_DIALOGUE_PREFIX = "TownwhisperHudDialogue"
CONTACTS_PER_PAGE = 6


def encode_frame(object_id, speaker, text, emotion):
    return encode_payload({
        "object_id": str(object_id),
        "speaker": speaker[:80],
        "text": text[:400],
        "emotion": emotion if isinstance(emotion, str) and emotion in EMOTIONS else "neutral",
    })


def encode_contacts(session, page, contacts, prefix=PREFIX, inbox=False):
    pages = max(1, (len(contacts) + CONTACTS_PER_PAGE - 1) // CONTACTS_PER_PAGE)
    if not 0 <= page < pages:
        raise ValueError("Contact page is out of range")
    start = page * CONTACTS_PER_PAGE
    displayed = contacts[start:start + CONTACTS_PER_PAGE]
    if prefix == HUD_PHONE_PREFIX:
        fields = [session, str(page), str(pages)]
        for index, (_, name, friendship, romance) in enumerate(displayed, start):
            fields.extend(("r" + str(index), name[:35], str(round(friendship)), str(round(romance))))
        return encode_hud(prefix, "inbox" if inbox else "contacts", *fields)
    return encode_payload({
        "kind": "phone", "session": session, "page": page, "pages": pages,
        "contacts": [
            {"id": str(sim_id), "name": name[:35], "friendship": round(friendship), "romance": round(romance)}
            for sim_id, name, friendship, romance in displayed
        ],
    }, prefix)


def encode_payload(data, prefix=PREFIX):
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return frame_bytes(prefix, payload)


def encode_hud(prefix, kind, *fields):
    escaped = (str(field).replace("%", "%25").replace("|", "%7C").replace("\0", "\ufffd") for field in fields)
    payload = "|".join((kind, *escaped)).encode("utf-8")
    return frame_bytes(prefix, payload)


def frame_bytes(prefix, payload):
    if len(payload) > 2046:
        raise ValueError("Speech frame exceeds the display channel limit")
    return (prefix + "Begin",) + tuple(prefix + "Byte%02X" % byte for byte in payload) + (prefix + "End",)



def decode_compose_command(command):
    fields = command.split("x", 4)
    if len(fields) < 2 or not re.fullmatch(r"s[0-9a-f]{32}", fields[0]):
        return None
    return tuple((fields[0][1:], *fields[1:], "", "", "")[:4])


def encode_messenger_directory(token, page, entries, inbox, query="", error="", row_ids=None):
    pages = max(1, (len(entries) + CONTACTS_PER_PAGE - 1) // CONTACTS_PER_PAGE)
    start = page * CONTACTS_PER_PAGE
    fields = [token, page, pages, query, error]
    for index, (sim_id, name, preview, stamp, unread) in enumerate(entries[start:start + CONTACTS_PER_PAGE], start):
        name = name[:40].encode("utf-8")[:80].decode("utf-8", "ignore")
        preview = preview[:43].encode("utf-8")[:110].decode("utf-8", "ignore")
        row_id = row_ids[sim_id] if row_ids is not None else index
        fields.extend(("r" + str(row_id), str(sim_id), name, preview, stamp[:16], int(unread)))
    return encode_hud(HUD_PHONE_PREFIX, "messenger_list" if inbox else "messenger_grid", *fields)
