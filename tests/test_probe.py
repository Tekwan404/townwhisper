import concurrent.futures
import asyncio
import json
import os
import re
import socket
import threading
import unittest
from unittest.mock import AsyncMock, Mock, patch
import uuid
from pathlib import Path
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import psycopg
import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mod"))
from phase0_wire import exchange

if os.environ.get("PHASE0_OPENAI_MODEL") or os.environ.get("TOWNWHISPER_MODEL"):
    raise RuntimeError("Unset TOWNWHISPER_MODEL and PHASE0_OPENAI_MODEL to run fixture tests")

from server import DSN, TurnRequest, app, generate, run
from townwhisper_local_reply import local_reply

KEY = os.environ["PHASE0_TOKEN"]


class ProbeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.listener = socket.socket()
        cls.addClassCleanup(cls.listener.close)
        cls.listener.bind(("127.0.0.1", 0))
        cls.listener.listen()
        cls.port = cls.listener.getsockname()[1]
        cls.server = uvicorn.Server(uvicorn.Config(app, log_level="warning", lifespan="off"))
        cls.thread = threading.Thread(
            target=run, args=(cls.server,), kwargs={"sockets": [cls.listener]}, daemon=True
        )
        cls.thread.start()
        cls.addClassCleanup(cls.stop_server)
        with psycopg.connect(DSN) as conn:
            conn.execute("SELECT 1 FROM phase0_turn WHERE false")

    @classmethod
    def stop_server(cls):
        cls.server.should_exit = True
        cls.thread.join(5)

    def payload(self):
        operation_id = str(uuid.uuid4())
        self.addCleanup(self.drop_turn, operation_id)
        return {
            "operation_id": operation_id,
            "sim_id": "18446744073709551615",
            "prompt": "Привет!",
            "schema_version": 1,
        }

    def drop_turn(self, operation_id):
        with psycopg.connect(DSN) as conn:
            conn.execute("DELETE FROM phase0_turn WHERE operation_id = %s", (operation_id,))
            conn.execute("DELETE FROM townwhisper_turn_job WHERE operation_id = %s", (operation_id,))
            conn.execute("DELETE FROM townwhisper_forgotten_operation WHERE operation_id = %s", (operation_id,))
            conn.execute("DELETE FROM townwhisper_autonomy_call WHERE operation_id = %s", (operation_id,))

    def test_playable_fixture_scene_memory_control_and_autonomy(self):
        def call(path, body):
            request = Request("http://127.0.0.1:{}{}".format(self.port, path), json.dumps(body).encode(),
                              {"Authorization": "Bearer " + KEY, "Content-Type": "application/json"})
            with urlopen(request, timeout=5) as response:
                return json.load(response)

        branch, scene = str(uuid.uuid4()), str(uuid.uuid4())
        scope = {"branch_id": branch, "actor_sim_id": "51", "sim_id": "52"}
        first = dict(self.payload(), **scope, scene_id=scene, speech_style="whisper",
                     prompt="Обещаю принести чай, обнимемся?", game_context={
                         "recipient_name": "Мира", "mood": "Happy", "mood_reason": "GoodConversation",
                         "nearby": ["Олег"], "needs": {"hunger": -25}, "location": "Парк", "game_time": "12:05",
                     })
        other = dict(self.payload(), branch_id=branch, actor_sim_id="51", sim_id="53", scene_id=scene,
                     game_context={"recipient_name": "Олег", "mood": "Angry"}, speech_style="shout")
        a = self.send(first)
        b = self.send(other)
        self.assertEqual((a["emotion"], a["action"], a["importance"], b["emotion"]), ("joy", "hug", 2, "anger"))
        self.assertNotEqual(a["reply"], b["reply"])
        recall = dict(self.payload(), **scope, scene_id=str(uuid.uuid4()), prompt="Помнишь чай?")
        self.assertIn("принести чай", self.send(recall)["reply"])
        self.assertEqual(call("/v1/memory/erase", dict(scope, mode="last")), {"erased": 1})
        with self.assertRaises(HTTPError) as erased:
            self.send(recall)
        self.assertEqual(erased.exception.code, 409)
        self.assertEqual(call("/v1/memory/erase", dict(scope, mode="pair")), {"erased": 1})
        self.assertEqual(call("/v1/memory", scope)["turns"], [])
        self.assertEqual(len(call("/v1/memory", dict(scope, sim_id="53"))["turns"]), 1)

        autos = [dict(self.payload(), **scope, autonomous=True, prompt="Мира, как твой день?") for _ in range(4)]
        for line in autos[:3]:
            self.assertEqual(self.send(line)["reply"], line["prompt"])
        self.assertEqual(self.send(autos[0]), self.send(autos[0]))
        with self.assertRaises(HTTPError) as limit:
            self.send(autos[-1])
        self.assertEqual(limit.exception.code, 429)

    def test_group_scene_charges_one_provider_request_and_replays_atomically(self):
        branch, scene = str(uuid.uuid4()), str(uuid.uuid4())
        turns = [dict(self.payload(), actor_sim_id="11", sim_id=sim, branch_id=branch, scene_id=scene,
                      game_context={"recipient_name": name})
                 for sim, name in (("19", "Мира"), ("18", "Даня"))]
        replies = [{"say": name, "emotion": "joy", "action": "none", "memory": None, "importance": 0}
                   for name in ("Первая.", "Второй.")]

        def send(values):
            payload = Request(f"http://127.0.0.1:{self.port}/v1/dialogue/scene",
                              json.dumps({"turns": values}).encode(),
                              {"Authorization": "Bearer " + KEY, "Content-Type": "application/json"})
            with urlopen(payload, timeout=5) as response:
                return json.load(response)["replies"]

        with patch("server.PROVIDER", Mock(timeout=3)), patch("server.request_reply", new_callable=AsyncMock) as model:
            model.return_value = replies
            with self.assertRaises(HTTPError) as private:
                send([dict(turn, speech_style="thought") for turn in turns])
            self.assertEqual(private.exception.code, 422)
            private.exception.close()
            result = send(turns)
            self.assertEqual(send(turns), result)
            model.assert_awaited_once()
            self.assertEqual(model.call_args.kwargs["count"], 2)
        self.assertEqual([item["reply"] for item in result], ["Первая.", "Второй."])
        self.assertEqual([item["operation_id"] for item in result], [turn["operation_id"] for turn in turns])
        self.assertEqual([self.send(turn) for turn in turns], result)

    def send(self, payload, key=KEY):
        try:
            return exchange(payload, key, port=self.port)
        except HTTPError as error:
            error.close()
            raise

    def test_parallel_duplicate_persists_one_reply(self):
        payload = self.payload()
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            first, second = list(pool.map(self.send, [payload, payload]))
        self.assertEqual(first, second)
        self.assertEqual(first["source"], "fixture")
        with psycopg.connect(DSN) as conn:
            rows = conn.execute(
                "SELECT response FROM phase0_turn WHERE operation_id = %s",
                (payload["operation_id"],),
            ).fetchall()
            status = conn.execute("SELECT status FROM townwhisper_turn_job WHERE operation_id = %s",
                                  (payload["operation_id"],)).fetchone()
        self.assertEqual(rows, [(first,)])
        self.assertEqual(status, ("done",))

    def test_idempotency_key_conflict(self):
        payload = self.payload()
        self.send(payload)
        with self.assertRaises(HTTPError) as error:
            self.send(dict(payload, prompt="Another text"))
        self.assertEqual(error.exception.code, 409)

    def test_saved_memory_only_searches_selected_branch_and_pair(self):
        branch, other_branch = str(uuid.uuid4()), str(uuid.uuid4())
        first = dict(self.payload(), actor_sim_id="11", branch_id=branch, prompt="Встреча в библиотеке",
                     game_context={"recipient_name": "Мира", "personality_traits": ["Creative"]})
        hidden = dict(self.payload(), actor_sim_id="11", branch_id=other_branch, prompt="Секрет о библиотеке")
        for item in (first, hidden):
            self.send(item)
        params = dict(branch_id=branch, actor_sim_id=first["actor_sim_id"],
                      sim_id=first["sim_id"], query="БИБЛИОТЕК")
        request = Request(f"http://127.0.0.1:{self.port}/v1/memory",
                          data=json.dumps(params).encode("utf-8"),
                          headers={"Authorization": "Bearer " + KEY, "Content-Type": "application/json"})
        with urlopen(request, timeout=5) as response:
            profile = json.load(response)
        self.assertEqual(profile["profile"]["recipient_name"], "Мира")
        self.assertEqual([turn["player_message"] for turn in profile["turns"]], ["Встреча в библиотеке"])
        with self.assertRaises(HTTPError) as error:
            self.send(dict(self.payload(), actor_sim_id="11", branch_id=other_branch,
                           previous_operation_id=first["operation_id"]))
        self.assertEqual(error.exception.code, 409)

    def test_phone_sends_only_to_active_contact_and_invalidates_closed_session(self):
        base = f"http://127.0.0.1:{self.port}"
        with urlopen(base + "/phone", timeout=5) as response:
            html = response.read().decode("utf-8")
        phone_key = re.search(r'name="townwhisper-token" content="([^"]+)"', html)[1]
        game_auth = {"Authorization": "Bearer " + KEY}
        phone_auth = {"X-Townwhisper-Token": phone_key}

        def call(path, body=None, headers=None):
            headers = dict(headers or {})
            if body is not None:
                body = json.dumps(body).encode("utf-8")
                headers["Content-Type"] = "application/json"
            req = Request(base + path, data=body, headers=headers)
            try:
                with urlopen(req, timeout=5) as response:
                    return json.load(response)
            except HTTPError as error:
                error.close()
                raise

        sid = str(uuid.uuid4())
        self.addCleanup(call, "/v1/phone/lease", {"session_id": sid, "active": False}, game_auth)
        operation = self.payload()["operation_id"]
        contact = {"sim_id": "20", "name": "Мира", "friendship": 68, "romance": 0,
                   "game_context": {"recipient_name": "Мира", "relationship": {"friendship": 68}}}
        call("/v1/phone/session", {"session_id": sid, "actor_sim_id": "10", "actor_name": "Алекс",
                                  "selected": "20", "contacts": [contact]}, game_auth)
        with self.assertRaises(HTTPError) as error:
            call("/v1/phone/state")
        self.assertEqual(error.exception.code, 401)
        entry = call("/v1/phone/state", headers=phone_auth)["session"]["contacts"][0]
        self.assertNotIn("game_context", entry)
        message = {"session_id": sid, "sim_id": "20", "operation_id": operation, "prompt": "Привет!"}
        reply = call("/v1/phone/message", message, phone_auth)
        self.assertEqual(reply["reply"], "Привет! Как здорово тебя видеть. Как у тебя дела?")
        self.assertEqual(reply, call("/v1/phone/message", message, phone_auth))
        with self.assertRaises(HTTPError) as error:
            call("/v1/phone/message", dict(message, prompt="Другой текст"), phone_auth)
        self.assertEqual(error.exception.code, 409)
        with self.assertRaises(HTTPError) as error:
            call("/v1/phone/message", dict(message, sim_id="99"), phone_auth)
        self.assertEqual(error.exception.code, 404)
        call("/v1/phone/lease", {"session_id": sid, "active": False}, game_auth)
        with self.assertRaises(HTTPError) as error:
            call("/v1/phone/message", message, phone_auth)
        self.assertEqual(error.exception.code, 409)

    def test_follow_up_only_reads_its_own_participants_and_chain(self):
        first = dict(self.payload(), actor_sim_id="11", prompt="Первый разговор")
        independent = dict(self.payload(), actor_sim_id="11", prompt="Другая цепочка")
        for request in (first, independent):
            self.send(request)

        follow_up = dict(self.payload(), actor_sim_id="11", previous_operation_id=first["operation_id"])
        next_turn = dict(self.payload(), actor_sim_id="11", previous_operation_id=follow_up["operation_id"])
        with patch("server.local_reply", wraps=local_reply) as scripted:
            self.send(follow_up)
            self.assertEqual(len(scripted.call_args.args[2]), 1)
            result = self.send(next_turn)
            self.assertEqual(len(scripted.call_args.args[2]), 2)
            self.assertEqual(result, self.send(next_turn))
            latest = next_turn
            for expected in (3, 4, 4):
                latest = dict(self.payload(), actor_sim_id="11", previous_operation_id=latest["operation_id"])
                self.send(latest)
                self.assertEqual(len(scripted.call_args.args[2]), expected)

        for actor, predecessor in (("11", str(uuid.uuid4())), ("12", first["operation_id"])):
            with self.assertRaises(HTTPError) as error:
                self.send(dict(self.payload(), actor_sim_id=actor, previous_operation_id=predecessor))
            self.assertEqual(error.exception.code, 409)

    def test_persists_both_participants_for_targeted_dialogue(self):
        payload = dict(self.payload(), actor_sim_id="1234567890123456789")
        self.send(payload)
        with psycopg.connect(DSN) as conn:
            row = conn.execute(
                "SELECT request FROM phase0_turn WHERE operation_id = %s",
                (payload["operation_id"],),
            ).fetchone()
        self.assertEqual(row, (payload,))

    def test_replays_legacy_rows_without_actor(self):
        payload = self.payload()
        reply = {
            "schema_version": 1,
            "operation_id": payload["operation_id"],
            "source": "fixture",
            "reply": "Previously stored reply.",
        }
        with psycopg.connect(DSN) as conn:
            conn.execute(
                "INSERT INTO phase0_turn (operation_id, request, response) VALUES (%s, %s, %s)",
                (payload["operation_id"], psycopg.types.json.Jsonb(payload), psycopg.types.json.Jsonb(reply)),
            )
        self.assertEqual(self.send(payload), reply)

    def test_persists_game_context_and_rejects_non_finite_scores(self):
        context = {
            "actor_name": "Алекс",
            "recipient_name": "Мира",
            "personality_traits": ["Creative", "HotHeaded"],
            "equipped_traits": ["Creative", "HotHeaded", "QuickLearner"],
            "mood": "angry",
            "relationship": {"friendship": 68, "romance": -12, "bits": ["GoodFriends"]},
        }
        payload = dict(self.payload(), game_context=context)
        self.assertIn("Привет", self.send(payload)["reply"])
        with psycopg.connect(DSN) as conn:
            row = conn.execute(
                "SELECT request->'game_context' FROM phase0_turn WHERE operation_id = %s",
                (payload["operation_id"],),
            ).fetchone()
        self.assertEqual(row, (context,))
        invalid = dict(context, relationship={"friendship": "inf"})
        with self.assertRaises(HTTPError) as error:
            self.send(dict(self.payload(), game_context=invalid))
        self.assertEqual(error.exception.code, 422)

    def test_rejects_wrong_token_and_extra_fields(self):
        payload = self.payload()
        with self.assertRaises(HTTPError) as error:
            self.send(payload, "wrong")
        self.assertEqual(error.exception.code, 401)
        with self.assertRaises(HTTPError) as error:
            self.send(dict(payload, action="change_save"))
        self.assertEqual(error.exception.code, 422)


