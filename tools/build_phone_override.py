import argparse
import re
import struct
import xml.etree.ElementTree as ET
from pathlib import Path

from tools.build_widget_package import WIDGET, pack, read_resources, resource_hash


PHONE_CLASS = "widgets.Gameplay.SimInfoHUD.SimInfoTray.PhonePanel"
TRAY = (WIDGET[0], WIDGET[1], resource_hash("SimInfoTray"))
DO_ABC = 82


def read_movie(data, magic):
    if data[:4] != magic + b"\x0f" or struct.unpack_from("<I", data, 4)[0] != len(data):
        raise ValueError("Expected an uncompressed version 15 movie")
    start = 8 + (5 + 4 * (data[8] >> 3) + 7) // 8 + 4
    position = start
    tags = []
    while position < len(data):
        offset = position
        header, = struct.unpack_from("<H", data, position)
        position += 2
        kind, length = header >> 6, header & 63
        if length == 63:
            length, = struct.unpack_from("<I", data, position)
            position += 4
        position += length
        if position > len(data):
            raise ValueError("Truncated movie tag")
        tags.append((kind, data[offset:position]))
    return data[8:start], tags


def bytecode(tags):
    matches = [tag for kind, tag in tags if kind == DO_ABC]
    if len(matches) != 1:
        raise ValueError("Expected exactly one ActionScript bytecode tag per movie")
    return matches[0]


def transplant_phone_code(stock, patched, original_screen):
    header, stock_tags = read_movie(stock, b"GFX")
    patched_magic = patched[:3]
    if patched_magic not in (b"GFX", b"FWS"):
        raise ValueError("Unexpected patched movie format")
    _, patched_tags = read_movie(patched, patched_magic)
    _, screen_tags = read_movie(original_screen, b"FWS")
    bytecode(stock_tags)
    patched_abc = bytecode(patched_tags)
    original_abc = bytecode(screen_tags)
    body = header + b"".join(patched_abc + original_abc if kind == DO_ABC else tag for kind, tag in stock_tags)
    return b"GFX\x0f" + struct.pack("<I", len(body) + 8) + body


def locate_method(xml):
    abc, = ET.parse(xml).getroot().findall("./tags/item[@type='DoABC2Tag']/abc")
    strings = [node.text for node in abc.findall("./constants/constant_string/item")]
    names = abc.findall("./constants/constant_multiname/item")
    namespaces = abc.findall("./constants/constant_namespace/item")

    def qualified_name(index):
        name = names[int(index)].attrib
        namespace = namespaces[int(name.get("namespace_index", "0"))].attrib
        scope = strings[int(namespace.get("name_index", "0"))]
        member = strings[int(name["name_index"])]
        return (scope + "." if scope else "") + member

    panel, = (entry for entry in abc.findall("./instance_info/item")
              if qualified_name(entry.get("name_index")) == PHONE_CLASS)
    trait, = (entry for entry in panel.findall("./instance_traits/traits/item")
              if qualified_name(entry.get("name_index")).rsplit(".", 1)[-1] == "SetScreen")
    index = trait.get("method_info")
    body, = (position for position, entry in enumerate(abc.findall("./bodies/item"))
             if entry.get("method_info") == index)
    return body


def make_hook(source):
    member = re.search(r'(?m)^\s*protected function SetScreen\([^\r\n]*', source)
    if not member:
        raise ValueError("PhonePanel.SetScreen was not found")
    part = source[member.end():]
    body = re.search(r'(?ms)^\s*method\s*\n(.*?)^\s*end ; method', part)
    if not body:
        raise ValueError("Unexpected FFDec method format")
    code = body.group(1).strip()
    scope = 'QName(ProtectedNamespace("' + PHONE_CLASS.rsplit(".", 1)[0] + ':PhonePanel"),"{}")'
    original = re.search(r'(?m)^\s*getlocal0\s*\n\s*pushscope\s*\n', code)
    if not original:
        raise ValueError("Unexpected PhonePanel.SetScreen prologue")
    fields = "\n".join("getlocal0\ngetproperty " + scope.format(name) for name in (
        "mScreen", "mCategories", "mTools", "ExecutePhoneInteraction", "mSelectedAffordanceId",
    ))
    hook = """getlocal0
pushscope
getlex QName(PackageNamespace("olympus.utils"),"SystemUtils")
getproperty QName(PackageNamespace(""),"UsingConsoleInputMode")
iftrue tw_stock_screen
getlocal0
getlex QName(PackageNamespace(""),"TownwhisperPhoneScreen")
getlocal0
""" + fields + """
getlocal1
getlocal2
getlocal0
getproperty QName(PackageNamespace(""),"Hide")
callproperty QName(PackageNamespace(""),"Mount"), 9
setproperty """ + scope.format("mScreen") + """
getlocal0
pushnull
setproperty """ + scope.format("mSelectedAffordanceId") + """
returnvoid
tw_stock_screen:
getlocal0
getproperty QName(PackageNamespace(""),"mcBg")
pushtrue
setproperty QName(PackageNamespace(""),"visible")
getlocal0
getproperty QName(PackageNamespace(""),"mcPhoneColorBg")
pushtrue
setproperty QName(PackageNamespace(""),"visible")
"""
    code = code[:original.start()] + "\n" + hook + code[original.end():]
    return re.sub(r"maxstack \d+", "maxstack 12", code, count=1) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Build a local SimInfoTray phone override")
    sub = parser.add_subparsers(dest="step", required=True)
    for step, paths in (
        ("extract", ("game_ui", "stock")),
        ("hook", ("movie_xml", "phone_pcode", "method_pcode")),
        ("pack", ("stock", "patched", "original_screen", "output")),
    ):
        command = sub.add_parser(step)
        for path in paths:
            command.add_argument(path, type=Path)
    args = parser.parse_args()
    if args.step == "extract":
        with args.game_ui.open("rb") as stream, args.stock.open("xb") as output:
            output.write(read_resources(stream, {TRAY})[TRAY])
    elif args.step == "hook":
        method = locate_method(args.movie_xml)
        args.method_pcode.write_text(make_hook(args.phone_pcode.read_text(encoding="utf-8-sig")), encoding="utf-8")
        print(method)
    else:
        movie = transplant_phone_code(args.stock.read_bytes(), args.patched.read_bytes(), args.original_screen.read_bytes())
        with args.output.open("xb") as output:
            output.write(pack({TRAY: movie}))


if __name__ == "__main__":
    main()
