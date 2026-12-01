import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


class PlayableSettingsTests(unittest.TestCase):
    def test_preferences_persist_and_invalid_updates_do_not_change_them(self):
        source = Path(__file__).resolve().parents[1] / "mod" / "townwhisper_settings.py"
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "settings.json"
            commands = SimpleNamespace(
                Command=lambda *args, **kwargs: lambda handler: handler,
                CommandType=SimpleNamespace(Live=1),
            )
            modules = {
                "services": SimpleNamespace(),
                "sims4": SimpleNamespace(commands=commands),
                "sims4.commands": commands,
                "townwhisper_branch": SimpleNamespace(local_data_path=lambda name: path),
                "townwhisper_native_speech": SimpleNamespace(show_game_options=lambda *_: True),
            }
            spec = importlib.util.spec_from_file_location("settings_fixture", source)
            settings = importlib.util.module_from_spec(spec)
            with patch.dict(sys.modules, modules):
                spec.loader.exec_module(settings)
            self.assertEqual(settings.load_settings(), {"bubbles": True, "autonomy": False, "actions": False})
            self.assertTrue(settings.save_setting("bubbles", False))
            self.assertTrue(settings.save_setting("autonomy", True))
            self.assertFalse(settings.save_setting("actions", "1"))
            self.assertEqual(settings.load_settings(), {"bubbles": False, "autonomy": True, "actions": False})
