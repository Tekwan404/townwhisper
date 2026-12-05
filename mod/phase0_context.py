# Python 3.7 compatible (The Sims 4 runtime)

NEED_TUNINGS = {
    "fun": 16655,
    "hygiene": 16657,
    "energy": 16654,
    "bladder": 16652,
    "social": 16658,
    "hunger": 16656,
}

DAY_NAMES = ("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")


def character_name(sim_info):
    if sim_info is None:
        return ""
    full = getattr(sim_info, "full_name", None)
    if isinstance(full, str) and full.strip():
        return full.strip()[:128]
    first = getattr(sim_info, "first_name", "") or ""
    last = getattr(sim_info, "last_name", "") or ""
    return (first + " " + last).strip()[:128]


def tuning_label(tuning, prefix=""):
    name = getattr(tuning, "__name__", None)
    if not isinstance(name, str) or not name:
        return ""
    if prefix and name.casefold().startswith(prefix.casefold()):
        name = name[len(prefix):]
    return name[:128]


def tuning_labels(values, limit, prefix=""):
    seen = set()
    result = []
    for item in values or ():
        label = tuning_label(item, prefix=prefix)
        if label and label not in seen:
            seen.add(label)
            result.append(label)
            if len(result) >= limit:
                break
    result.sort()
    return result


def _safe_mood_name(sim_info):
    try:
        mood = sim_info.get_mood()
        if mood is not None:
            return tuning_label(mood, prefix="mood_")
    except Exception:
        pass
    return ""


def _collect_active_buffs(recipient, limit=4):
    buffs_comp = getattr(recipient, "Buffs", None)
    if buffs_comp is None:
        return [], ""
    ranked = []
    dominant_mood = None
    try:
        dominant_mood = buffs_comp.get_mood()
    except Exception:
        dominant_mood = None

    top_reason = ""
    top_weight = -1
    try:
        for buff in buffs_comp:
            weight = getattr(buff, "mood_weight", 0) or 0
            label = tuning_label(getattr(buff, "buff_type", buff), prefix="buff_")
            if not label:
                continue
            ranked.append((weight, label))
            if dominant_mood is not None and getattr(buff, "mood_type", None) == dominant_mood and weight >= top_weight:
                top_weight = weight
                top_reason = label
    except Exception:
        pass

    ranked.sort(key=lambda pair: (-pair[0], pair[1]))
    seen = set()
    labels = []
    for _, label in ranked:
        if label not in seen:
            seen.add(label)
            labels.append(label)
            if len(labels) >= limit:
                break
    return labels, top_reason


def _collect_current_activity(recipient):
    try:
        sim_inst = recipient.get_sim_instance()
        if sim_inst is None:
            return ""
        for interaction in getattr(sim_inst, "si_state", ()):
            label = tuning_label(getattr(interaction, "__class__", interaction))
            if label and "stand" not in label.lower() and "idle" not in label.lower():
                return label
    except Exception:
        pass
    return ""


def _collect_weather():
    try:
        import services

        weather_svc = services.weather_service()
        if weather_svc is None:
            return ""
        current = weather_svc.get_current_weather_types()
        if current:
            names = [getattr(w, "name", str(w)) for w in current]
            return ", ".join(names[:3])[:96]
    except Exception:
        pass
    return ""


def _collect_lot_traits():
    try:
        import services

        zone = services.current_zone()
        if zone is None:
            return []
        modifier = services.get_zone_modifier_service()
        if modifier is None:
            return []
        mods = modifier.get_zone_modifiers(zone.id)
        return tuning_labels(mods, 5, prefix="zoneModifier_")
    except Exception:
        return []


