import unittest

from mod.townwhisper_invitation_text import parse_invitation


class InvitationTextTests(unittest.TestCase):
    def test_colloquial_timed_visits_keep_the_hour_and_do_not_turn_props_into_actions(self):
        minute = 15 * 60 + 6
        cases = (
            ("Здарова жду тебя в 16 с кофе и пирогом", ("visit", 54)),
            ("жду тя седня в 16", ("visit", 54)),
            ("Привет! Герберт, жду тебя завтра в 16:30, захвати кофе", ("visit", 1524)),
            ("Жду тебя сегодня", ("visit", None)),
            ("жду тебя в 14", ("visit", None)),
            ("Жду тебя в кафе в 16", (None, None)),
            ("Я не жду тебя сегодня в 16", (None, None)),
            ("да жду", (None, None)),
        )
        for message, expected in cases:
            with self.subTest(message=message):
                self.assertEqual(parse_invitation(message, game_minute=minute), expected)

    def test_suggestion_to_meet_at_the_players_home_is_an_invitation(self):
        self.assertEqual(parse_invitation("Ну давай познакомимся у меня в гостях", game_minute=480), ("visit", 0))
        self.assertEqual(parse_invitation("Давай встретимся у меня дома в 16", game_minute=480), ("visit", 480))
        self.assertEqual(parse_invitation("Давай познакомимся в кафе", game_minute=480), (None, None))

    def test_home_visit_includes_a_greeting_and_a_time_before_the_place(self):
        sunday_15_30 = 15 * 60 + 30
        self.assertEqual(parse_invitation("Привет, жду тебя в 16 у меня дома", game_minute=sunday_15_30),
                         ("visit", 30))
        self.assertEqual(parse_invitation("Герберт, приходи ко мне домой завтра в 16:15", game_minute=sunday_15_30),
                         ("visit", 1485))
        self.assertEqual(parse_invitation("Жду тебя в кафе в 16", game_minute=sunday_15_30),
                         (None, None))
        self.assertEqual(parse_invitation("Не жду тебя у себя дома", game_minute=sunday_15_30),
                         (None, None))

    def test_home_lot_time_can_be_followed_by_a_conversation_clause(self):
        minute = 17 * 60 + 52
        cases = (
            ("Здарова пес блохастый, жду тебя в 19 часов у себя на участке, биться будем", ("visit", 68)),
            ("Жду тебя на моём участке в 19 часов, есть разговор", ("visit", 68)),
            ("Жду тебя в 19 часов", ("visit", 68)),
            ("Жду тебя в 19 часов в кафе, есть разговор", (None, None)),
            ("Жду тебя в 19 часов у себя на участке, лучше в 20", (None, None)),
        )
        for message, expected in cases:
            with self.subTest(message=message):
                self.assertEqual(parse_invitation(message, game_minute=minute), expected)
        self.assertEqual(parse_invitation("Жду тебя в 19 часов у себя на участке, есть разговор",
                                          game_minute=20 * 60), ("visit", None))

    def test_explicit_invitation_in_conversation(self):
        self.assertEqual(parse_invitation("Приходи в гости сейчас!"), ("visit", 0))
        self.assertEqual(parse_invitation("Заходи ко мне, через час"), ("visit", 60))
        self.assertEqual(parse_invitation("Пойдём на свидание через два часа?"), ("date", 120))
        self.assertEqual(parse_invitation("Приходи через пять минут"), ("visit", 5))
        self.assertEqual(parse_invitation("Приходи завтра"), ("visit", None))
        self.assertEqual(parse_invitation("Не приходи через час"), (None, None))

    def test_calendar_time_uses_game_week(self):
        monday_08 = 1440 + 8 * 60
        self.assertEqual(parse_invitation("Пойдём на свидание вечером", game_minute=monday_08), ("date", 600))
        self.assertEqual(parse_invitation("в субботу вечером", "visit", monday_08), ("visit", 7800))
        self.assertEqual(parse_invitation("Приходи сегодня в 08:15", game_minute=monday_08), ("visit", 15))

    def test_timing_alone_requires_invitation_context(self):
        self.assertEqual(parse_invitation("Через два"), (None, None))
        self.assertEqual(parse_invitation("Через два", "visit"), ("visit", 120))
        self.assertEqual(parse_invitation("Через 25 часов", "date"), ("date", None))
        self.assertEqual(parse_invitation("Поговорим потом", "date"), (None, None))
