import importlib.util
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch


class InPersonTests(unittest.TestCase):
    def setUp(self):
        source = Path(__file__).resolve().parents[1] / "mod" / "townwhisper_in_person.py"
        spec = importlib.util.spec_from_file_location("in_person_test", source)
        self.module = importlib.util.module_from_spec(spec)
        self.chat = object()
        self.timer = Mock()
        self.alarms = SimpleNamespace(add_alarm_real_time=Mock(return_value=self.timer), cancel_alarm=Mock())
        self.context = Mock()
        self.context.SOURCE_SCRIPT = object()
        modules = {
            "alarms": self.alarms,
            "clock": SimpleNamespace(interval_in_real_seconds=lambda seconds: seconds),
            "services": SimpleNamespace(get_instance_manager=lambda kind: {13998: self.chat}),
            "interactions.context": SimpleNamespace(InteractionContext=self.context),
            "interactions.priority": SimpleNamespace(Priority=SimpleNamespace(High=1)),
            "sims4.resources": SimpleNamespace(Types=SimpleNamespace(INTERACTION=1)),
        }
        with patch.dict(sys.modules, modules):
            spec.loader.exec_module(self.module)

    def test_waits_until_npc_is_near_and_running_the_pair_chat(self):
        actor = SimpleNamespace(position=SimpleNamespace(x=0, y=0, z=0))
        recipient = SimpleNamespace(
            position=SimpleNamespace(x=9, y=0, z=0),
            push_super_affordance=Mock(return_value=True),
            running_interactions_with_target_gen=Mock(return_value=()),
        )
        arrived = Mock()
        self.module.start_conversation(SimpleNamespace(get_sim_instance=lambda: actor),
                                       SimpleNamespace(get_sim_instance=lambda: recipient),
                                       lambda: True, arrived, Mock())
        recipient.push_super_affordance.assert_called_once_with(self.chat, actor, self.context.return_value)
        tick = self.alarms.add_alarm_real_time.call_args.args[2]
        tick(self.timer)
        recipient.running_interactions_with_target_gen.return_value = (
            SimpleNamespace(affordance=self.chat, social_group=object()),
        )
        tick(self.timer)
        arrived.assert_not_called()
        recipient.position.x = 2
        tick(self.timer)
        arrived.assert_called_once_with()
        self.alarms.cancel_alarm.assert_called_once_with(self.timer)

    def test_nearby_sims_on_different_floors_are_not_in_talking_distance(self):
        a = SimpleNamespace(position=SimpleNamespace(x=0, y=0, z=0))
        b = SimpleNamespace(position=SimpleNamespace(x=0, y=3, z=0))
        self.assertFalse(self.module.within_talking_distance(a, b))
