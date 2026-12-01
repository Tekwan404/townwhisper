import json
import re
import unittest
from pathlib import Path

from mod.townwhisper_speech_wire import encode_frame


class NativeSpeechTests(unittest.TestCase):
    def test_roundtrip_preserves_id_and_unicode(self):
        object_id = 18446744073709551615
        frame = encode_frame(object_id, "Мира Белл", "Приве́т! 👋", "joy")
        self.assertEqual(frame[0], "TownwhisperSpeechBegin")
        self.assertEqual(frame[-1], "TownwhisperSpeechEnd")
        self.assertTrue(all(re.fullmatch(r"TownwhisperSpeechByte[0-9A-F]{2}", event) for event in frame[1:-1]))
        data = json.loads(bytes(int(event[-2:], 16) for event in frame[1:-1]))
        self.assertEqual(data, {"object_id": str(object_id), "speaker": "Мира Белл",
                                "text": "Приве́т! 👋", "emotion": "joy"})

    def test_payload_is_bounded_and_unknown_emotion_is_neutral(self):
        frame = encode_frame(52, "Я" * 300, "😀" * 500, "mystery")
        self.assertLessEqual(len(frame), 2048)
        data = json.loads(bytes(int(event[-2:], 16) for event in frame[1:-1]))
        self.assertEqual(len(data["speaker"]), 80)
        self.assertEqual(len(data["text"]), 400)
        self.assertEqual(data["emotion"], "neutral")

    def test_client_uses_same_message_names_and_binds_display_object(self):
        source = (Path(__file__).resolve().parents[1] / "ui/scaleform/TownwhisperDialogue.as").read_text(encoding="utf-8")
        for marker in ("TownwhisperSpeechBegin", "TownwhisperSpeechByte", "TownwhisperSpeechEnd",
                       "BindDisplayObject", "UnbindDisplayObject", "BALLOON"):
            self.assertIn(marker, source)
