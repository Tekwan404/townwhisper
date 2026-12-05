import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from mod.townwhisper_director_rules import InitiativeBudget, greeting


class AutonomyTests(unittest.TestCase):
    def test_cooldown_shared_by_contacts_and_quota(self):
        budget = InitiativeBudget(cooldown=30, limit=2)
        self.assertTrue(budget.allow(300, "11"))
        self.assertFalse(budget.allow(305, "20"))
        self.assertTrue(budget.allow(330, "20"))
        self.assertFalse(budget.allow(360, "11"))
        self.assertFalse(budget.allow(370, "31"))

    def test_negative_relationship_does_not_initiate(self):
        self.assertIsNone(greeting("Алекс", -15, 0))
        self.assertIn("Алекс", greeting("Алекс", 25, 0))
        self.assertNotEqual(greeting("Алекс", 25, 0), greeting("Алекс", 25, 45))

    def test_completed_social_interaction_proposes_one_reply_for_the_active_sim(self):
        class FakeZone:
            def on_loading_screen_animation_finished(self):
                return "loaded"

        class FakeSim:
            def __init__(self, sim_info):
                self.sim_info = sim_info
                self.sim_id = sim_info.sim_id

        active = SimpleNamespace(sim_id=10, full_name="Алекс")
        contact = SimpleNamespace(sim_id=20, is_human=True, relationship_tracker=Mock())
        contact.relationship_tracker.get_relationship_score.side_effect = lambda *_, **kw: 55 if kw["track"] == 1 else 0
        manager = Mock()
        services = SimpleNamespace(active_sim_info=lambda: active, get_event_manager=lambda: manager)
        game_modules = {
            "services": services,
            "distributor.shared_messages": SimpleNamespace(IconInfoData=Mock()),
            "event_testing.test_events": SimpleNamespace(TestEvent=SimpleNamespace(InteractionComplete=123)),
            "relationships.relationship_track": SimpleNamespace(
                RelationshipTrack=SimpleNamespace(FRIENDSHIP_TRACK=1, ROMANCE_TRACK=2)
            ),
            "sims.sim": SimpleNamespace(Sim=FakeSim),
            "ui.ui_dialog": SimpleNamespace(ButtonType=Mock(), UiDialogOkCancel=Mock(), UiDialogResponse=Mock()),
            "ui.ui_dialog_notification": SimpleNamespace(UiDialogNotification=Mock()),
            "zone": SimpleNamespace(Zone=FakeZone),
            "phase0_dialogue": SimpleNamespace(
                localized=Mock(), open_pie_chat=Mock(), show_reply=Mock(), sim_name=lambda sim: sim.full_name
            ),
            "townwhisper_branch": SimpleNamespace(local_data_path=Mock()),
            "townwhisper_native_speech": SimpleNamespace(_trace=Mock()),
            "townwhisper_settings": SimpleNamespace(get_setting=lambda key: 3 if key == "autonomy_limit" else False),
            "townwhisper_director_rules": sys.modules[InitiativeBudget.__module__],
        }
        source = Path(__file__).resolve().parents[1] / "mod" / "townwhisper_director.py"
        spec = importlib.util.spec_from_file_location("townwhisper_director", source)
        module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, game_modules):
            spec.loader.exec_module(module)
            self.assertEqual(FakeZone().on_loading_screen_animation_finished(), "loaded")
            manager.register_single_event.assert_called_once_with(module.director, 123)
            interaction = SimpleNamespace(sim=FakeSim(active), target=FakeSim(contact), is_social=True)
            resolver = SimpleNamespace(get_resolved_arg=lambda name: interaction)
            with patch.object(module, "enabled", return_value=True), patch.object(module.director, "notify") as notify:
                module.director.handle_event(active, 123, resolver)
                module.director.handle_event(active, 123, resolver)
                notify.assert_called_once()
                self.assertEqual(notify.call_args.args[:2], (active, contact))

    def test_context_changes_require_proximity_and_use_game_time(self):
        from mod.townwhisper_director_rules import ContactObservations

        observations = ContactObservations()

        def tick(minute, *contacts):
            result = observations.sample(minute, contacts)
            return [result] if result else []

        self.assertEqual(tick(420, (1, (20, 0), "happy")), [])
        self.assertEqual(tick(425, (1, (25, 0), "happy")), [(1, "relationship_shift")])
        self.assertEqual(tick(430, (1, (25, 0), "sad")), [(1, "mood_change")])
        self.assertEqual(tick(450, (1, (25, 0), "sad")), [(1, "long_proximity")])
        self.assertEqual(tick(455, (1, (25, 0), "sad")), [])
        self.assertEqual(tick(1860, (1, (25, 0), "sad")), [(1, "new_day")])
        self.assertEqual(tick(1865), [])
        self.assertEqual(tick(1870, (1, (25, 0), "happy")), [])
