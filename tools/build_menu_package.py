import argparse
from pathlib import Path
import struct

from mod.townwhisper_ids import (
    INITIATIVES_INTERACTION_ID, INTERACTION_ID, PHONE_INTERACTION_ID, PROFILE_INTERACTION_ID,
    UNDO_INTERACTION_ID, ERASE_INTERACTION_ID, MOODLETS, HUG_INTERACTION_ID, HIGH_FIVE_INTERACTION_ID,
    VISIT_INTERACTION_ID, DATE_INTERACTION_ID, MEMORY_INTERACTION_ID, GROUP_INTERACTION_ID, WHISPER_INTERACTION_ID,
    CONTACT_MENU_INTERACTION_ID,
)
from tools.build_widget_package import pack


INTERACTION_TYPE = 0xE882D22F
BUFF_TYPE = 0x6017E896
STRING_TABLE_TYPE = 0x220557DA
STRING_TABLE_ID = 0x5D691A87EEC346
PHONE_SOCIAL_CATEGORY = 105919
TOWNWHISPER_CATEGORY = 15504  # Stock sim_BeFriendly, present in the client's interaction category registry.
RUSSIAN = 0x12
MENU_ITEMS = (
    (INTERACTION_ID, "TalkToSim", 0xAC9160B2, TOWNWHISPER_CATEGORY, "Say · Townwhisper", "Сказать · Townwhisper"),
    (PHONE_INTERACTION_ID, "OpenPhoneContacts", 0xD11ACF3E, PHONE_SOCIAL_CATEGORY,
     "Contacts · Townwhisper", "Контакты · Townwhisper"),
    (PROFILE_INTERACTION_ID, "OpenSimProfile", 0x9BD25D8C, TOWNWHISPER_CATEGORY,
     "Profile · Townwhisper", "Профиль · Townwhisper"),
    (INITIATIVES_INTERACTION_ID, "ConfigureInitiatives", 0x6B52F37A, PHONE_SOCIAL_CATEGORY,
     "Settings · Townwhisper", "Настройки · Townwhisper"),
    (UNDO_INTERACTION_ID, "UndoConversation", 0x62CD7D22, TOWNWHISPER_CATEGORY,
     "Undo last exchange · Townwhisper", "Отменить последний обмен · Townwhisper"),
    (ERASE_INTERACTION_ID, "ErasePairMemory", 0xC910EF61, TOWNWHISPER_CATEGORY,
     "Reset pair memory · Townwhisper", "Сбросить память пары · Townwhisper"),
    (HUG_INTERACTION_ID, "HugSim", 0xD91F36B1, TOWNWHISPER_CATEGORY, "Hug · Townwhisper", "Обнять · Townwhisper"),
    (HIGH_FIVE_INTERACTION_ID, "HighFiveSim", 0xD91F36B2, TOWNWHISPER_CATEGORY, "High five · Townwhisper", "Дать пять · Townwhisper"),
    (VISIT_INTERACTION_ID, "InviteSimOver", 0xD91F36B3, TOWNWHISPER_CATEGORY, "Invite over · Townwhisper", "Позвать в гости · Townwhisper"),
    (DATE_INTERACTION_ID, "InviteSimOnDate", 0xD91F36B4, TOWNWHISPER_CATEGORY, "Ask on a date · Townwhisper", "На свидание · Townwhisper"),
    (MEMORY_INTERACTION_ID, "ReadSimMemory", 0xD91F36B5, TOWNWHISPER_CATEGORY, "Memory · Townwhisper", "Память · Townwhisper"),
    (GROUP_INTERACTION_ID, "TalkToGroup", 0xD91F36B7, TOWNWHISPER_CATEGORY, "Say to group · Townwhisper", "Сказать группе · Townwhisper"),
    (WHISPER_INTERACTION_ID, "WhisperToSim", 0xD91F36B8, TOWNWHISPER_CATEGORY, "Whisper · Townwhisper", "Шепнуть · Townwhisper"),
    (CONTACT_MENU_INTERACTION_ID, "OpenContactMenu", 0xD91F36B9, None, "Townwhisper…", "Townwhisper…"),
)


def string_table(labels):
    encoded = [(key, label.encode("utf-8")) for key, label in labels]
    data_size = sum(len(label) + 1 for _, label in encoded)
    header = struct.pack("<4sHBQHI", b"STBL", 5, 0, len(encoded), 0, data_size)
    return header + b"".join(struct.pack("<IBH", key, 0, len(label)) + label for key, label in encoded)


def interaction_tuning(tuning_id, class_name, label_id, category):
    on_phone = category == PHONE_SOCIAL_CATEGORY
    target_type = "ACTOR" if on_phone else "OBJECT"
    identity_test = "" if on_phone else """  <L n="test_globals">
    <V t="identity">
      <U n="identity">
        <T n="subjects_match">False</T>
      </U>
    </V>
  </L>
"""
    category_tag = f'  <T n="category">{category}</T>\n' if category is not None else ""
    return f"""<?xml version="1.0" encoding="utf-8"?>
<I c="{class_name}" i="interaction" m="townwhisper_menu" n="Townwhisper:{class_name}" s="{tuning_id}">
  <V n="_saveable" t="disabled" />
{category_tag}  <T n="display_name">0x{label_id:08X}</T>
  <T n="allow_autonomous">False</T>
  <E n="target_type">{target_type}</E>
{identity_test}</I>
""".encode("utf-8")


def build():
    resources = {
        (INTERACTION_TYPE, 0, tuning_id): interaction_tuning(tuning_id, class_name, label_id, category)
        for tuning_id, class_name, label_id, category, _, _ in MENU_ITEMS
    }
    for emotion, (tuning_id, mood_id) in MOODLETS.items():
        resources[(BUFF_TYPE, 0, tuning_id)] = moodlet_tuning(emotion, tuning_id, mood_id)
    for locale, column in ((0, 4), (RUSSIAN, 5)):
        resources[(STRING_TABLE_TYPE, 0, (locale << 56) | STRING_TABLE_ID)] = string_table(
            (item[2], item[column]) for item in MENU_ITEMS
        )
    return pack(resources)


def moodlet_tuning(emotion, tuning_id, mood_id):
    return f"""<?xml version="1.0" encoding="utf-8"?>
<I c="Buff" i="buff" m="buffs.buff" n="TownwhisperDialogue_{emotion}" s="{tuning_id}">
  <V n="_temporary_commodity_info" t="enabled">
    <U n="enabled"><T n="max_duration">45</T></U>
  </V>
  <T n="mood_type">{mood_id}</T>
  <T n="mood_weight">1</T>
  <T n="visible">False</T>
  <T n="refresh_on_add">True</T>
</I>
""".encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description="Build the Townwhisper Sim pie menu package")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_bytes(build())


if __name__ == "__main__":
    main()
