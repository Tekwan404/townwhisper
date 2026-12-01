import argparse
import struct
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path


REGISTRY = (0x0333406C, 0, 0xDE3FB8F4E5C1A9E5)
NAME = "SpeechWorkshop"
LIVE_WIDGET = "TownwhisperDialogue"
ENTRY = struct.Struct("<7I2H")
MASK_32 = 0xFFFFFFFF


def resource_hash(name):
    value = 0xCBF29CE484222325
    for byte in name.lower().encode("ascii"):
        value = ((value * 0x100000001B3) ^ byte) & 0xFFFFFFFFFFFFFFFF
    return value


WIDGET = (0x62ECC59A, 0, resource_hash(NAME))


def read_resources(stream, keys):
    header = stream.read(96)
    if header[:12] != struct.pack("<4sII", b"DBPF", 2, 1):
        raise ValueError("Expected DBPF 2.1")
    count = struct.unpack_from("<I", header, 36)[0]
    stream.seek(struct.unpack_from("<Q", header, 64)[0])
    if stream.read(4) != b"\x00" * 4:
        raise ValueError("Expected an unshared DBPF index on this build")
    index = stream.read(count * ENTRY.size)
    resources = {}
    for kind, group, high, low, offset, disk_size, size, compression, _ in ENTRY.iter_unpack(index):
        key = (kind, group, (high << 32) | low)
        if key not in keys:
            continue
        stream.seek(offset)
        data = stream.read(disk_size & 0x7FFFFFFF)
        if compression == 0x5A42:
            data = zlib.decompress(data)
        elif compression:
            raise ValueError("Unsupported compression for requested resource")
        if len(data) != size:
            raise ValueError("Unexpected resource length")
        resources[key] = data
    return resources


def register(payload, name=NAME):
    root = ET.fromstring(payload)
    widgets = root.find("./widgets")
    play = root.find("./gameStates/gameState[@stateName='play']")
    if widgets is None or play is None:
        raise ValueError("Widget registry lacks a widget list or play state")
    if widgets.find("./widget[@name='%s']" % name) is not None:
        raise ValueError("Townwhisper workshop is already registered")
    widget = ET.SubElement(widgets, "widget", name=name, telemetryName="TWSP")
    ET.SubElement(widget, "layerProps", layer="WIDGETS")
    if name == LIVE_WIDGET:
        ET.SubElement(widget, "position", vPerc="0", hPerc="0")
    else:
        ET.SubElement(widget, "position", vPerc="0.24", hPerc="0.28")
    ET.SubElement(widget, "origin", vPerc="0", hPerc="0")
    if name == LIVE_WIDGET:
        ET.SubElement(play, "widget", name=name)
    else:
        play.insert(0, ET.Element("widget", name=name))
    return ET.tostring(root, encoding="utf-8")


def convert_swf(movie, font_library=True):
    if movie[:4] != b"FWS\x0f" or struct.unpack_from("<I", movie, 4)[0] != len(movie):
        raise ValueError("Expected a complete uncompressed SWF 15")
    rect_size = (5 + 4 * (movie[8] >> 3) + 7) // 8
    position = 8 + rect_size + 4
    first_tag = struct.unpack_from("<H", movie, position)[0]
    if first_tag >> 6 != 69 or first_tag & 63 != 4:
        raise ValueError("Expected SWF FileAttributes first")
    attributes = struct.unpack_from("<I", movie, position + 2)[0] & ~1  # UseNetwork
    imports = bytearray()
    libraries = (b"gfxfontlib.swf", b"ComponentLibrary.swf") if font_library else (b"ComponentLibrary.swf",)
    for name in libraries:
        library = name + b"\x00\x01\x00\x00\x00"
        imports += struct.pack("<H", (71 << 6) | len(library)) + library
    payload = movie[8:position + 2] + struct.pack("<I", attributes) + imports + movie[position + 6:]
    return b"GFX\x0f" + struct.pack("<I", len(payload) + 8) + payload


def pack(resources):
    header = bytearray(96)
    struct.pack_into("<4sII", header, 0, b"DBPF", 2, 1)
    index = bytearray(4)
    contents = bytearray()
    for (kind, group, instance), payload in resources.items():
        offset = len(header) + len(contents)
        encoded = zlib.compress(payload)
        index += ENTRY.pack(
            kind, group, instance >> 32, instance & MASK_32, offset,
            len(encoded) | 0x80000000, len(payload), 0x5A42, 1
        )
        contents.extend(encoded)
    struct.pack_into("<III", header, 36, len(resources), 0, len(index))
    struct.pack_into("<IQ", header, 60, 3, len(header) + len(contents))
    return header + contents + index


def main():
    parser = argparse.ArgumentParser(description="Build a local Townwhisper UI experiment")
    parser.add_argument("game_ui", type=Path, help="The installed game's Data/Client/UI.package")
    parser.add_argument("movie", type=Path, help="Original ActionScript compiled as uncompressed SWF 15")
    parser.add_argument("output", type=Path, help="Local workshop package to create")
    parser.add_argument("--name", default=NAME, choices=(NAME, "TownwhisperGfxProbe", LIVE_WIDGET))
    args = parser.parse_args()
    if args.game_ui.resolve() == args.output.resolve():
        parser.error("Choose a separate output file")
    with args.game_ui.open("rb") as stream:
        registry = read_resources(stream, {REGISTRY})[REGISTRY]
    widget_key = (WIDGET[0], WIDGET[1], resource_hash(args.name))
    resources = {
        REGISTRY: register(registry, args.name),
        widget_key: convert_swf(args.movie.read_bytes(), font_library=args.name != LIVE_WIDGET),
    }
    with args.output.open("xb") as stream:
        stream.write(pack(resources))


if __name__ == "__main__":
    main()
