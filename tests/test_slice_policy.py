import unittest

from mod.townwhisper_slice import adult_pair, dev_enabled, player_text


class SlicePolicyTests(unittest.TestCase):
    def test_age_policy_requires_two_recognized_adults(self):
        for age in (None, '', 'TEEN', 'CHILD', 'UNKNOWN'):
            self.assertFalse(adult_pair(age, 'ADULT'))
            self.assertFalse(adult_pair('ELDER', age))
        self.assertTrue(adult_pair('YOUNGADULT', 'ELDER'))

    def test_development_is_explicit(self):
        self.assertFalse(dev_enabled({}))
        self.assertFalse(dev_enabled({'TOWNWHISPER_DEV': '0'}))
        self.assertTrue(dev_enabled({'TOWNWHISPER_DEV': '1'}))

    def test_player_notice_drops_diagnostic_suffix(self):
        self.assertEqual(player_text('Нет связи [NET-02].'), 'Нет связи.')
        self.assertEqual(player_text('Переписка'), 'Переписка')
