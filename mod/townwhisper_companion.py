import os
import queue
import subprocess
from pathlib import Path
from uuid import uuid4

import alarms
import clock
import services
from relationships.relationship_track import RelationshipTrack

from phase0_context import collect_context
from phase0_dialogue import read_local_token, request_async, show_reply, sim_name, valid_token
from phase0_wire import post_json
from townwhisper_branch import current_branch
from townwhisper_contacts import read_contacts


PHONE_URL = "http://127.0.0.1:8765/phone"
_phone_alarm = None


def publish_phone(payload, token):
    result = post_json("/v1/phone/session", payload, token)
    if result.get("opened") is True:
        program_files = os.environ.get("ProgramFiles(x86)")
        local_data = os.environ.get("LOCALAPPDATA")
        edge = Path(program_files) / "Microsoft" / "Edge" / "Application" / "msedge.exe" if program_files else None
        if edge is not None and edge.is_file() and local_data:
            profile = Path(local_data) / "Townwhisper" / "phone-browser"
            subprocess.Popen([str(edge), "--app=" + PHONE_URL, "--user-data-dir=" + str(profile), "--no-first-run"])
        else:
            os.startfile(PHONE_URL)
    return result


def refresh_phone(payload, token):
    return post_json("/v1/phone/lease", payload, token)


def open_companion(actor, selected=None):
    global _phone_alarm
    zone = services.current_zone()
    active = services.active_sim_info()
    token = read_local_token()
    if zone is None or active is None or active.sim_id != actor.sim_id or not valid_token(token):
        return False
    if _phone_alarm is not None:
        alarms.cancel_alarm(_phone_alarm)
    manager = services.sim_info_manager()
    tracks = RelationshipTrack.FRIENDSHIP_TRACK, RelationshipTrack.ROMANCE_TRACK
    contacts = read_contacts(actor, manager.get, *tracks)[:36]
    if selected is not None and all(sim.sim_id != selected.sim_id for sim, _, _ in contacts):
        contacts.insert(0, (selected, 0, 0))
    session_id = str(uuid4())
    branch = current_branch(services)
    opening = request_async(publish_phone, {
        "session_id": session_id, "actor_sim_id": str(actor.sim_id), "actor_name": sim_name(actor),
        "branch_id": branch, "selected": str(selected.sim_id) if selected else None,
        "contacts": [
            {"sim_id": str(sim.sim_id), "name": sim_name(sim), "friendship": friendship, "romance": romance,
             "game_context": collect_context(actor, sim, *tracks)}
            for sim, friendship, romance in contacts
        ],
    }, token)
    pending = None

    def maintain(alarm):
        nonlocal opening, pending
        global _phone_alarm
        active = services.active_sim_info()
        if active is None or active.sim_id != actor.sim_id or services.current_zone() is not zone:
            request_async(refresh_phone, {"session_id": session_id, "active": False}, token)
            alarms.cancel_alarm(alarm)
            _phone_alarm = None
            return
        waiting = opening or pending
        if waiting is not None:
            try:
                status = waiting.get_nowait()
            except queue.Empty:
                return
            if isinstance(status, str) or status.get("active") is False:
                if opening is not None:
                    show_reply(actor, "Townwhisper", "Не удалось открыть приложение. Проверьте локальный сервис.")
                alarms.cancel_alarm(alarm)
                _phone_alarm = None
                return
            opening = None
        pending = request_async(refresh_phone, {"session_id": session_id, "active": True}, token)

    _phone_alarm = alarms.add_alarm_real_time(
        actor, clock.interval_in_real_seconds(2), maintain, repeating=True, cross_zone=True
    )
    return True
