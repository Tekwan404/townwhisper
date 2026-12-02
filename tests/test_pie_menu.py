import importlib.util
import io
from pathlib import Path
import struct
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from xml.etree import ElementTree

from tools.build_widget_package import read_resources


ROOT = Path(__file__).resolve().parents[1]


class PieMenuTests(unittest.TestCase):
    def test_builds_localized_interaction_tuning(self):
        from tools.build_menu_package import (
            build, INTERACTION_ID, PHONE_INTERACTION_ID, STRING_TABLE_ID, TOWNWHISPER_CATEGORY,
        )
        from mod.townwhisper_ids import INITIATIVES_INTERACTION_ID, PROFILE_INTERACTION_ID

        tuning_key = (0xE882D22F, 0, INTERACTION_ID)
        english_key = (0x220557DA, 0, STRING_TABLE_ID)
        russian_key = (0x220557DA, 0, (0x12 << 56) | STRING_TABLE_ID)
        phone_key = (0xE882D22F, 0, PHONE_INTERACTION_ID)
        profile_key = (0xE882D22F, 0, PROFILE_INTERACTION_ID)
        initiative_key = (0xE882D22F, 0, INITIATIVES_INTERACTION_ID)
        keys = {tuning_key, phone_key, profile_key, initiative_key, english_key, russian_key}
        resources = read_resources(io.BytesIO(build()), keys)
        self.assertEqual(resources.keys(), keys)
        tuning = ElementTree.fromstring(resources[tuning_key])
        self.assertEqual(tuning.attrib["m"], "townwhisper_menu")
        self.assertEqual(tuning.attrib["c"], "TalkToSim")
        self.assertEqual(int(tuning.attrib["s"]), INTERACTION_ID)
        self.assertEqual(tuning.findtext("./T[@n='allow_autonomous']"), "False")
        self.assertEqual(tuning.findtext(".//T[@n='subjects_match']"), "False")
        self.assertEqual(tuning.findtext("./T[@n='category']"), str(TOWNWHISPER_CATEGORY))
        self.assertEqual(ElementTree.fromstring(resources[profile_key]).findtext("./T[@n='category']"),
                         str(TOWNWHISPER_CATEGORY))
        self.assertEqual(TOWNWHISPER_CATEGORY, 15504)
        phone = ElementTree.fromstring(resources[phone_key])
        self.assertEqual(phone.attrib["c"], "OpenPhoneContacts")
        self.assertEqual(phone.findtext("./T[@n='category']"), "105919")
        text_id = int(tuning.findtext("./T[@n='display_name']"), 16)
        phone_id = int(phone.findtext("./T[@n='display_name']"), 16)
        self.assertEqual(ElementTree.fromstring(resources[profile_key]).attrib["c"], "OpenSimProfile")
        self.assertEqual(ElementTree.fromstring(resources[initiative_key]).attrib["c"], "ConfigureInitiatives")
        for key, label, phone_label in (
            (english_key, "Say · Townwhisper", "Contacts · Townwhisper"),
            (russian_key, "Сказать · Townwhisper", "Контакты · Townwhisper"),
        ):
            data = resources[key]
            self.assertEqual(data[:7], b"STBL\x05\x00\x00")
            self.assertEqual(struct.unpack_from("<Q", data, 7)[0], 13)
            offset = 21
            for entry_id, expected in ((text_id, label), (phone_id, phone_label)):
                stored_id, flags, length = struct.unpack_from("<IBH", data, offset)
                self.assertEqual((stored_id, flags), (entry_id, 0))
                offset += 7
                self.assertEqual(data[offset:offset + length].decode("utf-8"), expected)
                offset += length

    def test_adds_one_affordance_and_passes_clicked_sim_to_dialog(self):
        class FakeSim:
            _super_affordances = ("vanilla",)
            _phone_affordances = (SimpleNamespace(guid64=13790), SimpleNamespace(guid64=13791), "vanilla_phone")
            _relation_panel_affordances = (SimpleNamespace(guid64=13784), "career")

            def on_add(self):
                return "original result"

        actor = FakeSim()
        actor.sim_info = SimpleNamespace(sim_id=10)
        clicked = FakeSim()
        clicked.sim_info = SimpleNamespace(sim_id=20)
        manager = Mock()
        manager.get.side_effect = {123: "menu", 124: "phone", 127: "speech"}.get
        open_chat = Mock(return_value=True)
        open_contacts = Mock(return_value=True)
        modules = {
            "services": SimpleNamespace(get_instance_manager=Mock(return_value=manager)),
            "interactions.base.immediate_interaction": SimpleNamespace(ImmediateSuperInteraction=object),
            "sims.sim": SimpleNamespace(Sim=FakeSim),
            "sims4.resources": SimpleNamespace(Types=SimpleNamespace(INTERACTION=456)),
            "phase0_dialogue": SimpleNamespace(open_pie_chat=open_chat),
            "townwhisper_ids": SimpleNamespace(
                INTERACTION_ID=123, PHONE_INTERACTION_ID=124, PROFILE_INTERACTION_ID=125,
                INITIATIVES_INTERACTION_ID=126, SPEECH_TEST_INTERACTION_ID=127,
                UNDO_INTERACTION_ID=128, ERASE_INTERACTION_ID=129, ADVANCED_INTERACTION_ID=130,
                HUG_INTERACTION_ID=131, HIGH_FIVE_INTERACTION_ID=132, VISIT_INTERACTION_ID=133,
                DATE_INTERACTION_ID=134, MEMORY_INTERACTION_ID=135, STORY_INTERACTION_ID=136, GROUP_INTERACTION_ID=137, WHISPER_INTERACTION_ID=138,
            ),
            "townwhisper_phone": SimpleNamespace(open_contacts=open_contacts),
            "townwhisper_profile": SimpleNamespace(open_profile=Mock()),
            "townwhisper_diagnostics": SimpleNamespace(log=Mock()),
            "townwhisper_status": SimpleNamespace(),
            "townwhisper_director": SimpleNamespace(show_initiative_settings=Mock()),
        }
        spec = importlib.util.spec_from_file_location("townwhisper_menu", ROOT / "mod" / "townwhisper_menu.py")
        module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, modules):
            spec.loader.exec_module(module)
            self.assertEqual(clicked.on_add(), "original result")
            clicked.on_add()
            self.assertEqual(clicked._super_affordances, ("vanilla", "menu"))
            self.assertEqual(clicked._phone_affordances, (*FakeSim._phone_affordances, "phone"))
            self.assertEqual(clicked._relation_panel_affordances, FakeSim._relation_panel_affordances)
            modules["services"].get_instance_manager.assert_called_with(456)
            manager.get.assert_any_call(123)
            manager.get.assert_any_call(124)
            interaction = module.TalkToSim()
            interaction.sim = actor
            interaction.target = clicked
            self.assertTrue(interaction._run_interaction_gen(None))
            open_chat.assert_called_once_with(actor.sim_info, clicked.sim_info)
            phone = module.OpenPhoneContacts()
            phone.sim = actor
            self.assertTrue(phone._run_interaction_gen(None))
            open_contacts.assert_called_once_with(actor.sim_info)
