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
    MEMORY_INTERACTION_ID, GROUP_INTERACTION_ID, WHISPER_INTERACTION_ID, CONTACT_MENU_INTERACTION_ID,
)
from townwhisper_phone import open_contacts
from townwhisper_slice import dev_enabled
from townwhisper_profile import open_profile


_CONTACT_ACTIONS = (
    INTERACTION_ID, GROUP_INTERACTION_ID, WHISPER_INTERACTION_ID, PROFILE_INTERACTION_ID,
    MEMORY_INTERACTION_ID, VISIT_INTERACTION_ID, DATE_INTERACTION_ID, HUG_INTERACTION_ID,
    HIGH_FIVE_INTERACTION_ID, UNDO_INTERACTION_ID, ERASE_INTERACTION_ID,
)


class OpenContactMenu(ImmediateSuperInteraction):
    def _run_interaction_gen(self, timeline):
        from interactions.context import InteractionContext
        from interactions.priority import Priority
        from ui.ui_dialog_picker import BasePickerRow, UiItemPicker

        from phase0_dialogue import localized, show_native_notice
        from townwhisper_branch import current_branch

        sim, target = self.sim, self.target
        if not isinstance(target, Sim) or target is sim:
            return False
        actor, recipient = sim.sim_info, target.sim_info
        zone = services.current_zone()
        if zone is None or services.active_sim_info() is not actor:
            return False
        branch = current_branch(services)
        manager = services.get_instance_manager(Types.INTERACTION)
        actions = {}
        for tuning_id in _CONTACT_ACTIONS:
            action = manager.get(tuning_id)
            if action is not None:
                actions[tuning_id] = action
        if not actions:
            show_native_notice(actor, recipient, "Townwhisper", "Действия Townwhisper не загрузились [MENU-01].")
            return False

        picker = UiItemPicker.TunableFactory().default(actor, title=localized("Townwhisper"))
        context = InteractionContext(sim, InteractionContext.SOURCE_PIE_MENU, Priority.High)
        for row_id, (tuning_id, action) in enumerate(actions.items(), start=1):
            picker.add_row(BasePickerRow(row_id, name=action.get_name(target, context), tag=tuning_id))

        def select(response):
            nonlocal selected
            if selected:
                return
            selected = True
            if not response.accepted or services.active_sim_info() is not actor or services.current_zone() is not zone:
                return
            if current_branch(services) != branch or recipient.get_sim_instance() is not target:
                show_native_notice(actor, actor, "Townwhisper", "Сим или ветка сохранения изменились [MENU-02].")
                return
            tags = response.get_result_tags()
            action = actions.get(tags[0]) if len(tags) == 1 else None
            if action is None or not sim.push_super_affordance(action, target, context):
                show_native_notice(actor, recipient, "Townwhisper", "Игра не приняла выбранное действие [MENU-03].")
                return
            log("PIE_CONTACT_SELECT", "Выбрано действие Townwhisper", str(action.guid64))

        selected = False
        picker.add_listener(select)
        picker.show_dialog()
        log("PIE_CONTACT_OPEN", "Открыт выбор действия Townwhisper")
        return True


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


# User-visible, direct person-to-person communication.
_STOCK_PHONE = frozenset((13790, 13791, 283136, 13784, 13795))
_last_registration = None


def filter_stock_menu(original):
    @wraps(original)
    def choices(sim, *args, **kwargs):
        from townwhisper_settings import get_setting
        from townwhisper_native_speech import phone_ready
        active = services.active_sim_info()
        replace = (dev_enabled() and active is not None and active.household is sim.sim_info.household
                   and phone_ready() and get_setting("messenger_replaces_stock"))
        for aop in original(sim, *args, **kwargs):
            if not replace or aop.affordance.guid64 not in _STOCK_PHONE:
                yield aop
    return choices


def register_sim_affordance(original):
    @wraps(original)
    def on_add(sim, *args, **kwargs):
        global _last_registration
        missing = []
        total = 0
        result = original(sim, *args, **kwargs)
        manager = services.get_instance_manager(Types.INTERACTION)
        if dev_enabled():
            contact_actions = ((CONTACT_MENU_INTERACTION_ID,)
                               if manager.get(CONTACT_MENU_INTERACTION_ID) is not None else _CONTACT_ACTIONS)
            registrations = (("_super_affordances", contact_actions),
                             ("_phone_affordances", (PHONE_INTERACTION_ID, INITIATIVES_INTERACTION_ID)))
        else:
            registrations = (("_super_affordances", (INTERACTION_ID, GROUP_INTERACTION_ID)),)
        for field, tuning_ids in registrations:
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

if hasattr(Sim, "potential_phone_interactions"):
    Sim.potential_phone_interactions = filter_stock_menu(Sim.potential_phone_interactions)
if hasattr(Sim, "potential_relation_panel_interactions"):
    Sim.potential_relation_panel_interactions = filter_stock_menu(Sim.potential_relation_panel_interactions)
