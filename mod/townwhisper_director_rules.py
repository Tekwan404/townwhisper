class InitiativeBudget:
    def __init__(self, cooldown=120, limit=3):
        self.cooldown = cooldown
        self.limit = limit
        self.contacts = set()
        self.last = None

    def allow(self, now, contact):
        if len(self.contacts) >= self.limit or contact in self.contacts:
            return False
        if self.last is not None and now - self.last < self.cooldown:
            return False
        self.contacts.add(contact)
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
