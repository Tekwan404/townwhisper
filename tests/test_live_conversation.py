import importlib.util
import queue
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch


class LiveConversationTests(unittest.TestCase):
    def setUp(self):
        source = Path(__file__).resolve().parents[1] / "mod" / "phase0_dialogue.py"
        spec = importlib.util.spec_from_file_location("live_dialogue_fixture", source)
        self.dialogue = importlib.util.module_from_spec(spec)
        self.branch = Mock(return_value="original")
        self.zone = object()
        self.actor = SimpleNamespace(sim_id=1, get_sim_instance=Mock(return_value=object()))
        self.recipient = SimpleNamespace(sim_id=2, get_sim_instance=Mock(return_value=object()))
        self.context = ("1", self.zone, self.recipient, True, "original")
        self.floor = Mock(return_value=None)
        self.speech = Mock(return_value=True)
        self.composer = Mock(return_value=True)
        self.now = 0

        commands = SimpleNamespace(Command=lambda *args, **kwargs: lambda handler: handler,
                                   CommandType=SimpleNamespace(Live=1))
        modules = {
            "alarms": SimpleNamespace(add_alarm_real_time=Mock(side_effect=lambda owner, interval, callback, **kw: callback),
                                      cancel_alarm=Mock()),
            "clock": SimpleNamespace(interval_in_real_seconds=lambda seconds: seconds),
            "services": SimpleNamespace(active_sim_info=lambda: self.actor, current_zone=lambda: self.zone,
                                        sim_info_manager=lambda: SimpleNamespace(instanced_sims_gen=lambda: [])),
            "sims4": SimpleNamespace(commands=commands),
            "sims4.commands": commands,
            "distributor.shared_messages": SimpleNamespace(IconInfoData=Mock()),
            "relationships.relationship_track": SimpleNamespace(RelationshipTrack=SimpleNamespace(
                FRIENDSHIP_TRACK=1, ROMANCE_TRACK=2)),
            "sims4.localization": SimpleNamespace(LocalizationHelperTuning=object()),
            "ui.ui_dialog": SimpleNamespace(UiDialogOk=object()),
            "phase0_context": SimpleNamespace(character_name=lambda _: "Сим", collect_context=Mock(return_value={}),
                                               collect_scene=Mock()),
            "phase0_wire": SimpleNamespace(HTTP_TIMEOUT_SECONDS=3, MAX_PROMPT_LENGTH=500, exchange=Mock(),
                                            exchange_scene=Mock(), normalize_prompt=lambda text: text),
            "townwhisper_branch": SimpleNamespace(current_branch=self.branch, local_data_path=Mock()),
            "townwhisper_in_person": SimpleNamespace(
                nearby_speakers=Mock(return_value=[self.recipient]), reserve_conversation_floor=self.floor,
                start_conversation=Mock(side_effect=lambda actor, recipient, current, arrived, failed: arrived()),
                within_talking_distance=Mock(return_value=True),
            ),
            "townwhisper_diagnostics": SimpleNamespace(log=Mock()),
            "townwhisper_native_speech": SimpleNamespace(show_anchored_speech=self.speech, show_game_composer=self.composer),
            "townwhisper_settings": SimpleNamespace(get_setting=lambda key: key == "bubbles"),
            "townwhisper_outcome": SimpleNamespace(apply_outcome=Mock(), are_adults=Mock(return_value=True)),
        }
        with patch.dict(sys.modules, modules):
            spec.loader.exec_module(self.dialogue)
        self.dialogue.time = SimpleNamespace(monotonic=lambda: self.now)
        self.dialogue.show_native_notice = Mock()
        self.dialogue.request_async = Mock(side_effect=self.reply)

    def reply(self, exchange, request, token):
        result = queue.Queue()
        def response(turn):
            return {"operation_id": turn["operation_id"], "reply": "Ответ", "emotion": "neutral"}

        result.put([response(turn) for turn in request] if isinstance(request, list) else response(request))
        return result

    def send(self, previous=None):
        self.assertTrue(self.dialogue.send_chat(self.actor, self.context, "local", "Реплика", previous, "whisper"))
        self.dialogue._chat_alarm(None)
        return self.dialogue._live_conversation

    def test_three_turns_continue_in_the_same_scene_after_bubble_is_shown(self):
        previous = None
        operations = []
        scenes = []
        for turn in range(3):
            live = self.send(previous)
            request = self.dialogue.request_async.call_args.args[1]
            operations.append(request["operation_id"])
            scenes.append(request["scene_id"])
            self.assertEqual(request.get("previous_operation_id"), previous)
            key = "r" + live.button_key
            self.now += 12
            self.dialogue.reply_bubble_ready(key)
            ready_deadline = live.deadline
            self.now += 8
            self.dialogue.reply_bubble_ready(key)
            self.assertEqual(live.deadline, ready_deadline)
            self.dialogue.continue_live_conversation(key)
            self.assertEqual(self.dialogue._composer[4], request["operation_id"])
            self.dialogue._composer = None
            previous = request["operation_id"]
        self.assertEqual(len(set(operations)), 3)
        self.assertEqual(len(set(scenes)), 1)
        self.assertEqual(self.composer.call_count, 3)

    def test_group_continues_after_last_speaker_and_keeps_each_sims_history(self):
        friend = SimpleNamespace(sim_id=3, get_sim_instance=Mock(return_value=object()))
        other = SimpleNamespace(sim_id=4, get_sim_instance=Mock(return_value=object()))
        self.dialogue.nearby_speakers.return_value = [self.recipient, friend, other]

        self.dialogue.send_chat(self.actor, self.context, "local", "Реплика", None, group=True)
        self.dialogue._chat_alarm(None)
        first_turn = self.dialogue.request_async.call_args.args[1]
        live = self.dialogue._live_conversation
        key = live.button_key
        bubbles = self.speech.call_args_list
        self.assertEqual([bubble.args[1] for bubble in bubbles],
                         [sim.get_sim_instance() for sim in (self.recipient, friend, other)])
        self.assertEqual([bubble.kwargs["continuation"] for bubble in bubbles], ["", "", key])

        self.now += 60
        self.dialogue.reply_bubble_ready("r" + key)
        self.dialogue.continue_live_conversation("r" + key)
        self.assertIs(self.dialogue._composer[2][2], self.recipient)
        self.assertEqual(self.dialogue._composer[4], first_turn[0]["operation_id"])
        self.dialogue.send_chat(self.actor, self.context, "local", "Дальше", self.dialogue._composer[4], group=True)
        next_turn = self.dialogue.request_async.call_args.args[1]
        self.assertEqual([turn["previous_operation_id"] for turn in next_turn],
                         [turn["operation_id"] for turn in first_turn])

    def test_continue_yields_when_player_queued_an_action_since_the_last_check(self):
        live = self.send()
        key = "r" + live.button_key
        self.floor.return_value = "player_action"
        self.dialogue.continue_live_conversation(key)
        self.assertIsNone(self.dialogue._live_conversation)
        self.composer.assert_not_called()
        self.assertIn("[CHAT-04]", self.dialogue.show_native_notice.call_args.args[-1])

    def test_key_without_reply_cannot_open_another_composer(self):
        live = self.send()
        key = "r" + live.button_key
        self.dialogue.continue_live_conversation(key)
        self.dialogue.continue_live_conversation("r")
        self.composer.assert_called_once()

    def test_draft_from_previous_branch_does_not_send_or_show_a_bubble(self):
        self.branch.return_value = "replacement"
        self.dialogue.submit_prompt(self.actor, self.context, "local", "previous", "Реплика", "whisper")
        self.speech.assert_not_called()
        self.dialogue.request_async.assert_not_called()
        self.assertIn("[CHAT-01]", self.dialogue.show_native_notice.call_args.args[-1])

    def test_route_completed_after_branch_change_does_not_send(self):
        self.dialogue.start_conversation.side_effect = None
        self.dialogue.submit_prompt(self.actor, self.context, "local", None, "Реплика", "whisper")
        arrive = self.dialogue.start_conversation.call_args.args[3]
        self.branch.return_value = "replacement"
        arrive()
        self.dialogue.request_async.assert_not_called()

    def test_player_speech_waits_for_arrival_before_dispatch(self):
        self.dialogue.start_conversation.side_effect = None
        self.dialogue.submit_prompt(self.actor, self.context, "local", None, "Реплика", "whisper")
        self.speech.assert_not_called()
        self.dialogue.request_async.assert_not_called()
        arrive = self.dialogue.start_conversation.call_args.args[3]
        arrive()
        self.speech.assert_called_once()
        self.assertEqual(self.speech.call_args.kwargs["speaker_role"], "player")
        self.dialogue.request_async.assert_called_once()

    def test_relationship_effects_wait_for_the_reply_bubble_and_recheck_branch(self):
        self.dialogue.get_setting = lambda key: key in ("bubbles", "weighted_outcomes")
        self.dialogue.apply_outcome.return_value = None
        reply = {"operation_id": "op", "reply": "Ответ", "emotion": "anger"}
        self.dialogue.show_turn(self.actor, self.context, reply)
        self.dialogue.apply_outcome.assert_not_called()
        presented = self.speech.call_args.kwargs["on_presented"]
        self.branch.return_value = "other"
        presented()
        self.dialogue.apply_outcome.assert_not_called()
        self.branch.return_value = "original"
        presented()
        self.dialogue.apply_outcome.assert_called_once_with(
            self.actor, self.recipient, reply, weighted=True, branch="original", actions=False)
