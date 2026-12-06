import json
import os
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


MAX_PROMPT_LENGTH = 500
HTTP_TIMEOUT_SECONDS = 95


def api_port():
    raw = os.environ.get("TOWNWHISPER_API_PORT", "8765").strip()
    if raw.isascii() and raw.isdecimal():
        val = int(raw)
        if 1 <= val <= 65535:
            return val
    return 8765


def normalize_prompt(value):
    prompt = value.strip()
    if not 1 <= len(prompt) <= MAX_PROMPT_LENGTH:
        raise ValueError("Dialogue text must contain 1–500 characters")
    return prompt


class RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request_json(method, path, payload=None, token="", port=None, timeout=HTTP_TIMEOUT_SECONDS, max_response=24576, extra_headers=None):
    target_port = api_port() if port is None else port
    endpoint = "http://127.0.0.1:{}{}".format(target_port, path)
    headers = {}
    if token:
        headers["Authorization"] = "Bearer " + token
    if extra_headers:
        headers.update(extra_headers)
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = Request(endpoint, data=data, headers=headers, method=method)
    with build_opener(ProxyHandler({}), RejectRedirects()).open(request, timeout=timeout) as response:
        body = response.read(max_response + 1)
    if len(body) > max_response:
        raise ValueError("Response too large")
    return json.loads(body)


def get_json(path, token, port=None, timeout=10, max_response=24576, extra_headers=None):
    return request_json("GET", path, None, token, port=port, timeout=timeout, max_response=max_response, extra_headers=extra_headers)


def post_json(path, payload, token, port=8765, max_response=8192):
    return request_json("POST", path, payload, token, port=port, timeout=HTTP_TIMEOUT_SECONDS, max_response=max_response)


def get_health():
    request = Request("http://127.0.0.1:8765/health")
    with build_opener(ProxyHandler({}), RejectRedirects()).open(request, timeout=3) as response:
        result = json.loads(response.read(1024))
    if not isinstance(result, dict) or result.get("status") != "ok":
        raise ValueError("Invalid health response")
    return result


def exchange(payload, token, port=8765):
    return validate_reply(post_json("/v1/dialogue/turn", payload, token, port), payload)


def exchange_scene(turns, token, port=8765):
    data = post_json("/v1/dialogue/scene", {"turns": turns}, token, port, max_response=24576)
    if not isinstance(data, dict) or set(data) != {"replies"}:
        raise ValueError("Invalid scene response")
    replies = data["replies"]
    if not isinstance(replies, list) or len(replies) != len(turns):
        raise ValueError("Invalid scene reply count")
    return [validate_reply(reply, turn) for reply, turn in zip(replies, turns)]


def validate_reply(data, payload):
    if (
        not isinstance(data, dict)
        or set(data) - {"emotion", "action", "memory", "importance", "friendship_delta", "romance_delta", "plan",
                        "thought", "emotion_intensity", "mood_reason_hint", "world_command"}
        != {"schema_version", "operation_id", "source", "reply"}
        or data["operation_id"] != payload["operation_id"]
        or data["schema_version"] != 1
        or data["source"] not in ("fixture", "model", "age_policy", "meeting")
        or not isinstance(data["reply"], str)
        or not 1 <= len(data["reply"].strip()) <= 400
        or data.get("action", "none") not in ("none", "hug", "high_five")
        or any(type(data.get(field, 0)) is not int or not -5 <= data.get(field, 0) <= 5
               for field in ("friendship_delta", "romance_delta"))
    ):
        raise ValueError("Invalid dialogue response")
    return data


def exchange_memory(payload, token):
    data = post_json("/v1/memory", payload, token)
    if not isinstance(data, dict) or not isinstance(data.get("turns"), list) or len(data["turns"]) > 6:
        raise ValueError("Invalid memory response")
    for turn in data["turns"]:
        if not isinstance(turn, dict) or not all(isinstance(turn.get(key), str) for key in ("player_message", "recipient_reply")):
            raise ValueError("Invalid remembered dialogue")
    return data["turns"]
