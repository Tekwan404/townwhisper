# Python 3.7 compatible (The Sims 4 runtime)
"""TownWhisper v3.0 — Living World Command Executor (RU + EN Companion Resolution)."""

from townwhisper_diagnostics import log

OBJECT_KEYWORDS = {
    "sofa": ("sofa", "couch", "loveseat", "sectional"),
    "chair": ("chair", "armchair", "diningchair", "livingchair", "bench", "stool"),
    "bed": ("bed",),
    "bar": ("bar", "drink", "globe_bar"),
    "tv": ("television", "tv_"),
    "stereo": ("stereo", "speaker", "jukebox", "radio"),
    "dining": ("dining", "table"),
    "kitchen": ("fridge", "refrigerator", "counter", "stove"),
    "pool": ("pool",),
}

SI_SIT_IDS = (
    31564,
    13991,
)

# Supports both English and Russian family/companion keywords seamlessly
FAMILY_RELATION_TOKENS = {
    "daughter": ("daughter", "child"),
    "дочка": ("daughter", "child"),
    "дочь": ("daughter", "child"),
    "son": ("son", "child"),
    "сын": ("son", "child"),
    "сынок": ("son", "child"),
    "child": ("child", "daughter", "son"),
    "ребёнок": ("child", "daughter", "son"),
    "ребенок": ("child", "daughter", "son"),
    "kids": ("child", "daughter", "son"),
    "дети": ("child", "daughter", "son"),
    "spouse": ("spouse", "husband", "wife"),
    "супруг": ("spouse", "husband"),
    "супруга": ("spouse", "wife"),
    "wife": ("spouse", "wife"),
    "жена": ("spouse", "wife"),
    "husband": ("spouse", "husband"),
    "муж": ("spouse", "husband"),
    "partner": ("spouse", "fiance", "boyfriend", "girlfriend", "significant_other"),
    "парень": ("boyfriend", "fiance", "spouse", "significant_other"),
    "девушка": ("girlfriend", "fiance", "spouse", "significant_other"),
    "mother": ("mother", "parent"),
    "мама": ("mother", "parent"),
    "мать": ("mother", "parent"),
    "father": ("father", "parent"),
    "папа": ("father", "parent"),
    "отец": ("father", "parent"),
    "parent": ("parent", "mother", "father"),
    "родители": ("parent", "mother", "father"),
    "sibling": ("sibling", "brother", "sister"),
    "sister": ("sister", "sibling"),
    "сестра": ("sister", "sibling"),
    "brother": ("brother", "sibling"),
    "брат": ("brother", "sibling"),
    "family": ("household",),
    "household": ("household",),
    "семья": ("household",),
    "родные": ("household",),
}

FEMALE_ONLY_SPECS = {"daughter", "дочка", "дочь", "wife", "жена", "mother", "мама", "мать", "sister", "сестра", "девушка", "супруга"}
MALE_ONLY_SPECS = {"son", "сын", "сынок", "husband", "муж", "father", "папа", "отец", "brother", "брат", "парень", "супруг"}


def _obj_name(obj):
    try:
        defn = getattr(obj, "definition", None)
        name = getattr(defn, "name", None) or getattr(obj, "__class__", obj).__name__
        return str(name).lower()
    except Exception:
        return ""


def _distance_sq(a, b):
    try:
        pa = a.position
        pb = b.position
        dx = pa.x - pb.x
        dz = pa.z - pb.z
        return dx * dx + dz * dz
    except Exception:
        return 1e9


def find_lot_objects(target_hint, near_sim=None, limit=4):
    import services

    hint = str(target_hint or "sofa").lower().strip()
    keywords = OBJECT_KEYWORDS.get(hint, (hint,))
    obj_mgr = services.object_manager()
    if obj_mgr is None:
        return []

    matches = []
    for obj in obj_mgr.valid_objects():
        if getattr(obj, "is_sim", False):
            continue
        if getattr(obj, "in_use", False) and hint not in ("sofa", "tv", "stereo", "dining"):
            continue
        name = _obj_name(obj)
        if any(kw in name for kw in keywords):
            dist = _distance_sq(obj, near_sim) if near_sim is not None else 0.0
            matches.append((dist, obj))

    matches.sort(key=lambda pair: pair[0])
    return [obj for _, obj in matches[:limit]]


