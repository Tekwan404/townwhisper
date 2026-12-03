from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from mod.townwhisper_contacts import read_contacts, relationship_role, strongest_relationships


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

    def test_profile_prioritizes_strong_ties_and_keeps_negative_relationships(self):
        sim = lambda name: SimpleNamespace(full_name=name)
        rows = [(sim("Алекс"), -55, 0), (sim("Мира"), 32, 80),
                (sim("Нора"), 8, 0), (sim("Джо"), 0, 0)]
        self.assertEqual([row[0].full_name for row in strongest_relationships(rows, limit=2)], ["Мира", "Алекс"])
        self.assertEqual(len(strongest_relationships(rows)), 3)

    def test_confirmed_family_links_rank_before_strong_scores(self):
        owner = SimpleNamespace(sim_id=1, spouse_sim_id=2, fiance_sim_id=3, household_id=7)
        spouse = SimpleNamespace(sim_id=2, household_id=8)
        fiance = SimpleNamespace(sim_id=3, household_id=9)
        housemate = SimpleNamespace(sim_id=4, household_id=7)
        rival = SimpleNamespace(sim_id=5, household_id=0)
        rows = [(rival, -100, 0), (housemate, 20, 0), (fiance, 0, 0), (spouse, 0, 0)]
        self.assertEqual([row[0].sim_id for row in strongest_relationships(rows, owner=owner)], [2, 3, 4, 5])
        self.assertEqual([relationship_role(owner, sim) for sim in (spouse, fiance, housemate, rival)],
                         ["Брак", "Помолвка", "Домочадцы", ""])
