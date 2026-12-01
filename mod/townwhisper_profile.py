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

from phase0_context import collect_context
from phase0_dialogue import CHAT_TIMEOUT_SECONDS, localized, read_local_token, request_async, show_reply, sim_name, valid_token
from phase0_wire import exchange_memory
from townwhisper_branch import current_branch
from townwhisper_contacts import describe_relationship


def open_profile(actor, recipient):
    zone = services.current_zone()
    token = read_local_token()
    branch = current_branch(services)
    if not valid_token(token) or branch is None:
        show_reply(actor, "Память · Townwhisper", "Откройте сохранённую игру с настроенным локальным сервисом.")
        return False
    title = "Профиль · " + sim_name(recipient)
    snapshot = collect_context(actor, recipient, RelationshipTrack.FRIENDSHIP_TRACK, RelationshipTrack.ROMANCE_TRACK)
    profile = []
    relationship = snapshot.get("relationship")
    if relationship:
        profile.append(describe_relationship(relationship["friendship"], relationship["romance"]))
    if snapshot.get("personality_traits"):
        profile.append("Черты: " + ", ".join(snapshot["personality_traits"][:6]))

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
