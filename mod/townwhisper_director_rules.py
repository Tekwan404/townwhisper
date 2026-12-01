class InitiativeBudget:
    def __init__(self, cooldown=120, limit=3, window=3600):
        self.cooldown = cooldown
        self.limit = limit
        self.window = window
        self.contacts = {}
        self.last = None

    def allow(self, now, contact):
        self.contacts = {pair: when for pair, when in self.contacts.items() if now - when < self.window}
        if len(self.contacts) >= self.limit or contact in self.contacts:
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
