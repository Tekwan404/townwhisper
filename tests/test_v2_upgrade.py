"""Comprehensive verification suite for TownWhisper v3.0 Living World Release."""

import ast
import json
import sys
import types
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "mod"))
sys.path.insert(0, str(ROOT / "tools"))

for _m in ("services", "sims4", "sims4.commands", "townwhisper_branch", "townwhisper_native_speech"):
    if _m not in sys.modules:
        _mod = types.ModuleType(_m)
        if _m == "sims4.commands":
            _mod.CommandType = types.SimpleNamespace(Live=1)
            _mod.Command = lambda *a, **kw: (lambda fn: fn)
        elif _m == "townwhisper_branch":
            _mod.local_data_path = lambda *a: None
        elif _m == "townwhisper_native_speech":
            _mod.show_game_options = lambda *a, **kw: True
        sys.modules[_m] = _mod
sys.modules["sims4"].commands = sys.modules["sims4.commands"]

if "townwhisper_diagnostics" not in sys.modules:
    stub = types.ModuleType("townwhisper_diagnostics")
    stub.log = lambda *a, **kw: None
    sys.modules["townwhisper_diagnostics"] = stub

from patch_server_v3 import patch_server_source  # noqa: E402
from townwhisper_director_rules import (  # noqa: E402
    ContactObservations,
    InitiativeBudget,
    trait_initiative_factor,
)
from townwhisper_memory_v2 import score_memory, tokenize_terms  # noqa: E402
from townwhisper_milestones import evaluate_milestones  # noqa: E402
from townwhisper_prompts import (  # noqa: E402
    build_system_prompt,
    describe_needs,
    describe_relationship,
)
from townwhisper_provider import (  # noqa: E402
    ProviderBudgetExhausted,
    ProviderConfig,
    parse_turn,
    validate_world_command,
)
from townwhisper_world_actions import _matches_companion_spec  # noqa: E402
from townwhisper_world_pulse import build_town_graph, describe_time_gap  # noqa: E402


class TestPromptsAndWorldCommands(unittest.TestCase):
    def test_needs_only_reports_deviations(self):
        self.assertEqual(len(describe_needs({"hunger": -65, "energy": 40, "fun": -30, "hygiene": 90})), 2)

    def test_relationship_semantic_translation(self):
        text = describe_relationship({"friendship": 82, "romance": 45, "bits": ["relationshipBit_GoodFriends"]})
        self.assertIn("very close friends", text)
        self.assertIn("romantically involved", text)

    def test_system_prompt_includes_living_world_commands(self):
        prompt = build_system_prompt(anti_slop=True, channel="in_person")
        self.assertIn("ANTI-SLOP VOICE RULES", prompt)
        self.assertIn("sit_together", prompt)
        self.assertIn("visit_with_group", prompt)

    def test_world_command_validation_allowlist(self):
        self.assertEqual(
            validate_world_command({"intent": "sit_together", "target": "sofa"}),
            {"intent": "sit_together", "target": "sofa"},
        )
        self.assertEqual(
            validate_world_command({"intent": "visit_with_group", "companions": ["дочка", "Мортимер"]}),
            {"intent": "visit_with_group", "companions": ["дочка", "Мортимер"]},
        )
        self.assertIsNone(validate_world_command({"intent": "exec_shell"}))

    def test_parse_turn_with_world_command(self):
        raw = json.dumps(
            {
                "thought": "Давно хотела поговорить спокойно.",
                "say": "Конечно, давай присядем на диван!",
                "emotion": "joy",
                "emotion_intensity": 2,
                "action": "none",
                "world_command": {"intent": "sit_together", "target": "sofa"},
                "friendship_delta": 2,
                "romance_delta": 0,
                "memory": "Согласилась присесть на диван",
                "importance": 2,
            }
        )
        turn = parse_turn(raw)
        self.assertEqual(turn["world_command"], {"intent": "sit_together", "target": "sofa"})


