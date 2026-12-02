import services

from townwhisper_branch import current_branch
from townwhisper_forms import confirm, service_request, text_form
from townwhisper_native_speech import show_hub_status
from townwhisper_settings import current, get_setting


def open_memory_panel(actor, recipient, from_hub=False):
    from phase0_dialogue import read_local_token, show_reply, sim_name, valid_token
    from townwhisper_profile import open_snapshot

    zone, branch, token = services.current_zone(), current_branch(services), read_local_token()
    title = "Память · " + sim_name(recipient)
    if branch is None or not valid_token(token):
        show_reply(actor, title, "Откройте сохранённую игру с настроенным локальным сервисом.")
        return False
    scope = {"branch_id": branch, "actor_sim_id": str(actor.sim_id), "sim_id": str(recipient.sim_id)}

    def valid():
        return current(actor, zone) and (from_hub or get_setting("memory_panel")) and current_branch(services) == branch

    def search(query="", offset=0):
        if from_hub:
            show_hub_status(actor, "memory", "loading", valid)
        service_request(actor, "/v1/memory/entries", dict(scope, query=query, offset=offset), token, valid,
                        lambda result: show_entries(result, query, offset))

    def show_entries(result, query, offset):
        if from_hub:
            state = "error" if result is None else "empty" if not result["entries"] else "idle"
            show_hub_status(actor, "memory", state, valid)
        if result is None:
            show_reply(actor, title, "Сервис памяти недоступен.")
            return
        entries = result["entries"]
        lines = ["Поиск: " + query if query else "Последние записи"]
        for number, entry in enumerate(entries, 1):
            initiator = actor if entry["actor_sim_id"] == scope["actor_sim_id"] else recipient
            respondent = recipient if initiator is actor else actor
            summary = entry.get("memory")
            subtitle = "Воспоминание: " + summary[:130] + "\n" if summary else ""
            if entry.get("promise_status"):
                labels = {"pending": "запланировано", "claimed": "доставка", "fulfilled": "выполнено",
                          "unfulfilled": "невыполнено", "handed_off": "передано игре"}
                status = labels[entry["promise_status"]]
                subtitle = f"Обещание ({status}): {entry['promise_subject'][:130]}\n"
            player_line = "" if entry["autonomous"] else f"{sim_name(initiator)}: {entry['player_message'][:75]}\n"
            lines.append(f"{number}. {subtitle}{player_line}{sim_name(respondent)}: {entry['recipient_reply'][:100]}")
        if not entries:
            lines.append("Записей нет.")
        commands = ["Введите запрос для поиска или номер записи для удаления.", "Досье: 0."]
        if result["has_more"]:
            commands.append("Далее: +.")
        if offset:
            commands.append("Назад: -.")

        def submit(values):
            if not valid():
                return
            value = values["query"]
            if value == "0":
                open_snapshot(actor, recipient)
            elif value == "+" and result["has_more"]:
                search(query, offset + 6)
            elif value == "-" and offset:
                search(query, offset - 6)
            elif value in tuple(str(n) for n in range(1, len(entries) + 1)):
                erase(entries[int(value) - 1]["operation_id"], query)
            else:
                search(value)

        text_form(actor, title, "\n\n".join(lines + [" ".join(commands)]),
                  (("query", 80, "Запрос или номер"),), submit, button="Открыть", portrait=recipient)

    def erase(operation, query):
        def remove():
            def finished(result):
                if result is None:
                    show_reply(actor, title, "Не удалось удалить запись.")
                else:
                    search(query)

            service_request(actor, "/v1/memory/erase", dict(scope, mode="entry", operation_id=operation),
                            token, valid, finished)

        confirm(actor, title, "Удалить этот обмен и связанное воспоминание или обещание?", "Удалить", remove)

    search()
    return True
