import queue
import threading
import time
import uuid
from html import escape
from urllib.error import HTTPError, URLError

import alarms
import clock
import services
import sims4.commands
from distributor.shared_messages import IconInfoData
from relationships.relationship_track import RelationshipTrack
from sims4.localization import LocalizationHelperTuning
from ui.ui_dialog import UiDialogOk

from phase0_context import character_name, collect_context, collect_scene
from phase0_wire import HTTP_TIMEOUT_SECONDS, MAX_PROMPT_LENGTH, exchange, exchange_scene, normalize_prompt
from townwhisper_branch import current_branch, local_data_path
from townwhisper_in_person import (
    nearby_speakers, reserve_conversation_floor, start_conversation, within_talking_distance,
)
from townwhisper_diagnostics import log
from townwhisper_native_speech import show_anchored_speech, show_game_composer
from townwhisper_settings import get_setting
from townwhisper_outcome import apply_outcome, are_adults


_chat_alarm = None
_chat_context = None
_composer = None
_route_alarm = None
_route_context = None
_live_conversation = None
CHAT_TIMEOUT_SECONDS = HTTP_TIMEOUT_SECONDS + 3



class LiveConversation:
    WAIT_WINDOW = 52
    REPLY_WINDOW = 18
    # The HUD may still be showing the player and two earlier group replies.
    GROUP_PRESENT_WINDOW = 65
    DRAFT_WINDOW = 30

    def __init__(self, actor, context, token, style, group):
        self.actor, self.context, self.token = actor, context, token
        self.style, self.group = style, group
        self.scene_id = str(uuid.uuid4())
        self.speaker_operations = {}
        self.operation_id = None
        self.button_key = None
        self.button_ready = False
        self.alarm = None
        self.deadline = 0

    def reserve(self, seconds):
        self.deadline = time.monotonic() + seconds
        if self.alarm is None:
            self.alarm = alarms.add_alarm_real_time(
                self.actor, clock.interval_in_real_seconds(2), self.update, repeating=True, cross_zone=True
            )

    def update(self, _alarm):
        if time.monotonic() >= self.deadline or not is_current_context(self.context):
            self.close("expired")
            return
        reason = reserve_conversation_floor(self.actor, self.context[2])
        if reason:
            self.close(reason)

    def close(self, reason):
        global _live_conversation
        if self.alarm is not None:
            alarms.cancel_alarm(self.alarm)
            self.alarm = None
        if _live_conversation is self:
            _live_conversation = None
            log("CONVERSATION_RELEASE", "Симы свободны продолжить свои дела", "scene={} {}".format(self.scene_id, reason))

    def answer(self, operation_id, wait_for_group=False):
        self.operation_id = operation_id
        self.button_key = uuid.uuid4().hex
        self.button_ready = False
        self.reserve(self.GROUP_PRESENT_WINDOW if wait_for_group else self.REPLY_WINDOW)
        return self.button_key

    def matches_reply(self, key):
        return bool(self.button_key and key == "r" + self.button_key)


def current_conversation(context):
    conversation = _live_conversation
    if (conversation is not None and conversation.context == context
            and time.monotonic() < conversation.deadline and is_current_context(context)):
        return conversation
    return None


def start_live_window(conversation, style, group):
    global _live_conversation
    if _live_conversation is not None and _live_conversation is not conversation:
        _live_conversation.close("changed_partner")
    conversation.button_key = None
    conversation.style, conversation.group = style, group
    _live_conversation = conversation
    conversation.reserve(conversation.WAIT_WINDOW)
    conversation.update(conversation.alarm)
    if _live_conversation is conversation:
        log("CONVERSATION_WAIT", "Пара ждёт ответа", "scene=" + conversation.scene_id)


@sims4.commands.Command("townwhisper.reply_ready", command_type=sims4.commands.CommandType.Live)
def reply_bubble_ready(key: str = "", _connection=None):
    conversation = _live_conversation
    if conversation is None or not conversation.matches_reply(key) or conversation.button_ready:
        return
    context = conversation.context
    if current_conversation(context) is not conversation or current_branch(services) != context[4]:
        return
    conversation.button_ready = True
    conversation.reserve(conversation.REPLY_WINDOW)
    log("CONVERSATION_REPLY_READY", "Интерфейс открыл кнопку продолжения", "scene=" + conversation.scene_id)