class TestMilestonesCompanionsAndPulse(unittest.TestCase):
    def test_milestone_unlocks_by_tier(self):
        close = evaluate_milestones(55, 50)
        self.assertEqual(close["friendship_tier"], "Близкие друзья")
        self.assertEqual(close["romance_tier"], "Симпатия")
        ids = {a["id"] for a in close["unlocked_actions"]}
        self.assertIn("invite_with_family", ids)
        self.assertIn("confess_feelings", ids)

    def test_companion_resolver_ru_and_en(self):
        class FakeBit:
            def __init__(self, name):
                self.__name__ = name

        class FakeTracker:
            def get_all_bits(self, cid):
                return [FakeBit("family_parent_child_daughter")] if cid == 2 else []

        class FakeGender:
            def __init__(self, name):
                self.name = name

        class FakeSim:
            def __init__(self, sim_id, first, last, hh, gender_name, tracker=None):
                self.sim_id = sim_id
                self.first_name = first
                self.last_name = last
                self.household_id = hh
                self.gender = FakeGender(gender_name)
                self.relationship_tracker = tracker

        mom = FakeSim(1, "Белла", "Гот", 10, "FEMALE", FakeTracker())
        daughter = FakeSim(2, "Кассандра", "Гот", 10, "FEMALE")
        son = FakeSim(3, "Александр", "Гот", 10, "MALE")

        self.assertTrue(_matches_companion_spec(mom, daughter, "daughter"))
        self.assertTrue(_matches_companion_spec(mom, daughter, "дочка"))
        self.assertFalse(_matches_companion_spec(mom, son, "дочка"))
        self.assertTrue(_matches_companion_spec(mom, daughter, "Кассандра"))
        self.assertTrue(_matches_companion_spec(mom, son, "семья"))

    def test_time_gap_and_town_graph(self):
        now = datetime.now(timezone.utc)
        self.assertIn("moments ago", describe_time_gap(now - timedelta(minutes=5), now))
        self.assertIn("3 days", describe_time_gap(now - timedelta(days=3), now))

        graph = build_town_graph(
            actor_sim_id="1",
            actor_name="Алекс",
            contacts=[
                {"sim_id": "2", "name": "Белла", "friendship": 60, "romance": 40, "mood": "flirty"},
                {"sim_id": "3", "name": "Дон", "friendship": -40, "romance": 0, "mood": "angry"},
            ],
            gossip=[{"source_sim_id": "3", "target_sim_id": "2", "fact": "Слух"}],
        )
        self.assertEqual(len(graph["nodes"]), 3)
        kinds = {e["kind"] for e in graph["edges"]}
        self.assertEqual(kinds, {"romance", "rivalry", "gossip"})


class TestAutoPatcherProviderAndPy37(unittest.TestCase):
    def test_server_auto_patcher_idempotent_and_valid_ast(self):
        sample = (
            "class TurnResponse(BaseModel):\n"
            "    reply: str\n"
            "    friendship_delta: int = Field(default=0, ge=-2, le=2)\n"
            "    importance: int = Field(default=0, ge=0, le=3)\n\n"
            "install_phone(app, TOKEN, TurnRequest, create_turn, get_memory, MemoryRequest, bool(PROVIDER))\n"
        )
        patched, changes = patch_server_source(sample)
        self.assertIn("wired_studio_and_coop_into_install_phone", changes)
        self.assertIn("expanded_turn_response_fields", changes)
        self.assertIn("ge=-5, le=5", patched)
        self.assertIn("get_conn=lambda:", patched)
        # Second pass is idempotent
        patched2, changes2 = patch_server_source(patched)
        self.assertEqual(changes2, ["already_patched"])
        self.assertEqual(patched, patched2)

    def test_tooken_and_local_ollama(self):
        cfg = ProviderConfig.from_environment(
            {"TOWNWHISPER_PROVIDER_PRESET": "tooken", "TOOKEN_API_KEY": "sk-ok", "TOWNWHISPER_ALLOW_PAID": "1", "TOWNWHISPER_MODEL_CALL_LIMIT": "0"}
        )
        self.assertEqual(cfg.key, "sk-ok")
        self.assertIsNone(cfg.budget.remaining)

        local = ProviderConfig.from_environment(
            {"TOWNWHISPER_PROVIDER_PRESET": "ollama", "TOWNWHISPER_MODEL": "qwen2.5:14b", "TOWNWHISPER_MODEL_CALL_LIMIT": "1"}
        )
        local.budget.spend()
        with self.assertRaises(ProviderBudgetExhausted):
            local.budget.spend()

    def test_russian_memory_scoring_and_director_rules(self):
        now = datetime.now(timezone.utc)
        terms = tokenize_terms("Помнишь нашу ссору на вечеринке?")
        s1 = score_memory(summary="Поссорились на вечеринке", tags=["ссора"], importance=4, pinned=False, created_at=now - timedelta(hours=6), query_terms=terms, now=now)
        s2 = score_memory(summary="Попили кофе", tags=[], importance=1, pinned=False, created_at=now - timedelta(hours=1), query_terms=terms, now=now)
        self.assertGreater(s1, s2)
        self.assertLess(trait_initiative_factor(["Outgoing", "Flirty"]), 1.0)
        obs = ContactObservations()
        obs.sample(600, [("s1", 30, 0, "happy", {"low_need": False})])
        self.assertEqual(obs.sample(620, [("s1", 30, 0, "happy", {"low_need": True})]), ("s1", "low_need_venting"))

    def test_all_mod_files_are_python37_compatible(self):
        mod_files = sorted((ROOT / "mod").glob("*.py"))
        self.assertGreaterEqual(len(mod_files), 6)
        for path in mod_files:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path), feature_version=(3, 7))
            self.assertIsNotNone(tree)