def _push_matching_affordance(sim_inst, target_obj, keyword_fragments, fallback_ids=()):
    import services
    from interactions.context import InteractionContext, QueueInsertStrategy
    from interactions.priority import Priority
    from sims4.resources import Types

    if sim_inst is None or target_obj is None:
        return False

    context = InteractionContext(
        sim_inst,
        InteractionContext.SOURCE_SCRIPT,
        Priority.High,
        insert_strategy=QueueInsertStrategy.NEXT,
    )

    try:
        for aff in target_obj.super_affordances():
            name = getattr(aff, "__name__", "").lower()
            if any(frag in name for frag in keyword_fragments):
                result = sim_inst.push_super_affordance(aff, target_obj, context)
                if result:
                    return True
    except Exception:
        pass

    aff_mgr = services.get_instance_manager(Types.INTERACTION)
    if aff_mgr is not None:
        for tid in fallback_ids:
            aff = aff_mgr.get(tid)
            if aff is not None:
                try:
                    result = sim_inst.push_super_affordance(aff, target_obj, context)
                    if result:
                        return True
                except Exception:
                    continue
    return False


def _sim_ready_for_lot_action(sim_info):
    if sim_info is None:
        return None, "missing_sim"
    inst = sim_info.get_sim_instance() if hasattr(sim_info, "get_sim_instance") else None
    if inst is None:
        return None, "not_instanced"
    if hasattr(inst, "is_on_active_lot") and not inst.is_on_active_lot():
        return None, "off_lot"
    try:
        from interactions.priority import Priority
        for interaction in getattr(inst, "queue", ()) or ():
            aff_name = getattr(getattr(interaction, "affordance", None), "__name__", "").lower()
            if "leave_lot" in aff_name:
                return None, "leaving_lot"
            if getattr(interaction, "priority", None) == Priority.Critical:
                return None, "busy_critical"
    except Exception:
        pass
    return inst, None


def execute_sit_together(actor_info, recipient_info, target_hint="sofa", detail=False):
    actor_inst, actor_reason = _sim_ready_for_lot_action(actor_info)
    recip_inst, recip_reason = _sim_ready_for_lot_action(recipient_info)
    if actor_inst is None or recip_inst is None:
        res = {"status": "rejected", "intent": "sit_together", "reason": recip_reason or actor_reason or "participant_unavailable"}
        return res if detail else "rejected"
    anchor = recip_inst

    seats = find_lot_objects(target_hint or "sofa", near_sim=anchor, limit=4)
    if not seats and target_hint != "chair":
        seats = find_lot_objects("chair", near_sim=anchor, limit=4)
    if not seats:
        res = {"status": "rejected", "intent": "sit_together", "reason": "no_object"}
        return res if detail else "rejected"

    primary_seat = seats[0]
    secondary_seat = seats[1] if len(seats) > 1 and target_hint == "chair" else primary_seat

    ok_recip = _push_matching_affordance(recip_inst, primary_seat, ("sit",), fallback_ids=SI_SIT_IDS)
    ok_actor = _push_matching_affordance(actor_inst, secondary_seat, ("sit",), fallback_ids=SI_SIT_IDS)

    if ok_recip and ok_actor:
        log("WORLD_ACTION_OK", "Поставлена команда сесть вместе", target_hint)
        res = {"status": "queued", "intent": "sit_together", "reason": None}
        return res if detail else "queued"
    res = {"status": "rejected", "intent": "sit_together", "reason": "queue_rejected"}
    return res if detail else "rejected"


def _sim_full_name_lower(sim_info):
    first = getattr(sim_info, "first_name", "") or ""
    last = getattr(sim_info, "last_name", "") or ""
    return (first + " " + last).strip().lower()


def _gender_ok(candidate_info, spec_l):
    gender = getattr(getattr(candidate_info, "gender", None), "name", "").lower()
    if spec_l in FEMALE_ONLY_SPECS and gender == "male":
        return False
    if spec_l in MALE_ONLY_SPECS and gender == "female":
        return False
    return True


def _matches_companion_spec(recipient_info, candidate_info, spec):
    spec_l = str(spec or "").strip().lower()
    if not spec_l or candidate_info.sim_id == recipient_info.sim_id:
        return False

    full_name = _sim_full_name_lower(candidate_info)
    first_name = (getattr(candidate_info, "first_name", "") or "").strip().lower()
    if spec_l == full_name or (first_name and spec_l == first_name) or (len(spec_l) >= 3 and spec_l in full_name):
        return True

    same_hh = getattr(candidate_info, "household_id", None) == getattr(recipient_info, "household_id", None)
    if spec_l in ("family", "household", "семья", "родные") and same_hh:
        return True

    if not _gender_ok(candidate_info, spec_l):
        return False

    try:
        tracker = getattr(recipient_info, "relationship_tracker", None)
        bits = tracker.get_all_bits(candidate_info.sim_id) if tracker is not None else ()
        bit_names = " ".join(getattr(b, "__name__", "").lower() for b in bits)
        tokens = FAMILY_RELATION_TOKENS.get(spec_l, (spec_l,))
        for token in tokens:
            if token == "household" and same_hh:
                return True
            if token in bit_names:
                return True
    except Exception:
        pass

    if spec_l in ("daughter", "дочка", "дочь", "son", "сын", "сынок", "child", "ребёнок", "ребенок", "kids", "дети"):
        try:
            gen = getattr(recipient_info, "genealogy", None)
            children_ids = set(gen.get_children_sim_ids_gen()) if gen is not None else set()
            if candidate_info.sim_id in children_ids:
                return True
        except Exception:
            pass
    return False


