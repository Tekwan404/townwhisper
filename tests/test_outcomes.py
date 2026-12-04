import importlib.util
import io
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4
from xml.etree import ElementTree

from mod import townwhisper_ids
from tools.build_menu_package import BUFF_TYPE, build
from tools.build_widget_package import read_resources


class OutcomeTests(unittest.TestCase):
    def test_temporary_moodlets_are_in_menu_package(self):
        keys = {(BUFF_TYPE, 0, tuning_id) for tuning_id, _ in townwhisper_ids.MOODLETS.values()}
        resources = read_resources(io.BytesIO(build()), keys)
        self.assertEqual(resources.keys(), keys)
        for (_, _, tuning_id), data in resources.items():
            tuning = ElementTree.fromstring(data)
            self.assertEqual(int(tuning.get("s")), tuning_id)
            self.assertEqual(tuning.findtext(".//T[@n='max_duration']"), "45")
            self.assertEqual(tuning.findtext(".//T[@n='mood_weight']"), "1")

    def test_applies_once_and_does_not_create_romance(self):
        source = Path(__file__).resolve().parents[1] / "mod" / "townwhisper_outcome.py"
        spec = importlib.util.spec_from_file_location("outcome_fixture", source)
        outcome = importlib.util.module_from_spec(spec)
        track = Mock()
        track.get_relationship_score.return_value = 0
        moodlet = object()
        modules = {
            "townwhisper_ids": townwhisper_ids,
            "services": SimpleNamespace(get_instance_manager=lambda _: {townwhisper_ids.MOODLETS["joy"][0]: moodlet}),
            "relationships.relationship_track": SimpleNamespace(
                RelationshipTrack=SimpleNamespace(FRIENDSHIP_TRACK="friendship", ROMANCE_TRACK="romance")
            ),
            "sims4.resources": SimpleNamespace(Types=SimpleNamespace(BUFF="buff")),
            "townwhisper_in_person": SimpleNamespace(try_speech_action=Mock(return_value=False)),
            "townwhisper_diagnostics": SimpleNamespace(log=Mock()),
        }
        adult = SimpleNamespace(name="ADULT")
        actor = SimpleNamespace(sim_id=12, age=adult, get_sim_instance=Mock())
        recipient = SimpleNamespace(sim_id=17, age=adult, relationship_tracker=track, Buffs=Mock(), get_sim_instance=Mock())
        turn = {"operation_id": str(uuid4()), "friendship_delta": 2, "romance_delta": 2, "emotion": "joy"}
        with tempfile.TemporaryDirectory() as temp:
            modules["townwhisper_branch"] = SimpleNamespace(local_data_path=lambda name: Path(temp) / name)
            with patch.dict(sys.modules, modules):
                spec.loader.exec_module(outcome)
                outcome.apply_outcome(actor, recipient, turn)
                outcome.apply_outcome(actor, recipient, turn)
                rejected = dict(turn, operation_id=str(uuid4()), action="hug")
                self.assertEqual(outcome.apply_outcome(actor, recipient, rejected, actions=True), "rejected")
                self.assertIsNone(outcome.apply_outcome(actor, recipient, rejected, weighted=True, actions=True))
                modules["townwhisper_in_person"].try_speech_action.assert_called_once()
                accepted = dict(rejected, operation_id=str(uuid4()), friendship_delta=0, emotion="neutral")
                modules["townwhisper_in_person"].try_speech_action.return_value = True
                self.assertEqual(outcome.apply_outcome(actor, recipient, accepted, actions=True), "queued")
        track.add_relationship_score.assert_called_once_with(12, 2, track="friendship")
        recipient.Buffs.add_buff_from_op.assert_called_once_with(moodlet, buff_reason=None, buff_source=None)

    def test_phone_relationship_changes_the_game_track_once_without_mood_or_new_romance(self):
        from mod import townwhisper_outcome as outcome

        scores = {"friendship": 27, "romance": 0}
        tracker = Mock()
        tracker.get_relationship_score.side_effect = lambda _, track: scores[track]

        def add_score(_, delta, track):
            scores[track] += delta

        tracker.add_relationship_score.side_effect = add_score
        adult = SimpleNamespace(name="ADULT")
        actor = SimpleNamespace(sim_id=12, age=adult)
        recipient = SimpleNamespace(sim_id=17, age=adult, relationship_tracker=tracker)
        modules = {
            "services": SimpleNamespace(game_clock_service=lambda: SimpleNamespace(
                now=lambda: SimpleNamespace(absolute_days=lambda: 4))),
            "relationships.relationship_track": SimpleNamespace(RelationshipTrack=SimpleNamespace(
                FRIENDSHIP_TRACK="friendship", ROMANCE_TRACK="romance")),
            "sims4.resources": SimpleNamespace(Types=SimpleNamespace(BUFF="buff")),
            "townwhisper_weight": __import__("mod.townwhisper_weight", fromlist=["reserve_effect"]),
        }
        turn = {"operation_id": str(uuid4()), "friendship_delta": 2, "romance_delta": 2,
                "emotion": "flirt", "importance": 3}
        with tempfile.TemporaryDirectory() as temp, patch.dict(sys.modules, modules):
            with patch.object(outcome, "local_data_path", side_effect=lambda name: Path(temp) / name):
                self.assertEqual(outcome.apply_phone_relationship(actor, recipient, turn, "branch"), (2, 0))
                self.assertIsNone(outcome.apply_phone_relationship(actor, recipient, turn, "branch"))
                self.assertEqual(scores, {"friendship": 29, "romance": 0})
                tracker.add_relationship_score.assert_called_once_with(12, 2, track="friendship")

    def test_weight_decreases_and_shares_absolute_budget_across_pair_directions(self):
        from mod.townwhisper_weight import reserve_effect

        def reserve(day, pair, operation):
            return reserve_effect(path, "branch", day, pair, operation, 2, -2, 3, "joy")

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "weights.json"
            operation = str(uuid4())
            self.assertEqual(reserve(1, (12, 17), operation), [6, -5])
            self.assertIsNone(reserve(1, (17, 12), operation))
            self.assertEqual(reserve(1, (17, 12), str(uuid4())), [1, 0])
            self.assertEqual(reserve(1, (12, 17), str(uuid4())), [0, 0])
            self.assertEqual(reserve(2, (12, 17), str(uuid4())), [6, -5])
