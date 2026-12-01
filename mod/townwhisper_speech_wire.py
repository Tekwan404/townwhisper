import json


EMOTIONS = {"joy", "sadness", "anger", "flirt", "embarrassment", "fear", "boredom", "surprise", "neutral"}
PREFIX = "TownwhisperSpeech"
HUD_PHONE_PREFIX = "TownwhisperHudPhone"
CONTACTS_PER_PAGE = 6


def encode_frame(object_id, speaker, text, emotion):
    return encode_payload({
        "object_id": str(object_id),
        "speaker": speaker[:80],
        "text": text[:400],
        "emotion": emotion if isinstance(emotion, str) and emotion in EMOTIONS else "neutral",
    })


def encode_contacts(session, page, contacts, prefix=PREFIX):
    pages = max(1, (len(contacts) + CONTACTS_PER_PAGE - 1) // CONTACTS_PER_PAGE)
    if not 0 <= page < pages:
        raise ValueError("Contact page is out of range")
    start = page * CONTACTS_PER_PAGE
    return encode_payload({
        "kind": "phone", "session": session, "page": page, "pages": pages,
        "contacts": [
            {"id": str(sim_id), "name": name[:35], "friendship": round(friendship), "romance": round(romance)}
            for sim_id, name, friendship, romance in contacts[start:start + CONTACTS_PER_PAGE]
        ],
    }, prefix)


def encode_payload(data, prefix=PREFIX):
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(payload) > 2046:
        raise ValueError("Speech frame exceeds the display channel limit")
    return (prefix + "Begin",) + tuple(prefix + "Byte%02X" % byte for byte in payload) + (prefix + "End",)