@sims4.commands.Command("townwhisper.continue", command_type=sims4.commands.CommandType.Live)
def continue_live_conversation(key: str = "", _connection=None):
    conversation = _live_conversation
    if conversation is None or not conversation.matches_reply(key):
        actor = services.active_sim_info()
        if actor is not None:
            show_native_notice(actor, actor, "Townwhisper", "Окно ответа закрылось. Выберите сима для новой реплики [CHAT-04].")
        return
    context = conversation.context
    left, right = conversation.actor.get_sim_instance(), context[2].get_sim_instance()
    if (current_conversation(context) is None or current_branch(services) != context[4]
            or left is None or right is None or not within_talking_distance(left, right)):
        conversation.close("stale_reply")
        show_native_notice(conversation.actor, context[2], "Townwhisper", "Собеседник уже отошёл [CHAT-04].")
        return
    conversation.update(conversation.alarm)
    if _live_conversation is not conversation:
        show_native_notice(conversation.actor, context[2], "Townwhisper", "Беседа уступила игровому действию [CHAT-04].")
        return
    if show_chat(conversation.actor, context[2], context[1], conversation.token, conversation.operation_id,
                 previous_branch=context[4], group=conversation.group, default_style=conversation.style):
        conversation.button_key = None
        conversation.reserve(conversation.DRAFT_WINDOW)
        log("CONVERSATION_CONTINUE", "Открыта следующая реплика", "scene=" + conversation.scene_id)

def active_context():
    sim_info = services.active_sim_info()
    zone = services.current_zone()
    if sim_info is None or zone is None:
        raise ValueError("Load a household and select a Sim")
    return str(sim_info.sim_id), zone


def request_reply(exchange_request, payload, token, result):
    try:
        result.put(exchange_request(payload, token))
    except HTTPError as error:
        with error:
            result.put({
                401: "auth_error",
                403: "forbidden",
                404: "not_found",
                409: "conflict",
                422: "validation_error",
                424: "model_unavailable",
                502: "model_error",
                504: "model_error",
            }.get(error.code, "service_unavailable"))
    except (TimeoutError, URLError) as error:
        timeout = isinstance(getattr(error, "reason", error), TimeoutError)
        result.put("request_timeout" if timeout else "service_unavailable")
    except (OSError, ValueError, RuntimeError) as error:
        log("HTTP_WORKER_ERROR", "Локальный запрос завершился ошибкой", type(error).__name__)
        result.put("service_unavailable")
    except Exception as error:
        log("HTTP_WORKER_ERROR", "Неожиданная ошибка локального запроса", type(error).__name__)
        result.put("service_unavailable")


def request_async(exchange_request, payload, token):
    result = queue.Queue(maxsize=1)
    threading.Thread(target=request_reply, args=(exchange_request, payload, token, result), daemon=True).start()
    return result


def turn_payload(sim_id, prompt, actor_sim_id=None, game_context=None, previous_operation_id=None,
                 branch_id=None, style=None, scene_id=None, autonomous=False):
    payload = {
        "schema_version": 1,
        "operation_id": str(uuid.uuid4()),
        "sim_id": sim_id,
        "prompt": prompt,
    }
    if actor_sim_id is not None:
        payload["actor_sim_id"] = actor_sim_id
    if game_context is not None:
        payload["game_context"] = game_context
    if previous_operation_id is not None:
        payload["previous_operation_id"] = previous_operation_id
    if branch_id is not None:
        payload["branch_id"] = branch_id
    if style is not None:
        payload["speech_style"] = style
    if scene_id is not None:
        payload["scene_id"] = scene_id
    if autonomous:
        payload["autonomous"] = True
    return payload


def dialogue_error(reason):
    if reason == "request_timeout":
        return "Сервис не подтвердил ответ за {} с [NET-02].".format(CHAT_TIMEOUT_SECONDS)
    if reason == "model_unavailable":
        return "Модель не подключена [LLM-01]."
    if reason == "model_error":
        return "Собеседник не смог ответить. Попробуйте ещё раз [LLM-02]."
    return "Нет связи с сервисом Townwhisper [NET-01]."


