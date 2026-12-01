import json
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


MAX_PROMPT_LENGTH = 500
HTTP_TIMEOUT_SECONDS = 95


def normalize_prompt(value):
    prompt = value.strip()
    if not 1 <= len(prompt) <= MAX_PROMPT_LENGTH:
        raise ValueError("Dialogue text must contain 1–500 characters")
    return prompt


class RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def post_json(path, payload, token, port=8765):
    endpoint = "http://127.0.0.1:{}{}".format(port, path)
    request = Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + token},
        method="POST",
    )
    with build_opener(ProxyHandler({}), RejectRedirects()).open(request, timeout=HTTP_TIMEOUT_SECONDS) as response:
        body = response.read(8193)
    if len(body) > 8192:
        raise ValueError("Response too large")

    return json.loads(body)


def exchange(payload, token, port=8765):
    data = post_json("/v1/probe/turn", payload, token, port)
    if (
        not isinstance(data, dict)
        or set(data) - {"emotion", "action", "memory", "importance"} != {"schema_version", "operation_id", "source", "reply"}
        or data["operation_id"] != payload["operation_id"]
        or data["schema_version"] != 1
        or data["source"] not in ("fixture", "model")
        or not isinstance(data["reply"], str)
        or not 1 <= len(data["reply"].strip()) <= 400
        or data.get("action", "none") not in ("none", "hug", "high_five")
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
