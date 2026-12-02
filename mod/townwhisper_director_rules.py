class InitiativeBudget:
    def __init__(self, cooldown=120, limit=3, window=3600):
        self.cooldown = cooldown
        self.limit = limit
        self.window = window
        self.contacts = {}
        self.last = None

    def allow(self, now, contact, limit=None):
        self.contacts = {pair: when for pair, when in self.contacts.items() if now - when < self.window}
        if len(self.contacts) >= (self.limit if limit is None else limit) or contact in self.contacts:
            return False
        if self.last is not None and now - self.last < self.cooldown:
            return False
        self.contacts[contact] = now
        self.last = now
        return True


def greeting(name, friendship, romance):
    if friendship < 20:
        return None
    if romance >= 35:
        return "{}, мне хочется побыть рядом. Поговорим?".format(name)
    if friendship >= 60:
        return "{}, с тобой легко говорить. Есть минутка?".format(name)
    return "{}, как у тебя дела? Есть минутка поговорить?".format(name)


class ContactObservations:
    def __init__(self):
        self.contacts = {}
        self.day = None

    def sample(self, minute, contacts):
        day = (minute - 7 * 60) // 1440
        new_day = self.day is not None and day > self.day
        self.day = day
        nearby = {}
        for contact, scores, mood in contacts:
            started, old_scores, old_mood, mentioned = self.contacts.get(contact, (minute, scores, mood, False))
            reason = None
            if max(abs(old - new) for old, new in zip(old_scores, scores)) >= 5:
                reason, old_scores = "relationship_shift", scores
            elif old_mood and mood and mood != old_mood:
                reason = "mood_change"
            elif minute - started >= 30 and not mentioned:
                reason, mentioned = "long_proximity", True
            elif new_day:
                reason = "new_day"
            nearby[contact] = (started, old_scores, mood, mentioned)
            if reason:
                yield contact, reason
        self.contacts = nearby


TOPICS = {
    "relationship_shift": "Кажется, между нами что-то изменилось. Можно поговорить?",
    "long_proximity": "Мы уже давно рядом, а я так и не спросил: как ты?",
    "mood_change": "У меня переменилось настроение. Есть минутка поговорить?",
    "new_day": "Как думаешь, что нам принесёт этот день?",
    "first_message": "Есть минутка? Мне захотелось тебе написать.",
}