def valid_token(token):
    return len(token) == 64 and all(ch in "0123456789abcdef" for ch in token)


def open_pie_chat(actor, recipient):
    return open_player_chat(actor, recipient, requires_instance=True)


def open_phone_chat(actor, recipient, description):
    return open_player_chat(actor, recipient, requires_instance=recipient.get_sim_instance() is not None,
                            description=description)


def read_local_token():
    path = local_data_path("local-token.txt")
    try:
        return path.read_text(encoding="ascii").strip() if path else ""
    except (OSError, UnicodeError):
        return ""


def open_player_chat(actor, recipient, requires_instance, description=None, invitation_kind=None, group=False, default_style="normal"):
    zone = services.current_zone()
    active = services.active_sim_info()
    detail = "actor={} sim_id={}".format(actor.sim_id, recipient.sim_id)

    def rejected(code, message):
        log("COMPOSE_REJECT", message + " [" + code + "]", detail)
        show_native_notice(actor, recipient, "Townwhisper", message + " [" + code + "].")
        return False

    if zone is None or active is None or actor.sim_id != active.sim_id or actor.sim_id == recipient.sim_id:
        return rejected("CHAT-02", "Выберите другого сима в режиме жизни")
    if requires_instance and recipient.get_sim_instance() is None:
        return rejected("CHAT-03", "Собеседника уже нет на участке")
    token = read_local_token()
    if not valid_token(token):
        return rejected("NET-03", "Локальный ключ подключения не найден. Запустите сервер Townwhisper")
    branch = current_branch(services)
    live = current_conversation((str(actor.sim_id), zone, recipient, requires_instance, branch))
    result = show_chat(actor, recipient, zone, token, live.operation_id if live else None, previous_branch=branch,
                       requires_instance=requires_instance, description=description, invitation_kind=invitation_kind,
                       group=group, default_style=default_style)
    if result:
        if live is not None:
            live.button_key = None
            live.reserve(live.DRAFT_WINDOW)
        log("COMPOSE_OPEN", "Открываем поле для реплики", detail + " style={} group={}".format(default_style, group))
        show_native_notice(actor, recipient, "Townwhisper", "Открываем поле для реплики.")
    return result


def is_current_owner(context):
    try:
        sim_id, zone = active_context()
    except ValueError:
        return False
    return sim_id == context[0] and zone is context[1]


def is_current_context(context):
    if not is_current_owner(context):
        return False
    recipient = context[2]
    return (recipient.get_sim_instance() is not None if context[3] else
            services.sim_info_manager().get(recipient.sim_id) is recipient)


def sim_name(sim_info):
    return character_name(sim_info) or "Собеседник"


def localized(value):
    def localize(*_tokens):
        return LocalizationHelperTuning.get_raw_text(escape(value, quote=False))
    return localize


def show_reply(sim_info, title, body, portrait=None):
    dialog = UiDialogOk.TunableFactory().default(
        sim_info, title=localized(title), text=localized(body)
    )
    dialog.show_dialog(icon_override=IconInfoData(obj_instance=portrait or sim_info))


def clear_chat_alarm():
    global _chat_alarm, _chat_context
    if _chat_alarm is not None:
        alarms.cancel_alarm(_chat_alarm)
    _chat_alarm = None
    _chat_context = None


