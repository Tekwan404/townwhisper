import concurrent.futures
import os
import socket
import threading
import unittest
import uuid
from pathlib import Path
import sys
from urllib.error import HTTPError

import psycopg
import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mod"))
from phase0_wire import exchange

if os.environ.get("PHASE0_OPENAI_MODEL"):
    raise RuntimeError("Unset PHASE0_OPENAI_MODEL to run fixture tests")

from server import DSN, app, run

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
        self.assertEqual(rows, [(first,)])

    def test_idempotency_key_conflict(self):
        payload = self.payload()
        self.send(payload)
        with self.assertRaises(HTTPError) as error:
            self.send(dict(payload, prompt="Another text"))
        self.assertEqual(error.exception.code, 409)

    def test_rejects_wrong_token_and_extra_fields(self):
        payload = self.payload()
        with self.assertRaises(HTTPError) as error:
            self.send(payload, "wrong")
        self.assertEqual(error.exception.code, 401)
        with self.assertRaises(HTTPError) as error:
            self.send(dict(payload, action="change_save"))
        self.assertEqual(error.exception.code, 422)


if __name__ == "__main__":
    unittest.main()
