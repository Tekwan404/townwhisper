"""End-to-end integration and regression suite for Workstreams 1-4."""

from __future__ import annotations

import asyncio
import json
import os
import re
import socket
import sys
import tempfile
import threading
import time
import types
import unittest
import zipfile
import zlib
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

import psycopg

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "mod") not in sys.path:
    sys.path.insert(0, str(ROOT / "mod"))

KEY = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
DSN = os.environ.get("PHASE0_DSN") or "postgresql://postgres@127.0.0.1:54339/townwhisper_test"
os.environ.setdefault("PHASE0_DSN", DSN)
os.environ.setdefault("PHASE0_TOKEN", KEY)
os.environ.setdefault("TOWNWHISPER_DEV", "1")

import server  # noqa: E402
import uvicorn  # noqa: E402
from mod.townwhisper_slice import adult_pair  # noqa: E402
from townwhisper_memory_v2 import apply_runtime_settings, load_runtime_settings  # noqa: E402
from townwhisper_provider import CallBudget, PROVIDER_PRESETS  # noqa: E402


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _http_json(
    base_url: str,
    path: str,
    *,
    method: str = "GET",
    body: dict | None = None,
    headers: dict[str, str] | None = None,
):
    hdrs = dict(headers or {})
    data = None
    if body is not None:
        hdrs["Content-Type"] = "application/json"
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = Request(base_url + path, data=data, headers=hdrs, method=method)
    with urlopen(req, timeout=8) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


class TestScaleformAndBuildArtifacts(unittest.TestCase):
    def test_actionscript_panels_contracts_and_no_remove_children(self):
        as_dir = ROOT / "ui" / "scaleform"
        for as_file in as_dir.glob("*.as"):
            self.assertNotIn(".removeChildren(", as_file.read_text(encoding="utf-8"), as_file.name)
        phone_as = (as_dir / "TownwhisperPhoneScreen.as").read_text(encoding="utf-8")
        panels_as = (as_dir / "TownwhisperInGamePanels.as").read_text(encoding="utf-8")
        hud_as = (as_dir / "HudConversation.as").read_text(encoding="utf-8")
        theme_as = (as_dir / "TownwhisperTheme.as").read_text(encoding="utf-8")
        comp_as = (as_dir / "TownwhisperComponents.as").read_text(encoding="utf-8")
        hub_as = (as_dir / "HudTownwhisper.as").read_text(encoding="utf-8")
        hub_py = (ROOT / "mod" / "townwhisper_hub.py").read_text(encoding="utf-8")
        phone_css = (ROOT / "ui" / "phone" / "phone.css").read_text(encoding="utf-8")

        self.assertIn("nativeAppBar", phone_as)
        self.assertIn("PhoneIsland", phone_as)
        self.assertIn("TownwhisperInGamePanels", phone_as)
        self.assertIn("TownwhisperTheme.palette", panels_as)
        for comp_sym in ("screenHeader", "segmentedBar", "toggleSwitch", "rangeSlider", "swatchCard", "moodRu", "memoryKindRu"):
            self.assertIn(comp_sym, comp_as)
        self.assertNotIn("webbrowser", hub_py)
        self.assertNotIn("Веб-студия", hub_as)
        self.assertNotIn("Открыть в браузере", hub_as)
        for frame_kind in ("feed_v1", "tree_v1", "sim_studio_v1", "coop_v1", "ui_config_v1", "memory_v1", "island_v1"):
            self.assertIn(frame_kind, panels_as)
        self.assertIn("dsave", hud_as)
        self.assertIn("dchunk", hud_as)
        self.assertIn("ConversationSteerBar", hud_as)
        self.assertIn("speech_meta", hud_as)
        self.assertIn("pie_ring_v1", hud_as)
        self.assertIn("TownwhisperPieRing", hud_as)
        phone_js = (ROOT / "ui" / "phone" / "phone.js").read_text(encoding="utf-8")
        self.assertIn("memory-map-svg", phone_js)
        self.assertIn("unsaved-bar", phone_js)
        self.assertIn("renderInviteModal", phone_js)
        for theme_id in ("dusk", "sunrise", "rain", "paper", "contrast"):
            self.assertIn(theme_id, theme_as)
            self.assertIn(f'[data-theme="{theme_id}"]', phone_css)

    def test_compiled_swf_contains_panels_and_five_frames_when_built(self):
        env_swf = os.environ.get("TOWNWHISPER_TEST_SWF")
        if not env_swf:
            self.skipTest("Set TOWNWHISPER_TEST_SWF to verify built SWF bytecode")
        swf_path = Path(env_swf)
        self.assertTrue(swf_path.exists(), f"Built SWF missing at {swf_path}")
        raw = swf_path.read_bytes()
        if raw[:3] == b"CWS":
            body = zlib.decompress(raw[8:])
        else:
            body = raw[8:]
        for symbol in (
            b"TownwhisperInGamePanels",
            b"TownwhisperPieRing",
            b"pie_ring_v1",
            b"TownwhisperComponents",
            b"toyAppIcon",
            b"drawLightCard",
            b"TownwhisperNavigation",
            b"PhoneIsland",
            b"ConversationSteerBar",
            b"InviteSheet",
            b"TownwhisperFrameAssembler",
            b"screenHeader",
            b"segmentedBar",
            b"toggleSwitch",
            b"rangeSlider",
            b"swatchCard",
            b"feed_v1",
            b"tree_v1",
            b"sim_studio_v1",
            b"coop_v1",
            b"ui_config_v1",
            b"memory_v1",
            b"island_v1",
        ):
            self.assertIn(symbol, body, f"{symbol!r} not found in compiled SWF")

    def test_compiled_ts4script_bytecode_magic_when_built(self):
        env_mod = os.environ.get("TOWNWHISPER_TEST_TS4SCRIPT")
        if not env_mod:
            self.skipTest("Set TOWNWHISPER_TEST_TS4SCRIPT to verify built .ts4script")
        mod_path = Path(env_mod)
        self.assertTrue(mod_path.exists(), f"Built ts4script missing at {mod_path}")
        with zipfile.ZipFile(mod_path, "r") as zf:
            names = set(zf.namelist())
            self.assertIn("townwhisper_ingame_ui.pyc", names)
            self.assertIn("townwhisper_drafts.pyc", names)
            header = zf.read("townwhisper_ingame_ui.pyc")[:4]
            self.assertEqual(header.hex(), "420d0d0a")