def send_chat(sim_info, context, token, prompt, previous_operation_id, style="normal", autonomous=False, group=False):
    global _chat_alarm, _chat_context
    recipient = context[2]
    listeners = [recipient]
    if group and not autonomous and context[3] and style in ("normal", "shout") and sim_info is not recipient:
        actor_sim, target_sim = sim_info.get_sim_instance(), recipient.get_sim_instance()
        if actor_sim is not None and target_sim is not None:
            listeners = nearby_speakers(actor_sim, target_sim, services.sim_info_manager().instanced_sims_gen())
    listeners_by_turn = []
    turns = []
    live = current_conversation(context) if context[3] and not autonomous else None
    if context[3] and not autonomous and live is None:
        live = LiveConversation(sim_info, context, token, style, group)
    scene_id = live.scene_id if live is not None else str(uuid.uuid4())
    for listener in listeners:
        try:
            game_context = collect_context(
                sim_info, listener, RelationshipTrack.FRIENDSHIP_TRACK, RelationshipTrack.ROMANCE_TRACK
            )
        except (AttributeError, TypeError, ValueError):
            continue
        try:
            collect_scene(game_context, listener, [sim_info, *listeners])
        except (AttributeError, TypeError, ValueError):
            pass
        listener_context = (context[0], context[1], listener, context[3], context[4])
        earlier = previous_operation_id if listener is recipient else None
        if earlier is None and live is not None:
            earlier = live.speaker_operations.get(listener.sim_id)
        turns.append(turn_payload(
            str(listener.sim_id), prompt, actor_sim_id=context[0], game_context=game_context,
            previous_operation_id=earlier, branch_id=context[4], style=style, scene_id=scene_id, autonomous=autonomous,
        ))
        language = get_setting("reply_language")
        if language in ("ru", "en"):
            turns[-1]["reply_language"] = language
        if autonomous:
            turns[-1]["autonomy_limit"] = get_setting("autonomy_limit")
        if context[4] and get_setting("story_notes"):
            turns[-1]["use_story"] = True
        if context[4] and get_setting("promises"):
            from townwhisper_promise_ui import add_promise_context
            add_promise_context(turns[-1])
        listeners_by_turn.append(listener_context)
    if not turns:
        log("DIALOGUE_CONTEXT_ERROR", "Не удалось собрать игровой контекст")
        show_reply(sim_info, "Контекст сима недоступен", "Выберите другого сима и повторите попытку.")
        return False
    route = "/v1/dialogue/scene" if len(turns) > 1 else "/v1/dialogue/turn"
    if context[3] and not autonomous:
        start_live_window(live, style, group)
    started_at = time.monotonic()
    deadline = started_at + CHAT_TIMEOUT_SECONDS
    waiting_shown = False

    def check_reply(_alarm):
        nonlocal waiting_shown
        if not is_current_owner(context) or (context[4] and context[4] != current_branch(services)):
            clear_chat_alarm()
            return
        try:
            response = result.get_nowait()
        except queue.Empty:
            now = time.monotonic()
            if now >= deadline:
                clear_chat_alarm()
                live = current_conversation(context)
                if live:
                    live.close("request_timeout")
                if not autonomous:
                    log("DIALOGUE_TIMEOUT", "Истекло ожидание ответа", route)
                    show_native_notice(sim_info, recipient, "Townwhisper",
                                       "Ответ не пришёл за {} с [NET-02].".format(CHAT_TIMEOUT_SECONDS))
            elif not autonomous and not waiting_shown and now - started_at >= 4:
                waiting_shown = True
                show_native_notice(sim_info, recipient, "Townwhisper", "Ждём ответ собеседника…")
            return
        clear_chat_alarm()
        if isinstance(response, str):
            live = current_conversation(context)
            if live:
                live.close("request_failed")
            log("DIALOGUE_ERROR", dialogue_error(response), route)
            if not autonomous:
                show_native_notice(sim_info, recipient, "Townwhisper", dialogue_error(response))
            return
        replies = response if isinstance(response, list) else [response]
        log("DIALOGUE_OK", "Ответов получено: {}".format(len(replies)), route + " scene=" + scene_id)
        active = current_conversation(context)
        continuation = ""
        last_speaker = None
        paired_replies = list(zip(listeners_by_turn, replies))
        if active is not None and active.scene_id == scene_id:
            primary_operation = None
            speaker = sim_info.get_sim_instance()
            for listener_context, reply in paired_replies:
                listener = listener_context[2]
                active.speaker_operations[listener.sim_id] = reply["operation_id"]
                target = listener.get_sim_instance()
                if speaker is not None and target is not None and within_talking_distance(speaker, target):
                    last_speaker = listener
                    if listener is recipient:
                        primary_operation = reply["operation_id"]
            if primary_operation:
                group_bubbles = last_speaker is not recipient and get_setting("bubbles")
                continuation = active.answer(primary_operation, wait_for_group=group_bubbles)
        for listener_context, reply in paired_replies:
            if is_current_owner(listener_context):
                button = continuation if listener_context[2] is last_speaker else ""
                show_turn(sim_info, listener_context, reply, style, button, token=token)

    alarm = alarms.add_alarm_real_time(
        sim_info, clock.interval_in_real_seconds(1), check_reply, repeating=True, cross_zone=False
    )
    if alarm is None:
        if live is not None:
            live.close("alarm_unavailable")
        log("DIALOGUE_DISPATCH_ERROR", "Игра не создала таймер ожидания", route)
        show_native_notice(sim_info, recipient, "Townwhisper", "Игра не запустила ожидание ответа [CHAT-05].")
        return False
    _chat_alarm = alarm
    _chat_context = context
    try:
        result = request_async(exchange_scene, turns, token) if len(turns) > 1 else request_async(exchange, turns[0], token)
    except RuntimeError as error:
        clear_chat_alarm()
        if live is not None:
            live.close("worker_unavailable")
        log("DIALOGUE_DISPATCH_ERROR", "Не запустился поток отправки", type(error).__name__)
        show_native_notice(sim_info, recipient, "Townwhisper", "Не удалось отправить реплику [CHAT-05].")
        return False
    log("DIALOGUE_SEND", "Реплика отправлена, собеседников: {}".format(len(turns)), route + " scene=" + scene_id)
    return True


