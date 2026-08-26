"""Defensive JSON parsing of the AI response (SPEC v0.2 - A4).

Real models routinely wrap the JSON in a code fence, add a sentence before
it, omit alternative_b, or return warnings as a single string. None of that
is a failure worth showing the user, so it is normalized here.

Only a response that cannot be turned into a dict at all is a failure.
"""

import json
import re

from ai.client_base import EMPTY_RESULT, AIParseError

_FENCE = re.compile(r"^\s*```[a-zA-Z0-9_+-]*\s*|\s*```\s*$")


def strip_fences(text: str) -> str:
    """Remove a leading ```json / trailing ``` wrapper."""
    out = text.strip()
    while True:
        stripped = _FENCE.sub("", out).strip()
        if stripped == out:
            return out
        out = stripped


def extract_json_object(text: str) -> str:
    """Slice from the first opening brace to the last closing brace."""
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise AIParseError()
    return text[start : end + 1]


def _clean_alternative(value) -> dict | None:
    """Return {"description", "code"} or None when there is no usable code."""
    if not isinstance(value, dict):
        return None
    code = value.get("code")
    if not isinstance(code, str) or not code.strip():
        return None
    description = value.get("description")
    return {
        "description": description if isinstance(description, str) else "",
        "code": code.strip("\n"),
    }


def _clean_warnings(value) -> list[str]:
    """Accept a list, a single string, or nothing at all."""
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, list):
        return [str(item) for item in value if str(item).strip()]
    return []


def normalize(data: dict) -> dict:
    """Apply the per-field tolerance rules. A missing field is not a failure."""
    intent = data.get("intent")
    return {
        **EMPTY_RESULT,
        "intent": intent.strip() if isinstance(intent, str) else "",
        "warnings": _clean_warnings(data.get("warnings")),
        "alternative_a": _clean_alternative(data.get("alternative_a")),
        "alternative_b": _clean_alternative(data.get("alternative_b")),
    }


def parse_response(text: str) -> dict:
    """Turn raw model output into a result dict, or raise AIParseError."""
    if not isinstance(text, str) or not text.strip():
        raise AIParseError()

    candidate = extract_json_object(strip_fences(text))
    try:
        data = json.loads(candidate)
    except json.JSONDecodeError:
        raise AIParseError() from None

    if not isinstance(data, dict):
        raise AIParseError()

    result = normalize(data)

    # Nothing usable at all: intent empty and no alternative to apply.
    if (
        not result["intent"]
        and not result["warnings"]
        and result["alternative_a"] is None
        and result["alternative_b"] is None
    ):
        raise AIParseError()

    return result
