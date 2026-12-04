import importlib.util
import sys
import unittest
import weakref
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
            "townwhisper_diagnostics": SimpleNamespace(log=Mock()),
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
        self.game.observe_home_visit(self.actor, self.recipient, lambda: True, complete)
        manager.create_situation.assert_called_once_with(
            manager.DEFAULT_VISIT_SITUATION, guest_list=self.guests, user_facing=False)
        self.construct_guest.assert_called_once_with(2, manager.DEFAULT_VISIT_SITUATION.default_job.return_value, 1)
        watch = self.alarms.add_alarm_real_time.call_args.args[2]
        watch("alarm")
        complete.assert_not_called()
        self.recipient.get_sim_instance.return_value = SimpleNamespace(is_on_active_lot=lambda: True)
        watch("alarm")
        complete.assert_called_once_with("arrived")

    def test_guest_already_on_lot_needs_no_new_situation(self):
        self.recipient.get_sim_instance.return_value = SimpleNamespace(is_on_active_lot=lambda: True)
        complete = Mock()
        self.game.observe_home_visit(self.actor, self.recipient, lambda: True, complete)
        complete.assert_called_once_with("arrived")
        self.services.get_zone_situation_manager.assert_not_called()

    def test_visit_keeps_game_alarm_alive_until_arrival(self):
        class AlarmHandle:
            pass

        def weak_alarm(owner, interval, callback, **options):
            handle = AlarmHandle()
            self.alarm_ref, self.watch = weakref.ref(handle), callback
            return handle

        self.alarms.add_alarm_real_time.side_effect = weak_alarm
        self.services.get_zone_situation_manager.return_value.create_situation.return_value = 19
        complete = Mock()
        self.game.observe_home_visit(self.actor, self.recipient, lambda: True, complete)
        handle = self.alarm_ref()
        self.assertIsNotNone(handle)
        self.recipient.get_sim_instance.return_value = SimpleNamespace(is_on_active_lot=lambda: True)
        self.watch(handle)
        self.alarms.cancel_alarm.assert_called_once_with(handle)
        complete.assert_called_once_with("arrived")

    def test_structured_visit_confirms_queue_arrival_and_outcome_separately(self):
        manager = self.services.get_zone_situation_manager.return_value
        manager.create_situation.return_value = 19
        stage, complete = Mock(), Mock()
        self.game.observe_home_visit(self.actor, self.recipient, lambda: True, complete, on_stage=stage)
        stage.assert_called_once_with("game_queued")
        watch = self.alarms.add_alarm_real_time.call_args.args[2]
        self.recipient.get_sim_instance.return_value = SimpleNamespace(is_on_active_lot=lambda: True)
        watch("alarm")
        self.assertEqual(stage.call_args.args, ("started",))
        complete.assert_not_called()
        watch("alarm")
        complete.assert_called_once_with("arrived")

    def test_date_end_must_match_the_observed_native_situation(self):
        events = SimpleNamespace(SituationStarted=1, SituationEnded=2)
        with patch.dict(sys.modules, {"event_testing.test_events": SimpleNamespace(TestEvent=events)}):
            stage, complete = Mock(), Mock()
            watch = self.game.DateObservation(self.actor, self.recipient, "branch", stage, complete)
        self.game.current_branch = lambda _: "branch"
        guests = SimpleNamespace(host_sim_id=1, get_invited_sim_ids=lambda: {2})
        situation = SimpleNamespace(id=12, guid64=16193, guest_list=guests)
        resolver = SimpleNamespace(get_resolved_arg=lambda _: situation)
        watch.handle_event(self.actor, events.SituationEnded, resolver)
        complete.assert_not_called()
        watch.handle_event(self.actor, events.SituationStarted, resolver)
        stage.assert_called_once_with("started")
        situation.id = 13
        watch.handle_event(self.actor, events.SituationEnded, resolver)
        complete.assert_not_called()
        situation.id = 12
        watch.handle_event(self.actor, events.SituationEnded, resolver)
        complete.assert_called_once_with("date_ended", True)

    def test_guest_busy_has_a_specific_outcome_without_a_situation(self):
        self.recipient.career_tracker.currently_at_work = True
        complete = Mock()
        self.game.observe_home_visit(self.actor, self.recipient, lambda: True, complete)
        complete.assert_called_once_with("visit_unavailable", "guest_busy")
        self.services.get_zone_situation_manager.assert_not_called()

    def test_alarm_failure_cancels_the_situation_before_reporting_rejection(self):
        manager = self.services.get_zone_situation_manager.return_value
        manager.create_situation.return_value = 19
        self.alarms.add_alarm_real_time.side_effect = RuntimeError("alarm unavailable")
        complete = Mock()
        self.game.observe_home_visit(self.actor, self.recipient, lambda: True, complete)
        manager.destroy_situation_by_id.assert_called_once_with(19)
        complete.assert_called_once_with("visit_unavailable", "game_rejected")

    def test_visit_receipt_survives_sim_selection_change_and_retries_only_the_receipt(self):
        source = Path(__file__).resolve().parents[1] / "mod" / "townwhisper_promise_ui.py"
        spec = importlib.util.spec_from_file_location("promise_fixture", source)
        scheduler = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(scheduler)
        scheduler.game_minute = lambda: 240
        scheduler.current_branch = lambda services: "branch"
        scheduler._alarm, scheduler._zone = object(), self.services.current_zone()
        self.services.active_sim_info = Mock(return_value=self.actor)
        self.services.sim_info_manager = lambda: {2: self.recipient}
        request = self.modules["townwhisper_forms"].service_request
        observe, refresh = Mock(), Mock()
        modules = {
            "phase0_dialogue": SimpleNamespace(read_local_token=lambda: "local", valid_token=lambda token: True,
                                              show_native_notice=Mock(), sim_name=lambda sim: str(sim.sim_id)),
            "townwhisper_invitation_ui": SimpleNamespace(observe_home_visit=observe),
            "townwhisper_thread": SimpleNamespace(refresh_delivery=refresh),
        }
        with patch.dict(sys.modules, modules):
            scheduler.poll_due(scheduler._alarm)
            claim = request.call_args.args
            claim[5]({"promise": {"operation_id": "operation-a", "kind": "visit", "place": "home", "sim_id": "2"}})
            self.services.active_sim_info.return_value = object()
            self.assertTrue(observe.call_args.args[2]())
            observe.call_args.args[3]("arrived")
            receipt = request.call_args.args
            self.assertEqual(receipt[1], "/v1/promises/receipt")
            receipt[5](None)
            self.assertEqual(request.call_args.args[2], receipt[2])
            request.call_args.args[5]({"status": "fulfilled"})
        self.assertIsNone(scheduler._pending)
        observe.assert_called_once()
        refresh.assert_not_called()
