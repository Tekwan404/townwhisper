import json
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


MAX_PROMPT_LENGTH = 240


def normalize_prompt(value):
    prompt = value.strip()
    if not 1 <= len(prompt) <= MAX_PROMPT_LENGTH:
        raise ValueError("Dialogue text must contain 1–240 characters")
    return prompt


class RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def exchange(payload, token, port=8765):
    endpoint = "http://127.0.0.1:{}/v1/probe/turn".format(port)
    request = Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + token},
        method="POST",
    )
    with build_opener(ProxyHandler({}), RejectRedirects()).open(request, timeout=9) as response:
        body = response.read(8193)
    if len(body) > 8192:
        raise ValueError("Response too large")

    data = json.loads(body)
    if (
        not isinstance(data, dict)
        or set(data) != {"schema_version", "operation_id", "source", "reply"}
        or data["operation_id"] != payload["operation_id"]
        or data["schema_version"] != 1
        or data["source"] not in ("fixture", "model")
        or not isinstance(data["reply"], str)
        or not 1 <= len(data["reply"].strip()) <= 400
    ):
        raise ValueError("Invalid dialogue response")
    return data
