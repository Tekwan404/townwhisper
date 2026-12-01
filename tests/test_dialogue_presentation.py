import unittest
from types import SimpleNamespace

from mod.phase0_context import character_name
from townwhisper_local_reply import local_reply


class DialoguePresentationTests(unittest.TestCase):
    def test_prefers_real_name_and_uses_readable_fallback(self):
        stub = SimpleNamespace(sim_id=800540742181978305, full_name="", first_name="  Мира", last_name="Белл ")
        self.assertEqual(character_name(stub), "Мира Белл")
        self.assertEqual(character_name(SimpleNamespace(sim_id=800540742181978305)), "")

    def test_local_greeting_and_follow_up_are_dialogue(self):
        self.assertEqual(local_reply("Привет!", 84, []), "Привет! Как здорово тебя видеть. Как у тебя дела?")
        self.assertNotEqual(local_reply("Привет!", -55, []), local_reply("Привет!", 84, []))
        line = local_reply("Почему?", 40, [{"player_message": "Доброе утро!", "recipient_reply": "Как ты?"}])
        self.assertNotIn("контекст", line.casefold())
        self.assertNotIn("Предыдущих обменов", line)
