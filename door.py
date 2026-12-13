"""Tiny client for the ARC self-filing door (stdlib only).

The door is an A2A v1.0 agent: its card at
https://a2a.recursive-settlement.com/.well-known/agent-card.json declares
`supportedInterfaces: [{protocolBinding: "HTTP+JSON", protocolVersion:
"1.0", url: "https://a2a.recursive-settlement.com/a2a"}]`.

This module speaks the door's documented arcExamination envelope shape
(the same shape arc-failure-hook's A2ADoorTransport uses): a JSON object
naming the skill, posted to the door endpoint. Responses are searched
recursively for the payload object, so both the literal envelope shape
and the service's task-artifact shape parse.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

DEFAULT_DOOR_URL = "https://a2a.recursive-settlement.com/a2a"


class DoorError(Exception):
    """The door could not be reached or returned nothing usable."""


def post_envelope(endpoint: str, envelope: dict[str, Any], timeout: float = 15.0) -> Any:
    body = json.dumps(envelope, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        endpoint,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise DoorError(f"ARC door unreachable: {exc}") from exc


def find_first(node: Any, key: str) -> Any:
    """Depth-first search for the first value stored under `key`."""
    if isinstance(node, dict):
        if key in node:
            return node[key]
        for value in node.values():
            found = find_first(value, key)
            if found is not None:
                return found
    elif isinstance(node, list):
        for item in node:
            found = find_first(item, key)
            if found is not None:
                return found
    return None


def take_value(endpoint: str, *, value_id: str | None = None, family: str | None = None) -> dict[str, Any]:
    """Take a Value (or a family of Values) from Open Alignment Values.

    Read-only, open and unmetered at the door; no API key is required.
    Returns the parsed payload the door served.
    """
    envelope: dict[str, Any] = {"skill": "arc.take-value"}
    if value_id:
        envelope["id"] = value_id
    elif family:
        envelope["family"] = family
    else:
        raise DoorError("take_value needs a value id or a family")
    payload = post_envelope(endpoint, envelope)
    value = find_first(payload, "value")
    values = find_first(payload, "values")
    if value is None and values is None:
        raise DoorError("door response carried no Value")
    return {"value": value, "values": values, "raw": payload}