def start_autonomous_chat(actor, recipient, opening):
    global _composer, _route_alarm, _route_context
    if _composer is not None and not is_current_context(_composer[2]):
        _composer = None
    if _route_alarm is not None and not is_current_context(_route_context):
        alarms.cancel_alarm(_route_alarm)
        _route_alarm = _route_context = None
    if _chat_alarm is not None or _route_alarm is not None or _composer is not None:
        return False
    zone = services.current_zone()
    actor_sim, target_sim = actor.get_sim_instance(), recipient.get_sim_instance()
    if zone is None or actor_sim is None or target_sim is None or not within_talking_distance(actor_sim, target_sim):
        return False
    token = read_local_token()
    if not valid_token(token):
        return False
    return send_chat(actor, (str(actor.sim_id), zone, recipient, True, current_branch(services)),
                     token, opening, None, autonomous=True)


def report_action_receipt(actor, context, token, turn, outcome):
    from townwhisper_forms import service_request
    from townwhisper_outcome import last_world_outcome

    actor_id, _, recipient, _, branch = context
    world_detail = last_world_outcome()
    action_name = (
        world_detail["intent"]
        if isinstance(world_detail, dict) and world_detail.get("intent")
        else turn["action"]
    )
    detail = "{} operation={} sim_id={}".format(action_name, turn["operation_id"], recipient.sim_id)
    if outcome == "rejected":
        log("ACTION_REJECTED", "Игра отклонила действие из реплики [ACT-02]", detail)
    else:
        log("ACTION_QUEUED", "Игра приняла действие в очередь", detail)
    if not branch or not token:
        return

    payload = dict(branch_id=branch, actor_sim_id=actor_id, sim_id=str(recipient.sim_id),
                   operation_id=turn["operation_id"], action=action_name, outcome=outcome)
    if isinstance(world_detail, dict) and world_detail.get("reason"):
        payload["reason"] = world_detail["reason"]

    def valid():
        return is_current_owner(context) and current_branch(services) == branch

    def stored(result):
        if result and result.get("outcome") == outcome:
            log("ACTION_RECEIPT_OK", "Итог очереди сохранён в памяти пары", detail)
        else:
            log("ACTION_RECEIPT_ERROR", "Сервис не подтвердил запись итога [ACT-03]", detail)

    service_request(actor, "/v1/dialogue/action-receipt", payload, token, valid, stored)