if __name__ == "__main__":
    unittest.main()


class TestCoopWickedWhimsAndEconomy(unittest.TestCase):
    def test_coop_invite_code_format(self):
        from townwhisper_coop import generate_invite_code

        code = generate_invite_code()
        self.assertTrue(code.startswith("TW-"))
        self.assertEqual(len(code), 7)

    def test_wickedwhims_bridge_safe_without_ww_and_blocks_minors(self):
        from townwhisper_ww_bridge import collect_ww_context, is_wickedwhims_installed

        class FakeAge:
            def __init__(self, name):
                self.name = name

        class FakeSim:
            def __init__(self, age):
                self.age = FakeAge(age)

        self.assertFalse(is_wickedwhims_installed())
        # Disabled by default -> empty
        self.assertEqual(collect_ww_context(FakeSim("ADULT"), FakeSim("ADULT"), enabled=False), {})
        # Minor -> always empty even if enabled
        self.assertEqual(collect_ww_context(FakeSim("TEEN"), FakeSim("ADULT"), enabled=True), {})
        # Without WW installed -> safe empty dict, zero crash
        self.assertEqual(collect_ww_context(FakeSim("ADULT"), FakeSim("ADULT"), enabled=True), {})

    def test_economy_transfer_bounds_and_execution(self):
        from townwhisper_economy import transfer_simoleons

        class FakeFunds:
            def __init__(self, money):
                self.money = money

            def try_remove(self, amount, _reason):
                if self.money >= amount:
                    self.money -= amount
                    return True
                return False

            def add(self, amount, _reason):
                self.money += amount

        class FakeHH:
            def __init__(self, money):
                self.funds = FakeFunds(money)

        class FakeSim:
            def __init__(self, money):
                self.household = FakeHH(money)

        a = FakeSim(1000)
        b = FakeSim(200)
        self.assertEqual(transfer_simoleons(a, b, 5), "rejected")       # below min
        self.assertEqual(transfer_simoleons(a, b, 9999), "rejected")    # above max
        self.assertEqual(transfer_simoleons(a, b, 2500), "insufficient_funds")
        self.assertEqual(transfer_simoleons(a, b, 300), "completed")
        self.assertEqual(a.household.funds.money, 700)
        self.assertEqual(b.household.funds.money, 500)

    def test_scaleform_moods_file_present(self):
        as_file = ROOT / "ui" / "scaleform" / "TownwhisperBubbleMoods.as"
        self.assertTrue(as_file.exists())
        text = as_file.read_text(encoding="utf-8")
        self.assertIn("class TownwhisperBubbleMoods", text)
        self.assertIn("steamy", text)


