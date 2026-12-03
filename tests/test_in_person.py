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
        self.chat = SimpleNamespace(guid64=13998)
        self.met = object()
        self.enqueued = SimpleNamespace(affordance=self.chat, social_group=None)
        self.mixer = SimpleNamespace(potential_interactions=Mock(side_effect=lambda *args: iter((self.aop,))))
        self.aop = SimpleNamespace(test_and_execute=Mock(return_value=SimpleNamespace(interaction=self.enqueued)))
        self.timer = Mock()
        self.alarms = SimpleNamespace(add_alarm_real_time=Mock(return_value=self.timer), cancel_alarm=Mock())
        self.context = Mock()
        self.context.SOURCE_PIE_MENU = object()
        self.context.SOURCE_SCRIPT = object()
        modules = {
            "alarms": self.alarms,
            "clock": SimpleNamespace(interval_in_real_seconds=lambda seconds: seconds),
            "services": SimpleNamespace(get_instance_manager=lambda kind: {13998: self.chat,
                                                                               26177: self.mixer, 15803: self.met}),
            "interactions.context": SimpleNamespace(InteractionContext=self.context, QueueInsertStrategy=SimpleNamespace(NEXT=1)),
            "interactions.priority": SimpleNamespace(Priority=SimpleNamespace(High=1, Critical=2)),
            "sims4.resources": SimpleNamespace(Types=SimpleNamespace(INTERACTION=1, RELATIONSHIP_BIT=2)),
            "townwhisper_diagnostics": SimpleNamespace(log=Mock()),
        }
        with patch.dict(sys.modules, modules):
            spec.loader.exec_module(self.module)

    def start_route(self, known, already_talking=False, nearby=False):
        tracker = SimpleNamespace(has_bit=Mock(return_value=known))
        actor = SimpleNamespace(position=SimpleNamespace(x=0, y=0, z=0), queue=[self.enqueued],
                                get_groups_for_sim_gen=lambda: (),
                                sim_info=SimpleNamespace(sim_id=7), running_interactions_with_target_gen=Mock(return_value=()),
                                push_super_affordance=Mock(return_value=SimpleNamespace(interaction=self.enqueued)))
        recipient = SimpleNamespace(position=SimpleNamespace(x=9, y=0, z=0), queue=[],
                                    sim_info=SimpleNamespace(sim_id=8))
        arrived = Mock()
        actor_info = SimpleNamespace(sim_id=7, relationship_tracker=tracker, get_sim_instance=lambda: actor)
        if nearby or already_talking:
            recipient.position.x = 2
        if already_talking:
            self.enqueued.social_group = object()
            actor.running_interactions_with_target_gen.return_value = (self.enqueued,)
        self.module.queue_approach = Mock(return_value=True)
        self.module.start_conversation(actor_info, SimpleNamespace(sim_id=8, get_sim_instance=lambda: recipient),
                                       lambda: True, arrived, Mock())
        if already_talking or nearby:
            return actor, arrived
        if known:
            self.module.queue_approach.assert_called_once_with(actor, recipient)
            actor.push_super_affordance.assert_not_called()
        else:
            self.context.assert_called_once_with(actor, self.context.SOURCE_SCRIPT, 1, insert_strategy=1,
                                                 cancel_if_incompatible_in_queue=False)
            actor.push_super_affordance.assert_called_once_with(self.chat, recipient, self.context.return_value)
        self.mixer.potential_interactions.assert_not_called()
        return actor, recipient, arrived, tracker, self.alarms.add_alarm_real_time.call_args.args[2]

    def test_existing_social_group_continues_immediately_without_new_queue_or_route_alarm(self):
        actor, arrived = self.start_route(known=True, already_talking=True)
        arrived.assert_called_once_with()
        actor.push_super_affordance.assert_not_called()
        self.alarms.add_alarm_real_time.assert_not_called()

    def test_existing_group_still_waits_for_an_unmet_sim(self):
        actor, arrived = self.start_route(known=False, already_talking=True)
        arrived.assert_not_called()
        actor.push_super_affordance.assert_not_called()
        self.alarms.add_alarm_real_time.assert_called_once()

    def test_waits_for_a_neutral_approach_without_requiring_a_social_group(self):
        actor, recipient, arrived, _, tick = self.start_route(known=True)
        tick(self.timer)
        arrived.assert_not_called()
        recipient.position.x = 2
        tick(self.timer)
        arrived.assert_called_once_with()
        self.alarms.cancel_alarm.assert_called_once_with(self.timer)

    def test_known_nearby_sim_needs_no_placeholder_social(self):
        actor, arrived = self.start_route(known=True, nearby=True)
        arrived.assert_called_once_with()
        actor.push_super_affordance.assert_not_called()
        self.module.queue_approach.assert_not_called()

    def test_introduction_waits_for_the_game_relationship_bit(self):
        actor, recipient, arrived, tracker, tick = self.start_route(known=False)
        recipient.position.x = 2
        active = SimpleNamespace(affordance=self.chat, social_group=None)
        actor.running_interactions_with_target_gen.return_value = (active,)
        tick(self.timer)
        self.mixer.potential_interactions.assert_not_called()
        arrived.assert_not_called()
        active.social_group = object()
        tick(self.timer)
        self.mixer.potential_interactions.assert_called_once_with(recipient, self.chat, active)
        self.aop.test_and_execute.assert_called_once_with(self.context.return_value)
        tick(self.timer)
        self.aop.test_and_execute.assert_called_once()
        arrived.assert_not_called()
        tracker.has_bit.return_value = True
        tick(self.timer)
        arrived.assert_called_once_with()

    def test_conversation_window_reschedules_only_nearby_uncommitted_sims(self):
        actor = SimpleNamespace(position=SimpleNamespace(x=0, y=0, z=0), queue=[],
                                autonomy_component=SimpleNamespace(set_last_autonomous_action_time=Mock()))
        recipient = SimpleNamespace(position=SimpleNamespace(x=2, y=0, z=0), queue=[],
                                    autonomy_component=SimpleNamespace(set_last_autonomous_action_time=Mock()))
        actor_info = SimpleNamespace(get_sim_instance=lambda: actor)
        recipient_info = SimpleNamespace(get_sim_instance=lambda: recipient)
        self.assertIsNone(self.module.reserve_conversation_floor(actor_info, recipient_info))
        for sim in (actor, recipient):
            sim.autonomy_component.set_last_autonomous_action_time.assert_called_once_with(to_reschedule_autonomy=True)
            sim.autonomy_component.set_last_autonomous_action_time.reset_mock()

        actor.queue.append(SimpleNamespace(affordance=SimpleNamespace(guid64=9111),
                                           context=SimpleNamespace(source=self.context.SOURCE_PIE_MENU)))
        self.assertEqual(self.module.reserve_conversation_floor(actor_info, recipient_info), "player_action")
        actor.queue.clear()
        recipient.queue.append(SimpleNamespace(affordance=SimpleNamespace(guid64=24236)))
        self.assertEqual(self.module.reserve_conversation_floor(actor_info, recipient_info), "leaving")
        for sim in (actor, recipient):
            sim.autonomy_component.set_last_autonomous_action_time.assert_not_called()
        recipient.queue[0] = SimpleNamespace(affordance=SimpleNamespace(guid64=9112), priority=2)
        self.assertEqual(self.module.reserve_conversation_floor(actor_info, recipient_info), "critical_action")

    def test_nearby_sims_on_different_floors_are_not_in_talking_distance(self):
        a = SimpleNamespace(position=SimpleNamespace(x=0, y=0, z=0))
        b = SimpleNamespace(position=SimpleNamespace(x=0, y=3, z=0))
        self.assertFalse(self.module.within_talking_distance(a, b))

    def test_existing_social_group_excludes_nearer_bystanders(self):
        def sim(sim_id, x):
            return SimpleNamespace(sim_info=SimpleNamespace(sim_id=sim_id, is_human=True),
                                   position=SimpleNamespace(x=x, y=0, z=0))

        actor, primary, member, bystander = (sim(1, 0), sim(2, 1), sim(3, 2), sim(4, .5))
        actor.get_groups_for_sim_gen = lambda: iter(([actor, primary, member], [actor, bystander]))
        self.assertEqual(self.module.nearby_speakers(actor, primary, [bystander, member]),
                         [primary.sim_info, member.sim_info])
