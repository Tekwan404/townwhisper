import sims4.commands
from distributor.ops import SendUIMessage
from distributor.system import Distributor

from townwhisper_branch import local_data_path
from townwhisper_slice import dev_enabled


@sims4.commands.Command("townwhisper.gfx_probe", command_type=sims4.commands.CommandType.Live)
def record_gfx_probe(state: str = "", _connection=None):
    if not dev_enabled() or state not in ("initialized", "roundtrip"):
        return
    path = local_data_path("gfx-probe.trace")
    if path is not None:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="ascii") as trace:
                trace.write(state + "\n")
        except OSError:
            pass
    if state == "initialized":
        Distributor.instance().add_op_with_no_owner(SendUIMessage("TownwhisperGfxProbePing"))
