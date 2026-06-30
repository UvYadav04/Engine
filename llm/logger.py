"""Logging wrapper around OpenAIChatCompletionClient.

Prints three things on every LLM round-trip:
  1. TOOLS SCHEMA  — the full JSON schema list sent to the model (printed once,
                     then only again when the schema changes between calls).
  2. LLM INPUT     — every message in the conversation at the time of the call.
  3. LLM OUTPUT    — the model's response (text and/or tool calls).
"""

from __future__ import annotations

import json
from typing import Any

from autogen_ext.models.openai import OpenAIChatCompletionClient

# Sentinel so we can detect the first call and schema changes.
_LAST_TOOLS_HASH: int | None = None


def _tools_schema_changed(tools: list[Any] | None) -> bool:
    global _LAST_TOOLS_HASH
    current = hash(json.dumps(tools, default=str, sort_keys=True)) if tools else None
    if current != _LAST_TOOLS_HASH:
        _LAST_TOOLS_HASH = current
        return True
    return False


def _fmt_message(msg: Any) -> str:
    """Return a compact, readable string for a single message object."""
    lines: list[str] = []

    role = getattr(msg, "role", type(msg).__name__)
    lines.append(f"  role: {role}")

    # Content (text)
    content = getattr(msg, "content", None)
    if isinstance(content, str) and content.strip():
        preview = content[:500] + ("…" if len(content) > 500 else "")
        lines.append(f"  content: {preview}")
    elif isinstance(content, list):
        for part in content:
            lines.append(f"  content[{type(part).__name__}]: {str(part)[:300]}")

    # Tool calls (assistant requesting tools)
    tool_calls = getattr(msg, "tool_calls", None)
    if tool_calls:
        for tc in tool_calls:
            name = getattr(tc, "name", "?") or getattr(
                getattr(tc, "function", None), "name", "?"
            )
            raw_args = getattr(tc, "arguments", None) or getattr(
                getattr(tc, "function", None), "arguments", "{}"
            )
            try:
                args = json.dumps(json.loads(raw_args), indent=4)
            except Exception:
                args = str(raw_args)
            lines.append(f"  tool_call → {name}({args})")

    # Tool result (content when role=tool)
    tool_call_id = getattr(msg, "tool_call_id", None)
    if tool_call_id:
        lines.append(f"  tool_call_id: {tool_call_id}")

    return "\n".join(lines)


class LoggingModel(OpenAIChatCompletionClient):

    async def create(self, messages: list[Any], **kwargs: Any) -> Any:  # type: ignore[override]
        tools: list[Any] | None = kwargs.get("tools")

        # ── TOOLS SCHEMA (only when it changes) ──────────────────────────────
        if _tools_schema_changed(tools):
            print("\n" + "━" * 80)
            print("TOOLS SCHEMA  (sent to model)")
            print("━" * 80)
            if tools:
                for i, t in enumerate(tools):
                    try:
                        print(f"\n[{i}] {json.dumps(t, indent=2, default=str)}")
                    except Exception:
                        print(f"\n[{i}] {t}")
            else:
                print("  (no tools)")

        # ── LLM INPUT ─────────────────────────────────────────────────────────
        print("\n" + "━" * 80)
        print(f"LLM INPUT  ({len(messages)} messages)")
        print("━" * 80)
        for i, msg in enumerate(messages):
            print(f"\n[{i}]")
            print(_fmt_message(msg))

        # ── CALL ──────────────────────────────────────────────────────────────
        result = await super().create(messages, **kwargs)

        # ── LLM OUTPUT ────────────────────────────────────────────────────────
        print("\n" + "━" * 80)
        print("LLM OUTPUT")
        print("━" * 80)

        # finish_reason
        finish = getattr(result, "finish_reason", None)
        print(f"  finish_reason: {finish}")

        # usage
        usage = getattr(result, "usage", None)
        if usage:
            print(f"  usage: prompt={usage.prompt_tokens}  completion={usage.completion_tokens}")

        # content blocks (text + tool calls)
        content = getattr(result, "content", None)
        if isinstance(content, str):
            print(f"  text: {content[:600]}" + ("…" if len(content) > 600 else ""))
        elif isinstance(content, list):
            for item in content:
                item_type = type(item).__name__
                if hasattr(item, "text"):
                    print(f"  [{item_type}] text: {item.text[:400]}")
                elif hasattr(item, "name") and hasattr(item, "arguments"):
                    try:
                        args = json.dumps(json.loads(item.arguments), indent=4)
                    except Exception:
                        args = item.arguments
                    print(f"  [{item_type}] tool_call: {item.name}({args})")
                else:
                    print(f"  [{item_type}] {str(item)[:300]}")
        print("━" * 80 + "\n")

        return result
