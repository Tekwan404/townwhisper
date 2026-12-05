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


def execute_sit_together(actor_info, recipient_info, target_hint="sofa"):
    actor_inst = actor_info.get_sim_instance() if actor_info is not None else None
    recip_inst = recipient_info.get_sim_instance() if recipient_info is not None else None
    anchor = recip_inst or actor_inst
    if anchor is None:
        return "rejected"

    seats = find_lot_objects(target_hint or "sofa", near_sim=anchor, limit=4)
    if not seats and target_hint != "chair":
        seats = find_lot_objects("chair", near_sim=anchor, limit=4)
    if not seats:
        return "rejected"

    primary_seat = seats[0]
    secondary_seat = seats[1] if len(seats) > 1 and target_hint == "chair" else primary_seat

    ok_recip = _push_matching_affordance(recip_inst, primary_seat, ("sit",), fallback_ids=SI_SIT_IDS) if recip_inst else False
    ok_actor = _push_matching_affordance(actor_inst, secondary_seat, ("sit",), fallback_ids=SI_SIT_IDS) if actor_inst else False

    if ok_recip or ok_actor:
        log("WORLD_ACTION_OK", "Поставлена команда сесть вместе", target_hint)
        return "queued"
    return "rejected"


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


def execute_visit_with_group(actor_info, recipient_info, companion_specs=()):
    import services

    zone_sit_mgr = services.get_zone_situation_manager()
    if zone_sit_mgr is None or recipient_info is None:
        return "rejected"

    group = [recipient_info] + resolve_companions(recipient_info, companion_specs, limit=3)
    summoned = 0
    for member in group:
        if actor_info is not None and member.sim_id == actor_info.sim_id:
            continue
        if member.get_sim_instance() is not None:
            summoned += 1
            continue
        try:
            zone_sit_mgr.make_sim_visit_lot(member)
            summoned += 1
        except Exception as err:
            log("WORLD_VISIT_ERROR", "Не удалось позвать сима на участок", type(err).__name__)

    if summoned > 0:
        log("WORLD_GROUP_VISIT", "Приглашена группа симов на участок", str(summoned))
        return "queued"
    return "rejected"


def execute_object_activity(actor_info, recipient_info, target_hint, affordance_keywords, together=True):
    actor_inst = actor_info.get_sim_instance() if actor_info is not None else None
    recip_inst = recipient_info.get_sim_instance() if recipient_info is not None else None
    anchor = recip_inst or actor_inst
    if anchor is None:
        return "rejected"

    objs = find_lot_objects(target_hint, near_sim=anchor, limit=2)
    if not objs:
        return "rejected"
    obj = objs[0]
    ok_r = _push_matching_affordance(recip_inst, obj, affordance_keywords) if recip_inst else False
    ok_a = _push_matching_affordance(actor_inst, obj, affordance_keywords) if (together and actor_inst) else False
    return "queued" if (ok_r or ok_a) else "rejected"


def execute_leave_lot(recipient_info):
    import services

    if recipient_info is None:
        return "rejected"
    recip_inst = recipient_info.get_sim_instance()
    if recip_inst is None:
        return "rejected"
    try:
        zone_sit_mgr = services.get_zone_situation_manager()
        if zone_sit_mgr is not None:
            zone_sit_mgr.make_sim_leave_now_must_run(recip_inst)
            log("WORLD_LEAVE_OK", "Сим покидает участок")
            return "queued"
    except Exception:
        pass
    return "rejected"


def dispatch_world_command(actor_info, recipient_info, world_command):
    if not isinstance(world_command, dict):
        return None
    intent = str(world_command.get("intent") or "none").lower().strip()
    target = str(world_command.get("target") or "").lower().strip()
    companions = world_command.get("companions") or []

    if intent == "sit_together":
        return execute_sit_together(actor_info, recipient_info, target_hint=target or "sofa")
    if intent == "visit_with_group":
        return execute_visit_with_group(actor_info, recipient_info, companion_specs=companions)
    if intent == "grab_drink_together":
        return execute_object_activity(actor_info, recipient_info, "bar", ("drink", "make", "order", "bar"), together=True)
    if intent == "watch_tv_together":
        return execute_object_activity(actor_info, recipient_info, "tv", ("watch", "tv"), together=True)
    if intent == "dance_together":
        return execute_object_activity(actor_info, recipient_info, "stereo", ("dance", "listen"), together=True)
    if intent == "eat_together":
        return execute_object_activity(actor_info, recipient_info, "kitchen", ("grab", "eat", "cook", "snack"), together=True)
    if intent == "walk_to_object" and target in OBJECT_KEYWORDS:
        return execute_object_activity(actor_info, recipient_info, target, ("sit", "use", "view", "watch", "drink"), together=True)
    if intent == "leave_lot":
        return execute_leave_lot(recipient_info)
    return None


def execute_send_simoleons(actor_info, recipient_info, amount):
    from townwhisper_economy import transfer_simoleons
    return transfer_simoleons(actor_info, recipient_info, amount)
