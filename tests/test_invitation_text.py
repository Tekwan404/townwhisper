import unittest

from mod.townwhisper_invitation_text import parse_invitation


class InvitationTextTests(unittest.TestCase):
    def test_explicit_invitation_in_conversation(self):
        self.assertEqual(parse_invitation("Приходи в гости сейчас!"), ("visit", 0))
        self.assertEqual(parse_invitation("Заходи ко мне, через час"), ("visit", 60))
        self.assertEqual(parse_invitation("Пойдём на свидание через два часа?"), ("date", 120))
        self.assertEqual(parse_invitation("Приходи через пять минут"), ("visit", 5))
        self.assertEqual(parse_invitation("Приходи завтра"), ("visit", None))
        self.assertEqual(parse_invitation("Не приходи через час"), (None, None))

    def test_timing_alone_requires_invitation_context(self):
        self.assertEqual(parse_invitation("Через два"), (None, None))
        self.assertEqual(parse_invitation("Через два", "visit"), ("visit", 120))
        self.assertEqual(parse_invitation("Через 25 часов", "date"), ("date", None))
        self.assertEqual(parse_invitation("Поговорим потом", "date"), (None, None))
