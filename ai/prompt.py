"""Prompt construction (SPEC v0.1 section 12 / SPEC v0.2 - A8, A10).

The A/B axes are pinned here on purpose: without them the model tends to
return two nearly identical snippets, which defeats the point of showing
two alternatives.
"""

from core import i18n

SYSTEM_PROMPT = (
    "You are a careful code reviewer. You analyze a fragment of source code "
    "that the user selected in an editor.\n"
    "Reply with a single JSON object and nothing else. No prose before or "
    "after it, no markdown code fences."
)

JSON_SCHEMA = """{
  "intent": "one to three sentences describing what the code does",
  "warnings": ["potential bug, edge case, performance or safety concern"],
  "alternative_a": {"description": "short explanation", "code": "..."},
  "alternative_b": {"description": "short explanation", "code": "..."}
}"""

INSTRUCTIONS = """Analyze the selected code and answer these four points.

1. Explain what the code is trying to do.
2. Point out potential bugs, edge cases, performance or safety concerns.
   If you find none, return an empty list.
3. Give improved code A. Prefer readability and clarity. Stay close to the
   basic syntax of the language.
4. Give improved code B. Prefer performance or the idiomatic style of the
   language. Using the standard library is allowed.

A and B must be clearly different from each other.
Both must preserve the behaviour of the original code.
Return only the code fragment that replaces the selection, at its own
indentation level. Do not wrap it in a function that was not there.
Keep each description short."""


def build_messages(
    language: str, selected_code: str, output_language: str | None = None
) -> list[dict]:
    """Build the chat messages for one analysis request."""
    lang_name = i18n.OUTPUT_LANGUAGE_NAME.get(
        output_language or i18n.output_language(), "English"
    )

    user = (
        f"Language: {language}\n\n"
        "Selected Code:\n"
        "----------------\n"
        f"{selected_code}\n"
        "----------------\n\n"
        f"{INSTRUCTIONS}\n\n"
        f"Write `intent`, `warnings` and both `description` fields in "
        f"{lang_name}. Keep the `code` fields as source code only.\n\n"
        "Answer with exactly this JSON shape:\n"
        f"{JSON_SCHEMA}"
    )

    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]
