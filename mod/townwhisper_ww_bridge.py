# Python 3.7 compatible (The Sims 4 runtime)
"""TownWhisper v3.5 — Safe, Opt-In WickedWhims (wickedwhimsmod.com) Integration Bridge.

Design & safety guarantees:
1. 100% defensive runtime detection: if WickedWhims is NOT installed, every function
   cleanly returns False / empty dict with zero ImportError or log spam.
2. Strictly adult-only (`YOUNGADULT`, `ADULT`, `ELDER`) — NEVER activates for minors.
3. Opt-in via `get_setting("wickedwhims_enabled")` (disabled by default until the player enables it).
4. Reads high-level romantic chemistry / attractiveness impression, privacy/witness state,
   and whether an adult romantic scene is active, enriching `game_context["romance_context"]`
   so Sims react naturally with chemistry, tension, or embarrassment when interrupted.
"""

ADULT_AGES = {"YOUNGADULT", "YOUNG_ADULT", "ADULT", "ELDER"}


def is_wickedwhims_installed():
    """Return True if WickedWhims script modules are loaded in the current Sims 4 session."""
    try:
        import wickedwhims  # noqa: F401
        return True
    except Exception:
        return False


def _are_both_adults(actor_info, recipient_info):
    if actor_info is None or recipient_info is None:
        return False
    a_age = getattr(getattr(actor_info, "age", None), "name", "")
    r_age = getattr(getattr(recipient_info, "age", None), "name", "")
    return a_age in ADULT_AGES and r_age in ADULT_AGES


def _detect_attractiveness_label(actor_info, recipient_info):
    """Safely query WickedWhims attractiveness score if available across WW versions."""
    try:
        from wickedwhims.nudity.attractiveness.attractiveness_score import get_sim_attractiveness_score

        score = get_sim_attractiveness_score(recipient_info, actor_info)
        if isinstance(score, (int, float)):
            if score >= 50:
                return "extremely_attractive"
            if score >= 20:
                return "attractive"
            if score >= -10:
                return "basic_looking"
            return "unattractive"
    except Exception:
        pass
    return None


def _detect_active_romantic_scene(recipient_info):
    """Check if recipient is currently in an active WickedWhims intimate interaction."""
    try:
        from wickedwhims.sex.active.active_sex_handlers_operator import get_sim_active_sex_handler

        handler = get_sim_active_sex_handler(recipient_info)
        if handler is not None:
            return True
    except Exception:
        pass

    # Secondary fallback via active interaction name inspection (non-invasive)
    try:
        sim_inst = recipient_info.get_sim_instance()
        if sim_inst is not None:
            for si in getattr(sim_inst, "si_state", ()):
                name = getattr(getattr(si, "__class__", si), "__name__", "").lower()
                if "wickedwhims" in name and ("sex" in name or "intimate" in name):
                    return True
    except Exception:
        pass
    return False


def collect_ww_context(actor_info, recipient_info, witnesses=(), enabled=False):
    """Return a compact, tasteful adult romance/chemistry dict or empty dict if disabled/ineligible."""
    if not enabled:
        return {}
    if not _are_both_adults(actor_info, recipient_info):
        return {}
    if not is_wickedwhims_installed():
        return {}

    ctx = {"ww_detected": True}
    attraction = _detect_attractiveness_label(actor_info, recipient_info)
    if attraction:
        ctx["attraction"] = attraction

    in_scene = _detect_active_romantic_scene(recipient_info)
    if in_scene:
        ctx["steamy_scene_active"] = True
        ctx["privacy"] = "witnesses_present" if witnesses else "private_alone"

    return ctx
