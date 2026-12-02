from functools import wraps

import services
from interactions.base.immediate_interaction import ImmediateSuperInteraction
from sims.sim import Sim
from sims4.resources import Types

from phase0_dialogue import open_pie_chat
from townwhisper_director import show_initiative_settings
from townwhisper_ids import (
    INITIATIVES_INTERACTION_ID, INTERACTION_ID, PHONE_INTERACTION_ID, PROFILE_INTERACTION_ID,
    UNDO_INTERACTION_ID, ERASE_INTERACTION_ID,
    HUG_INTERACTION_ID, HIGH_FIVE_INTERACTION_ID, VISIT_INTERACTION_ID, DATE_INTERACTION_ID,
    MEMORY_INTERACTION_ID, STORY_INTERACTION_ID,
)
from townwhisper_phone import open_contacts
from townwhisper_profile import open_profile


class TalkToSim(ImmediateSuperInteraction):
    def _run_interaction_gen(self, timeline):
        if not isinstance(self.target, Sim):
            return False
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
        return isinstance(self.target, Sim) and erase_memory(self.sim.sim_info, self.target.sim_info, "last")


class ErasePairMemory(ImmediateSuperInteraction):
    def _run_interaction_gen(self, timeline):
        from townwhisper_profile import erase_memory
        return isinstance(self.target, Sim) and erase_memory(self.sim.sim_info, self.target.sim_info, "pair")


class ContactInteraction(ImmediateSuperInteraction):
    def _run_interaction_gen(self, timeline):
        if not isinstance(self.target, Sim):
            return False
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
        open_player_chat(actor, recipient, requires_instance=True, invitation_kind="date")


class ReadSimMemory(ContactInteraction):
    def perform(self, actor, recipient):
        from townwhisper_memory_ui import open_memory_panel
        open_memory_panel(actor, recipient, from_hub=True)


class EditSimStory(ContactInteraction):
    def perform(self, actor, recipient):
        from townwhisper_story_ui import offer_story_editor
        offer_story_editor(actor, services.current_zone(), from_hub=True, subject=recipient)


def register_sim_affordance(original):
    @wraps(original)
    def on_add(sim, *args, **kwargs):
        result = original(sim, *args, **kwargs)
        manager = services.get_instance_manager(Types.INTERACTION)
        for field, tuning_ids in (
            ("_super_affordances", (INTERACTION_ID, PROFILE_INTERACTION_ID,
                                   UNDO_INTERACTION_ID, ERASE_INTERACTION_ID, HUG_INTERACTION_ID,
                                   HIGH_FIVE_INTERACTION_ID, VISIT_INTERACTION_ID, DATE_INTERACTION_ID,
                                   MEMORY_INTERACTION_ID, STORY_INTERACTION_ID)),
            ("_phone_affordances", (PHONE_INTERACTION_ID, INITIATIVES_INTERACTION_ID)),
        ):
            affordances = getattr(sim, field)
            for tuning_id in tuning_ids:
                affordance = manager.get(tuning_id)
                if affordance is not None and affordance not in affordances:
                    affordances = (*affordances, affordance)
            setattr(sim, field, affordances)
        return result
    return on_add


Sim.on_add = register_sim_affordance(Sim.on_add)
