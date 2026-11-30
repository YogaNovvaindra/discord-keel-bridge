#!/usr/bin/env python3
import json
import os
import re

import requests
from flask import Flask, jsonify, request
from gevent.pywsgi import WSGIServer

app = Flask(__name__)

_COLOR_ERROR = 0xE74C3C
_COLOR_DELETE = 0x95A5A6
_COLOR_PREPARING = 0xE67E22
_COLOR_SUCCESS = 0x2ECC71
_COLOR_DEFAULT = 0x3447003  # Discord blurple

# Matches the "deployment <ns>/<name> <tag> (sha256:<old>)-><tag> (sha256:<new>) (<image>)"
# portion of Keel messages, ignoring whatever action prefix comes before it.
_UPDATE_RE = re.compile(
    r"(?P<kind>deployments?|daemonsets?|statefulsets?|replicasets?|jobs?|pods?|services?|ingresses?)\s+"
    r"(?P<target>[\w./-]+)\s+"
    r"(?P<old_tag>\S+)\s*"
    r"\(sha256:(?P<old_digest>[0-9a-f]+)\)\s*->\s*"
    r"(?P<new_tag>\S+)\s*"
    r"\(sha256:(?P<new_digest>[0-9a-f]+)\)"
    r"(?:\s*\((?P<image>[^)]+)\))?",
    re.IGNORECASE,
)


def _discord_url() -> str:
    return os.environ["DISCORD_BRIDGE_URL"]


def _port() -> int:
    return int(os.environ["DISCORD_BRIDGE_PORT"])


def _truncate(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _phase(text: str) -> tuple[str, int]:
    """Pick an icon and colour for the notification phase."""
    lowered = text.lower()
    if any(word in lowered for word in ("fail", "error", "unable", "forbidden")):
        return "⚠️", _COLOR_ERROR
    if "delet" in lowered:
        return "\U0001f5d1️", _COLOR_DELETE
    if "prepar" in lowered:
        return "\U0001f504", _COLOR_PREPARING
    if "success" in lowered or "updated" in lowered:
        return "✅", _COLOR_SUCCESS
    return "\U0001f4e6", _COLOR_DEFAULT


def _build_embed(payload: dict) -> dict:
    name = (payload.get("name") or "").strip()
    message = (payload.get("message") or "").strip()
    timestamp = payload.get("createdAt") or payload.get("timestamp")

    icon, color = _phase(f"{name} {message}")
    title = (name[:1].upper() + name[1:]) if name else "Keel notification"
    embed: dict = {"title": f"{icon} {_truncate(title, 250)}", "color": color}
    if timestamp:
        embed["timestamp"] = timestamp

    match = _UPDATE_RE.search(message)
    if match:
        kind = match.group("kind").lower().rstrip("s")
        target = match.group("target")
        action = message[: match.start()].strip(" :") or name or "Updated"
        embed["description"] = f"{action} {kind} **{target}**"

        fields = []
        if match.group("image"):
            fields.append(
                {"name": "Image", "value": f"`{match.group('image')}`", "inline": False}
            )
        old_digest = match.group("old_digest")[:12]
        new_digest = match.group("new_digest")[:12]
        if old_digest != new_digest:
            fields.append(
                {"name": "Digest", "value": f"`{old_digest}` → `{new_digest}`", "inline": False}
            )
        if fields:
            embed["fields"] = fields

        if "/" in target:
            embed["footer"] = {"text": f"Keel · {target.split('/')[0]}"}
    else:
        embed["description"] = _truncate(message or title, 4096)

    return embed


@app.route("/v1/incoming", methods=["POST"])
def incoming():
    embed = _build_embed(request.json or {})
    result = requests.post(
        _discord_url(),
        data=json.dumps({"embeds": [embed]}),
        headers={"Content-Type": "application/json"},
    )
    try:
        result.raise_for_status()
    except requests.exceptions.HTTPError as err:
        print(err)
        resp = jsonify(success=False)
        resp.status_code = result.status_code
    else:
        print(f"Payload delivered successfully, code {result.status_code}.")
        resp = jsonify(success=True)
        resp.status_code = 200
    return resp


if __name__ == "__main__":
    http_server = WSGIServer(("0.0.0.0", _port()), app)
    print(f"Bridge listening on port: {_port()}")
    http_server.serve_forever()
