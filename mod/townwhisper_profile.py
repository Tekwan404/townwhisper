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


def erase_memory(actor, recipient, mode):
    from ui.ui_dialog import UiDialogOkCancel

    zone = services.current_zone()
    branch = current_branch(services)
    token = read_local_token()
    if branch is None or not valid_token(token):
        show_reply(actor, "Память · Townwhisper", "Для удаления нужна сохранённая игра и локальный сервис.")
        return False
    title = "Отменить последний обмен" if mode == "last" else "Сбросить память пары"
    dialog = UiDialogOkCancel.TunableFactory().default(
        actor, title=localized(title), text=localized("Удалить историю для этой пары в текущей ветке?"),
        text_ok=localized("Удалить"), text_cancel=localized("Отмена"),
    )

    def is_current():
        active = services.active_sim_info()
        return services.current_zone() is zone and active is actor and current_branch(services) == branch

    def on_confirm(response):
        if not response.accepted or not is_current():
            return
        pending = request_async(lambda payload, auth: post_json("/v1/memory/erase", payload, auth), {
            "branch_id": branch, "actor_sim_id": str(actor.sim_id), "sim_id": str(recipient.sim_id), "mode": mode,
        }, token)
        deadline = time.monotonic() + 10

        def finish(alarm):
            if not is_current():
                alarms.cancel_alarm(alarm)
                return
            try:
                result = pending.get_nowait()
            except queue.Empty:
                if time.monotonic() < deadline:
                    return
                result = None
            alarms.cancel_alarm(alarm)
            message = "Не удалось удалить записи." if not isinstance(result, dict) else (
                "Удалено записей: {}.".format(result.get("erased", 0))
            )
            show_reply(actor, title, message, portrait=recipient)

        alarms.add_alarm_real_time(actor, clock.interval_in_real_seconds(.5), finish, repeating=True, cross_zone=False)

    dialog.show_dialog(on_response=on_confirm, icon_override=IconInfoData(obj_instance=recipient))
    return True


def open_profile(actor, recipient):
    from phase0_dialogue import show_native_notice
    from townwhisper_native_speech import show_game_profile
    from townwhisper_settings import current

    zone = services.current_zone()
    title = sim_name(recipient)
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
        show_native_notice(actor, recipient, "Профиль Townwhisper", "Не удалось получить сведения об этом симе.")
        return False

    def fallback():
        show_native_notice(actor, recipient, title, summary)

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
