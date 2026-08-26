"""Prompt construction (SPEC v0.1 section 12 / SPEC v0.2 - A8, A10).

Two shapes, one JSON schema:

- analysis: the selection holds real code, to be explained and improved.
- fill-in:  the selection is a blank - empty, or a stub such as a
            signature with `pass` - so the model writes what belongs
            there. The selected region is replaced; the lines around it
            are context.

The A/B axes are pinned here on purpose: without them the model tends to
return two nearly identical snippets, which defeats the point of showing
two alternatives.
"""

from core import i18n
from core.selection import FILL_MARKER

SYSTEM_PROMPT = (
    "You are a careful code reviewer. You analyze a fragment of source code "
    "that the user selected in an editor.\n"
    "Reply with a single JSON object and nothing else. No prose before or "
    "after it, no markdown code fences."
)

JSON_SCHEMA = """{
  "intent": "5 to 10 sentences: what the code does, how it works, and why",
  "warnings": ["potential bug, edge case, performance or safety concern"],
  "alternative_a": {"description": "short explanation", "code": "..."},
  "alternative_b": {"description": "short explanation", "code": "..."}
}"""

INSTRUCTIONS = """Analyze the selected code and answer these four points.

1. Explain the code in `intent`. Write 5 to 10 sentences - a real
   explanation, not a one-line summary. Cover, in this order and only
   where each applies to this fragment:
     - the goal: what the code produces or accomplishes
     - the inputs it reads and the outputs or side effects it produces
     - how it works step by step, naming the actual variables and calls
     - any control flow that is not obvious at a glance: loop bounds,
       branches, early exits, error handling
     - assumptions it makes about its inputs or surrounding state
   Describe only what this fragment does. Do not restate the code line by
   line, do not guess at code you cannot see, and do not put suggestions
   here - improvements belong in points 3 and 4.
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
Keep the two `description` fields short - one or two sentences each. The
length guidance above applies to `intent` only."""


FILL_SYSTEM_PROMPT = (
    "You are a careful programmer. The user selected a blank region of a "
    "file and wants the code that belongs there.\n"
    "Reply with a single JSON object and nothing else. No prose before or "
    "after it, no markdown code fences."
)

FILL_INSTRUCTIONS = f"""The marker {FILL_MARKER} stands for a region the
user selected and wants written. Everything around it is the existing file;
that part is context only and must not be repeated.

The region was blank: empty, or a stub such as a signature with `pass`, a
placeholder return, or a comment. Write the code that belongs there.

If the region contained a declaration - a function signature, a class
header - reproduce it and complete its body, so the result drops straight
into the marker's place and leaves the file valid. If the region was only
an empty body, write just the body.

1. In `intent`, explain what the code you wrote does. Write 5 to 10
   sentences: the goal, the inputs it reads, what it returns or changes,
   how it works step by step, the control flow that is not obvious, and
   the assumptions it makes.
2. In `warnings`, list what the caller should watch out for: failure
   modes, edge cases, performance or safety concerns. Empty list if none.
3. Candidate A: prefer readability and clarity, using the basic syntax of
   the language.
4. Candidate B: prefer performance or the idiomatic style of the language.
   The standard library is allowed.

Both candidates must be complete, working code for that spot, and must be
clearly different from each other. Honour the signature, type hints, names
and style already visible in the context. Use only imports that are already
present, or standard-library ones you can rely on.

Write the code at column zero; the editor re-indents it on insert. Keep
both `description` fields to one or two sentences."""


def _language_clause(output_language: str | None) -> str:
    lang_name = i18n.OUTPUT_LANGUAGE_NAME.get(
        output_language or i18n.output_language(), "English"
    )
    return (
        f"Write `intent`, `warnings` and both `description` fields in "
        f"{lang_name}. Keep the `code` fields as source code only."
    )


def build_messages(
    language: str, selected_code: str, output_language: str | None = None
) -> list[dict]:
    """Build the chat messages for one analysis request."""
    user = (
        f"Language: {language}\n\n"
        "Selected Code:\n"
        "----------------\n"
        f"{selected_code}\n"
        "----------------\n\n"
        f"{INSTRUCTIONS}\n\n"
        f"{_language_clause(output_language)}\n\n"
        "Answer with exactly this JSON shape:\n"
        f"{JSON_SCHEMA}"
    )

    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]


def build_fill_messages(
    language: str, context: str, output_language: str | None = None
) -> list[dict]:
    """Build the chat messages for one fill-in request."""
    user = (
        f"Language: {language}\n\n"
        "File context (the marker shows where your code goes):\n"
        "----------------\n"
        f"{context}\n"
        "----------------\n\n"
        f"{FILL_INSTRUCTIONS}\n\n"
        f"{_language_clause(output_language)}\n\n"
        "Answer with exactly this JSON shape:\n"
        f"{JSON_SCHEMA}"
    )

    return [
        {"role": "system", "content": FILL_SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]
