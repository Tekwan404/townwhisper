import asyncio
import logging
import os
import secrets
import sys
from typing import Literal
from uuid import UUID

import psycopg
import uvicorn
from fastapi import FastAPI, Header, HTTPException
from openai import APIError, AsyncOpenAI
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, ValidationError


DSN = os.environ["PHASE0_DSN"]
TOKEN = os.environ["PHASE0_TOKEN"]
MODEL = os.environ.get("PHASE0_OPENAI_MODEL")
if len(TOKEN) != 64 or any(ch not in "0123456789abcdef" for ch in TOKEN):
    raise RuntimeError("PHASE0_TOKEN must contain 64 lowercase hexadecimal characters")
if MODEL and not os.environ.get("OPENAI_API_KEY"):
    raise RuntimeError("Set OPENAI_API_KEY to enable the model probe")

app = FastAPI(title="Dialogue feasibility probe", docs_url=None, redoc_url=None)
logger = logging.getLogger("uvicorn.error")


class TurnRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    schema_version: Literal[1]
    operation_id: UUID
    sim_id: str = Field(pattern=r"^[0-9]{1,20}$")
    prompt: str = Field(min_length=1, max_length=240)


class ModelReply(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    reply: str = Field(min_length=1, max_length=400)


class TurnResponse(ModelReply):
    schema_version: Literal[1] = 1
    operation_id: UUID
    source: Literal["fixture", "model"]


async def generate(request: TurnRequest) -> TurnResponse:
    if not MODEL:
        return TurnResponse(
            operation_id=request.operation_id,
            source="fixture",
            reply="Local test reply. Dialogue persistence is active.",
        )

    try:
        async with AsyncOpenAI(timeout=5, max_retries=0) as client:
            result = await client.responses.parse(
                model=MODEL,
                instructions="Reply as a fictional life-simulation character. Output only a short in-character reply.",
                input=request.prompt,
                text_format=ModelReply,
                store=False,
                max_output_tokens=300,
            )
        if result.output_parsed is None:
            raise HTTPException(status_code=502, detail="No validated dialogue")
        return TurnResponse(
            operation_id=request.operation_id,
            source="model",
            reply=result.output_parsed.reply,
        )
    except (APIError, ValidationError, ValueError):
        raise HTTPException(status_code=502, detail="Dialogue provider failed") from None


@app.post("/v1/probe/turn", response_model=TurnResponse)
async def create_turn(
    request: TurnRequest, authorization: str = Header(default="")
) -> TurnResponse:
    if not secrets.compare_digest(authorization.encode(), ("Bearer " + TOKEN).encode()):
        raise HTTPException(status_code=401, detail="Authentication required")

    payload = request.model_dump(mode="json")
    try:
        async with await psycopg.AsyncConnection.connect(DSN, connect_timeout=3) as conn:
            await conn.execute("SET LOCAL lock_timeout = '6s'")
            await conn.execute("SELECT pg_advisory_xact_lock(%s)", (
                int.from_bytes(request.operation_id.bytes[:8], "big", signed=True),
            ))
            cursor = await conn.execute(
                "SELECT request, response FROM phase0_turn WHERE operation_id = %s",
                (request.operation_id,),
            )
            row = await cursor.fetchone()
            if row is not None:
                if row[0] != payload:
                    raise HTTPException(status_code=409, detail="Operation ID already used")
                return TurnResponse.model_validate(row[1])

            response = await generate(request)
            await conn.execute(
                "INSERT INTO phase0_turn (operation_id, request, response) VALUES (%s, %s, %s)",
                (request.operation_id, Jsonb(payload), Jsonb(response.model_dump(mode="json"))),
            )
        return response
    except psycopg.Error as error:
        logger.warning("Dialogue storage failed (%s, SQLSTATE %s)", type(error).__name__, error.sqlstate)
        raise HTTPException(status_code=503, detail="Dialogue storage unavailable") from None


def run(server, **kwargs):
    # Psycopg async I/O requires a selector loop on Windows.
    loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    asyncio.run(server.serve(**kwargs), loop_factory=loop_factory)


if __name__ == "__main__":
    run(uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=8765)))
