import struct
import unittest

from tools.build_phone_override import make_hook, transplant_phone_code


def tag(kind, payload):
    return struct.pack("<HI", (kind << 6) | 63, len(payload)) + payload


def movie(*tags, magic=b"GFX"):
    body = b"\x08\x00\x00\x1e\x01\x00" + b"".join(tags)
    return magic + b"\x0f" + struct.pack("<I", len(body) + 8) + body


class PhoneOverrideTests(unittest.TestCase):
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
