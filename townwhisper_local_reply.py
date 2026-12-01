import re


def local_reply(message, friendship, previous_turns):
    words = set(re.findall(r"[^\W\d_]+", message.casefold()))
    if not re.search(r"[а-яё]", message, re.IGNORECASE):
        if words & {"hi", "hello", "hey"}:
            return "Hey! Good to see you. How are you?" if friendship >= 60 else "Hi! How's your day going?"
        if words & {"thanks", "thank"}:
            return "You're welcome."
        return "Can you tell me a bit more?" if message.endswith("?") else "What happened next?"
    if words & {"привет", "здравствуй", "здравствуйте", "приветик"}:
        if friendship >= 60:
            return "Привет! Как здорово тебя видеть. Как у тебя дела?"
        if friendship < -20:
            return "Привет. Ты хотел о чём-то поговорить?"
        return "Привет! Как проходит твой день?"
    if words & {"спасибо", "благодарю"}:
        return "Да не за что."
    if words & {"пока", "прощай"} and len(words) <= 3:
        return "До встречи!"
    if words & {"грустно", "тяжело", "устал", "устала"}:
        return "Хочешь рассказать, что случилось? Я могу просто послушать."
    if previous_turns and words & {"почему", "зачем", "правда"}:
        return "Я задумался над тем, что ты сказал. Что ты сам об этом думаешь?"
    if message.rstrip().endswith("?"):
        return "Хороший вопрос. А что ты думаешь?"
    return "И что было дальше?" if previous_turns else "Расскажешь чуть подробнее?"
