import asyncio
import io
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError

from townwhisper_provider import CallBudget, ProviderConfig, ProviderError, parse_completion, parse_turn, plan_invitation, request_reply


class ProviderTests(unittest.TestCase):
    def test_invitation_model_plan_must_preserve_explicit_time_and_use_safe_place(self):
        config = ProviderConfig("model", "http://127.0.0.1/v1", "test", 2)
        invitation = SimpleNamespace(message="Приходи через два часа", kind="visit", game_minute=100, delay=120)
        candidates = [
            {"kind": "visit", "due_minute": 220, "place": "home"},
            {"kind": "visit", "due_minute": 240, "place": "home"},
            {"kind": "visit", "due_minute": 220, "place": "current_lot"},
            {"kind": "date", "due_minute": 220, "place": "home"},
            {"kind": "visit", "due_minute": True, "place": "home"},
        ]
        for body, expected in zip(candidates, [(120, "home"), None, None, None, None]):
            with self.subTest(body=body), patch("townwhisper_provider._chat", return_value=json.dumps(body)):
                self.assertEqual(asyncio.run(plan_invitation(config, invitation)), expected)

    def test_strict_reply_and_emotion_fallback(self):
        self.assertEqual(parse_completion('{"say":" Привет! ","emotion":"joy"}'), ("Привет!", "joy"))
        self.assertEqual(parse_completion('```json\n{"say":"Привет!","emotion":"wild"}\n```'),
                         ("Привет!", "neutral"))
        for invalid in ("Обычный текст", '{"say":" "}', '{"action":"run"}'):
            with self.assertRaises(ValueError):
                parse_completion(invalid)

    def test_optional_alternative_is_checked_like_dialogue(self):
        reply = parse_turn(json.dumps({"say": "Вечером?", "alternate_say": " Что задумала? "}))
        self.assertEqual(reply["alternate_say"], "Что задумала?")
        for value in (None, 42, " ", "я" * 401, chr(0)):
            self.assertNotIn("alternate_say", parse_turn(json.dumps({"say": "Вечером?", "alternate_say": value})))

    def test_closes_remote_configuration_without_permission(self):
        with self.assertRaises(RuntimeError):
            ProviderConfig.from_environment({"TOWNWHISPER_MODEL": "example", "OPENAI_API_KEY": "example"})
        self.assertIsNotNone(ProviderConfig.from_environment({
            "TOWNWHISPER_MODEL": "example", "TOWNWHISPER_BASE_URL": "http://127.0.0.1:11434/v1",
        }))

    def test_tooken_environment_key_is_scoped_to_its_confirmed_host(self):
        settings = {"TOWNWHISPER_MODEL": "deepseek-v4-pro", "TOWNWHISPER_ALLOW_PAID": "1",
                    "TOOKEN_API_KEY": "test-key", "TOWNWHISPER_BASE_URL": "https://tooken.club/v1"}
        self.assertEqual(ProviderConfig.from_environment(settings).key, "test-key")
        with self.assertRaises(RuntimeError):
            ProviderConfig.from_environment(dict(settings, TOWNWHISPER_BASE_URL="https://example.test/v1"))

    def test_uses_chat_api_and_falls_back_when_json_mode_is_unsupported(self):
        requests = []

        def endpoint(config, body):
            requests.append(dict(body))
            if "response_format" in body:
                raise HTTPError(config.base_url, 400, "Bad request", {}, io.BytesIO(b"response_format is unsupported"))
            return '{"say":"Конечно. Как ты?","emotion":"joy"}'

        async def run():
            return await request_reply(ProviderConfig("sim-model", "http://127.0.0.1/v1", "example", 2),
                                       {"player_message": "Привет"})

        with patch("townwhisper_provider._chat", side_effect=endpoint):
            self.assertEqual(asyncio.run(run())["say"], "Конечно. Как ты?")
        self.assertEqual(len(requests), 2)
        self.assertEqual(json.loads(requests[0]["messages"][1]["content"]), {"player_message": "Привет"})

    def test_action_and_memory_allow_lists_and_network_budget(self):
        reply = parse_turn('{"say":"Договорились","emotion":"joy","action":"hug","memory":"Встреча в среду","importance":3}')
        self.assertEqual((reply["action"], reply["memory"], reply["importance"]), ("hug", "Встреча в среду", 3))
        invalid = parse_turn('{"say":"Окей","emotion":[],"action":"unknown","memory":"x","importance":true}')
        self.assertEqual((invalid["emotion"], invalid["action"], invalid["memory"]), ("neutral", "none", None))
        budget = CallBudget(1)
        budget.spend()
        with self.assertRaises(ProviderError):
            budget.spend()

    def test_ignores_extra_keys_and_extracts_one_object_from_prose(self):
        self.assertEqual(parse_turn('Вот ответ: {"say":"Ладно.","debug":42}')["say"], "Ладно.")
        with self.assertRaises(ValueError):
            parse_turn('{"say":"Первый"} {"say":"Второй"}')

    def test_retries_invalid_model_output_once_with_a_format_reminder(self):
        config = ProviderConfig("model", "http://127.0.0.1/v1", "test", 2)
        with patch("townwhisper_provider._chat", side_effect=["not JSON", '{"say":"Ладно."}']) as endpoint:
            response = asyncio.run(request_reply(config, {"player_message": "Привет"}))
        self.assertEqual(response["say"], "Ладно.")
        self.assertEqual(endpoint.call_count, 2)
        self.assertIn("valid JSON", endpoint.call_args.args[1]["messages"][-1]["content"])

    def test_world_effects_are_small_explicit_integers(self):
        turn = parse_turn('{"say":"Спасибо","friendship_delta":2,"romance_delta":12}')
        self.assertEqual((turn["friendship_delta"], turn["romance_delta"]), (2, 0))
        invalid = parse_turn('{"say":"Окей","friendship_delta":true,"romance_delta":-2}')
        self.assertEqual((invalid["friendship_delta"], invalid["romance_delta"]), (0, -2))

    def test_gateway_can_reject_optional_thinking_parameter(self):
        requests = []

        def endpoint(config, body):
            requests.append(dict(body))
            if "thinking" in body:
                raise HTTPError(config.base_url, 400, "Bad request", {}, io.BytesIO(b"thinking is unsupported"))
            return '{"say":"Хорошо."}'

        config = ProviderConfig("model", "http://127.0.0.1/v1", "test", 2, disable_thinking=True)
        with patch("townwhisper_provider._chat", side_effect=endpoint):
            self.assertEqual(asyncio.run(request_reply(config, {}))["say"], "Хорошо.")
        self.assertIn("thinking", requests[0])
        self.assertNotIn("thinking", requests[1])

    def test_ignores_non_json_braces_around_fenced_reply(self):
        turn = parse_turn('Context {draft}\n```json\n{"say":"Ладно.","extra":{"x":1}}\n```\n{end}')
        self.assertEqual(turn["say"], "Ладно.")
        self.assertNotIn("extra", turn)

    def test_invalid_transport_envelope_is_retried_once(self):
        config = ProviderConfig("model", "http://127.0.0.1/v1", "test", 2)
        with patch("townwhisper_provider._chat", side_effect=[KeyError("choices"), '{"say":"Ладно."}']) as endpoint:
            self.assertEqual(asyncio.run(request_reply(config, {}))["say"], "Ладно.")
        self.assertEqual(endpoint.call_count, 2)

    def test_structured_plan_rejects_unknown_roles_and_game_effects(self):
        plan = {"kind": "visit", "with_role": "player", "in_minutes": 15, "subject": "Tea"}
        serialized = lambda value: json.dumps({"say": "I'll see you soon.", "plan": value})
        self.assertEqual(parse_turn(serialized(dict(plan, extra="ignored")))["plan"], plan)
        for invalid in (dict(plan, kind="spawn"), dict(plan, with_role="123"), dict(plan, in_minutes=True)):
            self.assertNotIn("plan", parse_turn(serialized(invalid)))
