# Python 3.7 compatible (pure rules, zero Sims 4 runtime imports for easy unit testing)

PROACTIVE_TRAITS = {
    "Outgoing", "Flirty", "Erratic", "HotHeaded", "Nosy", "Insider", "Bro", "Romantic", "SelfAssured",
}
RESERVED_TRAITS = {
    "Loner", "Shy", "SociallyAwkward", "Paranoid", "Gloomy",
}

TOPICS = {
    "relationship_shift": "Отреагируй на то, как только что изменились ваши отношения.",
    "mood_change": "Тебя заметно накрыло новое настроение — начни разговор исходя из того, что чувствуешь прямо сейчас.",
    "low_need_venting": "Ты устал, голоден или тебе некомфортно — естественно пожалуйся или упомяни это в разговоре.",
    "long_proximity": "Вы уже какое-то время находитесь рядом на одном участке — естественно начни беседу о происходящем вокруг.",
    "late_night_text": "Уже поздно, но тебе не спится — напиши короткое личное сообщение по настроению.",
    "gossip_share": "Поделись свежим слухом или наблюдением о знакомых, если это уместно твоему характеру.",
    "new_day": "Начался новый день — напиши коротко и живо по своим текущим делам или планам.",
    "first_message": "Начни живой разговор без шаблонных приветствий, опираясь на обстановку и характер.",
}


def trait_initiative_factor(traits):
    """Return a cooldown multiplier (< 1.0 = more proactive, > 1.0 = more reserved)."""
    factor = 1.0
    for trait in traits or ():
        clean = str(trait).replace("trait_", "")
        if clean in PROACTIVE_TRAITS:
            factor *= 0.82
        elif clean in RESERVED_TRAITS:
            factor *= 1.35
    return max(0.5, min(2.2, factor))


class InitiativeBudget:
    """Rate limiter for autonomous NPC initiatives with dynamic cooldown and per-contact spacing."""

    def __init__(self, cooldown=120, limit=4, window=3600):
        self.cooldown = cooldown
        self.limit = limit
        self.window = window
        self.entries = []
        self._snapshot = None

    def allow(self, now, contact, limit=None, cooldown=None, trait_factor=1.0):
        effective_limit = self.limit if limit is None else limit
        effective_cooldown = (self.cooldown if cooldown is None else cooldown) * float(trait_factor)
        if effective_limit <= 0:
            return False
        self._snapshot = list(self.entries)
        cutoff = now - self.window
        self.entries = [(ts, cid) for ts, cid in self.entries if ts >= cutoff]
        if len(self.entries) >= effective_limit:
            return False
        if self.entries and (now - self.entries[-1][0]) < effective_cooldown:
            return False
        if any(cid == contact for _, cid in self.entries):
            return False
        self.entries.append((now, contact))
        return True

    def rollback(self):
        if self._snapshot is not None:
            self.entries = self._snapshot
            self._snapshot = None


def greeting(name, friendship, romance):
    if friendship < 15:
        return None
    if romance >= 35:
        return "Вы только что общались с {} — продолжи разговор тепло и с лёгким флиртом.".format(name)
    if friendship >= 60:
        return "Вы близко общались с {} — естественно подхвати тему как хороший друг.".format(name)
    return "Вы только что перекинулись парой слов с {} — продолжи беседу естественно.".format(name)


class ContactObservations:
    """Tracks nearby Sims' state transitions and picks the highest-priority organic conversation seed."""

    def __init__(self):
        self.state = {}
        self.last_day = None

    def sample(self, minute, contacts):
        """`contacts` is a list of tuples:
        (contact_id, friendship, romance, mood) OR extended
        (contact_id, friendship, romance, mood, extra_dict)
        where extra_dict may contain `low_need` (bool) and `asked_for_space_until` (int).
        """
        day = (minute - 7 * 60) // 1440
        is_new_day = self.last_day is not None and day > self.last_day
        self.last_day = day
        hour = (minute % 1440) // 60

        candidates = []
        present = set()
        for item in contacts:
            if len(item) == 3:
                cid, (fr, ro), mood = item
                extra = {}
            elif len(item) >= 5:
                cid, fr, ro, mood, extra = item[0], item[1], item[2], item[3], item[4] or {}
            else:
                cid, fr, ro, mood, extra = item[0], item[1], item[2], item[3], {}
            present.add(cid)
            space_until = int(extra.get("asked_for_space_until") or 0)
            if space_until and minute < space_until:
                continue

            prev = self.state.get(cid)
            if prev is None:
                self.state[cid] = {
                    "first_seen": minute,
                    "friendship": fr,
                    "romance": ro,
                    "mood": mood,
                    "mentioned_proximity": False,
                    "mentioned_need": False,
                }
                if is_new_day:
                    candidates.append((5, cid, "new_day"))
                continue

            if abs(fr - prev["friendship"]) >= 5 or abs(ro - prev["romance"]) >= 5:
                prev["friendship"] = fr
                prev["romance"] = ro
                candidates.append((1, cid, "relationship_shift"))
            elif mood and prev["mood"] and mood != prev["mood"]:
                prev["mood"] = mood
                candidates.append((2, cid, "mood_change"))
            elif extra.get("low_need") and not prev["mentioned_need"]:
                prev["mentioned_need"] = True
                candidates.append((3, cid, "low_need_venting"))
            elif (minute - prev["first_seen"]) >= 30 and not prev["mentioned_proximity"]:
                prev["mentioned_proximity"] = True
                candidates.append((4, cid, "long_proximity"))
            elif is_new_day:
                candidates.append((5, cid, "new_day"))
            elif hour >= 23 or hour < 4:
                if fr >= 45 or ro >= 25:
                    candidates.append((6, cid, "late_night_text"))

        # Clean up Sims no longer nearby
        for cid in list(self.state.keys()):
            if cid not in present:
                del self.state[cid]

        if not candidates:
            return None
        candidates.sort(key=lambda row: row[0])
        _, chosen_id, reason = candidates[0]
        return chosen_id, reason
