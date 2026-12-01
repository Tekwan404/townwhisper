import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from mod.phase0_context import collect_context


class GameContextTests(unittest.TestCase):
    def test_reads_recipient_profile_and_tracks_toward_actor(self):
        actor = SimpleNamespace(sim_id=101, full_name="Алекс")
        creative = type("trait_Creative", (), {})
        recipient = SimpleNamespace(
            sim_id=202,
            full_name="Мира",
            age=SimpleNamespace(name="YOUNGADULT"),
            get_mood=lambda: type("Mood_Angry", (), {}),
            trait_tracker=SimpleNamespace(
                personality_traits=(creative,),
                equipped_traits=(creative, type("trait_QuickLearner", (), {})),
            ),
            relationship_tracker=Mock(),
        )
        recipient.relationship_tracker.get_relationship_score.side_effect = [68, -12]
        recipient.relationship_tracker.get_all_bits.return_value = (type("GoodFriends", (), {}),)
        self.assertEqual(collect_context(actor, recipient, "friendship", "romance"), {
            "actor_name": "Алекс",
            "recipient_name": "Мира",
            "personality_traits": ["Creative"],
            "equipped_traits": ["Creative", "QuickLearner"],
            "age": "YOUNGADULT",
            "mood": "Angry",
            "relationship": {"friendship": 68.0, "romance": -12.0, "bits": ["GoodFriends"]},
        })
        recipient.relationship_tracker.get_relationship_score.assert_any_call(101, track="friendship")
        recipient.relationship_tracker.get_relationship_score.assert_any_call(101, track="romance")
        recipient.relationship_tracker.get_all_bits.assert_called_once_with(101)

    def test_self_chat_omits_relationship_and_unavailable_mood(self):
        actor = SimpleNamespace(sim_id=101, full_name="", relationship_tracker=Mock())
        self.assertEqual(collect_context(actor, actor, None, None), {
            "recipient_name": "Собеседник",
            "personality_traits": [],
            "equipped_traits": [],
        })
        self.assertEqual(actor.relationship_tracker.mock_calls, [])
