import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch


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
            self.assertEqual(settings.load_settings(), dict(settings.DEFAULTS))
            self.assertTrue(settings.save_setting("bubbles", False))
            self.assertTrue(settings.save_setting("autonomy", True))
            self.assertFalse(settings.save_setting("actions", "1"))
            self.assertEqual(settings.load_settings(), dict(settings.DEFAULTS, bubbles=False, autonomy=True))


    def test_appearance_is_saved_atomically_and_bad_values_leave_it_intact(self):
        source = Path(__file__).resolve().parents[1] / "mod" / "townwhisper_settings.py"
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "settings.json"
            commands = SimpleNamespace(Command=lambda *args, **kwargs: lambda handler: handler,
                                       CommandType=SimpleNamespace(Live=1))
            modules = {
                "services": SimpleNamespace(),
                "sims4": SimpleNamespace(commands=commands),
                "sims4.commands": commands,
                "townwhisper_branch": SimpleNamespace(local_data_path=lambda name: path),
                "townwhisper_native_speech": SimpleNamespace(show_game_options=lambda *_: True),
                "townwhisper_diagnostics": SimpleNamespace(log=lambda *_: None),
            }
            spec = importlib.util.spec_from_file_location("appearance_fixture", source)
            settings = importlib.util.module_from_spec(spec)
            with patch.dict(sys.modules, modules):
                spec.loader.exec_module(settings)
            self.assertTrue(settings.save_setting("bubbles", False))
            self.assertEqual(settings.get_appearance(), ("dusk", "standard", "paper"))
            self.assertTrue(settings.save_appearance("rain", "large", "contrast"))
            original = path.read_bytes()
            self.assertFalse(settings.save_appearance("sunrise", "giant", "paper"))
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(settings.get_appearance(), ("rain", "large", "contrast"))
            self.assertFalse(settings.get_setting("bubbles"))

            actor, zone = object(), object()
            settings.services = SimpleNamespace(active_sim_info=lambda: actor, current_zone=lambda: zone)
            settings._appearance_session = ("panel", actor, zone)
            send = Mock(return_value=True)
            dependencies = {
                "townwhisper_native_speech": SimpleNamespace(send_widget_frame=send),
                "townwhisper_speech_wire": SimpleNamespace(HUD_DIALOGUE_PREFIX="hud", encode_hud=lambda *v: v),
            }
            with patch.dict(sys.modules, dependencies):
                settings.appearance("oldxapplyxduskxstandardxnight")
                self.assertEqual(path.read_bytes(), original)
                send.assert_not_called()
                settings.appearance("panelxapplyxsunrisexcompactxnight")
                self.assertEqual(send.call_args.args[1], ("hud", "appearance_result", "panel", "ok",
                                                        "sunrise", "compact", "night"))
                settings.appearance("panelxclose")
                settings.appearance("panelxapplyxduskxstandardxnight")
                self.assertEqual(settings.get_appearance(), ("sunrise", "compact", "night"))
