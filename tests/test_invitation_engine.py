import importlib.util
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch


class InvitationEngineTests(unittest.TestCase):
    def setUp(self):
        self.alarms = SimpleNamespace(add_alarm_real_time=Mock(return_value=object()), cancel_alarm=Mock())
        self.services = SimpleNamespace(
            current_zone=Mock(return_value=SimpleNamespace(id=10)),
            get_instance_manager=Mock(), client_manager=Mock(), get_zone_situation_manager=Mock(),
        )
        self.guests = Mock()
        self.construct_guest = Mock()
        self.modules = {
            "alarms": self.alarms,
            "clock": SimpleNamespace(interval_in_real_seconds=lambda seconds: seconds),
            "services": self.services,
            "relationships.relationship_track": SimpleNamespace(RelationshipTrack=Mock()),
            "townwhisper_forms": SimpleNamespace(confirm=Mock(), service_request=Mock(), text_form=Mock()),
            "townwhisper_native_speech": SimpleNamespace(_trace=Mock()),
            "townwhisper_settings": SimpleNamespace(current=Mock(), get_setting=Mock()),
            "sims4.resources": SimpleNamespace(Types=SimpleNamespace(INTERACTION=1)),
            "situations.situation_guest_list": SimpleNamespace(
                SituationGuestInfo=SimpleNamespace(construct_from_purpose=self.construct_guest),
                SituationGuestList=Mock(return_value=self.guests),
                SituationInvitationPurpose=SimpleNamespace(INVITED=1),
            ),
        }
        context = patch.dict(sys.modules, self.modules)
        context.start()
        self.addCleanup(context.stop)
        source = Path(__file__).resolve().parents[1] / "mod" / "townwhisper_invitation_ui.py"
        spec = importlib.util.spec_from_file_location("invitation_fixture", source)
        self.game = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.game)
        age = SimpleNamespace(name="ADULT")
        self.actor = SimpleNamespace(sim_id=1, age=age, household=SimpleNamespace(id=7, home_zone_id=10),
                                     get_sim_instance=Mock())
        self.recipient = SimpleNamespace(sim_id=2, age=age, household=object(), is_dead=False,
                                         career_tracker=SimpleNamespace(currently_at_work=False),
                                         get_sim_instance=Mock(return_value=None))

    def test_native_adult_date_queues_only_the_allowlisted_portrait_action(self):
        sim = self.actor.get_sim_instance()
        affordance = self.services.get_instance_manager.return_value.get.return_value
        sim._relation_panel_affordances = (affordance,)
        candidate = SimpleNamespace(affordance=affordance, test_and_execute=Mock(return_value=True))
        affordance.potential_interactions.return_value = [candidate]
        client = self.services.client_manager.return_value.get_client_by_household_id.return_value
        self.assertTrue(self.game.start_native_date(self.actor, self.recipient, "current_lot"))
        self.services.get_instance_manager.return_value.get.assert_called_once_with(0x1CF9B)
        client.create_interaction_context.assert_called_once_with(sim, target_sim_id=2)
        context = client.create_interaction_context.return_value
        affordance.potential_interactions.assert_called_once_with(sim, context, picked_item_ids={2})
        candidate.test_and_execute.assert_called_once_with(context)
        self.recipient.age = SimpleNamespace(name="TEEN")
        self.assertFalse(self.game.start_native_date(self.actor, self.recipient, "current_lot"))
        candidate.test_and_execute.assert_called_once()

    def test_home_visit_reports_success_only_after_guest_is_on_lot(self):
        manager = self.services.get_zone_situation_manager.return_value
        manager.create_situation.return_value = 19
        complete = Mock()
        self.assertTrue(self.game.observe_home_visit(self.actor, self.recipient, lambda: True, complete))
        manager.create_situation.assert_called_once_with(
            manager.DEFAULT_VISIT_SITUATION, guest_list=self.guests, user_facing=False)
        self.construct_guest.assert_called_once_with(2, manager.DEFAULT_VISIT_SITUATION.default_job.return_value, 1)
        watch = self.alarms.add_alarm_real_time.call_args.args[2]
        watch("alarm")
        complete.assert_not_called()
        self.recipient.get_sim_instance.return_value = SimpleNamespace(is_on_active_lot=lambda: True)
        watch("alarm")
        complete.assert_called_once_with("arrived")
