def read_contacts(actor, find_sim, friendship_track, romance_track, household_members=()):
    tracker = actor.relationship_tracker
    contacts = []
    household = {sim.sim_id: sim for sim in household_members}
    for sim_id in set(tracker.target_sim_gen()) | set(household):
        if sim_id == actor.sim_id:
            continue
        sim = household.get(sim_id) or find_sim(sim_id)
        if sim is None or not getattr(sim, "is_human", True):
            continue
        friendship = float(tracker.get_relationship_score(sim_id, track=friendship_track))
        romance = float(tracker.get_relationship_score(sim_id, track=romance_track))
        contacts.append((sim, friendship, romance))
    return sorted(contacts, key=lambda contact: (contact[0].full_name.casefold(), contact[0].sim_id))


def describe_relationship(friendship, romance):
    return "Дружба {:+.0f} · Романтика {:+.0f}".format(friendship, romance)

def strongest_relationships(contacts, limit=8):
    return sorted(
        (row for row in contacts if row[1] or row[2]),
        key=lambda row: -max(abs(row[1]), abs(row[2])),
    )[:limit]
