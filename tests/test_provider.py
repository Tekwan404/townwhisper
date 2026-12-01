import asyncio
import io
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from townwhisper_provider import CallBudget, ProviderConfig, ProviderError, parse_completion, parse_turn, request_reply


class ProviderTests(unittest.TestCase):
    def test_strict_reply_and_emotion_fallback(self):
        self.assertEqual(parse_completion('{"say":" Привет! ","emotion":"joy"}'), ("Привет!", "joy"))
        self.assertEqual(parse_completion('```json\n{"say":"Привет!","emotion":"wild"}\n```'),
                         ("Привет!", "neutral"))
        for invalid in ("Обычный текст", '{"say":" "}', '{"say":"a","action":"run"}'):
            with self.assertRaises(ValueError):
                parse_completion(invalid)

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
