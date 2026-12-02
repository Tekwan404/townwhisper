from functools import wraps

import services
from interactions.base.immediate_interaction import ImmediateSuperInteraction
from sims.sim import Sim
from sims4.resources import Types

from phase0_dialogue import open_pie_chat
from townwhisper_diagnostics import log
import townwhisper_status  # noqa: F401
from townwhisper_director import show_initiative_settings
from townwhisper_ids import (
    INITIATIVES_INTERACTION_ID, INTERACTION_ID, PHONE_INTERACTION_ID, PROFILE_INTERACTION_ID,
    UNDO_INTERACTION_ID, ERASE_INTERACTION_ID,
    HUG_INTERACTION_ID, HIGH_FIVE_INTERACTION_ID, VISIT_INTERACTION_ID, DATE_INTERACTION_ID,
    MEMORY_INTERACTION_ID, GROUP_INTERACTION_ID, WHISPER_INTERACTION_ID,
)
from townwhisper_phone import open_contacts
from townwhisper_profile import open_profile


class TalkToSim(ImmediateSuperInteraction):
    def _run_interaction_gen(self, timeline):
        if not isinstance(self.target, Sim):
            return False
        log("PIE_TALK", "Выбрано действие «Сказать»")
        return open_pie_chat(self.sim.sim_info, self.target.sim_info)


class OpenPhoneContacts(ImmediateSuperInteraction):
    def _run_interaction_gen(self, timeline):
        return open_contacts(self.sim.sim_info)


class OpenSimProfile(ImmediateSuperInteraction):
    def _run_interaction_gen(self, timeline):
        if not isinstance(self.target, Sim):
            return False
        return open_profile(self.sim.sim_info, self.target.sim_info)


class ConfigureInitiatives(ImmediateSuperInteraction):
    def _run_interaction_gen(self, timeline):
        return show_initiative_settings(self.sim.sim_info)


class UndoConversation(ImmediateSuperInteraction):
    def _run_interaction_gen(self, timeline):
        from townwhisper_profile import erase_memory
        log("PIE_ACTION", "Выбрано действие памяти", type(self).__name__)
        return isinstance(self.target, Sim) and erase_memory(self.sim.sim_info, self.target.sim_info, "last")


class ErasePairMemory(ImmediateSuperInteraction):
    def _run_interaction_gen(self, timeline):
        from townwhisper_profile import erase_memory
        log("PIE_ACTION", "Выбрано действие памяти", type(self).__name__)
        return isinstance(self.target, Sim) and erase_memory(self.sim.sim_info, self.target.sim_info, "pair")


class ContactInteraction(ImmediateSuperInteraction):
    def _run_interaction_gen(self, timeline):
        if not isinstance(self.target, Sim):
            return False
        log("PIE_ACTION", "Выбрано действие в круговом меню", type(self).__name__)
        self.perform(self.sim.sim_info, self.target.sim_info)
        return True


class HugSim(ContactInteraction):
    def perform(self, actor, recipient):
        from townwhisper_hub import quick_social
        quick_social(actor, recipient, "hug")


class HighFiveSim(ContactInteraction):
    def perform(self, actor, recipient):
        from townwhisper_hub import quick_social
        quick_social(actor, recipient, "high_five")


class InviteSimOver(ContactInteraction):
    def perform(self, actor, recipient):
        from phase0_dialogue import open_player_chat
        open_player_chat(actor, recipient, requires_instance=True, invitation_kind="visit")


class InviteSimOnDate(ContactInteraction):
    def perform(self, actor, recipient):
        from phase0_dialogue import open_player_chat
        from phase0_dialogue import show_native_notice
        from townwhisper_outcome import are_adults

        if not are_adults(actor, recipient):
            log("DATE_AGE", "Свидание недоступно по возрасту")
            show_native_notice(actor, recipient, "Townwhisper", "Свидание доступно двум взрослым симам [INV-02].")
            return
        open_player_chat(actor, recipient, requires_instance=True, invitation_kind="date")


class ReadSimMemory(ContactInteraction):
    def perform(self, actor, recipient):
        from townwhisper_memory_ui import open_memory_panel
        open_memory_panel(actor, recipient, from_hub=True)


class TalkToGroup(ContactInteraction):
    def perform(self, actor, recipient):
        from phase0_dialogue import open_player_chat
        open_player_chat(actor, recipient, requires_instance=True, group=True)


class WhisperToSim(ContactInteraction):
    def perform(self, actor, recipient):
        from phase0_dialogue import open_player_chat
        open_player_chat(actor, recipient, requires_instance=True, default_style="whisper")


# Base-game social communication tunings from the installed 1.130.60.1030 resources.
_STOCK_PHONE = frozenset((13790, 13791, 283136, 77765, 13784, 13795, 100855, 100859, 283140, 30769))
_STOCK_AUTONOMOUS = frozenset((127082, 32433, 99547, 99548))
_last_registration = None


def filter_affordances(items, blocked):
    return tuple(item for item in items if getattr(item, "guid64", None) not in blocked)


def register_sim_affordance(original):
    @wraps(original)
    def on_add(sim, *args, **kwargs):
        global _last_registration
        missing = []
        total = 0
        result = original(sim, *args, **kwargs)
        for field in ("_phone_affordances", "_relation_panel_affordances"):
            items = getattr(sim, field, None)
            if items is not None:
                setattr(sim, field, filter_affordances(items, _STOCK_PHONE))
        sim._super_affordances = filter_affordances(sim._super_affordances, _STOCK_PHONE | _STOCK_AUTONOMOUS)
        manager = services.get_instance_manager(Types.INTERACTION)
        for field, tuning_ids in (
            ("_super_affordances", (INTERACTION_ID, PROFILE_INTERACTION_ID,
                                   UNDO_INTERACTION_ID, ERASE_INTERACTION_ID, HUG_INTERACTION_ID,
                                   HIGH_FIVE_INTERACTION_ID, VISIT_INTERACTION_ID, DATE_INTERACTION_ID,
                                   MEMORY_INTERACTION_ID, GROUP_INTERACTION_ID, WHISPER_INTERACTION_ID)),
            ("_phone_affordances", (PHONE_INTERACTION_ID, INITIATIVES_INTERACTION_ID)),
        ):
            affordances = getattr(sim, field)
            for tuning_id in tuning_ids:
                affordance = manager.get(tuning_id)
                total += 1
                if affordance is None:
                    missing.append(str(tuning_id))
                elif affordance not in affordances:
                    affordances = (*affordances, affordance)
            setattr(sim, field, affordances)
        registration = tuple(missing)
        if registration != _last_registration:
            _last_registration = registration
            log("TUNING_MISSING" if missing else "TUNING_OK",
                "Тюнинги {}/{}".format(total - len(missing), total), ",".join(missing))
        return result
    return on_add


Sim.on_add = register_sim_affordance(Sim.on_add)
