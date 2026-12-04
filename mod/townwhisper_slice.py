import os
import re


ADULT_AGES = frozenset(("YOUNGADULT", "ADULT", "ELDER"))


def adult_pair(actor_age, recipient_age):
    return actor_age in ADULT_AGES and recipient_age in ADULT_AGES


def dev_enabled(environment=None):
    if environment is None:
        environment = os.environ
    return environment.get("TOWNWHISPER_DEV") == "1"


def player_text(text):
    return re.sub(r" \[[A-Z]+(?:-[A-Z]+)*-\d+\]", "", text)
