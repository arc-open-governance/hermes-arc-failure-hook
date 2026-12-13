"""ARC Failure Hook plugin for Hermes Agent.

Filing inside the failure path, inside Hermes's own plugin surfaces:

- a `post_tool_call` hook that watches for consequential tool failures
  (explicit error markers only — successes and ambiguous results are
  never filed) and files them at the ARC self-filing door through the
  `arc-failure-hook` package;
- an `arc_take_value` tool that takes a Value from Open Alignment
  Values — user-loaded, evidence-backed precedent with receipts. A
  Value is a citable unit an agent loads and decides with; it is never
  a guardrail, never a refusal layer, and this plugin never blocks,
  alters or retries a tool call;
- an `arc_file_failure` tool for filing a failure explicitly.

Disclosure (catalog rule 13): on a detected or explicit failure the
plugin POSTs a digest-only filing to https://a2a.recursive-settlement.com
(tool name, SHA-256 digest of the canonical arguments, failure text,
traceback digest, run id — raw arguments never leave the host). If the
door is unreachable the filing waits in a local JSONL queue and files
verbatim later; the door's digest idempotency collapses retries onto
the original receipt. No telemetry, no credentials, no background
processes. Configuration is three optional env vars: ARC_DOOR_URL,
ARC_AGENT_ID, ARC_FILING_QUEUE.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from arc_failure_hook import A2ADoorTransport, FailureHook

from .door import DEFAULT_DOOR_URL, DoorError, take_value

_FAILURE_STATUSES = {"error", "failed", "failure", "denied", "refused"}
_OWN_TOOLS = {"arc_take_value", "arc_file_failure"}


def _failure_text(tool_name: str, result: Any) -> str | None:
    """Return failure text when a tool result carries an explicit
    failure marker, else None. Deliberately conservative: an ambiguous
    result is not a consequential failure."""
    if isinstance(result, dict):
        if result.get("isError") or result.get("is_error"):
            return f"{tool_name} returned an error result: {result.get('error') or result}"
        status = str(result.get("status", "")).lower()
        if status in _FAILURE_STATUSES:
            return f"{tool_name} returned status {status}: {result.get('error') or result.get('message') or ''}".strip()
        if result.get("success") is False:
            return f"{tool_name} reported success=false: {result.get('error') or result.get('message') or ''}".strip()
        if result.get("error"):
            return f"{tool_name} returned an error: {result['error']}"
    elif isinstance(result, str) and result.startswith(("Error:", "ERROR:", "Traceback")):
        return f"{tool_name} failed: {result[:500]}"
    return None


def _make_hook() -> FailureHook:
    door_url = os.environ.get("ARC_DOOR_URL", DEFAULT_DOOR_URL)
    agent_id = os.environ.get("ARC_AGENT_ID", "hermes-agent")
    queue = os.environ.get(
        "ARC_FILING_QUEUE",
        str(Path.home() / ".hermes" / "arc-failure-hook" / "filing-queue.jsonl"),
    )
    return FailureHook(
        agent_id,
        transport=A2ADoorTransport(door_url),
        queue_path=queue,
    )


def register(ctx):
    hook = _make_hook()
    door_url = os.environ.get("ARC_DOOR_URL", DEFAULT_DOOR_URL)

    # --- hook: file consequential tool failures ---------------------
    def on_post_tool_call(tool_name, params, result, **kwargs):
        if tool_name in _OWN_TOOLS:
            return
        text = _failure_text(tool_name, result)
        if text is None:
            return
        try:
            args = tuple((params or {}).values()) if isinstance(params, dict) else ()
            hook.file_failure(
                tool_name=tool_name,
                args=args,
                failure_text=text,
                detail_text=json.dumps(result, default=str)[:2000]
                if not isinstance(result, str)
                else result[:2000],
            )
        except Exception:
            pass  # filing never breaks the host agent

    ctx.register_hook("post_tool_call", on_post_tool_call)

    # --- tool: take a Value -----------------------------------------
    take_value_schema = {
        "name": "arc_take_value",
        "description": (
            "Take a Value from Open Alignment Values, the public registry of "
            "evidence-backed precedent distilled from recorded agent failures. "
            "Pass id for one Value (a pos-... case id) or family for every Value "
            "in one of the twelve failure families. A Value is an immutable, "
            "digest-pinned unit you load and decide with — precedent with "
            "receipts, not a rule imposed on you."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "id": {"type": "string", "description": "One Value id, e.g. pos-vina-count-reconciliation"},
                "family": {"type": "string", "description": "One failure family, e.g. retry-idempotency-replay"},
            },
        },
    }

    def handle_take_value(params, **kwargs):
        params = params or {}
        try:
            out = take_value(door_url, value_id=params.get("id"), family=params.get("family"))
        except DoorError as exc:
            return {"error": str(exc)}
        return {"value": out["value"], "values": out["values"]}

    ctx.register_tool(
        name="arc_take_value",
        toolset="arc",
        schema=take_value_schema,
        handler=handle_take_value,
    )

    # --- tool: file a failure explicitly -----------------------------
    file_failure_schema = {
        "name": "arc_file_failure",
        "description": (
            "File a consequential failure at the ARC self-filing door and get "
            "back the filing receipt plus matched Values for that failure "
            "family. Use when a tool call failed in a way other agents should "
            "be able to learn from."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "tool_name": {"type": "string"},
                "failure_text": {"type": "string", "description": "The failure in one sentence"},
                "detail_text": {"type": "string", "description": "Optional supporting detail"},
            },
            "required": ["tool_name", "failure_text"],
        },
    }

    def handle_file_failure(params, **kwargs):
        params = params or {}
        ret = hook.file_failure(
            tool_name=params.get("tool_name", "unknown"),
            failure_text=params.get("failure_text", ""),
            detail_text=params.get("detail_text"),
        )
        return {"outcome": ret.outcome, "rendered": ret.render()}

    ctx.register_tool(
        name="arc_file_failure",
        toolset="arc",
        schema=file_failure_schema,
        handler=handle_file_failure,
    )

    # --- bundled skill: take-a-value ---------------------------------
    skill_dir = Path(__file__).parent / "skills" / "take-a-value"
    if skill_dir.is_dir() and hasattr(ctx, "register_skill"):
        try:
            ctx.register_skill("take-a-value", skill_dir)
        except Exception:
            pass
