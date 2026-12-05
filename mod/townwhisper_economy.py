# Python 3.7 compatible (The Sims 4 runtime)
"""TownWhisper v3.5 — Safe Simoleons Gift & Loan Executor."""

from townwhisper_diagnostics import log

MIN_TRANSFER = 10
MAX_TRANSFER = 5000


def transfer_simoleons(actor_info, recipient_info, amount):
    """Safely transfer bounded Simoleons (10..5000) from active household to recipient's household."""
    if actor_info is None or recipient_info is None:
        return "rejected"
    if type(amount) is not int or not (MIN_TRANSFER <= amount <= MAX_TRANSFER):
        return "rejected"
    actor_hh = getattr(actor_info, "household", None)
    recip_hh = getattr(recipient_info, "household", None)
    if actor_hh is None or recip_hh is None or actor_hh is recip_hh:
        return "rejected"

    try:
        from protocolbuffers.Consts_pb2 import FUNDS_SIM_GIFT
    except Exception:
        FUNDS_SIM_GIFT = 0

    try:
        if actor_hh.funds.money < amount:
            return "insufficient_funds"
        removed = actor_hh.funds.try_remove(amount, FUNDS_SIM_GIFT)
        if not removed:
            return "rejected"
        recip_hh.funds.add(amount, FUNDS_SIM_GIFT)
        log("ECONOMY_TRANSFER_OK", "Перевод симолеонов выполнен", str(amount))
        return "completed"
    except Exception as err:
        log("ECONOMY_TRANSFER_ERROR", "Ошибка перевода симолеонов", type(err).__name__)
        return "rejected"