class TestRelease131Audit(unittest.TestCase):
    def test_no_demo_stubs_in_production_ui(self):
        phone_js = (ROOT / "ui" / "phone" / "phone.js").read_text(encoding="utf-8")
        coop_js = (ROOT / "ui" / "phone" / "coop.js").read_text(encoding="utf-8")
        self.assertNotIn("enableDemoMode", phone_js)
        self.assertNotIn("createDemoCoopState", coop_js)
        for screen_id in ("'home'", "'chats'", "'feed'", "'tree'", "'sim'", "'coop'", "'settings'"):
            self.assertIn(screen_id, phone_js)

    def test_sim_habits_goals_and_ui_timer_settings_everywhere(self):
        sql = (ROOT / "db" / "015_enhanced_memory_autonomy.sql").read_text(encoding="utf-8")
        self.assertIn("habits", sql)
        self.assertIn("goals", sql)

        from townwhisper_settings import valid_value
        self.assertTrue(valid_value("dialogue_size", "wide"))
        self.assertTrue(valid_value("bubble_duration_mode", "manual"))
        self.assertTrue(valid_value("bubble_duration_sec", 15))
        self.assertFalse(valid_value("bubble_duration_sec", 99))
        self.assertTrue(valid_value("font_scale", 115))
        self.assertTrue(valid_value("bubble_opacity", 85))
        self.assertTrue(valid_value("hud_position", "top_right"))

        dlg_as = (ROOT / "ui" / "scaleform" / "TownwhisperDialogue.as").read_text(encoding="utf-8")
        self.assertIn("durationMode", dlg_as)
        self.assertIn("durationSec", dlg_as)
        hud_as = (ROOT / "ui" / "scaleform" / "HudTownwhisper.as").read_text(encoding="utf-8")
        self.assertIn("TownWhisper 1.3.1", hud_as)
        self.assertIn("setHudPosition", hud_as)


class TestInGameNativeAndWiringFixes(unittest.TestCase):
    def test_patcher_forwards_world_command_in_model_turn(self):
        sample = (
            "def model_turn(request, turn):\n"
            "    phone = request.channel == 'phone'\n"
            "    return TurnResponse(\n"
            "        operation_id=request.operation_id,\n"
            '        source="model",\n'
            '        reply=turn["say"],\n'
            '        emotion=turn["emotion"],\n'
            "    )\n"
        )
        patched, changes = patch_server_source(sample)
        self.assertIn("forwarded_world_command_in_model_turn", changes)
        self.assertIn('world_command=(turn.get("world_command")', patched)
        self.assertIn('thought=turn.get("thought")', patched)

    def test_hub_opens_native_ingame_panels_not_browser(self):
        hub_src = (ROOT / "mod" / "townwhisper_hub.py").read_text(encoding="utf-8")
        self.assertNotIn("webbrowser", hub_src)
        self.assertIn("townwhisper_ingame_ui", hub_src)
        as_src = (ROOT / "ui" / "scaleform" / "TownwhisperInGamePanels.as").read_text(encoding="utf-8")
        for kind in ("feed_v1", "tree_v1", "sim_studio_v1", "coop_v1", "ui_config_v1"):
            self.assertIn(kind, as_src)

    def test_studio_blocks_base_url_key_leak_and_persists_runtime(self):
        api_src = (ROOT / "townwhisper_studio_api.py").read_text(encoding="utf-8")
        self.assertIn("Смена URL провайдера с прежним API-ключом запрещена", api_src)
        self.assertIn("runtime_settings", api_src)

    def test_persistent_sms_drafts_roundtrip(self):
        import tempfile
        import townwhisper_branch
        from townwhisper_drafts import load_saved_draft, save_draft_persistent

        with tempfile.TemporaryDirectory() as tmp:
            import townwhisper_drafts
            orig = townwhisper_drafts.local_data_path
            townwhisper_drafts.local_data_path = lambda name: Path(tmp) / name
            try:
                self.assertTrue(save_draft_persistent("b1", "100", "200", "Приходи в гости с дочкой!"))
                self.assertEqual(load_saved_draft("b1", "100", "200"), "Приходи в гости с дочкой!")
                self.assertTrue(save_draft_persistent("b1", "100", "200", ""))
                self.assertEqual(load_saved_draft("b1", "100", "200"), "")
            finally:
                townwhisper_drafts.local_data_path = orig
