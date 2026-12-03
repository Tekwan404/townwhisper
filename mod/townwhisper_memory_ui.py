"""Read the latest exchanges on the phone."""
import services

from townwhisper_branch import current_branch
from townwhisper_diagnostics import log
from townwhisper_forms import service_request
from townwhisper_native_speech import show_game_memory
from townwhisper_settings import current, get_setting


def outcome_labels(entry):
    kind, status = entry.get("promise_kind"), entry.get("promise_status")
    if kind == "visit" and status == "fulfilled":
        yield "Визит состоялся"
    elif kind == "phone_message" and status == "fulfilled":
        yield "Сообщение доставлено"
    elif status in ("pending", "claimed", "unfulfilled", "handed_off"):
        yield {"pending": "Запланировано", "claimed": "В обработке", "unfulfilled": "Не выполнено",
               "handed_off": "Передано игре"}[status]
    action = {"hug": "Объятие", "high_five": "Дать пять"}.get(entry.get("action"))
    action_outcome = {"queued": "в очереди", "rejected": "отклонено"}.get(entry.get("action_outcome"))
    if action and action_outcome:
        yield "{} · {}".format(action, action_outcome)


def open_memory_panel(actor, recipient, from_hub=False, profile_key=None, profile_current=None):
    from phase0_dialogue import read_local_token, show_native_notice, sim_name, valid_token

    zone, branch, token = services.current_zone(), current_branch(services), read_local_token()
    title = "Память · " + sim_name(recipient)

    def notify(text):
        log("MEMORY_ERROR" if "[" in text else "MEMORY_OPEN", text, "sim_id=" + str(recipient.sim_id))
        show_native_notice(actor, recipient, title, text)

    if not get_setting("memory_panel") and not from_hub:
        notify("Включите память пары в настройках телефона [MEM-01].")
        return False
    if branch is None or not valid_token(token):
        notify("Откройте сохранённую игру с настроенным локальным сервисом [MEM-02].")
        return False
    scope = {"branch_id": branch, "actor_sim_id": str(actor.sim_id), "sim_id": str(recipient.sim_id)}

    def valid():
        return (current(actor, zone) and current_branch(services) == branch
                and (profile_current is None or profile_current()))

    def unavailable():
        notify("Экран памяти не загрузился [UI-01].")

    def render(result):
        if result is None:
            notify("Нет связи с сервисом памяти [NET-01].")
            return
        lines = []
        for entry in result["entries"]:
            exchange = [*outcome_labels(entry), entry["player_message"][:45], entry["recipient_reply"][:60]]
            if entry.get("promise_subject"):
                exchange.append(entry["promise_subject"][:24])
            lines.append("\n".join(exchange))
        summary = "\n\n".join(lines) or "Записей пока нет."
        summary = summary.replace("|", "｜").replace("%", "％").encode("utf-8")[:1500].decode("utf-8", "ignore")
        if not show_game_memory(actor, title, summary, valid, unavailable, profile_key=profile_key):
            unavailable()

    notify("Загружаем память пары.")
    service_request(actor, "/v1/memory/entries", scope, token, valid, render)
    return True
