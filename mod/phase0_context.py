def character_name(sim_info):
    name = (getattr(sim_info, "full_name", "") or "").strip()
    if name:
        return name[:128]
    parts = (getattr(sim_info, "first_name", ""), getattr(sim_info, "last_name", ""))
    return " ".join(part.strip() for part in parts if part and part.strip())[:128]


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
        "recipient_name": character_name(recipient) or "Собеседник",
        "personality_traits": tuning_labels(getattr(traits, "personality_traits", ()), 32, "trait_"),
        "equipped_traits": tuning_labels(getattr(traits, "equipped_traits", ()), 128, "trait_"),
    }

    actor_name = character_name(actor)
    if actor_name:
        profile["actor_name"] = actor_name
    actor_age = getattr(getattr(actor, "age", None), "name", None)
    if actor_age:
        profile["actor_age"] = actor_age[:128]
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
NEED_TUNINGS = {"fun": 16655, "hygiene": 16657, "energy": 16654,
                "bladder": 16652, "social": 16658, "hunger": 16656}




def collect_scene(profile, recipient, witnesses):
    import services
    from sims4.resources import Types

    profile["nearby"] = [name for name in (character_name(sim) for sim in witnesses if sim is not recipient) if name][:6]
    lot = services.active_lot()
    if lot is not None:
        lot_name = lot.get_lot_name()
        if isinstance(lot_name, str) and lot_name.strip():
            profile["location"] = lot_name.strip()[:128]
    game_clock = services.game_clock_service()
    if game_clock is not None:
        now = game_clock.now()
        profile["game_time"] = "{:02}:{:02}".format(now.hour(), now.minute())

    careers = getattr(getattr(recipient, "career_tracker", None), "careers", {})
    titles = []
    for career in careers.values():
        tuning = tuning_label(type(career), "career_")
        level = tuning_label(type(career.current_level_tuning), "careerLevel_")
        if tuning:
            titles.append("{} {} {}".format(tuning, career.user_level, level).strip()[:128])
    if titles:
        profile["careers"] = titles[:4]

    buffs = getattr(recipient, "Buffs", None)
    if buffs is not None and profile.get("mood"):
        mood = buffs.get_mood()
        best_reason = (0, "")
        for buff in buffs:
            if buff.mood_type is mood:
                name = tuning_label(buff.buff_type, "buff_")
                best_reason = max(best_reason, (buff.mood_weight, name))
        if best_reason[0] > 0 and best_reason[1]:
            profile["mood_reason"] = best_reason[1]

    if recipient.get_sim_instance() is not None:
        manager = services.get_instance_manager(Types.STATISTIC)
        values = {}
        for label, tuning_id in NEED_TUNINGS.items():
            tuning = manager.get(tuning_id)
            stat = recipient.get_statistic(tuning, add=False) if tuning is not None else None
            if stat is not None:
                values[label] = round(float(stat.get_value()), 1)
        if values:
            profile["needs"] = values
    return profile
