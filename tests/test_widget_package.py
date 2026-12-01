import importlib.util
import struct
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path


MODULE = Path(__file__).resolve().parents[1] / "tools" / "build_widget_package.py"
SPEC = importlib.util.spec_from_file_location("build_widget_package", MODULE)
widget = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(widget)


class WidgetPackageTests(unittest.TestCase):
    def test_isolated_probe_registers_by_its_own_name(self):
        source = b'<widgetList><widgets/><gameStates><gameState stateName="play"/></gameStates></widgetList>'
        manifest = ET.fromstring(widget.register(source, "TownwhisperGfxProbe"))
        self.assertIsNotNone(manifest.find("./widgets/widget[@name='TownwhisperGfxProbe']"))
        self.assertIsNotNone(manifest.find("./gameStates/gameState/widget[@name='TownwhisperGfxProbe']"))
        self.assertIsNone(manifest.find("./widgets/widget[@name='SpeechWorkshop']"))

    def test_hash_matches_existing_game_widget(self):
        self.assertEqual(widget.resource_hash("ObjectBoundElements"), 0x499F6A94F677B6C7)

    def test_registers_only_in_play_state(self):
        source = b"""<widgetList><widgets><widget name="Existing"/></widgets><gameStates>
            <gameState stateName="play"><widget name="Existing"/></gameState>
            <gameState stateName="mainmenu"><widget name="Existing"/></gameState>
        </gameStates></widgetList>"""
        registry = ET.fromstring(widget.register(source))
        self.assertEqual(registry.find("./widgets/widget[@name='SpeechWorkshop']/layerProps").get("layer"), "WIDGETS")
        for name, count in (("play", 2), ("mainmenu", 1)):
            self.assertEqual(len(registry.findall("./gameStates/gameState[@stateName='%s']/widget" % name)), count)

    def test_packages_registry_and_movie(self):
        resources = {widget.REGISTRY: b"<widgets/>", widget.WIDGET: b"GFX-test"}
        import io
        self.assertEqual(widget.read_resources(io.BytesIO(widget.pack(resources)), resources), resources)

    def test_preview_keeps_actionscript_and_imports_local_ui_libraries(self):
        body = b"\x08\x00" + bytes(4) + struct.pack("<HIH", (69 << 6) | 4, 0x19, 0)
        movie = b"FWS\x0f" + struct.pack("<I", len(body) + 8) + body
        game_movie = widget.convert_swf(movie)
        self.assertEqual(game_movie[:4], b"GFX\x0f")
        self.assertEqual(struct.unpack_from("<I", game_movie, 4)[0], len(game_movie))
        self.assertEqual(struct.unpack_from("<I", game_movie, 16)[0], 0x18)
        self.assertIn(b"gfxfontlib.swf\x00", game_movie)
        self.assertIn(b"ComponentLibrary.swf\x00", game_movie)