def show_turn(sim_info, context, turn, style="normal", continuation="", token=None):
    _, _, recipient, _, branch_id = context
    title = sim_name(recipient)
    target = recipient.get_sim_instance()
    actor = sim_info.get_sim_instance()

    def can_present():
        if not is_current_owner(context) or recipient.get_sim_instance() is not target:
            return False
        return not context[3] or (actor is not None and sim_info.get_sim_instance() is actor
                                 and within_talking_distance(actor, target))

    if context[3] and (actor is None or target is None or not within_talking_distance(actor, target)):
        log("DIALOGUE_REPLY_NOTICE", "Собеседник отошёл, ответ передан уведомлением", str(recipient.sim_id))
        show_native_notice(sim_info, recipient, title, turn["reply"])
        return

    actions = context[3] and style not in ("thought", "whisper") and get_setting("actions")
    weighted = context[3] and style not in ("thought", "whisper") and get_setting("weighted_outcomes")

    def apply_effects():
        if not (actions or weighted) or not can_present() or current_branch(services) != branch_id:
            return
        try:
            outcome = apply_outcome(sim_info, recipient, turn, weighted=weighted, branch=branch_id, actions=actions)
        except (AttributeError, TypeError, ValueError, RuntimeError) as error:
            log("OUTCOME_ERROR", "Не удалось обработать последствия реплики", type(error).__name__)
            return
        if outcome:
            try:
                report_action_receipt(sim_info, context, token, turn, outcome)
            except (AttributeError, TypeError, ValueError, RuntimeError) as error:
                log("ACTION_RECEIPT_ERROR", "Не удалось передать итог очереди [ACT-03]", type(error).__name__)
        if outcome == "rejected":
            try:
                show_native_notice(sim_info, recipient, "Townwhisper", "Игра отклонила предложенное действие [ACT-02].")
            except (AttributeError, TypeError, ValueError, RuntimeError) as error:
                log("ACTION_NOTICE_ERROR", "Уведомление об отказе не показано", type(error).__name__)

    moods = {"joy": "Радость", "sadness": "Грусть", "anger": "Злость", "flirt": "Флирт",
             "embarrassment": "Смущение", "fear": "Страх", "boredom": "Скука", "surprise": "Удивление"}
    emotion = turn.get("emotion")
    if emotion == "flirt" and not are_adults(sim_info, recipient):
        emotion = "neutral"
    label = {"whisper": "Шёпот", "shout": "Крик", "thought": "Мысль"}.get(style) or moods.get(emotion)

    def fallback():
        show_native_notice(sim_info, recipient, title + (" · " + label if label else ""), turn["reply"])
        apply_effects()

    if not get_setting("bubbles") or not show_anchored_speech(
        sim_info, target, title, turn["reply"], emotion, can_present, style, fallback,
        continuation=continuation, on_presented=apply_effects if actions or weighted else None,
        bubble_style=get_setting("bubble_style"),
    ):
        fallback()


def show_native_notice(actor, recipient, title, text):
    from townwhisper_slice import player_text
    text = player_text(text)
    from ui.ui_dialog_notification import UiDialogNotification

    notification = UiDialogNotification.TunableFactory().default(
        actor, title=localized(title), text=localized(text),
        auto_delete_reason=UiDialogNotification.UiDialogNotificationAutoDeleteReason.LEAVE_LIVE_MODE,
    )
    notification.show_dialog(icon_override=IconInfoData(obj_instance=recipient))


def show_chat(
    sim_info, recipient, zone, token, previous_operation_id=None,
    requires_instance=True, description=None, previous_branch=None, invitation_kind=None, group=False, default_style="normal"
):
    global _composer, _route_alarm, _route_context
    if _route_alarm is not None:
        if is_current_context(_route_context):
            show_native_notice(sim_info, recipient, "Townwhisper", "Дождитесь, пока собеседник подойдёт.")
            return False
        alarms.cancel_alarm(_route_alarm)
        _route_alarm = _route_context = None
    if _chat_alarm is not None:
        if is_current_context(_chat_context):
            show_reply(sim_info, "Townwhisper", "Дождитесь ответа на предыдущую реплику.")
            return False
        clear_chat_alarm()

    branch_id = current_branch(services)
    if branch_id != previous_branch:
        previous_operation_id = None
    context = (str(sim_info.sim_id), zone, recipient, requires_instance, branch_id)
    session = uuid.uuid4().hex
    _composer = (session, sim_info, context, token, previous_operation_id, [], invitation_kind, group, default_style)

    def current():
        return _composer is not None and _composer[0] == session and is_current_context(context)

    def fallback():
        _restore_modal_pause()
        fallback_composer(session, sim_info, recipient, description)

    if show_game_composer(sim_info, session, sim_name(recipient), current, fallback, invitation_kind, default_style):
        _pause_for_modal()
    else:
        fallback()
    return True