def resolve_companions(recipient_info, companion_specs, limit=3):
    import services

    if recipient_info is None or not companion_specs:
        return []
    sim_mgr = services.sim_info_manager()
    if sim_mgr is None:
        return []

    found = []
    seen = {recipient_info.sim_id}
    for spec in companion_specs[:4]:
        for candidate in sim_mgr.get_all():
            if candidate.sim_id in seen:
                continue
            if _matches_companion_spec(recipient_info, candidate, spec):
                seen.add(candidate.sim_id)
                found.append(candidate)
                if len(found) >= limit:
                    return found
                if str(spec).lower() not in ("family", "household", "kids", "семья", "родные", "дети"):
                    break
    return found


def execute_visit_with_group(actor_info, recipient_info, companion_specs=(), detail=False):
    import services

    zone_sit_mgr = services.get_zone_situation_manager()
    if zone_sit_mgr is None or recipient_info is None:
        res = {"status": "rejected", "intent": "visit_with_group", "reason": "guest_unavailable"}
        return res if detail else "rejected"
    if getattr(recipient_info, "is_dead", False):
        res = {"status": "rejected", "intent": "visit_with_group", "reason": "guest_unavailable"}
        return res if detail else "rejected"
    zone = services.current_zone() if hasattr(services, "current_zone") else None
    actor_hh = getattr(actor_info, "household", None) if actor_info is not None else None
    if zone is not None and actor_hh is not None and getattr(actor_hh, "home_zone_id", zone.id) != zone.id:
        res = {"status": "rejected", "intent": "visit_with_group", "reason": "host_away"}
        return res if detail else "rejected"
    if actor_info is not None and actor_hh is not None and actor_hh is getattr(recipient_info, "household", None):
        res = {"status": "rejected", "intent": "visit_with_group", "reason": "same_household"}
        return res if detail else "rejected"
    career = getattr(recipient_info, "career_tracker", None)
    if career is not None and getattr(career, "currently_at_work", False):
        res = {"status": "rejected", "intent": "visit_with_group", "reason": "guest_busy"}
        return res if detail else "rejected"

    resolved = [
        m for m in resolve_companions(recipient_info, companion_specs, limit=3)
        if not getattr(m, "is_dead", False)
        and (actor_info is None or m.sim_id != actor_info.sim_id)
        and not getattr(getattr(m, "career_tracker", None), "currently_at_work", False)
    ]
    group = [recipient_info] + resolved
    summoned = 0
    already_here = 0
    visit = getattr(zone_sit_mgr, "DEFAULT_VISIT_SITUATION", None)
    if visit is not None:
        try:
            from situations.situation_guest_list import SituationGuestInfo, SituationGuestList, SituationInvitationPurpose
            guests = SituationGuestList(invite_only=True)
            for member in group:
                if member.get_sim_instance() is not None:
                    already_here += 1
                    continue
                guests.add_guest_info(SituationGuestInfo.construct_from_purpose(
                    member.sim_id, visit.default_job(), SituationInvitationPurpose.INVITED
                ))
                summoned += 1
            if summoned > 0:
                sit_id = zone_sit_mgr.create_situation(visit, guest_list=guests, user_facing=False)
                if sit_id:
                    log("WORLD_GROUP_VISIT", "Приглашена группа симов на участок", str(summoned))
                    res = {"status": "queued", "intent": "visit_with_group", "reason": None, "count": summoned}
                    return res if detail else "queued"
                summoned = 0
        except Exception:
            summoned = 0

    for member in group:
        if actor_info is not None and member.sim_id == actor_info.sim_id:
            continue
        if member.get_sim_instance() is not None:
            already_here += 1
            continue
        try:
            zone_sit_mgr.make_sim_visit_lot(member)
            summoned += 1
        except Exception as err:
            log("WORLD_VISIT_ERROR", "Не удалось позвать сима на участок", type(err).__name__)

    if summoned > 0 or already_here > 0:
        status = "started" if (summoned == 0 and already_here > 0) else "queued"
        log("WORLD_GROUP_VISIT", "Приглашена группа симов на участок", str(summoned or already_here))
        res = {"status": status, "intent": "visit_with_group", "reason": None, "count": summoned or already_here}
        return res if detail else "queued"
    res = {"status": "rejected", "intent": "visit_with_group", "reason": "game_rejected"}
    return res if detail else "rejected"


