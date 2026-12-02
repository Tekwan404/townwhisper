import json
import re
import unittest
from pathlib import Path

from mod.townwhisper_contact_selection import resolve_choice, resolve_page
from mod.townwhisper_speech_wire import HUD_DIALOGUE_PREFIX, HUD_PHONE_PREFIX, decode_compose_command, encode_contacts, encode_frame, encode_hud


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

    def test_phone_page_keeps_ids_as_strings_and_limits_contacts(self):
        ids = range(18446744073709551600, 18446744073709551610)
        frame = encode_contacts("a" * 32, 1, [(sim_id, "Мира" * 50, 23.8, -9.1) for sim_id in ids])
        payload = json.loads(bytes(int(event[-2:], 16) for event in frame[1:-1]))
        self.assertEqual(payload["kind"], "phone")
        self.assertEqual(payload["session"], "a" * 32)
        self.assertEqual(payload["page"], 1)
        self.assertEqual(payload["pages"], 2)
        self.assertEqual([contact["id"] for contact in payload["contacts"]], list(map(str, list(ids)[6:])))
        self.assertEqual(payload["contacts"][0]["friendship"], 24)
        self.assertEqual(len(payload["contacts"][0]["name"]), 35)
        with self.assertRaises(ValueError):
            encode_contacts("a" * 32, 2, [(sim_id, "Мира", 0, 0) for sim_id in ids])

    def test_hud_uses_escaped_fields_and_preserves_unicode(self):
        frame = encode_hud(HUD_DIALOGUE_PREFIX, "speech", 18446744073709551615, "Мира",
                           "50% | %7C 🙂", "joy")
        self.assertEqual(frame[0], HUD_DIALOGUE_PREFIX + "Begin")
        payload = bytes(int(event[-2:], 16) for event in frame[1:-1]).decode("utf-8")
        self.assertEqual(payload, "speech|18446744073709551615|Мира|50%25 %7C %257C 🙂|joy")

    def test_hud_contacts_use_the_same_field_transport(self):
        frame = encode_contacts("a" * 32, 0, [(47, "Анна", 4.1, -2.6)], HUD_PHONE_PREFIX)
        payload = bytes(int(event[-2:], 16) for event in frame[1:-1]).decode("utf-8")
        self.assertEqual(payload.split("|"), ["contacts", "a" * 32, "0", "1", "r0", "Анна", "4", "-3"])


    def test_compose_command_has_one_non_numeric_transport_argument(self):
        key = "0" * 32
        self.assertEqual(decode_compose_command("s" + key + "x0x0041"), (key, "0", "0041", ""))
        self.assertEqual(decode_compose_command("s" + key + "xsendx1xwhisper"), (key, "send", "1", "whisper"))
        self.assertIsNone(decode_compose_command("1234"))


    def test_contact_packet_resolves_uint64_on_current_page_only(self):
        token = "c" + "0" * 32
        ids = [(2 ** 64 - index - 1,) for index in range(7)]
        self.assertEqual(resolve_choice(token, 0, ids, token + "xmessagexr0"), ((2 ** 64 - 1, "message"), None))
        self.assertEqual(resolve_choice(token, 1, ids, token + "xdatexr0"), (None, "row"))
        self.assertEqual(resolve_choice(token, 1, ids, "c" + "1" * 32 + "xdatexr6"), (None, "session"))
        self.assertEqual(resolve_page(token, 0, ids, token + "xnext"), 1)
        self.assertIsNone(resolve_page(token, 1, ids, token + "xnext"))
        self.assertEqual(resolve_choice(token, 0, ids, token + "xmessagexr0", {ids[6][0]}), (None, "row"))
        self.assertEqual(resolve_choice(token, 0, ids, token + "xmessagexr6", {ids[6][0]}),
                         ((ids[6][0], "message"), None))