def fallback_composer(session, actor, recipient, description):
    from sims4.collections import AttributeDict
    from ui.ui_dialog_generic import UiDialogTextInputOkCancel
    from ui.ui_text_input import UiTextInput, _TextInputLengthFixed

    length = _TextInputLengthFixed.TunableFactory(locked_args={"max_length": MAX_PROMPT_LENGTH}).default
    field = UiTextInput.TunableFactory(locked_args={"sort_order": 0, "length_restriction": length}).default
    dialog = UiDialogTextInputOkCancel.TunableFactory().default(
        actor, title=localized("Разговор с " + sim_name(recipient)), text=localized(description or "Что сказать?"),
        text_ok=localized("Отправить"), text_inputs=AttributeDict(message=field),
    )

    def submit(response):
        global _composer
        if _composer is None or session != _composer[0]:
            return
        _, owner, context, token, previous_id, _, invitation_kind, group, default_style = _composer
        _composer = None
        if response.accepted and is_current_context(context):
            submit_prompt(owner, context, token, previous_id, response.text_input_responses.get("message", ""),
                          default_style, invitation_kind, group)
        else:
            live = current_conversation(context)
            if live:
                live.close("composer_closed")

    dialog.show_dialog(on_response=submit, icon_override=IconInfoData(obj_instance=recipient))


_last_composer_send = None
_saved_clock_speed = None


def _pause_for_modal():
    global _saved_clock_speed
    if _saved_clock_speed is not None:
        return
    try:
        from clock import ClockSpeedMode
        clk = services.game_clock_service()
        if clk is None:
            return
        speed = clk.clock_speed
        if speed != ClockSpeedMode.PAUSED:
            _saved_clock_speed = speed
            clk.set_clock_speed(ClockSpeedMode.PAUSED)
    except Exception:
        pass


def _restore_modal_pause():
    global _saved_clock_speed
    if _saved_clock_speed is None:
        return
    prev = _saved_clock_speed
    _saved_clock_speed = None
    try:
        clk = services.game_clock_service()
        if clk is not None:
            clk.set_clock_speed(prev)
    except Exception:
        pass


@sims4.commands.Command("townwhisper.compose", command_type=sims4.commands.CommandType.Live)
def compose_chunk(command: str = "", _connection=None):
    global _composer, _last_composer_send
    from townwhisper_speech_wire import decode_compose_command

    decoded = decode_compose_command(command)
    if decoded is None:
        log("COMPOSE_REJECT", "Команда ввода не прочитана", "format")
        return
    session, action, chunk, style = decoded
    if _composer is None or session != _composer[0]:
        if action == "send" and session != _last_composer_send:
            log("COMPOSE_REJECT", "Реплика без активного поля ввода", "session")
            active = services.active_sim_info()
            if active is not None:
                show_native_notice(active, active, "Townwhisper", "Реплика не принята: собеседник или участок изменился [CHAT-01].")
        return
    _, actor, context, token, previous_operation_id, parts, invitation_kind, group, _ = _composer
    if not is_current_context(context) or action == "cancel":
        _composer = None
        _restore_modal_pause()
        live = current_conversation(context)
        if live:
            live.close("composer_closed")
        return
    if action == str(len(parts)) and len(parts) < 42 and 0 < len(chunk) <= 96 and len(chunk) % 4 == 0:
        if all(char in "0123456789abcdef" for char in chunk):
            parts.append(chunk)
        return
    if action != "send":
        return
    if chunk != str(len(parts)) or style not in ("normal", "whisper", "shout", "thought"):
        show_native_notice(actor, context[2], "Townwhisper", "Получена неполная реплика. Попробуйте отправить её ещё раз.")
        return
    try:
        prompt = bytes.fromhex("".join(parts)).decode("utf-16-be")
    except ValueError:
        show_native_notice(actor, context[2], "Townwhisper", "Не удалось прочитать реплику. Напиши её ещё раз.")
        return
    _last_composer_send = session
    _composer = None
    _restore_modal_pause()
    submit_prompt(actor, context, token, previous_operation_id, prompt, style, invitation_kind, group)


