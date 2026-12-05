"""TownWhisper v2.5 — Relationship Milestones & Unlockable Contextual Actions.

Tracks platonic, romantic, and rivalry relationship arcs.
Crossing a threshold unlocks new in-chat quick actions (including living-world
commands like sitting together on a sofa or inviting a Sim over with their family).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID


@dataclass(frozen=True)
class MilestoneDef:
    key: str
    track: str  # friendship | romance | rivalry
    threshold: float
    title_ru: str
    badge_ru: str
    unlocks: tuple[dict[str, str], ...]


MILESTONES: tuple[MilestoneDef, ...] = (
    # Always available baseline living-world actions
    MilestoneDef(
        key="acquaintance",
        track="friendship",
        threshold=0,
        title_ru="Знакомство",
        badge_ru="Знакомые",
        unlocks=(
            {
                "id": "sit_sofa",
                "label": "Сесть на диван и поговорить",
                "prompt": "Давай присядем на диван и спокойно поговорим.",
                "category": "world",
            },
        ),
    ),
    MilestoneDef(
        key="friendly_25",
        track="friendship",
        threshold=25,
        title_ru="Тёплое знакомство",
        badge_ru="Приятели",
        unlocks=(
            {
                "id": "grab_drink",
                "label": "Выпить вместе",
                "prompt": "Пойдём возьмём по напитку и поболтаем?",
                "category": "world",
            },
            {
                "id": "invite_over",
                "label": "Позвать в гости",
                "prompt": "Приходи ко мне в гости сегодня, посидим!",
                "category": "world",
            },
        ),
    ),
    MilestoneDef(
        key="close_friend_50",
        track="friendship",
        threshold=50,
        title_ru="Близкая дружба",
        badge_ru="Близкие друзья",
        unlocks=(
            {
                "id": "invite_with_family",
                "label": "Позвать в гости с семьёй",
                "prompt": "Приходи в гости и бери с собой родных — давно не виделись!",
                "category": "world",
            },
            {
                "id": "share_secret",
                "label": "Поделиться секретом",
                "prompt": "Слушай, только между нами — мне нужно рассказать тебе кое-что личное.",
                "category": "social",
            },
        ),
    ),
    MilestoneDef(
        key="best_friend_80",
        track="friendship",
        threshold=80,
        title_ru="Неразлучные друзья",
        badge_ru="Лучшие друзья",
        unlocks=(
            {
                "id": "deep_couch_talk",
                "label": "Разговор по душам на диване",
                "prompt": "Садись рядом на диван, расскажи, что у тебя на самом деле на душе.",
                "category": "world",
            },
            {
                "id": "spill_gossip",
                "label": "Обсудить слухи города",
                "prompt": "Ну давай, выкладывай — что там нового шепчутся в городе?",
                "category": "social",
            },
        ),
    ),
    # Romantic arc
    MilestoneDef(
        key="spark_20",
        track="romance",
        threshold=20,
        title_ru="Первая искра",
        badge_ru="Искра",
        unlocks=(
            {
                "id": "flirt_tease",
                "label": "Лёгкий флирт",
                "prompt": "Знаешь, рядом с тобой время как-то слишком быстро летит.",
                "category": "romance",
            },
        ),
    ),
    MilestoneDef(
        key="crush_45",
        track="romance",
        threshold=45,
        title_ru="Взаимная симпатия",
        badge_ru="Симпатия",
        unlocks=(
            {
                "id": "confess_feelings",
                "label": "Признаться в симпатии",
                "prompt": "Давай сядем рядом. Я давно хочу сказать, что ты мне правда нравишься.",
                "category": "romance",
            },
            {
                "id": "dance_together",
                "label": "Потанцевать вместе",
                "prompt": "Пойдём потанцуем под музыку?",
                "category": "world",
            },
        ),
    ),
    MilestoneDef(
        key="lovers_70",
        track="romance",
        threshold=70,
        title_ru="Влюблённые",
        badge_ru="Влюблённые",
        unlocks=(
            {
                "id": "cozy_evening",
                "label": "Уютный вечер вдвоём",
                "prompt": "Давай устроим сегодня тихий вечер вдвоём на диване, без лишних глаз.",
                "category": "romance",
            },
        ),
    ),
    MilestoneDef(
        key="soulmates_90",
        track="romance",
        threshold=90,
        title_ru="Родственные души",
        badge_ru="Родственные души",
        unlocks=(
            {
                "id": "future_plans",
                "label": "Поговорить о будущем",
                "prompt": "Иногда я ловлю себя на мысли, каким будет наше будущее вместе.",
                "category": "romance",
            },
        ),
    ),
    # Rivalry / Conflict arc
    MilestoneDef(
        key="tension_neg25",
        track="rivalry",
        threshold=-25,
        title_ru="Напряжение в отношениях",
        badge_ru="Напряжение",
        unlocks=(
            {
                "id": "clear_air",
                "label": "Прояснить конфликт",
                "prompt": "Хватит ходить вокруг да около — давай сядем и разберёмся, что между нами не так.",
                "category": "conflict",
            },
        ),
    ),
    MilestoneDef(
        key="enemies_neg60",
        track="rivalry",
        threshold=-60,
        title_ru="Открытая вражда",
        badge_ru="Враги",
        unlocks=(
            {
                "id": "truce_offer",
                "label": "Предложить перемирие",
                "prompt": "Я устал от этой войны. Может, попробуем хотя бы не срываться друг на друга?",
                "category": "conflict",
            },
            {
                "id": "tell_to_leave",
                "label": "Попросить уйти",
                "prompt": "Знаешь что, лучше тебе сейчас уйти. Нам не о чем говорить.",
                "category": "world",
            },
        ),
    ),
)


def evaluate_milestones(friendship: float, romance: float) -> dict[str, Any]:
    """Compute reached milestones, current tier badges, progress to next tier, and unlocked actions."""
    reached: list[MilestoneDef] = []
    for m in MILESTONES:
        if m.track == "friendship" and friendship >= m.threshold:
            reached.append(m)
        elif m.track == "romance" and romance >= m.threshold:
            reached.append(m)
        elif m.track == "rivalry" and friendship <= m.threshold:
            reached.append(m)

    fr_tier = next((m for m in reversed(reached) if m.track == "friendship"), MILESTONES[0])
    ro_tier = next((m for m in reversed(reached) if m.track == "romance"), None)
    riv_tier = next((m for m in reversed(reached) if m.track == "rivalry"), None)

    next_fr = next((m for m in MILESTONES if m.track == "friendship" and friendship < m.threshold), None)
    next_ro = next((m for m in MILESTONES if m.track == "romance" and romance < m.threshold), None)

    unlocked_actions: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    for m in reached:
        for act in m.unlocks:
            if act["id"] not in seen_ids:
                seen_ids.add(act["id"])
                unlocked_actions.append({**act, "milestone_badge": m.badge_ru})

    return {
        "friendship_tier": riv_tier.badge_ru if riv_tier else fr_tier.badge_ru,
        "romance_tier": ro_tier.badge_ru if ro_tier else None,
        "next_friendship": {"title": next_fr.badge_ru, "target": next_fr.threshold} if next_fr else None,
        "next_romance": {"title": next_ro.badge_ru, "target": next_ro.threshold} if next_ro else None,
        "reached_keys": [m.key for m in reached],
        "unlocked_actions": unlocked_actions,
    }


async def sync_milestones(
    conn,
    branch_id: UUID,
    actor_sim_id: str,
    sim_id: str,
    friendship: float,
    romance: float,
) -> dict[str, Any]:
    """Persist newly crossed milestones and return them for UI celebration banners."""
    status = evaluate_milestones(friendship, romance)
    cursor = await conn.execute(
        """SELECT milestone_key FROM townwhisper_milestones
           WHERE branch_id = %s AND actor_sim_id = %s AND sim_id = %s""",
        (branch_id, actor_sim_id, sim_id),
    )
    existing = {row[0] for row in await cursor.fetchall()}
    newly_unlocked: list[dict[str, str]] = []

    for m in MILESTONES:
        if m.key in status["reached_keys"] and m.key not in existing:
            await conn.execute(
                """INSERT INTO townwhisper_milestones (branch_id, actor_sim_id, sim_id, milestone_key)
                   VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING""",
                (branch_id, actor_sim_id, sim_id, m.key),
            )
            if m.key != "acquaintance":
                newly_unlocked.append(
                    {
                        "key": m.key,
                        "title_ru": m.title_ru,
                        "badge_ru": m.badge_ru,
                        "track": m.track,
                        "unlocked_count": str(len(m.unlocks)),
                    }
                )

    status["newly_unlocked"] = newly_unlocked
    return status
