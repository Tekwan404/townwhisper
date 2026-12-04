import importlib.util
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch


class PhoneDeliveryTests(unittest.TestCase):
    def setUp(self):
        source = Path(__file__).resolve().parents[1] / "mod" / "townwhisper_thread.py"
        spec = importlib.util.spec_from_file_location("phone_delivery_test", source)
        self.module = importlib.util.module_from_spec(spec)
        self.request, self.notice, self.log = Mock(), Mock(), Mock()
        self.actor, self.recipient = SimpleNamespace(sim_id=7), SimpleNamespace(sim_id=8)
        game = SimpleNamespace(sim_info_manager=lambda: {8: self.recipient})
        commands = SimpleNamespace(Command=lambda *args, **kw: lambda fn: fn,
                                   CommandType=SimpleNamespace(Live=0))
        modules = {
            "services": game,
            "sims4": SimpleNamespace(commands=commands),
            "sims4.commands": commands,
            "relationships.relationship_track": SimpleNamespace(RelationshipTrack=SimpleNamespace(
                FRIENDSHIP_TRACK=1, ROMANCE_TRACK=2)),
            "phase0_context": SimpleNamespace(collect_context=Mock(return_value={})),
            "phase0_wire": SimpleNamespace(exchange=Mock(), normalize_prompt=str.strip),
            "phase0_dialogue": SimpleNamespace(
                CHAT_TIMEOUT_SECONDS=45, dialogue_error=lambda code: code, sim_name=lambda sim: str(sim.sim_id),
                show_native_notice=self.notice, turn_payload=lambda sim_id, prompt, **kw: {
                    "operation_id": "operation-a", "prompt": prompt}),
            "townwhisper_branch": SimpleNamespace(current_branch=lambda services: "branch"),
            "townwhisper_diagnostics": SimpleNamespace(log=self.log),
            "townwhisper_forms": SimpleNamespace(service_request=self.request),
            "townwhisper_native_speech": SimpleNamespace(send_widget_frame=Mock(return_value=True), show_hub_status=Mock()),
            "townwhisper_settings": SimpleNamespace(current=lambda *args: True, get_setting=lambda key: key == "phone_messages"),
            "townwhisper_speech_wire": SimpleNamespace(HUD_DIALOGUE_PREFIX="tw", decode_compose_command=Mock(),
                                                      encode_hud=lambda *args: args),
            "townwhisper_invitation_text": SimpleNamespace(parse_invitation=lambda *args: (None, None)),
            "townwhisper_promise_ui": SimpleNamespace(game_minute=lambda: 1920),
            "townwhisper_phone": SimpleNamespace(message_time=lambda *args, **kw: ""),
        }
        self.enterContext(patch.dict(sys.modules, modules))
        spec.loader.exec_module(self.module)

    def open_thread(self):
        phone = self.module.PhoneSession(self.actor, self.recipient, "token", object(), "branch")
        self.module._thread = phone
        return phone

    def test_thread_menu_opens_profile_and_memory_for_the_visible_pair(self):
        phone = self.open_thread()
        profile, memory = Mock(), Mock()
        dependencies = {
            "townwhisper_profile": SimpleNamespace(open_profile=profile),
            "townwhisper_memory_ui": SimpleNamespace(open_memory_panel=memory),
        }
        with patch.dict(sys.modules, dependencies):
            for route in ("profile", "memory"):
                self.module.decode_compose_command.return_value = (phone.key, route, "", "")
                self.module.phone_compose("menu")
            self.module.decode_compose_command.return_value = ("stale-key", "profile", "", "")
            self.module.phone_compose("menu")
        profile.assert_called_once_with(self.actor, self.recipient)
        memory.assert_called_once_with(self.actor, self.recipient, from_hub=True)

    def test_closed_thread_reports_saved_reply_once(self):
        phone = self.open_thread()
        self.assertTrue(phone.send("Как дела?"))
        request = self.request.call_args.args
        phone.close()
        self.assertTrue(request[4]())
        request[5]({"reply": "Хорошо"})
        self.notice.assert_called_once()
        self.log.assert_any_call("SMS_REPLY_BACKGROUND", "Ответ сохранён при закрытом диалоге",
                                 "sim_id=8 operation=operation-a")

    def test_reopened_thread_gets_error_and_retries_original_operation(self):
        phone = self.open_thread()
        self.assertTrue(phone.send("Как дела?"))
        original = self.request.call_args
        phone.close()
        reopened = self.open_thread()
        original.kwargs["on_error"]("request_timeout")
        self.assertEqual(self.module.send_widget_frame.call_args.args[1][-3:],
                         (reopened.key, "error", "request_timeout"))
        reopened.render({"messages": []})
        self.assertEqual(self.module.send_widget_frame.call_args.args[1][-1], "request_timeout")
        reopened.retry()
        self.assertIs(self.request.call_args.args[2], original.args[2])

    def test_error_that_arrives_while_closed_is_restored_on_reopen(self):
        phone = self.open_thread()
        self.assertTrue(phone.send("Как дела?"))
        original = self.request.call_args
        phone.close()
        original.kwargs["on_error"]("request_timeout")
        self.notice.assert_called_once()
        reopened = self.open_thread()
        reopened.render({"messages": []})
        self.assertEqual(self.module.send_widget_frame.call_args.args[1][-1], "request_timeout")
        reopened.retry()
        self.assertIs(self.request.call_args.args[2], original.args[2])

    def test_reopened_thread_distinguishes_waiting_from_loading_saved_reply(self):
        phone = self.open_thread()
        self.assertTrue(phone.send("Как дела?"))
        request = self.request.call_args.args
        phone.close()
        reopened = self.open_thread()
        reopened.render({"messages": []})
        frame = self.module.send_widget_frame.call_args.args[1]
        self.assertEqual(frame[8], "pending")
        request[5]({"reply": "Хорошо"})
        self.assertEqual(self.module.send_widget_frame.call_args.args[1][-2], "delivered")
        reopened.render({"messages": []})
        self.assertEqual(self.module.send_widget_frame.call_args.args[1][8], "")

    def test_pending_invitation_is_shared_by_reopened_thread_and_retries_same_request(self):
        invitation = Mock(return_value=True)
        parse = Mock(return_value=("date", 600))
        with patch.dict(sys.modules, {"townwhisper_invitation_ui": SimpleNamespace(open_invitation=invitation),
                                      "townwhisper_invitation_text": SimpleNamespace(parse_invitation=parse)}):
            phone = self.open_thread()
            self.assertTrue(phone.send("Пойдём на свидание вечером"))
            parse.assert_called_once_with("Пойдём на свидание вечером", None, 1920)
            phone.close()
            reopened = self.open_thread()
            self.assertFalse(reopened.send("Пойдём на свидание вечером"))
            invitation.assert_called_once()
            self.assertEqual(invitation.call_args.kwargs["selected_place"], "current_lot")
            retry = Mock()
            invitation.call_args.kwargs["on_error"]("Приглашение не подтверждено [NET-02]", retry)
            reopened.close()
            resumed = self.open_thread()
            resumed.retry()
            self.assertIs(retry.call_args.args[2], resumed)
            invitation.assert_called_once()

    def test_reload_retries_a_scoped_relationship_effect_from_committed_history(self):
        phone = self.open_thread()
        self.module.services.sim_info_manager = lambda: {7: self.actor, 8: self.recipient}
        apply = Mock(return_value=(2, 0))
        response = {"messages": [{"operation_id": "operation-a", "outgoing": False, "body": "Спасибо.",
                                  "relationship_effect": {"friendship_delta": 2, "romance_delta": 0}}]}
        with patch.dict(sys.modules, {"townwhisper_outcome": SimpleNamespace(apply_phone_relationship=apply)}):
            phone.render(response)
            apply.assert_called_once_with(self.actor, self.recipient,
                                          {"operation_id": "operation-a", "friendship_delta": 2, "romance_delta": 0},
                                          "branch")
            self.notice.assert_called_once_with(self.actor, self.recipient, "8", "Дружба +2")

    def test_sms_with_a_home_lot_time_routes_to_the_invitation_flow(self):
        from mod.townwhisper_invitation_text import parse_invitation

        invitation = Mock(return_value=True)
        dependencies = {
            "townwhisper_invitation_ui": SimpleNamespace(open_invitation=invitation),
            "townwhisper_invitation_text": SimpleNamespace(parse_invitation=parse_invitation),
            "townwhisper_promise_ui": SimpleNamespace(game_minute=lambda: 17 * 60 + 52),
        }
        message = "Здарова пес блохастый, жду тебя в 19 часов у себя на участке, биться будем"
        with patch.dict(sys.modules, dependencies):
            phone = self.open_thread()
            self.assertTrue(phone.send(message))
        self.request.assert_not_called()
        self.assertEqual(invitation.call_args.args, (self.actor, self.recipient, "visit", 68))
        self.assertEqual(invitation.call_args.kwargs["selected_place"], "home")
        self.assertEqual(invitation.call_args.kwargs["message"], message)

    def test_time_only_message_can_complete_the_requested_invitation_details(self):
        from mod.townwhisper_invitation_text import parse_invitation

        invitation = Mock(return_value=True)
        with patch.dict(sys.modules, {"townwhisper_invitation_ui": SimpleNamespace(open_invitation=invitation),
                                      "townwhisper_invitation_text": SimpleNamespace(parse_invitation=parse_invitation)}):
            phone = self.open_thread()
            phone.meeting = {"state": "needs_time", "kind": "visit"}
            self.assertTrue(phone.send("в 16"))
            self.assertEqual(invitation.call_args.args[:4], (self.actor, self.recipient, "visit", 480))
            self.assertEqual(invitation.call_args.kwargs["selected_place"], "home")

    def test_unsynced_first_message_stays_reachable_from_the_inbox(self):
        phone = self.open_thread()
        phone.send("Первое сообщение")
        request = self.request.call_args
        phone.close()
        self.assertEqual(self.module.unsynced_threads("branch", 7), {8: ("Первое сообщение", "Ждём ответ")})
        self.assertEqual(self.module.unsynced_threads("branch", 99), {})
        request.kwargs["on_error"]("request_timeout")
        self.assertEqual(self.module.unsynced_threads("branch", 7), {8: ("Первое сообщение", "Повторить")})

    def test_expired_request_cannot_replace_the_new_retry(self):
        phone = self.open_thread()
        with patch.object(self.module, "monotonic", side_effect=[100, 146]):
            self.assertTrue(phone.send("Первое сообщение"))
            old = self.request.call_args
            self.assertTrue(phone.send("Второе сообщение"))
        latest = self.request.call_args.args[2]
        old.kwargs["on_error"]("request_timeout")
        self.assertIs(phone.retry_turn, latest)
        self.assertEqual(phone.retry_turn["prompt"], "Второе сообщение")
        self.assertEqual(phone.send_error, "")

    def test_date_queue_receipt_can_retry_without_opening_the_native_picker_twice(self):
        phone = self.open_thread()
        phone.date_ready = True
        phone.refresh = Mock()
        self.module.services.current_zone = lambda: phone.zone
        start_date = Mock(return_value=True)
        helper_path = Path(__file__).resolve().parents[1] / "mod" / "townwhisper_promise_ui.py"
        spec = importlib.util.spec_from_file_location("phone_date_receipt_fixture", helper_path)
        promises = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"alarms": SimpleNamespace(), "clock": SimpleNamespace(),
                                      "townwhisper_native_speech": SimpleNamespace(_trace=Mock())}):
            spec.loader.exec_module(promises)
        promises.game_minute = lambda: 1920
        with patch.dict(sys.modules, {"townwhisper_promise_ui": promises,
                                      "townwhisper_invitation_ui": SimpleNamespace(start_native_date=start_date)}),                 patch.object(self.module, "get_setting", return_value=True):
            phone.choose_date_place()
            claim = self.request.call_args.args
            self.assertEqual(claim[1], "/v1/promises/date/claim")
            claim[5]({"date": {"operation_id": "date-op", "place": "venue"}})

            first_receipt = self.request.call_args.args
            self.assertEqual(first_receipt[1], "/v1/promises/receipt")
            self.assertTrue(first_receipt[2].get("confirm"))
            self.assertEqual(first_receipt[2]["result"], "date_queued")
            first_receipt[5](None)

            retry = self.request.call_args.args
            self.assertIs(retry[2], first_receipt[2])
            retry[5]({"status": "handed_off"})
            start_date.assert_called_once_with(self.actor, self.recipient, "venue")
            phone.refresh.assert_called_once_with(mark_seen=False)
            self.log.assert_any_call("INV_RECEIPT_OK", "Итог передан в историю", "date date_queued operation=date-op")
