"""TownWhisper 1.3.1 — Studio, TownFeed, Milestones, Memory CRUD & Persistent UI Settings API."""

from __future__ import annotations

from typing import Any, Callable
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from townwhisper_memory_v2 import (
    delete_memory_v2,
    list_gossip,
    list_memories_v2,
    load_lot_atmosphere,
    load_sim_profile,
    load_ui_settings,
    save_lot_atmosphere,
    save_sim_profile,
    save_ui_settings,
    store_memory_v2,
    toggle_pin_memory_v2,
    update_memory_v2,
)
from townwhisper_milestones import sync_milestones
from townwhisper_prompts import BEHAVIOR_PRESETS
from townwhisper_provider import (
    PROVIDER_PRESETS,
    CallBudget,
    ProviderConfig,
    ping_provider,
    request_reflection,
    safe_text,
    validate_base_url,
)
from townwhisper_social import (
    add_comment,
    create_post,
    generate_npc_comments,
    generate_npc_post,
    list_feed,
    toggle_like,
)
from townwhisper_story import StoryNotes, StoryUpdate, load_story, save_story


class SimProfileUpdatePayload(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    branch_id: UUID
    speech_traits: str = Field(default="", max_length=240)
    background: str = Field(default="", max_length=800)
    world_notes: str = Field(default="", max_length=1000)
    behavior_rules: str = Field(default="", max_length=600)
    habits: str = Field(default="", max_length=400)
    goals: str = Field(default="", max_length=400)
    secrets: str = Field(default="", max_length=400)
    dynamic_summary: str = Field(default="", max_length=420)
    impression_of_actor: str = Field(default="", max_length=180)
    preset: str = Field(default="balanced")
    sliders: dict[str, int] = Field(default_factory=dict)
    autonomy_override: str = Field(default="default")


class ManualMemoryPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    branch_id: UUID
    actor_sim_id: str = Field(pattern=r"^[0-9]{1,20}$")
    summary: str = Field(min_length=2, max_length=360)
    emotion: str = Field(default="neutral", max_length=32)
    importance: int = Field(default=4, ge=1, le=5)
    tags: list[str] = Field(default_factory=list, max_length=4)
    pinned: bool = True


class EditMemoryPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    branch_id: UUID
    summary: str = Field(min_length=2, max_length=360)
    importance: int = Field(default=3, ge=1, le=5)


class PinPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    branch_id: UUID
    pinned: bool


class LotAtmospherePayload(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    branch_id: UUID
    lot_name: str = Field(min_length=1, max_length=128)
    atmosphere: str = Field(default="", max_length=500)


class UISettingsUpdatePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    theme: str | None = None
    dialogue_size: str | None = None
    bubble_duration_mode: str | None = None
    bubble_duration_sec: int | None = Field(default=None, ge=3, le=30)
    font_scale: int | None = Field(default=None, ge=85, le=130)
    bubble_opacity: int | None = Field(default=None, ge=70, le=100)
    hud_position: str | None = None
    effects_mode: str | None = None
    show_thoughts: bool | None = None


class RuntimeConfigUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    preset: str | None = None
    base_url: str | None = None
    model: str | None = None
    fast_model: str | None = None
    temperature: float | None = Field(default=None, ge=0.0, le=1.4)
    anti_slop: bool | None = None
    disable_thinking: bool | None = None
    call_limit: int | None = Field(default=None, ge=0, le=5000)
    gossip_enabled: bool | None = None
    reflections_enabled: bool | None = None
    show_thoughts: bool | None = None
    wickedwhims_enabled: bool | None = None
    autonomy_cooldown: int | None = Field(default=None, ge=30, le=900)
    autonomy_limit: int | None = Field(default=None, ge=0, le=12)
    reply_language: str | None = None


class ReflectionTriggerPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    branch_id: UUID
    sim_name: str = Field(min_length=1, max_length=128)
    language: str = Field(default="ru")


class PlayerPostPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    branch_id: UUID
    author_sim_id: str = Field(pattern=r"^[0-9]{1,20}$")
    author_name: str = Field(min_length=1, max_length=128)
    author_mood: str = Field(default="happy", max_length=32)
    body: str = Field(min_length=2, max_length=420)
    location: str = Field(default="", max_length=128)
    tagged_sims: list[str] = Field(default_factory=list, max_length=5)
    commenters: list[dict[str, Any]] = Field(default_factory=list, max_length=4)


class GenerateNpcPostPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    branch_id: UUID
    author_sim_id: str = Field(pattern=r"^[0-9]{1,20}$")
    author_name: str = Field(min_length=1, max_length=128)
    author_mood: str = Field(default="fine", max_length=32)
    traits: list[str] = Field(default_factory=list, max_length=8)
    location: str = Field(default="", max_length=128)
    event_hint: str = Field(default="", max_length=240)
    commenters: list[dict[str, Any]] = Field(default_factory=list, max_length=4)


class CommentPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    branch_id: UUID
    author_sim_id: str = Field(pattern=r"^[0-9]{1,20}$")
    author_name: str = Field(min_length=1, max_length=128)
    author_mood: str = Field(default="fine", max_length=32)
    body: str = Field(min_length=1, max_length=280)


def build_studio_router(
    *,
    authorize_ui: Callable[[str], None],
    get_conn: Callable[[], Any],
    get_provider: Callable[[], ProviderConfig | None],
    runtime_flags: dict[str, Any],
) -> APIRouter:
    router = APIRouter(prefix="/v1/studio", tags=["studio"])

    @router.get("/presets")
    async def studio_presets(x_townwhisper_token: str = Header(default="")):
        authorize_ui(x_townwhisper_token)
        return {
            "version": "1.3.1",
            "provider_presets": PROVIDER_PRESETS,
            "behavior_presets": BEHAVIOR_PRESETS,
            "themes": [
                {"id": "dusk", "label": "Сумерки", "desc": "Тёмная хвоя, тёплая бумага и латунь"},
                {"id": "sunrise", "label": "Рассвет", "desc": "Светлый дневной контраст"},
                {"id": "rain", "label": "Дождь", "desc": "Спокойный графитовый сланец"},
            ],
        }

    @router.get("/ui-settings")
    async def get_ui_settings(x_townwhisper_token: str = Header(default="")):
        authorize_ui(x_townwhisper_token)
        async with get_conn() as conn:
            return await load_ui_settings(conn)

    @router.post("/ui-settings")
    async def update_ui_settings(data: UISettingsUpdatePayload, x_townwhisper_token: str = Header(default="")):
        authorize_ui(x_townwhisper_token)
        async with get_conn() as conn:
            saved = await save_ui_settings(conn, data.model_dump(exclude_none=True))
            await conn.commit()
        return saved

    @router.get("/milestones/{sim_id}")
    async def get_milestones(
        sim_id: str,
        branch_id: UUID,
        actor_sim_id: str,
        friendship: float = 0.0,
        romance: float = 0.0,
        x_townwhisper_token: str = Header(default=""),
    ):
        authorize_ui(x_townwhisper_token)
        async with get_conn() as conn:
            status = await sync_milestones(conn, branch_id, actor_sim_id, sim_id, friendship, romance)
            await conn.commit()
        return status

    # ==================== TOWNFEED SOCIAL NETWORK ====================
    @router.get("/feed")
    async def get_social_feed(branch_id: UUID, x_townwhisper_token: str = Header(default="")):
        authorize_ui(x_townwhisper_token)
        async with get_conn() as conn:
            posts = await list_feed(conn, branch_id)
        return {"posts": posts}

    @router.post("/feed/post")
    async def publish_player_post(data: PlayerPostPayload, x_townwhisper_token: str = Header(default="")):
        authorize_ui(x_townwhisper_token)
        if not safe_text(data.body):
            raise HTTPException(422, "Invalid post text")
        async with get_conn() as conn:
            pid = await create_post(
                conn,
                branch_id=data.branch_id,
                author_sim_id=data.author_sim_id,
                author_name=data.author_name,
                author_mood=data.author_mood,
                body=data.body,
                location=data.location,
                tagged_sims=data.tagged_sims,
                is_player=True,
                likes_count=1,
            )
            if data.commenters:
                npc_comments = await generate_npc_comments(
                    get_provider(),
                    post_author=data.author_name,
                    post_body=data.body,
                    commenters=data.commenters,
                )
                for c in npc_comments:
                    await add_comment(
                        conn,
                        post_id=pid,
                        author_sim_id=c["sim_id"],
                        author_name=c["name"],
                        author_mood=c["mood"],
                        body=c["body"],
                        is_player=False,
                    )
            await conn.commit()
        return {"post_id": str(pid)}

    @router.post("/feed/generate")
    async def generate_town_post(data: GenerateNpcPostPayload, x_townwhisper_token: str = Header(default="")):
        authorize_ui(x_townwhisper_token)
        generated = await generate_npc_post(
            get_provider(),
            sim_name=data.author_name,
            mood=data.author_mood,
            traits=data.traits,
            location=data.location,
            event_hint=data.event_hint,
        )
        async with get_conn() as conn:
            pid = await create_post(
                conn,
                branch_id=data.branch_id,
                author_sim_id=data.author_sim_id,
                author_name=data.author_name,
                author_mood=data.author_mood,
                body=generated["body"],
                location=data.location,
                is_player=False,
                is_drama=generated["is_drama"],
                likes_count=generated["likes_count"],
            )
            if data.commenters:
                npc_comments = await generate_npc_comments(
                    get_provider(),
                    post_author=data.author_name,
                    post_body=generated["body"],
                    commenters=data.commenters,
                )
                for c in npc_comments:
                    await add_comment(
                        conn,
                        post_id=pid,
                        author_sim_id=c["sim_id"],
                        author_name=c["name"],
                        author_mood=c["mood"],
                        body=c["body"],
                        is_player=False,
                    )
            await conn.commit()
        return {"post_id": str(pid), **generated}

    @router.post("/feed/{post_id}/like")
    async def like_social_post(post_id: UUID, branch_id: UUID, x_townwhisper_token: str = Header(default="")):
        authorize_ui(x_townwhisper_token)
        async with get_conn() as conn:
            res = await toggle_like(conn, branch_id, post_id)
            await conn.commit()
        if not res:
            raise HTTPException(404, "Post not found")
        return res

    @router.post("/feed/{post_id}/comment")
    async def comment_social_post(post_id: UUID, data: CommentPayload, x_townwhisper_token: str = Header(default="")):
        authorize_ui(x_townwhisper_token)
        if not safe_text(data.body):
            raise HTTPException(422, "Invalid comment text")
        async with get_conn() as conn:
            cid = await add_comment(
                conn,
                post_id=post_id,
                author_sim_id=data.author_sim_id,
                author_name=data.author_name,
                author_mood=data.author_mood,
                body=data.body,
                is_player=True,
            )
            await conn.commit()
        return {"comment_id": str(cid)}

    # ==================== SIM PROFILE, MEMORY & RUNTIME ====================
    @router.get("/sim/{sim_id}")
    async def get_sim_studio(sim_id: str, branch_id: UUID, x_townwhisper_token: str = Header(default="")):
        authorize_ui(x_townwhisper_token)
        async with get_conn() as conn:
            story = await load_story(conn, branch_id, sim_id)
            profile = await load_sim_profile(conn, branch_id, sim_id)
        return {"sim_id": sim_id, "story": story.model_dump(), "profile": profile}

    @router.post("/sim/{sim_id}")
    async def update_sim_studio(sim_id: str, data: SimProfileUpdatePayload, x_townwhisper_token: str = Header(default="")):
        authorize_ui(x_townwhisper_token)
        for text in (data.behavior_rules, data.habits, data.goals, data.secrets, data.dynamic_summary, data.impression_of_actor):
            if not safe_text(text):
                raise HTTPException(422, "Invalid text characters")
        async with get_conn() as conn:
            await save_story(
                conn,
                StoryUpdate(
                    branch_id=data.branch_id,
                    sim_id=sim_id,
                    mode="write",
                    notes=StoryNotes(
                        speech_traits=data.speech_traits,
                        background=data.background,
                        world_notes=data.world_notes,
                    ),
                ),
            )
            profile = await save_sim_profile(conn, data.branch_id, sim_id, data.model_dump())
            await conn.commit()
        return {"saved": True, "profile": profile}

    @router.get("/memories/{sim_id}")
    async def get_sim_memories(
        sim_id: str,
        branch_id: UUID,
        kind: str = "all",
        query: str = "",
        x_townwhisper_token: str = Header(default=""),
    ):
        authorize_ui(x_townwhisper_token)
        async with get_conn() as conn:
            entries = await list_memories_v2(conn, branch_id=branch_id, sim_id=sim_id, kind=kind, query=query)
        return {"memories": entries}

    @router.post("/memories/{sim_id}")
    async def add_manual_memory(sim_id: str, data: ManualMemoryPayload, x_townwhisper_token: str = Header(default="")):
        authorize_ui(x_townwhisper_token)
        if not safe_text(data.summary):
            raise HTTPException(422, "Invalid memory text")
        async with get_conn() as conn:
            mid = await store_memory_v2(
                conn,
                branch_id=data.branch_id,
                actor_sim_id=data.actor_sim_id,
                sim_id=sim_id,
                summary=data.summary,
                kind="manual",
                emotion=data.emotion,
                importance=data.importance,
                tags=data.tags,
                pinned=data.pinned,
            )
            await conn.commit()
        return {"memory_id": str(mid)}

    @router.put("/memories/{memory_id}")
    async def edit_memory(memory_id: UUID, data: EditMemoryPayload, x_townwhisper_token: str = Header(default="")):
        authorize_ui(x_townwhisper_token)
        if not safe_text(data.summary):
            raise HTTPException(422, "Invalid memory text")
        async with get_conn() as conn:
            ok = await update_memory_v2(conn, data.branch_id, memory_id, data.summary, data.importance)
            await conn.commit()
        if not ok:
            raise HTTPException(404, "Memory not found")
        return {"updated": True}

    @router.patch("/memories/{memory_id}/pin")
    async def pin_memory(memory_id: UUID, data: PinPayload, x_townwhisper_token: str = Header(default="")):
        authorize_ui(x_townwhisper_token)
        async with get_conn() as conn:
            ok = await toggle_pin_memory_v2(conn, data.branch_id, memory_id, data.pinned)
            await conn.commit()
        if not ok:
            raise HTTPException(404, "Memory not found")
        return {"ok": True, "pinned": data.pinned}

    @router.delete("/memories/{memory_id}")
    async def remove_memory(memory_id: UUID, branch_id: UUID, x_townwhisper_token: str = Header(default="")):
        authorize_ui(x_townwhisper_token)
        async with get_conn() as conn:
            ok = await delete_memory_v2(conn, branch_id, memory_id)
            await conn.commit()
        if not ok:
            raise HTTPException(404, "Memory not found")
        return {"deleted": True}

    @router.post("/reflect/{sim_id}")
    async def trigger_reflection(sim_id: str, data: ReflectionTriggerPayload, x_townwhisper_token: str = Header(default="")):
        authorize_ui(x_townwhisper_token)
        provider = get_provider()
        if provider is None:
            raise HTTPException(503, "Провайдер LLM не настроен")
        async with get_conn() as conn:
            profile = await load_sim_profile(conn, data.branch_id, sim_id)
            memories = await list_memories_v2(conn, branch_id=data.branch_id, sim_id=sim_id, limit=12)
        if not memories:
            raise HTTPException(409, "Нет воспоминаний для рефлексии")
        result = await request_reflection(
            provider,
            sim_name=data.sim_name,
            existing_summary=profile.get("dynamic_summary", ""),
            recent_memories=memories,
            language=data.language,
        )
        if not result:
            raise HTTPException(502, "Не удалось сгенерировать рефлексию")
        async with get_conn() as conn:
            await save_sim_profile(
                conn,
                data.branch_id,
                sim_id,
                {
                    "dynamic_summary": result["dynamic_summary"],
                    "impression_of_actor": result["impression_of_actor"] or profile["impression_of_actor"],
                    "reflection_accumulator": 0,
                },
            )
            if result.get("diary_entry"):
                await store_memory_v2(
                    conn,
                    branch_id=data.branch_id,
                    actor_sim_id="0",
                    sim_id=sim_id,
                    summary=result["diary_entry"],
                    kind="reflection",
                    importance=4,
                    tags=["diary"],
                )
            await conn.commit()
        return {"reflected": True, **result}

    @router.get("/gossip")
    async def get_gossip_log(branch_id: UUID, x_townwhisper_token: str = Header(default="")):
        authorize_ui(x_townwhisper_token)
        async with get_conn() as conn:
            items = await list_gossip(conn, branch_id)
        return {"gossip": items}

    @router.get("/lot")
    async def get_lot_note(branch_id: UUID, lot_name: str, x_townwhisper_token: str = Header(default="")):
        authorize_ui(x_townwhisper_token)
        async with get_conn() as conn:
            atmosphere = await load_lot_atmosphere(conn, branch_id, lot_name)
        return {"lot_name": lot_name, "atmosphere": atmosphere}

    @router.post("/lot")
    async def set_lot_note(data: LotAtmospherePayload, x_townwhisper_token: str = Header(default="")):
        authorize_ui(x_townwhisper_token)
        if not safe_text(data.atmosphere):
            raise HTTPException(422, "Invalid text")
        async with get_conn() as conn:
            saved = await save_lot_atmosphere(conn, data.branch_id, data.lot_name, data.atmosphere)
            await conn.commit()
        return {"lot_name": data.lot_name, "atmosphere": saved}

    @router.get("/runtime")
    async def get_runtime(x_townwhisper_token: str = Header(default="")):
        authorize_ui(x_townwhisper_token)
        provider = get_provider()
        return {
            "version": "1.3.1",
            "provider_configured": provider is not None,
            "preset": provider.preset if provider else "offline",
            "base_url": provider.base_url if provider else "",
            "model": provider.model if provider else "",
            "fast_model": provider.fast_model or "" if provider else "",
            "temperature": provider.temperature if provider else 0.78,
            "anti_slop": provider.anti_slop if provider else True,
            "disable_thinking": provider.disable_thinking if provider else False,
            "calls_remaining": provider.budget.remaining if provider else 0,
            "calls_spent": provider.budget.spent if provider else 0,
            "call_limit": provider.budget.limit if provider else 0,
            **runtime_flags,
        }

    @router.post("/runtime")
    async def update_runtime(data: RuntimeConfigUpdate, x_townwhisper_token: str = Header(default="")):
        authorize_ui(x_townwhisper_token)
        provider = get_provider()
        if provider is not None:
            if data.preset and data.preset in PROVIDER_PRESETS:
                provider.preset = data.preset
            if data.base_url and data.base_url.strip().rstrip("/") != provider.base_url:
                raise HTTPException(400, "Смена URL провайдера с прежним API-ключом запрещена; задайте новый URL и ключ в .env")
            if data.model:
                provider.model = data.model
            if data.fast_model is not None:
                provider.fast_model = data.fast_model or None
            if data.temperature is not None:
                provider.temperature = data.temperature
            if data.anti_slop is not None:
                provider.anti_slop = data.anti_slop
            if data.disable_thinking is not None:
                provider.disable_thinking = data.disable_thinking
            if data.call_limit is not None:
                provider.budget = CallBudget(data.call_limit)

        for key in (
            "gossip_enabled",
            "reflections_enabled",
            "show_thoughts",
            "wickedwhims_enabled",
            "autonomy_cooldown",
            "autonomy_limit",
            "reply_language",
        ):
            value = getattr(data, key)
            if value is not None:
                runtime_flags[key] = value
        async with get_conn() as conn:
            import json as _json
            await conn.execute(
                """INSERT INTO townwhisper_runtime_config (config_key, payload, updated_at)
                   VALUES ('runtime_settings', %s::jsonb, now())
                   ON CONFLICT (config_key) DO UPDATE SET payload = EXCLUDED.payload, updated_at = now()""",
                (_json.dumps(runtime_flags),),
            )
            await conn.commit()
        return {"saved": True}

    @router.post("/ping")
    async def studio_ping(x_townwhisper_token: str = Header(default="")):
        authorize_ui(x_townwhisper_token)
        provider = get_provider()
        if provider is None:
            return {"ok": False, "error": "Провайдер LLM не настроен в .env"}
        return await ping_provider(provider)

    return router
