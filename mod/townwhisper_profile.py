import queue
import time

import alarms
import clock
import services
from distributor.shared_messages import IconInfoData
from relationships.relationship_track import RelationshipTrack
from sims4.collections import AttributeDict
from ui.ui_dialog_generic import UiDialogTextInputOkCancel
from ui.ui_text_input import UiTextInput, _TextInputLengthFixed

from phase0_context import collect_context, collect_scene
from phase0_dialogue import CHAT_TIMEOUT_SECONDS, localized, read_local_token, request_async, show_reply, sim_name, valid_token
from phase0_wire import exchange_memory, post_json
from townwhisper_branch import current_branch
from townwhisper_contacts import describe_relationship
from townwhisper_diagnostics import log


_pending_erase = None


def erase_memory(actor, recipient, mode):
    from uuid import uuid4

    from phase0_dialogue import show_native_notice
    from townwhisper_native_speech import show_game_confirmation

    global _pending_erase
    zone, branch, token = services.current_zone(), current_branch(services), read_local_token()
    if branch is None or not valid_token(token):
        show_native_notice(actor, recipient, "Память Townwhisper", "Нужна сохранённая игра и локальный сервис [MEM-02].")
        return False

    def valid():
        active = services.active_sim_info()
        return services.current_zone() is zone and active is actor and current_branch(services) == branch

    title = "Отменить последний обмен" if mode == "last" else "Сбросить память пары"
    key = uuid4().hex
    _pending_erase = (key, actor, recipient, token, branch, mode, valid)
    fallback = lambda: show_native_notice(actor, recipient, title, "Подтверждение не открылось [UI-01].")
    if not show_game_confirmation(actor, key, title, sim_name(recipient), valid, fallback):
        fallback()
        return False
    return True


def confirm_erase(key):
    from phase0_dialogue import show_native_notice
    from townwhisper_forms import service_request

    global _pending_erase
    pending = _pending_erase
    if pending is None or key != pending[0] or not pending[-1]():
        return
    _pending_erase = None
    _, actor, recipient, token, branch, mode, valid = pending

    def notify(text):
        show_native_notice(actor, recipient, "Память Townwhisper", text)

    def done(result):
        if result is None:
            notify("Сервис не подтвердил удаление [NET-01].")
        else:
            log("MEMORY_ERASE_OK", "Память пары обновлена", mode)
            notify("Удалено записей: {}.".format(result["erased"]))

    notify("Удаление принято.")
    log("MEMORY_ERASE", "Удаление подтверждено", mode)
    scope = {"branch_id": branch, "actor_sim_id": str(actor.sim_id), "sim_id": str(recipient.sim_id), "mode": mode}
    service_request(actor, "/v1/memory/erase", scope, token, valid, done)


def open_profile(actor, recipient):
    from phase0_dialogue import show_native_notice
    from townwhisper_native_speech import show_game_profile
    from townwhisper_settings import current

    zone = services.current_zone()
    title = sim_name(recipient)
    detail = "sim_id=" + str(recipient.sim_id)
    show_native_notice(actor, recipient, "Townwhisper", "Открываем профиль.")
    try:
        snapshot = collect_context(actor, recipient, RelationshipTrack.FRIENDSHIP_TRACK, RelationshipTrack.ROMANCE_TRACK)
        details = []
        scores = snapshot.get("relationship", {})
        if "friendship" in scores and "romance" in scores:
            details.append(describe_relationship(scores["friendship"], scores["romance"]))
        if snapshot.get("personality_traits"):
            details.append("Черты: " + ", ".join(snapshot["personality_traits"][:6]))
        if snapshot.get("mood"):
            details.append("Настроение: " + snapshot["mood"])
        summary = "\n\n".join(details) or "У этого сима пока нет доступных сведений."
    except (AttributeError, TypeError, ValueError, RuntimeError):
        log("PROFILE_ERROR", "Профиль сима недоступен [PF-01]", detail)
        show_native_notice(actor, recipient, "Профиль Townwhisper", "Не удалось получить сведения об этом симе [PF-01].")
        return False

    def fallback():
        log("PROFILE_ERROR", "Экран профиля недоступен [UI-01]", detail)
        show_native_notice(actor, recipient, title, "Профиль не открылся [UI-01].")

    log("PROFILE_LOCAL", "Локальный профиль прочитан", detail)
    if not show_game_profile(actor, title, summary, lambda: current(actor, zone), fallback):
        fallback()
    return True


