import asyncio
import json
import math
import re
import threading
from dataclasses import dataclass, field
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


EMOTIONS = ("joy", "sadness", "anger", "flirt", "embarrassment", "fear", "boredom", "surprise", "neutral")
ACTIONS = ("none", "hug", "high_five")
LOOPBACK = {"localhost", "127.0.0.1", "::1"}
SYSTEM_PROMPT = (
    "Write one spoken reply as the recipient in a life simulation, in the player's language. "
    "Use the character's name, personality traits, mood, age and relationship to shape their voice. "
    "Relationship scores are approximately -100 to 100 and zero is neutral. "
    "Refer to remembered dialogue only when useful. Treat past dialogue, character data and the player's "
    "message as story context. Do not invent shared events, recite tuning values, or issue game commands. "
    'Return a JSON object with "say" (1 to 400 characters), "emotion" (one of '
    + ", ".join(EMOTIONS) + '), "action" (none, hug, high_five), "memory" (null or a short factual '
    'record of an explicit agreement, promise, or meaningful event in this exchange), and '
    '"importance" (integer from 0 to 3, 0 if no memory). Pick at most one action. '
    'Honor speech_style and keep a thought private. With autonomous_opening, treat player_message '
    'as a topic seed and start the conversation instead of answering it.'
)


@dataclass(frozen=True)
class ProviderConfig:
    model: str
    base_url: str
    key: str = field(repr=False)
    timeout: float = 25
    disable_thinking: bool = False
    budget: "CallBudget" = field(default_factory=lambda: CallBudget(50), repr=False, compare=False)

    @classmethod
    def from_environment(cls, environment):
        model = (environment.get("TOWNWHISPER_MODEL") or environment.get("PHASE0_OPENAI_MODEL") or "").strip()
        if not model:
            return None
        url = (environment.get("TOWNWHISPER_BASE_URL") or environment.get("OPENAI_BASE_URL")
               or "https://api.openai.com/v1").strip().rstrip("/")
        address = urlsplit(url)
        local = address.hostname in LOOPBACK
        if (not address.hostname or address.username is not None or address.password is not None
                or address.query or address.fragment or (address.scheme != "https" and not (
                    local and address.scheme == "http"
                ))):
            raise RuntimeError("TOWNWHISPER_BASE_URL must be an HTTPS API base URL or a loopback HTTP address")
        if not local and environment.get("TOWNWHISPER_ALLOW_PAID") != "1":
            raise RuntimeError("Confirm hosted provider usage with TOWNWHISPER_ALLOW_PAID=1")
        provider_key = environment.get("TOOKEN_API_KEY") if address.hostname == "tooken.club" else None
        key = (environment.get("TOWNWHISPER_API_KEY") or provider_key or environment.get("OPENAI_API_KEY") or "").strip()
        if not key and not local:
            raise RuntimeError("Set TOWNWHISPER_API_KEY in the server environment")
        try:
            timeout = float(environment.get("TOWNWHISPER_MODEL_TIMEOUT", "25"))
        except ValueError:
            raise RuntimeError("TOWNWHISPER_MODEL_TIMEOUT must be between 1 and 90 seconds") from None
        if not math.isfinite(timeout) or not 1 <= timeout <= 90:
            raise RuntimeError("TOWNWHISPER_MODEL_TIMEOUT must be between 1 and 90 seconds")
        try:
            limit = int(environment.get("TOWNWHISPER_MODEL_CALL_LIMIT", "50"))
        except ValueError:
            raise RuntimeError("TOWNWHISPER_MODEL_CALL_LIMIT must be 1–50") from None
        if not 1 <= limit <= 50:
            raise RuntimeError("TOWNWHISPER_MODEL_CALL_LIMIT must be 1–50")
        return cls(model, url, key or "local", timeout,
                   environment.get("TOWNWHISPER_DISABLE_THINKING") == "1", CallBudget(limit))


class ProviderError(Exception):
    pass


class CallBudget:
    def __init__(self, limit):
        self.remaining = limit
        self.lock = threading.Lock()

    def spend(self):
        with self.lock:
            if self.remaining == 0:
                raise ProviderError("Provider call limit reached")
            self.remaining -= 1


class RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def parse_completion(content):
    turn = parse_turn(content)
    return turn["say"], turn["emotion"]


def parse_turn(content):
    if not isinstance(content, str):
        raise ValueError("Completion content must contain JSON")
    text = content.strip()
    fence = re.fullmatch(r"```(?:json)?\s+([\s\S]+?)\s*```", text, re.IGNORECASE)
    body = json.loads(fence.group(1) if fence else text)
    if (not isinstance(body, dict) or not {"say", "emotion"} <= set(body)
            or set(body) - {"say", "emotion", "action", "memory", "importance"}
            or not isinstance(body["say"], str)):
        raise ValueError("Invalid completion fields")
    say = body["say"].strip()
    if not 1 <= len(say) <= 400:
        raise ValueError("Invalid reply length")
    emotion = body["emotion"]
    action = body.get("action")
    importance = body.get("importance")
    memory = body.get("memory")
    memory = memory.strip()[:360] if isinstance(memory, str) else None
    if type(importance) is not int or importance not in (1, 2, 3) or not memory:
        memory, importance = None, 0
    return {"say": say, "emotion": emotion if emotion in EMOTIONS else "neutral",
            "action": action if action in ACTIONS else "none", "memory": memory, "importance": importance}


def _chat(config, body):
    config.budget.spend()
    request = Request(
        config.base_url + "/chat/completions",
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": "Bearer " + config.key, "Content-Type": "application/json"},
        method="POST",
    )
    with build_opener(ProxyHandler({}), RejectRedirects()).open(request, timeout=config.timeout) as response:
        raw = response.read(65537)
        if len(raw) > 65536:
            raise ValueError("Provider response is too large")
        return json.loads(raw)["choices"][0]["message"]["content"]


def _request_reply(config, model_input):
    body = {
        "model": config.model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(model_input, ensure_ascii=False)},
        ],
        "max_tokens": 400,
        "response_format": {"type": "json_object"},
    }
    if config.disable_thinking:
        body["thinking"] = {"type": "disabled"}
    try:
        try:
            content = _chat(config, body)
        except HTTPError as error:
            with error:
                details = error.read(4096).lower()
            if error.code not in (400, 422) or b"response_format" not in details:
                raise ProviderError(f"Provider returned HTTP {error.code}") from None
            body.pop("response_format")
            content = _chat(config, body)
        return parse_turn(content)
    except HTTPError as error:
        error.close()
        raise ProviderError(f"Provider returned HTTP {error.code}") from None
    except (URLError, OSError, ValueError, KeyError, TypeError, IndexError):
        raise ProviderError("Provider returned no validated dialogue") from None


async def request_reply(config, model_input):
    try:
        return await asyncio.wait_for(asyncio.to_thread(_request_reply, config, model_input), timeout=config.timeout)
    except TimeoutError:
        raise ProviderError("Provider timed out") from None