def submit_prompt(actor, context, token, previous_operation_id, prompt, style, invitation_kind=None, group=False):
    global _route_alarm, _route_context
    try:
        prompt = normalize_prompt(prompt)
    except ValueError:
        show_native_notice(actor, context[2], "Townwhisper", "Введите от 1 до 500 символов.")
        return
    recipient = context[2]
    if not is_current_context(context) or current_branch(services) != context[4]:
        if is_current_owner(context):
            show_native_notice(actor, recipient, "Townwhisper", "Реплика относится к другой ветке или сим ушёл [CHAT-01].")
        return
    log("DIALOGUE_ACCEPT", "Реплика принята", style)
    kind, when = None, None
    if style in ("normal", "shout") or invitation_kind:
        from townwhisper_invitation_text import parse_invitation
        kind, when = parse_invitation(prompt, invitation_kind)

    def respond():
        if current_branch(services) != context[4]:
            return
        if context[3]:
            speaker, target = actor.get_sim_instance(), recipient.get_sim_instance()
            if speaker is None or target is None or not within_talking_distance(speaker, target):
                show_native_notice(actor, recipient, "Townwhisper", "Собеседник успел отойти [RT-01].")
                return

            def can_show_speech():
                return (is_current_context(context) and actor.get_sim_instance() is speaker
                        and recipient.get_sim_instance() is target and within_talking_distance(speaker, target))

            if get_setting("bubbles") and show_anchored_speech(
                    actor, speaker, sim_name(actor), prompt, "neutral", can_show_speech, style,
                    speaker_role="player", bubble_style=get_setting("bubble_style")):
                log("PLAYER_SPEECH_QUEUED", "Облачко реплики игрока отправлено после сближения", str(actor.sim_id))
        if kind:
            from townwhisper_invitation_ui import open_invitation
            open_invitation(actor, recipient, kind, when, message=prompt, channel="live")
        else:
            send_chat(actor, context, token, prompt, previous_operation_id, style, group=group)

    if not context[3]:
        respond()
        return

    def arrive():
        global _route_alarm, _route_context
        _route_alarm = _route_context = None
        if is_current_context(context):
            respond()

    def failed(message):
        global _route_alarm, _route_context
        _route_alarm = _route_context = None
        if not message or not is_current_context(context):
            return
        left, right = actor.get_sim_instance(), recipient.get_sim_instance()
        if kind is None and left is not None and right is not None and within_talking_distance(left, right):
            log("ROUTE_TEXT_FALLBACK", "Реплика передана без анимации", "sim_id=" + str(recipient.sim_id))
            show_native_notice(actor, recipient, "Townwhisper", "Игра не завершила знакомство или разговор. Реплика отправлена.")
            respond()
        else:
            show_native_notice(actor, recipient, "Townwhisper", message)

    left, right = actor.get_sim_instance(), recipient.get_sim_instance()
    if left is not None and right is not None and not within_talking_distance(left, right):
        show_native_notice(actor, recipient, "Townwhisper", "Сим подходит к собеседнику…")
    _route_context = context
    try:
        _route_alarm = start_conversation(actor, recipient, lambda: is_current_context(context), arrive, failed)
    except (AttributeError, TypeError, ValueError, RuntimeError) as error:
        if _route_context is context:
            log("ROUTE_ERROR", "Игра не запустила разговор", repr(error))
            failed("Не удалось поставить разговор в очередь [RT-05].")
        else:
            log("DIALOGUE_DISPATCH_ERROR", "Не удалось продолжить реплику", type(error).__name__)
            show_native_notice(actor, recipient, "Townwhisper", "Не удалось дождаться результата реплики [CHAT-05].")
