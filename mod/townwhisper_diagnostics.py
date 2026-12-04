"""Bounded local diagnostics. Never record prompts, secrets, or provider bodies."""
from collections import deque
from datetime import datetime
import os
from pathlib import Path
import re
from threading import RLock

from townwhisper_branch import local_data_path
from townwhisper_slice import dev_enabled


BUILD = "0.4.6-restored-gameplay"
_LIMIT = 128 * 1024
_events = deque(maxlen=20)
_lock = RLock()
_started = False


def game_version():
    home = Path.home()
    roots = [home / "Documents", home / "OneDrive" / "Documents"]
    if os.environ.get("OneDrive"):
        roots.append(Path(os.environ["OneDrive"]) / "Documents")
    for root in roots:
        try:
            value = (root / "Electronic Arts" / "The Sims 4" / "GameVersion.txt").read_text(
                encoding="utf-8-sig"
            ).strip()
        except (OSError, UnicodeError):
            continue
        version = re.search(r"\b\d+\.\d+\.\d+\.\d+\b", value)
        if version:
            return version.group()
    return "unknown"


def log(code, message, detail=""):
    global _started
    if not dev_enabled():
        return
    with _lock:
        event = "{} {} · {}".format(datetime.now().strftime("%H:%M:%S"), code, message)
        _events.appendleft(event)
        path = local_data_path("Townwhisper.log")
        if path is None:
            return
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists() and (not _started or path.stat().st_size >= _LIMIT):
                path.replace(path.with_suffix(".log.1"))
                _started = False
            if not _started:
                path.write_text("Townwhisper build={} game={}\n".format(BUILD, game_version()), encoding="utf-8")
                _started = True
            with path.open("a", encoding="utf-8") as stream:
                stream.write(event + (" | " + detail if detail else "") + "\n")
        except OSError:
            pass


def recent():
    with _lock:
        return list(_events)
