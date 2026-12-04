import importlib.util
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from mod import townwhisper_speech_wire


class HudFallbackTests(unittest.TestCase):
    def test_acknowledgement_unblocks_queue_and_timeout_uses_fallback_once(self):
        source = Path(__file__).resolve().parents[1] / "mod" / "townwhisper_native_speech.py"
        spec = importlib.util.spec_from_file_location("hud_fixture", source)
        hud = importlib.util.module_from_spec(spec)
        events = []
        schedules = []

        def schedule(owner, interval, callback, **options):
            schedules.append(callback)
            return callback

        commands = SimpleNamespace(Command=lambda *args, **kwargs: lambda handler: handler,
                                   CommandType=SimpleNamespace(Live=1))
        trace_path = Mock(return_value=None)
        mocks = {
            "alarms": SimpleNamespace(add_alarm_real_time=schedule, cancel_alarm=Mock()),
            "clock": SimpleNamespace(interval_in_real_seconds=lambda seconds: seconds),
            "sims4": SimpleNamespace(commands=commands),
            "sims4.commands": commands,
            "distributor.ops": SimpleNamespace(SendUIMessage=lambda message: message),
            "distributor.system": SimpleNamespace(Distributor=SimpleNamespace(instance=lambda: SimpleNamespace(
                add_op_with_no_owner=events.append,
            ))),
            "zone": SimpleNamespace(Zone=type("Zone", (), {"on_teardown": Mock()})),
            "townwhisper_branch": SimpleNamespace(local_data_path=trace_path),
            "townwhisper_diagnostics": SimpleNamespace(log=Mock()),
            "townwhisper_slice": SimpleNamespace(dev_enabled=lambda: False),
            "townwhisper_speech_wire": townwhisper_speech_wire,
        }
        with patch.dict(sys.modules, mocks):
            spec.loader.exec_module(hud)
        hud.widget_status("hud-dialogue-ready")
        trace_path.assert_not_called()
        first, second = Mock(), Mock()
        self.assertTrue(hud.show_game_composer("actor", "first", "Мира", lambda: True, first))
        self.assertTrue(hud.show_game_options("actor", "second", {
            "bubbles": True, "autonomy": False, "actions": False,
        }, lambda: True, second))
        self.assertEqual(len(schedules), 1)
        schedules[0](schedules[0])
        self.assertEqual(len(schedules), 2)
        hud.widget_status("hud-composer-received")
        first.assert_not_called()
        self.assertEqual(len(schedules), 3)
        schedules[2](schedules[2])
        schedules[3](schedules[3])
        second.assert_called_once_with()
        self.assertEqual(events.count(townwhisper_speech_wire.HUD_DIALOGUE_PREFIX + "End"), 2)

        appeared = Mock()
        self.assertTrue(hud.show_anchored_speech("actor", SimpleNamespace(id=1), "Мира", "Ответ", "neutral",
                                                lambda: True, on_presented=appeared))
        ticket, = hud._presentation_callbacks
        appeared.assert_not_called()
        hud.speech_presented(ticket)
        hud.speech_presented(ticket)
        appeared.assert_called_once_with()
