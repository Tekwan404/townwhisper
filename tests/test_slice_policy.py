import os
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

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

    def test_diagnostic_journal_is_only_recorded_in_dev(self):
        source = Path(__file__).resolve().parents[1] / "mod" / "townwhisper_diagnostics.py"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "Townwhisper.log"
            modules = {
                "townwhisper_branch": SimpleNamespace(local_data_path=lambda _: path),
                "townwhisper_slice": SimpleNamespace(dev_enabled=dev_enabled),
            }
            with patch.dict(sys.modules, modules), patch.dict(os.environ, {"TOWNWHISPER_DEV": "0"}):
                journal = runpy.run_path(str(source))
                journal["log"]("STATUS_OPEN", "Проверка связи")
                self.assertFalse(path.exists())
                self.assertEqual(journal["recent"](), [])
                os.environ["TOWNWHISPER_DEV"] = "1"
                journal["log"]("HEALTH_OK", "Сервер доступен")
                self.assertIn("HEALTH_OK", path.read_text(encoding="utf-8"))
                self.assertIn("HEALTH_OK", journal["recent"]()[0])

    def test_player_notice_drops_diagnostic_suffix(self):
        self.assertEqual(player_text('Нет связи [NET-02].'), 'Нет связи.')
        self.assertEqual(player_text('Переписка'), 'Переписка')