def execute_object_activity(actor_info, recipient_info, target_hint, affordance_keywords, together=True, detail=False):
    recip_inst, recip_reason = _sim_ready_for_lot_action(recipient_info)
    if together:
        actor_inst, actor_reason = _sim_ready_for_lot_action(actor_info)
        if recip_inst is None or actor_inst is None:
            res = {"status": "rejected", "intent": target_hint, "reason": recip_reason or actor_reason or "participant_unavailable"}
            return res if detail else "rejected"
    else:
        actor_inst = actor_info.get_sim_instance() if actor_info is not None else None
        if recip_inst is None:
            res = {"status": "rejected", "intent": target_hint, "reason": recip_reason or "participant_unavailable"}
            return res if detail else "rejected"

    objs = find_lot_objects(target_hint, near_sim=recip_inst, limit=2)
    if not objs:
        res = {"status": "rejected", "intent": target_hint, "reason": "no_object"}
        return res if detail else "rejected"
    obj = objs[0]
    ok_r = _push_matching_affordance(recip_inst, obj, affordance_keywords)
    ok_a = _push_matching_affordance(actor_inst, obj, affordance_keywords) if together else True
    ok = ok_r and ok_a
    res = {"status": "queued" if ok else "rejected", "intent": target_hint, "reason": None if ok else "queue_rejected"}
    return res if detail else ("queued" if ok else "rejected")


def execute_leave_lot(recipient_info, detail=False):
    import services

    if recipient_info is None:
        res = {"status": "rejected", "intent": "leave_lot", "reason": "missing_sim"}
        return res if detail else "rejected"
    recip_inst = recipient_info.get_sim_instance()
    if recip_inst is None:
        res = {"status": "rejected", "intent": "leave_lot", "reason": "not_instanced"}
        return res if detail else "rejected"
    try:
        zone_sit_mgr = services.get_zone_situation_manager()
        if zone_sit_mgr is not None:
            zone_sit_mgr.make_sim_leave_now_must_run(recip_inst)
            log("WORLD_LEAVE_OK", "Сим покидает участок")
            res = {"status": "queued", "intent": "leave_lot", "reason": None}
            return res if detail else "queued"
    except Exception:
        pass
    res = {"status": "rejected", "intent": "leave_lot", "reason": "game_rejected"}
    return res if detail else "rejected"


def dispatch_world_command_detail(actor_info, recipient_info, world_command):
    if not isinstance(world_command, dict):
        return None
    intent = str(world_command.get("intent") or "none").lower().strip()
    target = str(world_command.get("target") or "").lower().strip()
    companions = world_command.get("companions") or []

    if intent == "sit_together":
        return execute_sit_together(actor_info, recipient_info, target_hint=target or "sofa", detail=True)
    if intent == "visit_with_group":
        return execute_visit_with_group(actor_info, recipient_info, companion_specs=companions, detail=True)
    if intent == "grab_drink_together":
        return execute_object_activity(actor_info, recipient_info, "bar", ("drink", "make", "order", "bar"), together=True, detail=True)
    if intent == "watch_tv_together":
        return execute_object_activity(actor_info, recipient_info, "tv", ("watch", "tv"), together=True, detail=True)
    if intent == "dance_together":
        return execute_object_activity(actor_info, recipient_info, "stereo", ("dance", "listen"), together=True, detail=True)
    if intent == "eat_together":
        return execute_object_activity(actor_info, recipient_info, "kitchen", ("grab", "eat", "cook", "snack"), together=True, detail=True)
    if intent == "walk_to_object" and target in OBJECT_KEYWORDS:
        return execute_object_activity(actor_info, recipient_info, target, ("sit", "use", "view", "watch", "drink"), together=True, detail=True)
    if intent == "leave_lot":
        return execute_leave_lot(recipient_info, detail=True)
    return None


def dispatch_world_command(actor_info, recipient_info, world_command):
    result = dispatch_world_command_detail(actor_info, recipient_info, world_command)
    if result is None:
        return None
    return "queued" if result["status"] in ("queued", "started") else "rejected"


def execute_send_simoleons(actor_info, recipient_info, amount):
    from townwhisper_economy import transfer_simoleons
    return transfer_simoleons(actor_info, recipient_info, amount)
