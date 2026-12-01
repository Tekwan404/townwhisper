from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from mod.townwhisper_contacts import read_contacts


class ContactTests(unittest.TestCase):
    def test_lists_known_sims_including_contacts_off_lot(self):
        tracker = Mock()
        tracker.target_sim_gen.return_value = iter((1, 2, 2, 3, 4, 99))
        tracker.get_relationship_score.side_effect = lambda sim_id, track: {
            2: {"friendship": 32, "romance": -5},
            3: {"friendship": -55, "romance": 0},
        }[sim_id][track]
        actor = SimpleNamespace(sim_id=1, relationship_tracker=tracker, full_name="Actor")
        sims = {
            1: actor,
            2: SimpleNamespace(sim_id=2, full_name="Мира", get_sim_instance=lambda: None),
            3: SimpleNamespace(sim_id=3, full_name="Алекс"),
            4: SimpleNamespace(sim_id=4, full_name="Пёс", is_human=False),
        }
        contacts = read_contacts(actor, sims.get, "friendship", "romance")
        self.assertEqual([(sim.sim_id, friendship, romance) for sim, friendship, romance in contacts],
                         [(3, -55.0, 0.0), (2, 32.0, -5.0)])
        self.assertEqual(tracker.get_relationship_score.call_count, 4)
