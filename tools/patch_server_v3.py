"""TownWhisper 1.3.1 — Complete Idempotent End-to-End Patcher for `server.py` (commit 9096d2c+).

Fixes all 4 server-side gaps reported in 1.3.1 (9096d2c):
1. Forwards `world_command`, `thought`, `emotion_intensity`, `mood_reason_hint` inside `model_turn(...)`
   so living-world commands (sit together, visit with daughter/group) reach the Sims 4 client!
2. Expands `TurnResponse` bounds (-5..5 deltas, 0..5 importance) if still on legacy bounds.
3. Wires Studio API + Co-op API (`get_conn`, `get_provider`) into `install_phone(...)`.
4. Preserves original `server.py` as `server.py.bak` and validates Python AST before writing.
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

MARKER = "# TOWNWHISPER_131_END2END_PATCHED"


def patch_server_source(source: str) -> tuple[str, list[str]]:
    if MARKER in source:
        return source, ["already_patched"]

    changes: list[str] = []
    updated = source

    # 1. Header marker
    if "from typing import Any as _TWAny" not in updated:
        updated = f"{MARKER}\nfrom typing import Any as _TWAny\n" + updated
    else:
        updated = f"{MARKER}\n" + updated
    changes.append("added_131_marker")

    # 2. Ensure TurnResponse has v1.3.1 fields
    turn_resp_pattern = re.compile(r"(class\s+TurnResponse\s*\([^)]*\)\s*:\s*\n)")
    if turn_resp_pattern.search(updated) and "world_command:" not in updated:
        extra_fields = (
            "    thought: str | None = None\n"
            "    emotion_intensity: int | None = None\n"
            "    mood_reason_hint: str | None = None\n"
            "    world_command: dict[str, _TWAny] | None = None\n"
        )
        updated = turn_resp_pattern.sub(r"\1" + extra_fields, updated, count=1)
        changes.append("expanded_turn_response_fields")

    # 3. Forward world_command, thought, emotion_intensity, mood_reason_hint inside model_turn(...)
    # Matches the main TurnResponse(operation_id=..., reply=turn["say"], ...) return block
    model_turn_pattern = re.compile(
        r"(TurnResponse\(\s*\n?\s*operation_id=request\.operation_id,\s*\n?\s*source=\"model\",\s*\n?\s*reply=turn\[\"say\"\],)"
    )
    if model_turn_pattern.search(updated) and 'world_command=turn.get("world_command")' not in updated:
        forwarded = (
            r'\1\n'
            '        thought=turn.get("thought"),\n'
            '        emotion_intensity=turn.get("emotion_intensity"),\n'
            '        mood_reason_hint=turn.get("mood_reason_hint"),\n'
            '        world_command=(turn.get("world_command") if (not phone or (isinstance(turn.get("world_command"), dict) and turn["world_command"].get("intent") == "visit_with_group")) else None),'
        )
        updated = model_turn_pattern.sub(forwarded, updated, count=1)
        changes.append("forwarded_world_command_in_model_turn")

    # 4. Relax legacy bounds if still present
    updated_bounds = re.sub(r"ge=-2,\s*le=2", "ge=-5, le=5", updated)
    if updated_bounds != updated:
        updated = updated_bounds
        changes.append("expanded_delta_bounds")

    updated_imp = re.sub(r"ge=0,\s*le=3", "ge=0, le=5", updated)
    if updated_imp != updated:
        updated = updated_imp
        changes.append("expanded_importance_bounds")

    # 5. Wire Studio + Co-op API into install_phone(...)
    install_pattern = re.compile(
        r"install_phone\(\s*app\s*,\s*TOKEN\s*,\s*TurnRequest\s*,\s*create_turn\s*,\s*get_memory\s*,\s*MemoryRequest\s*,\s*bool\(PROVIDER\)\s*\)"
    )
    if install_pattern.search(updated):
        replacement = (
            "install_phone(\n"
            "    app, TOKEN, TurnRequest, create_turn, get_memory, MemoryRequest, bool(PROVIDER),\n"
            "    get_conn=lambda: psycopg.AsyncConnection.connect(DSN),\n"
            "    get_provider=lambda: PROVIDER,\n"
            ")"
        )
        updated = install_pattern.sub(replacement, updated, count=1)
        changes.append("wired_studio_and_coop_into_install_phone")

    # 6. Validate Python AST before writing
    ast.parse(updated)
    return updated, changes


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python patch_server_v3.py PATH/TO/server.py")
    target = Path(sys.argv[1])
    if not target.exists():
        raise SystemExit(f"File not found: {target}")
    original = target.read_text(encoding="utf-8")
    patched, changes = patch_server_source(original)
    if changes == ["already_patched"]:
        print("server.py is already patched for TownWhisper 1.3.1 end-to-end.")
        return
    backup = target.with_suffix(".py.bak")
    if not backup.exists():
        backup.write_text(original, encoding="utf-8")
    target.write_text(patched, encoding="utf-8")
    print("Patched server.py successfully:", ", ".join(changes))


if __name__ == "__main__":
    main()
