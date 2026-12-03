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

def relationship_role(owner, contact):
    if contact.sim_id == getattr(owner, "spouse_sim_id", None):
        return "Брак"
    if contact.sim_id == getattr(owner, "fiance_sim_id", None):
        return "Помолвка"
    household_id = getattr(owner, "household_id", None)
    if household_id and household_id == getattr(contact, "household_id", None):
        return "Домочадцы"
    return ""


def strongest_relationships(contacts, limit=8, owner=None):
    priority = {"Брак": 0, "Помолвка": 1, "Домочадцы": 2, "": 3}
    ranked = []
    for sim, friendship, romance in contacts:
        role = relationship_role(owner, sim) if owner is not None else ""
        if role or friendship or romance:
            ranked.append((priority[role], -max(abs(friendship), abs(romance)), (sim, friendship, romance)))
    return [entry[2] for entry in sorted(ranked, key=lambda entry: entry[:2])[:limit]]
