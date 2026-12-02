from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from townwhisper_provider import safe_text


class StoryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    branch_id: UUID
    sim_id: str = Field(pattern=r"^[0-9]{1,20}$")


class StoryNotes(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    speech_traits: str = Field(max_length=240)
    background: str = Field(max_length=800)
    world_notes: str = Field(max_length=1000)

    @field_validator("speech_traits", "background", "world_notes")
    @classmethod
    def validate_story_text(cls, value):
        if not safe_text(value):
            raise ValueError("Invalid story text")
        return value


class StoryUpdate(StoryRequest):
    mode: Literal["read", "write"]
    notes: StoryNotes | None = None


async def load_story(conn, branch, sim_id):
    result = await conn.execute(
        """SELECT COALESCE(max(speech_traits), ''), COALESCE(max(background), ''),
                  COALESCE(max(world_notes), '')
           FROM townwhisper_story_notes WHERE branch_id = %s AND subject IN (%s, 'world')""",
        (branch, sim_id),
    )
    traits, background, world = await result.fetchone()
    return StoryNotes(speech_traits=traits, background=background, world_notes=world)


async def save_story(conn, request):
    notes = request.notes
    await conn.execute(
        """INSERT INTO townwhisper_story_notes (branch_id, subject, speech_traits, background, world_notes)
           VALUES (%s, 'world', '', '', %s), (%s, %s, %s, %s, '')
           ON CONFLICT (branch_id, subject) DO UPDATE SET speech_traits = EXCLUDED.speech_traits,
               background = EXCLUDED.background, world_notes = EXCLUDED.world_notes""",
        (request.branch_id, notes.world_notes, request.branch_id, request.sim_id, notes.speech_traits, notes.background),
    )
