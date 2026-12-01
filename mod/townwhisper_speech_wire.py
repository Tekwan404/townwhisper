import json


EMOTIONS = {"joy", "sadness", "anger", "flirt", "embarrassment", "fear", "boredom", "surprise", "neutral"}
PREFIX = "TownwhisperSpeech"


def encode_frame(object_id, speaker, text, emotion):
    payload = json.dumps({
        "object_id": str(object_id),
        "speaker": speaker[:80],
        "text": text[:400],
        "emotion": emotion if isinstance(emotion, str) and emotion in EMOTIONS else "neutral",
    }, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(payload) > 2046:
        raise ValueError("Speech frame exceeds the display channel limit")
    return (PREFIX + "Begin",) + tuple(PREFIX + "Byte%02X" % byte for byte in payload) + (PREFIX + "End",)
