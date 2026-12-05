"""Safe, idempotent auto-patcher for TownWhisper's `server.py` (v3.0).

Automatically wires:
1. Studio API + TownFeed + Milestones (`get_conn` & `get_provider` passed into `install_phone`).
2. Expanded `TurnResponse` fields (`thought`, `emotion_intensity`, `mood_reason_hint`, `world_command`)
   and relaxed `friendship_delta`/`romance_delta` bounds (`-5..5`) & `importance` (`0..5`).
3. Preserves original file as `server.py.bak` and validates Python AST before writing.
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

MARKER = "# TOWNWHISPER_V3_PATCHED"


def patch_server_source(source: str) -> tuple[str, list[str]]:
    if MARKER in source:
        return source, ["already_patched"]

    changes: list[str] = []
    updated = source

    # 1. Inject v3 marker & optional bridge import at top
    header = (
        f"{MARKER}\n"
        "from typing import Any as _TWAny\n"
    )
    updated = header + updated
    changes.append("added_v3_header")

    # 2. Expand TurnResponse fields if TurnResponse class is present
    turn_resp_pattern = re.compile(r"(class\s+TurnResponse\s*\([^)]*\)\s*:\s*\n)")
    if turn_resp_pattern.search(updated) and "world_command:" not in updated:
        extra_fields = (
            "    thought: str = ''\n"
            "    emotion_intensity: int = 1\n"
            "    mood_reason_hint: str | None = None\n"
            "    world_command: dict[str, _TWAny] | None = None\n"
        )
        updated = turn_resp_pattern.sub(r"\1" + extra_fields, updated, count=1)
        changes.append("expanded_turn_response_fields")

    # 3. Relax legacy -2..2 / 0..3 bounds in TurnResponse if written with ge=-2, le=2
    updated_bounds = re.sub(r"ge=-2,\s*le=2", "ge=-5, le=5", updated)
    if updated_bounds != updated:
        updated = updated_bounds
        changes.append("expanded_relationship_delta_bounds")

    updated_imp = re.sub(r"ge=0,\s*le=3", "ge=0, le=5", updated)
    if updated_imp != updated:
        updated = updated_imp
        changes.append("expanded_importance_bounds")

    # 4. Wire Studio API (`get_conn`, `get_provider`) into `install_phone(...)`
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
        changes.append("wired_studio_api_into_install_phone")

    # 5. Validate syntax before returning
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
        print("server.py is already patched for TownWhisper v3.0.")
        return
    backup = target.with_suffix(".py.bak")
    if not backup.exists():
        backup.write_text(original, encoding="utf-8")
    target.write_text(patched, encoding="utf-8")
    print("Patched server.py successfully:", ", ".join(changes))


if __name__ == "__main__":
    main()
