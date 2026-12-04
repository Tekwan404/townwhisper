import struct
import unittest
from pathlib import Path

from tools.build_phone_override import make_hook, make_hud_hook, read_movie, read_symbols, tag_payload, transplant_phone_code


def tag(kind, payload):
    return struct.pack("<HI", (kind << 6) | 63, len(payload)) + payload


def movie(*tags, magic=b"GFX"):
    body = b"\x08\x00\x00\x1e\x01\x00" + b"".join(tags)
    return magic + b"\x0f" + struct.pack("<I", len(body) + 8) + body


class PhoneOverrideTests(unittest.TestCase):
    def test_phone_display_lists_avoid_bulk_removal_on_scaleform(self):
        screen = Path(__file__).resolve().parents[1] / "ui" / "scaleform" / "TownwhisperPhoneScreen.as"
        unsafe = [line.strip() for line in screen.read_text(encoding="utf-8").splitlines() if ".removeChildren(" in line]
        self.assertEqual(unsafe, [])

    def test_messenger_layout_does_not_fit_to_the_scroll_contents(self):
        path = Path(__file__).resolve().parents[1] / "ui" / "scaleform" / "TownwhisperPhoneScreen.as"
        show_page = path.read_text(encoding="utf-8").split("private function showPage", 1)[1]
        show_page = show_page.split("private function clearDisplay", 1)[0]
        self.assertRegex(show_page, r"(?s)if \(!messenger\).*?WIDTH / content.width.*?HEIGHT / content.height")
        self.assertIn("content.x = content.y = 0;", show_page)

    def test_only_stock_bytecode_is_replaced_and_original_class_is_inserted(self):
        image = tag(1009, b"external texture")
        timeline = tag(76, b"symbol table") + tag(1, b"") + tag(0, b"")
        stock = tag(82, b"original bytecode")
        patched = tag(82, b"patched bytecode")
        original_screen = tag(82, b"Townwhisper bytecode")
        self.assertEqual(
            transplant_phone_code(movie(image, stock, timeline), movie(patched, timeline),
                                  movie(original_screen, magic=b"FWS")),
            movie(image, patched, original_screen, timeline),
        )

    def test_ambiguous_source_bytecode_is_rejected(self):
        abc = tag(82, b"abc")
        with self.assertRaises(ValueError):
            transplant_phone_code(movie(abc, abc), movie(abc), movie(abc, magic=b"FWS"))

    def test_phone_bitmap_symbol_is_remapped_and_stock_root_is_preserved(self):
        abc = tag(82, b"abc")
        bitmap = b"\x05\x01\x00\x01\x00"
        stock = movie(tag(2, b"\xfe\x7f"), abc, tag(76, b"\x01\x00\x00\x00StockRoot\0"), tag(1, b""))
        addition = movie(abc, tag(36, b"\x01\x00" + bitmap),
                         tag(76, b"\x02\x00\x01\x00NewBitmap\0\x00\x00NewRoot\0"), magic=b"FWS")
        _, tags = read_movie(transplant_phone_code(stock, stock, addition), b"GFX")
        assets = [tag_payload(part) for kind, part in tags if kind == 36]
        self.assertEqual(assets, [b"\xfd\x7f" + bitmap])
        symbols = [symbol for kind, part in tags if kind == 76 for symbol in read_symbols(part)]
        self.assertEqual(symbols, [(0, b"StockRoot"), (0x7FFD, b"NewBitmap")])

    def test_hook_preserves_parameters_and_inserts_desktop_branch(self):
        source = '''
protected function SetScreen(param1:int, param2:int) : void
{
    method
        name null
        param QName(PackageNamespace(""),"int")
        param QName(PackageNamespace(""),"int")
        returns QName(PackageNamespace(""),"void")
        body
            maxstack 6
            localcount 3
            code
                getlocal0
                pushscope
                returnvoid
            end ; code
        end ; body
    end ; method
}
'''
        result = make_hook(source)
        self.assertEqual(result.count('param QName(PackageNamespace(""),"int")'), 2)
        self.assertIn('iftrue tw_stock_screen', result)
        self.assertIn('callproperty QName(PackageNamespace(""),"Mount"), 9', result)
        self.assertIn('tw_stock_screen:', result)
        self.assertTrue(result.rstrip().endswith("end ; body"))


    def test_hud_hook_passes_the_native_phone_button_to_the_view(self):
        source = """
override public function Initialize() : void
{
    method
        body
            getlocal0
            callsupervoid QName(PackageNamespace(""),"Initialize"), 0
            returnvoid
        end ; body
    end ; method
}
"""
        result = make_hud_hook(source)
        self.assertIn('getproperty QName(PackageNamespace(""),"btnPhone")', result)
        self.assertIn('callpropvoid QName(PackageNamespace(""),"Enable"), 2', result)
        self.assertEqual(result.count("callsupervoid"), 1)
        self.assertIn("returnvoid", result)