class TestDraftsAndAgePolicy(unittest.TestCase):
    def test_disk_drafts_persist_across_reload_and_clear_on_confirm(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            branch_mod = types.ModuleType("townwhisper_branch")
            branch_mod.local_data_path = lambda name: tmp_path / name
            with patch.dict(sys.modules, {"townwhisper_branch": branch_mod}):
                sys.modules.pop("townwhisper_drafts", None)
                from mod.townwhisper_drafts import (
                    load_saved_draft,
                    save_draft_persistent,
                    saved_drafts_for_actor,
                )

                self.assertTrue(save_draft_persistent("br-1", 101, 202, "Привет! Заглянешь вечером?"))
                self.assertEqual(load_saved_draft("br-1", 101, 202), "Привет! Заглянешь вечером?")
                self.assertEqual(load_saved_draft("br-2", 101, 202), "")
                self.assertEqual(load_saved_draft("br-1", 101, 303), "")

                reloaded = json.loads((tmp_path / "phone-drafts.json").read_text(encoding="utf-8"))
                self.assertEqual(reloaded["br-1:101:202"], "Привет! Заглянешь вечером?")
                self.assertEqual(saved_drafts_for_actor("br-1", 101), {202: "Привет! Заглянешь вечером?"})

                # Clear on confirmed delivery
                self.assertTrue(save_draft_persistent("br-1", 101, 202, ""))
                self.assertEqual(load_saved_draft("br-1", 101, 202), "")
                self.assertEqual(saved_drafts_for_actor("br-1", 101), {})
            sys.modules.pop("townwhisper_drafts", None)

    def test_strict_adult_age_policy_blocks_minor_and_unknown_ages(self):
        self.assertTrue(adult_pair("YOUNGADULT", "ADULT"))
        self.assertTrue(adult_pair("YOUNG_ADULT", "ELDER"))
        self.assertFalse(adult_pair("TEEN", "YOUNGADULT"))
        self.assertFalse(adult_pair("YOUNGADULT", "CHILD"))
        self.assertFalse(adult_pair("UNKNOWN", "ADULT"))
        self.assertFalse(adult_pair("", "ADULT"))
        self.assertFalse(adult_pair(None, "YOUNGADULT"))

    def test_chunked_hud_v2_frames_respect_utf8_2046_byte_limit(self):
        sims4_cmd = types.ModuleType("sims4.commands")
        sims4_cmd.CommandType = types.SimpleNamespace(Live=1)
        sims4_cmd.Command = lambda *a, **kw: (lambda fn: fn)
        sims4_pkg = types.ModuleType("sims4")
        sims4_pkg.commands = sims4_cmd
        diag_mod = types.ModuleType("townwhisper_diagnostics")
        diag_mod.log = lambda *a, **kw: None
        native_mod = types.ModuleType("townwhisper_native_speech")
        native_mod.send_widget_frame = lambda *a, **kw: True
        native_mod.show_native_notice = lambda *a, **kw: True
        p0_diag = types.ModuleType("phase0_dialogue")
        p0_diag.read_local_token = lambda: ""
        p0_diag.show_native_notice = lambda *a, **kw: None
        p0_diag.sim_name = lambda *a, **kw: "Sim"
        p0_diag.valid_token = lambda *a, **kw: True
        p0_wire = types.ModuleType("phase0_wire")
        p0_wire.request_json = lambda *a, **kw: {}
        branch_mod = types.ModuleType("townwhisper_branch")
        branch_mod.current_branch = lambda *a, **kw: None
        forms_mod = types.ModuleType("townwhisper_forms")
        forms_mod.service_request = lambda *a, **kw: None
        sett_mod = types.ModuleType("townwhisper_settings")
        sett_mod.current = lambda *a, **kw: True
        sett_mod.load_settings = lambda *a, **kw: {}
        sett_mod.push_ui_state = lambda *a, **kw: None
        sett_mod.save_setting = lambda *a, **kw: True
        sett_mod.sync_ui_to_server = lambda *a, **kw: True
        with patch.dict(
            sys.modules,
            {
                "alarms": types.ModuleType("alarms"),
                "clock": types.ModuleType("clock"),
                "services": types.ModuleType("services"),
                "sims4": sims4_pkg,
                "sims4.commands": sims4_cmd,
                "phase0_dialogue": p0_diag,
                "phase0_wire": p0_wire,
                "townwhisper_branch": branch_mod,
                "townwhisper_diagnostics": diag_mod,
                "townwhisper_forms": forms_mod,
                "townwhisper_native_speech": native_mod,
                "townwhisper_settings": sett_mod,
            },
        ):
            sys.modules.pop("townwhisper_ingame_ui", None)
            from mod.townwhisper_ingame_ui import chunk_hud_v2_frames

            long_ru = ("Кириллический текст с символами | и % для проверки лимита кадра. " * 70)
            frames = chunk_hud_v2_frames("memory_v1", 7, "req1", ["101", "Сим", "all", long_ru])
            self.assertGreater(len(frames), 1)
            for frame in frames:
                # frame[1:-1] corresponds to payload byte commands inside Begin..End
                self.assertLessEqual(len(frame) - 2, 2046)
        sys.modules.pop("townwhisper_ingame_ui", None)

    def test_ui_settings_accepts_all_five_themes(self):
        sims4_cmd = types.ModuleType("sims4.commands")
        sims4_cmd.CommandType = types.SimpleNamespace(Live=1)
        sims4_cmd.Command = lambda *a, **kw: (lambda fn: fn)
        sims4_pkg = types.ModuleType("sims4")
        sims4_pkg.commands = sims4_cmd
        with patch.dict(
            sys.modules,
            {
                "services": types.ModuleType("services"),
                "sims4": sims4_pkg,
                "sims4.commands": sims4_cmd,
                "townwhisper_native_speech": types.SimpleNamespace(show_game_options=lambda *a: True),
            },
        ):
            sys.modules.pop("townwhisper_settings", None)
            from mod.townwhisper_settings import valid_value

            for theme_id in ("dusk", "sunrise", "rain", "paper", "contrast"):
                self.assertTrue(valid_value("phone_theme", theme_id))
        sys.modules.pop("townwhisper_settings", None)


class TestEndToEndServerAndCoop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = _free_port()
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.uvicorn_server = uvicorn.Server(
            uvicorn.Config(server.app, host="127.0.0.1", port=cls.port, log_level="warning")
        )
        cls.thread = threading.Thread(
            target=server.run, args=(cls.uvicorn_server,), daemon=True
        )
        cls.thread.start()
        for _ in range(50):
            try:
                status, _ = _http_json(cls.base, "/health")
                if status == 200:
                    break
            except Exception:
                time.sleep(0.1)
        else:
            raise RuntimeError("Audit test server failed to start")

    @classmethod
    def tearDownClass(cls):
        cls.uvicorn_server.should_exit = True
        cls.thread.join(timeout=5)

    def _bearer(self):
        return {"Authorization": "Bearer " + KEY}

    def test_bearer_local_token_auth_and_rejects_bad_token(self):
        status, presets = _http_json(self.base, "/v1/studio/presets", headers=self._bearer())
        self.assertEqual(status, 200)
        self.assertIn("behavior_presets", presets)

        with self.assertRaises(HTTPError) as unauth:
            _http_json(self.base, "/v1/studio/presets", headers={"Authorization": "Bearer wrong"})
        unauth.exception.close()
        self.assertEqual(unauth.exception.code, 401)

    def test_world_command_end_to_end_with_action_receipt_and_sms_zero_deltas(self):
        branch = str(uuid4())
        op_sit = str(uuid4())
        op_sms = str(uuid4())
        base_ctx = {
            "recipient_name": "Белла Гот",
            "actor_name": "Алекс",
            "age": "YOUNGADULT",
            "actor_age": "YOUNGADULT",
            "mood": "happy",
            "personality_traits": ["Romantic"],
            "relationship": {"friendship": 55, "romance": 0},
        }
        mocked = AsyncMock(
            side_effect=[
                {
                    "say": "Давай присядем на диван!",
                    "emotion": "joy",
                    "emotion_intensity": 2,
                    "thought": "Хорошая идея посидеть рядом.",
                    "action": "none",
                    "world_command": {"intent": "sit_together", "target": "sofa"},
                    "memory": "Сели вместе на диван",
                    "importance": 2,
                    "friendship_delta": 1,
                    "romance_delta": 0,
                },
                {
                    "say": "Отлично, зайду к тебе с дочкой Кассандрой!",
                    "emotion": "joy",
                    "emotion_intensity": 2,
                    "action": "none",
                    "world_command": {"intent": "visit_with_group", "companions": ["дочка"]},
                    "memory": "Обещала зайти в гости с дочкой",
                    "importance": 2,
                    "friendship_delta": 2,
                    "romance_delta": 2,
                },
            ]
        )
        with patch.object(server, "PROVIDER", Mock(timeout=3)), patch.object(server, "request_reply", mocked):
            _, sit_res = _http_json(
                self.base,
                "/v1/dialogue/turn",
                method="POST",
                headers=self._bearer(),
                body={
                    "schema_version": 1,
                    "operation_id": op_sit,
                    "branch_id": branch,
                    "actor_sim_id": "101",
                    "sim_id": "202",
                    "prompt": "Давай присядем на диван",
                    "game_context": base_ctx,
                },
            )
            self.assertEqual(sit_res["world_command"], {"intent": "sit_together", "target": "sofa"})
            self.assertEqual(sit_res["thought"], "Хорошая идея посидеть рядом.")

            # SMS without phone_relationships zeroes deltas while forwarding visit_with_group
            _, sms_res = _http_json(
                self.base,
                "/v1/dialogue/turn",
                method="POST",
                headers=self._bearer(),
                body={
                    "schema_version": 1,
                    "operation_id": op_sms,
                    "branch_id": branch,
                    "actor_sim_id": "101",
                    "sim_id": "202",
                    "channel": "phone",
                    "prompt": "Приходи в гости с дочкой",
                    "game_context": base_ctx,
                },
            )
            self.assertEqual(sms_res["world_command"], {"intent": "visit_with_group", "companions": ["дочка"]})
            self.assertEqual(sms_res["friendship_delta"], 0)
            self.assertEqual(sms_res["romance_delta"], 0)

        # ActionReceipt lifecycle for world_command independent of relationship delta
        for outcome in ("queued", "started", "fulfilled"):
            st, ack = _http_json(
                self.base,
                "/v1/dialogue/action-receipt",
                method="POST",
                headers=self._bearer(),
                body={
                    "branch_id": branch,
                    "actor_sim_id": "101",
                    "sim_id": "202",
                    "operation_id": op_sit,
                    "action": "sit_together",
                    "outcome": outcome,
                },
            )
            self.assertEqual((st, ack["outcome"]), (200, outcome))

    def test_memory_v2_clothing_profile_delivery_and_deleted_memory_exclusion(self):
        branch = str(uuid4())
        sim_id = "2020"
        actor_id = "1010"
        _, saved_sim = _http_json(
            self.base,
            f"/v1/studio/sim/{sim_id}",
            method="POST",
            headers=self._bearer(),
            body={
                "branch_id": branch,
                "clothing": "Тёмное бархатное платье и серебряное кольцо",
                "speech_traits": "Говорит сдержанно и метко",
                "background": "Живёт в Винденбурге",
                "world_notes": "Старый театр закрыт",
                "behavior_rules": "Всегда держит слово",
                "habits": "Пьёт зелёный чай по утрам",
                "goals": "Открыть галерею",
                "secrets": "Хранит старый ключ",
                "preset": "romance",
                "sliders": {"warmth": 85, "drama": 20, "verbosity": 60, "flirt_openness": 30, "autonomy_drive": 55},
            },
        )
        self.assertTrue(saved_sim["saved"])
        self.assertEqual(saved_sim["profile"]["clothing"], "Тёмное бархатное платье и серебряное кольцо")

        _, added = _http_json(
            self.base,
            f"/v1/studio/memories/{sim_id}",
            method="POST",
            headers=self._bearer(),
            body={
                "branch_id": branch,
                "actor_sim_id": actor_id,
                "summary": "Вместе нашли потерянный медальон в саду",
                "importance": 5,
                "pinned": True,
            },
        )
        manual_mem_id = added["memory_id"]

        captured_inputs = []

        async def capture_reply(_cfg, model_input, **_kw):
            captured_inputs.append(model_input)
            return {
                "say": "Привет! Помню про медальон.",
                "emotion": "joy",
                "action": "none",
                "memory": "Вспомнили про медальон у фонтана",
                "importance": 2,
                "friendship_delta": 1,
                "romance_delta": 0,
            }

        turn_base = {
            "schema_version": 1,
            "branch_id": branch,
            "actor_sim_id": actor_id,
            "sim_id": sim_id,
            "use_story": True,
            "game_context": {
                "recipient_name": "Кассандра",
                "actor_name": "Алекс",
                "age": "YOUNGADULT",
                "actor_age": "YOUNGADULT",
                "mood": "happy",
                "personality_traits": ["Creative"],
                "relationship": {"friendship": 40, "romance": 0},
            },
        }
        with patch.object(server, "PROVIDER", Mock(timeout=3)), patch.object(server, "request_reply", side_effect=capture_reply):
            _http_json(
                self.base,
                "/v1/dialogue/turn",
                method="POST",
                headers=self._bearer(),
                body=dict(turn_base, operation_id=str(uuid4()), prompt="Привет, что вспомнишь о нашем разговоре?"),
            )
            first_input = captured_inputs[-1]
            persona = first_input["story_and_persona"]
            self.assertEqual(persona["clothing"], "Тёмное бархатное платье и серебряное кольцо")
            self.assertEqual(persona["habits"], "Пьёт зелёный чай по утрам")
            self.assertEqual(persona["goals"], "Открыть галерею")
            self.assertEqual(persona["behavior_rules"], "Всегда держит слово")
            self.assertEqual(persona["secrets"], "Хранит старый ключ")
            self.assertEqual(first_input["character"]["behavior_preset"], "romance")
            self.assertEqual(first_input["character"]["behavior_sliders"]["warmth"], 85)
            self.assertTrue(any("медальон" in m["summary"] for m in first_input["memories"]))

            # Now list memories (including dialogue V2 memory persisted from previous turn) and delete both
            _, mem_list = _http_json(
                self.base,
                f"/v1/studio/memories/{sim_id}?branch_id={branch}",
                headers=self._bearer(),
            )
            for m in mem_list["memories"]:
                _http_json(
                    self.base,
                    f"/v1/studio/memories/{m['memory_id']}?branch_id={branch}",
                    method="DELETE",
                    headers=self._bearer(),
                )
            self.assertTrue(any(m["memory_id"] == manual_mem_id for m in mem_list["memories"]))

            _http_json(
                self.base,
                "/v1/dialogue/turn",
                method="POST",
                headers=self._bearer(),
                body=dict(turn_base, operation_id=str(uuid4()), prompt="Медальон ещё у тебя?"),
            )
            second_input = captured_inputs[-1]
            self.assertFalse(any("медальон" in (m.get("summary") or "") for m in second_input.get("memories", [])))
            self.assertFalse(any("медальон" in json.dumps(r, ensure_ascii=False) for r in second_input.get("remembered_dialogue", [])))

    def test_phone_history_filters_in_person_and_preserves_order(self):
        branch = str(uuid4())
        actor_id = "7101"
        sim_id = "7202"
        ctx = {
            "recipient_name": "Дина",
            "actor_name": "Алекс",
            "age": "YOUNGADULT",
            "actor_age": "YOUNGADULT",
            "mood": "fine",
            "relationship": {"friendship": 25, "romance": 0},
        }
        mocked = AsyncMock(
            side_effect=[
                {"say": "Это очно у кофейни.", "emotion": "neutral", "action": "none", "memory": None, "importance": 0, "friendship_delta": 0, "romance_delta": 0},
                {"say": "Первое СМС от меня.", "emotion": "neutral", "action": "none", "memory": None, "importance": 0, "friendship_delta": 0, "romance_delta": 0},
                {"say": "Второе СМС вдогонку.", "emotion": "neutral", "action": "none", "memory": None, "importance": 0, "friendship_delta": 0, "romance_delta": 0},
            ]
        )
        with patch.object(server, "PROVIDER", Mock(timeout=3)), patch.object(server, "request_reply", mocked):
            for ch, prompt in (
                (None, "Личная встреча"),
                ("phone", "Первое сообщение по телефону"),
                ("phone", "Второе сообщение по телефону"),
            ):
                payload = {
                    "schema_version": 1,
                    "operation_id": str(uuid4()),
                    "branch_id": branch,
                    "actor_sim_id": actor_id,
                    "sim_id": sim_id,
                    "prompt": prompt,
                    "game_context": ctx,
                }
                if ch:
                    payload["channel"] = ch
                _http_json(self.base, "/v1/dialogue/turn", method="POST", headers=self._bearer(), body=payload)

        # Open web session & fetch /v1/phone/history
        _, phone_html_req = (200, urlopen(Request(self.base + "/phone"), timeout=5).read().decode("utf-8"))
        m = re.search(r'name="townwhisper-token" content="([^"]+)"', phone_html_req)
        self.assertIsNotNone(m)
        ui_tok = m.group(1)
        sess_id = str(uuid4())
        _http_json(
            self.base,
            "/v1/phone/session",
            method="POST",
            headers=self._bearer(),
            body={
                "session_id": sess_id,
                "branch_id": branch,
                "actor_sim_id": actor_id,
                "actor_name": "Алекс",
                "contacts": [
                    {"sim_id": sim_id, "name": "Дина", "friendship": 25, "romance": 0, "game_context": ctx}
                ],
            },
        )
        _, hist = _http_json(
            self.base,
            f"/v1/phone/history?session_id={sess_id}&sim_id={sim_id}",
            headers={"X-Townwhisper-Token": ui_tok},
        )
        bodies = [line["body"] for line in hist["messages"]]
        self.assertEqual(
            bodies,
            [
                "Первое сообщение по телефону",
                "Первое СМС от меня.",
                "Второе сообщение по телефону",
                "Второе СМС вдогонку.",
            ],
        )

    def test_runtime_persistence_across_restart_and_base_url_409_guard(self):
        fake_provider = types.SimpleNamespace(
            preset="tooken",
            base_url="https://tooken.club/v1",
            model="deepseek-chat",
            fast_model="deepseek-chat",
            temperature=0.78,
            anti_slop=True,
            disable_thinking=False,
            budget=CallBudget(500),
        )
        with patch.object(server, "PROVIDER", fake_provider):
            with self.assertRaises(HTTPError) as conflict:
                _http_json(
                    self.base,
                    "/v1/studio/runtime",
                    method="POST",
                    headers=self._bearer(),
                    body={"base_url": "https://evil.example/v1"},
                )
            conflict.exception.close()
            self.assertEqual(conflict.exception.code, 409)

            _, saved = _http_json(
                self.base,
                "/v1/studio/runtime",
                method="POST",
                headers=self._bearer(),
                body={"model": "deepseek-v4-pro", "gossip_enabled": False, "anti_slop": False},
            )
            self.assertTrue(saved["saved"])

        # Simulate server restart onto a fresh Provider + default flags
        restarted_provider = types.SimpleNamespace(
            preset="tooken",
            base_url="https://tooken.club/v1",
            model="default-before-restart",
            fast_model="fast-default",
            temperature=0.78,
            anti_slop=True,
            disable_thinking=False,
            budget=CallBudget(500),
        )
        restarted_flags = {"gossip_enabled": True, "reflections_enabled": True}

        async def reload_from_db():
            async with await psycopg.AsyncConnection.connect(DSN, connect_timeout=3) as conn:
                return await load_runtime_settings(conn)

        loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
        persisted = asyncio.run(reload_from_db(), loop_factory=loop_factory)
        apply_runtime_settings(
            persisted,
            restarted_provider,
            restarted_flags,
            presets=PROVIDER_PRESETS,
            call_budget_cls=CallBudget,
        )
        self.assertEqual(restarted_provider.model, "deepseek-v4-pro")
        self.assertFalse(restarted_provider.anti_slop)
        self.assertFalse(restarted_flags["gossip_enabled"])

    def test_coop_two_client_auth_presence_chat_invite_and_leave(self):
        branch = str(uuid4())
        _, c1 = _http_json(
            self.base,
            "/v1/coop/rooms",
            method="POST",
            headers=self._bearer(),
            body={
                "room_name": "Тестовый Уиллоу Крик",
                "player_id": "pl-host",
                "display_name": "Игрок 1",
                "shared_branch_id": branch,
                "allow_shared_feed": True,
                "allow_shared_gossip": False,
                "active_sim_id": "101",
                "active_sim_name": "Алекс",
                "current_lot": "Кофейня",
            },
        )
        room_id = c1["room_id"]
        c1_hdrs = {**self._bearer(), "X-Coop-Member-Token": c1["member_token"]}

        _, c2 = _http_json(
            self.base,
            "/v1/coop/rooms/join",
            method="POST",
            headers=self._bearer(),
            body={
                "invite_code": c1["invite_code"],
                "player_id": "pl-guest",
                "display_name": "Игрок 2",
                "active_sim_id": "202",
                "active_sim_name": "Белла",
                "current_lot": "Парк",
            },
        )
        c2_hdrs = {**self._bearer(), "X-Coop-Member-Token": c2["member_token"]}

        # Unauthenticated state/heartbeat rejected; foreign author rejected; mode='system' rejected
        with self.assertRaises(HTTPError) as missing_tok:
            _http_json(self.base, f"/v1/coop/state?room_id={room_id}", headers=self._bearer())
        missing_tok.exception.close()
        self.assertEqual(missing_tok.exception.code, 401)

        with self.assertRaises(HTTPError) as spoof_msg:
            _http_json(
                self.base,
                "/v1/coop/message",
                method="POST",
                headers=c1_hdrs,
                body={
                    "room_id": room_id,
                    "sender_player_id": c2["member_id"],
                    "sender_name": "Игрок 2",
                    "mode": "ic",
                    "body": "Поддельное сообщение",
                },
            )
        spoof_msg.exception.close()
        self.assertEqual(spoof_msg.exception.code, 403)

        with self.assertRaises(HTTPError) as sys_msg:
            _http_json(
                self.base,
                "/v1/coop/message",
                method="POST",
                headers=c1_hdrs,
                body={
                    "room_id": room_id,
                    "sender_player_id": c1["member_id"],
                    "sender_name": "Игрок 1",
                    "mode": "system",
                    "body": "Фейк система",
                },
            )
        sys_msg.exception.close()
        self.assertEqual(sys_msg.exception.code, 403)

        # Heartbeat + message exchange + invite
        _http_json(
            self.base,
            "/v1/coop/heartbeat",
            method="POST",
            headers=c2_hdrs,
            body={
                "room_id": room_id,
                "player_id": c2["member_id"],
                "display_name": "Игрок 2",
                "active_sim_id": "202",
                "active_sim_name": "Белла",
                "current_lot": "Библиотека",
                "mood": "inspired",
            },
        )
        _http_json(
            self.base,
            "/v1/coop/message",
            method="POST",
            headers=c1_hdrs,
            body={
                "room_id": room_id,
                "sender_player_id": c1["member_id"],
                "sender_name": "Игрок 1",
                "sim_name": "Алекс",
                "mode": "ic",
                "body": "Привет из Кофейни!",
            },
        )
        _, inv = _http_json(
            self.base,
            "/v1/coop/invite",
            method="POST",
            headers=c1_hdrs,
            body={
                "room_id": room_id,
                "from_player_id": c1["member_id"],
                "from_sim_name": "Алекс",
                "to_player_id": c2["member_id"],
                "kind": "visit",
                "lot_name": "Кофейня",
                "note": "Заходи на кофе!",
            },
        )
        inv_id = inv["invite_id"]

        # Host cannot respond to guest's invite -> 403
        with self.assertRaises(HTTPError) as wrong_recip:
            _http_json(
                self.base,
                f"/v1/coop/invite/{inv_id}/respond",
                method="POST",
                headers=c1_hdrs,
                body={"room_id": room_id, "accept": True},
            )
        wrong_recip.exception.close()
        self.assertEqual(wrong_recip.exception.code, 403)

        # Recipient accepts invite and both clients see updated state + sync_scope
        _, accepted = _http_json(
            self.base,
            f"/v1/coop/invite/{inv_id}/respond",
            method="POST",
            headers=c2_hdrs,
            body={"room_id": room_id, "accept": True},
        )
        self.assertEqual(accepted["status"], "accepted")
        _, room_state = _http_json(self.base, f"/v1/coop/state?room_id={room_id}", headers=c2_hdrs)
        self.assertFalse(room_state["sync_scope"]["live_world_simulation"])
        self.assertTrue(room_state["sync_scope"]["shared_feed"])
        self.assertFalse(room_state["sync_scope"]["shared_gossip"])
        self.assertTrue(any(m["body"] == "Привет из Кофейни!" for m in room_state["messages"]))
        self.assertTrue(any(p["current_lot"] == "Библиотека" and p["online"] for p in room_state["players"]))

        # Leave room closes room when last member exits
        _, l1 = _http_json(self.base, "/v1/coop/leave", method="POST", headers=c1_hdrs, body={"room_id": room_id})
        self.assertFalse(l1["room_closed"])
        _, l2 = _http_json(self.base, "/v1/coop/leave", method="POST", headers=c2_hdrs, body={"room_id": room_id})
        self.assertTrue(l2["room_closed"])

        with self.assertRaises(HTTPError) as gone:
            _http_json(self.base, f"/v1/coop/state?room_id={room_id}", headers=c2_hdrs)
        gone.exception.close()
        self.assertEqual(gone.exception.code, 404)

    def test_group_visit_preserves_companions_end_to_end(self):
        branch = str(uuid4())
        op_id = str(uuid4())
        _, res = _http_json(
            self.base,
            "/v1/invitations",
            method="POST",
            headers=self._bearer(),
            body={
                "branch_id": branch,
                "actor_sim_id": "101",
                "sim_id": "202",
                "operation_id": op_id,
                "kind": "visit",
                "when": "now",
                "place": "home",
                "game_minute": 600,
                "eligible": True,
                "adults": True,
                "actor_age": "YOUNGADULT",
                "recipient_age": "YOUNGADULT",
                "busy": False,
                "friendship": 65,
                "romance": 0,
                "mood": "comfortable",
                "structured": True,
                "channel": "phone",
                "message": "Приходи в гости с дочкой",
            },
        )
        self.assertEqual(res["decision"], "accepted")
        self.assertEqual(res.get("companions"), ["дочка"])
        _, due = _http_json(
            self.base,
            "/v1/promises/due",
            method="POST",
            headers=self._bearer(),
            body={
                "branch_id": branch,
                "actor_sim_id": "101",
                "game_minute": 600,
            },
        )
        self.assertEqual(due["promise"]["companions"], ["дочка"])


if __name__ == "__main__":
    unittest.main()