def open_snapshot(actor, recipient):
    zone = services.current_zone()
    token = read_local_token()
    branch = current_branch(services)
    if not valid_token(token) or branch is None:
        show_reply(actor, "Память · Townwhisper", "Откройте сохранённую игру с настроенным локальным сервисом.")
        return False
    title = "Профиль · " + sim_name(recipient)
    snapshot = collect_context(actor, recipient, RelationshipTrack.FRIENDSHIP_TRACK, RelationshipTrack.ROMANCE_TRACK)
    try:
        collect_scene(snapshot, recipient, (actor,))
    except (AttributeError, TypeError, ValueError):
        pass
    profile = []
    relationship = snapshot.get("relationship")
    if relationship:
        profile.append(describe_relationship(relationship["friendship"], relationship["romance"]))
    if snapshot.get("personality_traits"):
        profile.append("Черты: " + ", ".join(snapshot["personality_traits"][:6]))
    if snapshot.get("mood"):
        profile.append("Настроение: " + snapshot["mood"] + (
            " · " + snapshot["mood_reason"] if snapshot.get("mood_reason") else ""
        ))
    if snapshot.get("careers"):
        profile.append("Карьера: " + ", ".join(snapshot["careers"]))
    moment = " · ".join(snapshot[key] for key in ("location", "game_time") if snapshot.get(key))
    if moment:
        profile.append(moment)
    if snapshot.get("needs"):
        labels = {"hunger": "голод", "energy": "энергия", "bladder": "туалет",
                  "fun": "досуг", "social": "общение", "hygiene": "гигиена"}
        profile.append("Потребности: " + ", ".join(
            "{} {:.0f}".format(labels[need], value) for need, value in snapshot["needs"].items()
        ))

    def valid_context():
        active = services.active_sim_info()
        return (zone is services.current_zone() and active is not None and actor.sim_id == active.sim_id
                and services.sim_info_manager().get(recipient.sim_id) is recipient)

    def request_history(query):
        if not valid_context() or branch != current_branch(services):
            return
        pending = request_async(exchange_memory, {
            "branch_id": branch, "actor_sim_id": str(actor.sim_id),
            "sim_id": str(recipient.sim_id), "query": query,
        }, token)
        deadline = time.monotonic() + CHAT_TIMEOUT_SECONDS

        def finish(alarm):
            if not valid_context():
                alarms.cancel_alarm(alarm)
                return
            try:
                turns = pending.get_nowait()
            except queue.Empty:
                if time.monotonic() >= deadline:
                    alarms.cancel_alarm(alarm)
                    show_reply(actor, title, "Сервис памяти не ответил.", portrait=recipient)
                return
            alarms.cancel_alarm(alarm)
            if branch != current_branch(services):
                return
            if isinstance(turns, str):
                show_reply(actor, title, "Сервис памяти недоступен.", portrait=recipient)
                return
            show_history(turns, query)

        alarms.add_alarm_real_time(
            actor, clock.interval_in_real_seconds(1), finish, repeating=True, cross_zone=False
        )

    def show_history(turns, query):
        lines = list(profile)
        lines.append("Результаты поиска" if query else "Последние разговоры")
        for turn in turns:
            lines.append("Вы: {}\n{}: {}".format(
                turn["player_message"][:90], sim_name(recipient), turn["recipient_reply"][:120]
            ))
        if not turns:
            lines.append("В этой ветке ничего не найдено.")
        lines.append("Введите слово или фразу для поиска.")
        length = _TextInputLengthFixed.TunableFactory(locked_args={"max_length": 80}).default
        field = UiTextInput.TunableFactory(locked_args={"sort_order": 0, "length_restriction": length}).default
        dialog = UiDialogTextInputOkCancel.TunableFactory().default(
            actor, title=localized(title), text=localized("\n\n".join(lines)),
            text_ok=localized("Найти"), text_cancel=localized("Закрыть"),
            text_inputs=AttributeDict(query=field),
        )

        def on_search(response):
            if response.accepted:
                request_history(response.text_input_responses.get("query", "").strip()[:80])

        dialog.show_dialog(on_response=on_search, icon_override=IconInfoData(obj_instance=recipient))

    request_history("")
    return True
