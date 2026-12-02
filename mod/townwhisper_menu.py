from functools import wraps

import services
from interactions.base.immediate_interaction import ImmediateSuperInteraction
from sims.sim import Sim
from sims4.resources import Types

from phase0_dialogue import open_pie_chat, test_native_speech
from townwhisper_director import show_initiative_settings
from townwhisper_ids import (
    INITIATIVES_INTERACTION_ID, INTERACTION_ID, PHONE_INTERACTION_ID, PROFILE_INTERACTION_ID,
    SPEECH_TEST_INTERACTION_ID, UNDO_INTERACTION_ID, ERASE_INTERACTION_ID, ADVANCED_INTERACTION_ID,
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


class TestSpeechBubble(ImmediateSuperInteraction):
    def _run_interaction_gen(self, timeline):
        if not isinstance(self.target, Sim):
            return False
        return test_native_speech(self.sim.sim_info, self.target.sim_info)


class OpenSimProfile(ImmediateSuperInteraction):
    def _run_interaction_gen(self, timeline):
        if not isinstance(self.target, Sim):
            return False
        return open_profile(self.sim.sim_info, self.target.sim_info)


class ConfigureInitiatives(ImmediateSuperInteraction):
    def _run_interaction_gen(self, timeline):
        return show_initiative_settings(self.sim.sim_info)


class ConfigureDepth(ImmediateSuperInteraction):
    def _run_interaction_gen(self, timeline):
        from townwhisper_settings import show_advanced
        return show_advanced(self.sim.sim_info)


class UndoConversation(ImmediateSuperInteraction):
    def _run_interaction_gen(self, timeline):
        from townwhisper_profile import erase_memory
        return isinstance(self.target, Sim) and erase_memory(self.sim.sim_info, self.target.sim_info, "last")


class ErasePairMemory(ImmediateSuperInteraction):
    def _run_interaction_gen(self, timeline):
        from townwhisper_profile import erase_memory
        return isinstance(self.target, Sim) and erase_memory(self.sim.sim_info, self.target.sim_info, "pair")


def register_sim_affordance(original):
    @wraps(original)
    def on_add(sim, *args, **kwargs):
        result = original(sim, *args, **kwargs)
        manager = services.get_instance_manager(Types.INTERACTION)
        for field, tuning_ids in (
            ("_super_affordances", (INTERACTION_ID, PROFILE_INTERACTION_ID, SPEECH_TEST_INTERACTION_ID,
                                   UNDO_INTERACTION_ID, ERASE_INTERACTION_ID)),
            ("_phone_affordances", (PHONE_INTERACTION_ID, INITIATIVES_INTERACTION_ID, ADVANCED_INTERACTION_ID)),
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