def collect_context(actor, recipient, friendship_track, romance_track):
    traits = getattr(recipient, "trait_tracker", None)
    profile = {
        "recipient_name": character_name(recipient) or "Собеседник",
        "personality_traits": tuning_labels(getattr(traits, "personality_traits", ()), 32, prefix="trait_"),
        "equipped_traits": tuning_labels(getattr(traits, "equipped_traits", ()), 128, prefix="trait_"),
    }
    actor_name = character_name(actor)
    if actor_name:
        profile["actor_name"] = actor_name
    actor_age = getattr(getattr(actor, "age", None), "name", "")
    if actor_age:
        profile["actor_age"] = actor_age
    age = getattr(getattr(recipient, "age", None), "name", "")
    if age:
        profile["age"] = age

    mood = _safe_mood_name(recipient)
    if mood:
        profile["mood"] = mood
    actor_mood = _safe_mood_name(actor)
    if actor_mood:
        profile["actor_mood"] = actor_mood

    if actor is not None and recipient is not None and actor.sim_id != recipient.sim_id:
        tracker = getattr(recipient, "relationship_tracker", None)
        if tracker is not None:
            try:
                friendship = float(tracker.get_relationship_score(actor.sim_id, track=friendship_track))
                romance = float(tracker.get_relationship_score(actor.sim_id, track=romance_track))
                bits = tuning_labels(tracker.get_all_bits(actor.sim_id), 80)
                profile["relationship"] = {
                    "friendship": round(friendship, 1),
                    "romance": round(romance, 1),
                    "bits": bits,
                }
            except Exception:
                pass

    # Optional opt-in WickedWhims romantic chemistry context (strictly adult-gated, defensive)
    try:
        from townwhisper_settings import get_setting
        from townwhisper_ww_bridge import collect_ww_context

        if get_setting("wickedwhims_enabled"):
            ww_ctx = collect_ww_context(actor, recipient, witnesses=(), enabled=True)
            if ww_ctx:
                profile["romance_context"] = ww_ctx
    except Exception:
        pass

    return profile


def collect_scene(profile, recipient, witnesses):
    nearby = []
    for sim_info in witnesses or ():
        if sim_info is recipient:
            continue
        name = character_name(sim_info)
        if name and name not in nearby:
            nearby.append(name)
            if len(nearby) >= 6:
                break
    if nearby:
        profile["nearby"] = nearby
        if isinstance(profile.get("romance_context"), dict) and profile["romance_context"].get("steamy_scene_active"):
            profile["romance_context"]["privacy"] = "witnesses_present"

    try:
        import services

        lot = services.active_lot()
        lot_name = lot.get_lot_name() if lot is not None else ""
        if isinstance(lot_name, str) and lot_name.strip():
            profile["location"] = lot_name.strip()[:128]
    except Exception:
        pass

    try:
        import services

        now = services.game_clock_service().now()
        profile["game_time"] = "{:02d}:{:02d}".format(int(now.hour()), int(now.minute()))
        day_idx = int(now.day()) % 7
        profile["day_of_week"] = DAY_NAMES[day_idx]
    except Exception:
        pass

    weather = _collect_weather()
    if weather:
        profile["weather"] = weather

    lot_traits = _collect_lot_traits()
    if lot_traits:
        profile["lot_traits"] = lot_traits

    activity = _collect_current_activity(recipient)
    if activity:
        profile["current_activity"] = activity

    careers = []
    try:
        career_tracker = getattr(recipient, "career_tracker", None)
        if career_tracker is not None:
            for career in career_tracker.careers.values():
                c_name = tuning_label(getattr(career, "__class__", career))
                level = getattr(career, "user_level", "")
                lvl_name = tuning_label(getattr(career, "current_level_tuning", None))
                entry = " ".join(str(x) for x in (c_name, level, lvl_name) if x).strip()
                if entry:
                    careers.append(entry[:128])
                    if len(careers) >= 4:
                        break
    except Exception:
        pass
    if careers:
        profile["careers"] = careers

    active_buffs, top_reason = _collect_active_buffs(recipient, limit=4)
    if top_reason:
        profile["mood_reason"] = top_reason
    if active_buffs:
        profile["active_buffs"] = active_buffs

    needs = {}
    try:
        if recipient.get_sim_instance() is not None:
            import services
            from sims4.resources import Types

            stat_mgr = services.get_instance_manager(Types.STATISTIC)
            for key, tuning_id in NEED_TUNINGS.items():
                tuning = stat_mgr.get(tuning_id)
                if tuning is None:
                    continue
                stat = recipient.get_statistic(tuning, add=False)
                if stat is not None:
                    needs[key] = round(float(stat.get_value()), 1)
    except Exception:
        pass
    if needs:
        profile["needs"] = needs

    return profile