class ModelContextTests(unittest.TestCase):
    def test_sends_separate_context_and_message_without_sim_ids(self):
        request = TurnRequest.model_validate({
            "schema_version": 1,
            "operation_id": str(uuid.uuid4()),
            "sim_id": "4002",
            "actor_sim_id": "4001",
            "prompt": "Привет, Мира!",
            "game_context": {
                "actor_name": "Алекс", "recipient_name": "Мира",
                "personality_traits": ["Creative", "HotHeaded"],
                "mood": "angry",
                "relationship": {"friendship": 68, "romance": -12},
            },
        })
        provider = AsyncMock(return_value={"say":"Привет. Давай поговорим чуть позже.", "emotion":"neutral",
                                           "action":"none", "memory":None, "importance":0})
        with patch("server.PROVIDER", "test-config"), patch("server.request_reply", provider):
            history = [{"player_message": "Доброе утро!", "recipient_reply": "Как спалось?"}]
            response = asyncio.run(generate(request, history))
        data = provider.call_args.args[1]
        self.assertEqual(data["player_message"], request.prompt)
        self.assertEqual(data["previous_turns"], history)
        self.assertEqual(data["character_context"]["personality_traits"], ["Creative", "HotHeaded"])
        self.assertEqual(data["character_context"]["relationship"]["romance"], -12)
        self.assertNotIn("4002", json.dumps(data))
        self.assertNotIn("4001", json.dumps(data))
        self.assertEqual(response.source, "model")
        self.assertEqual(response.emotion, "neutral")

if __name__ == "__main__":
    unittest.main()
