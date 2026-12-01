def tuning_label(tuning, prefix=""):
    name = getattr(tuning, "__name__", "")
    if prefix and name.lower().startswith(prefix):
        name = name[len(prefix):]
    return name.strip()[:128]


def tuning_labels(values, limit, prefix=""):
    labels = {tuning_label(value, prefix) for value in values}
    labels.discard("")
    return sorted(labels)[:limit]


def collect_context(actor, recipient, friendship_track, romance_track):
    traits = getattr(recipient, "trait_tracker", None)
    profile = {
        "recipient_name": recipient.full_name.strip()[:128] or "Sim",
        "personality_traits": tuning_labels(getattr(traits, "personality_traits", ()), 32, "trait_"),
        "equipped_traits": tuning_labels(getattr(traits, "equipped_traits", ()), 128, "trait_"),
    }

    actor_name = actor.full_name.strip()[:128]
    if actor_name:
        profile["actor_name"] = actor_name
    age = getattr(getattr(recipient, "age", None), "name", None)
    if age:
        profile["age"] = age[:128]
    get_mood = getattr(recipient, "get_mood", None)
    if get_mood is not None:
        mood = tuning_label(get_mood(), "mood_")
        if mood:
            profile["mood"] = mood

    relationship = getattr(recipient, "relationship_tracker", None)
    if actor.sim_id != recipient.sim_id and relationship is not None:
        profile["relationship"] = {
            "friendship": float(relationship.get_relationship_score(actor.sim_id, track=friendship_track)),
            "romance": float(relationship.get_relationship_score(actor.sim_id, track=romance_track)),
            "bits": tuning_labels(relationship.get_all_bits(actor.sim_id), 80),
        }
    return profile
