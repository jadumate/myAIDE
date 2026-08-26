"""Reindent suggested code (SPEC v0.2 - A3).

Inserting an AI suggestion verbatim breaks indentation for code that sits
inside a function.

    1. Take the leading whitespace of the selection's first line as base.
    2. Strip the common leading whitespace from the suggestion (dedent).
    3. Put the base indent back on every non-empty line.
"""

WHITESPACE = " \t"


def leading_whitespace(line: str) -> str:
    return line[: len(line) - len(line.lstrip(WHITESPACE))]


def base_indent_of(selected_text: str) -> str:
    """Leading whitespace of the first line of the selection."""
    if not selected_text:
        return ""
    return leading_whitespace(selected_text.split("\n", 1)[0])


def indent_of_line(document_text: str, position: int) -> str:
    """Leading whitespace of the line holding `position`.

    An empty selection carries no text to take an indent from, so fill-in
    uses the caret's own line instead. (base_indent_of would return "".)
    """
    line_start = document_text.rfind("\n", 0, position) + 1
    line_end = document_text.find("\n", position)
    if line_end == -1:
        line_end = len(document_text)
    return leading_whitespace(document_text[line_start:line_end])


def dedent(code: str) -> str:
    """Remove the whitespace prefix common to all non-empty lines."""
    lines = code.split("\n")
    prefixes = [leading_whitespace(line) for line in lines if line.strip()]
    if not prefixes:
        return code

    common = prefixes[0]
    for prefix in prefixes[1:]:
        limit = min(len(common), len(prefix))
        i = 0
        while i < limit and common[i] == prefix[i]:
            i += 1
        common = common[:i]
        if not common:
            break

    if not common:
        return code
    return "\n".join(
        line[len(common) :] if line.strip() else line for line in lines
    )


def reindent(code: str, base_indent: str) -> str:
    """Dedent, then re-apply base_indent. Empty lines stay empty."""
    body = dedent(code.replace("\r\n", "\n").replace("\r", "\n"))
    if not base_indent:
        return body
    return "\n".join(
        base_indent + line if line.strip() else line for line in body.split("\n")
    )


def apply_to_selection(suggested_code: str, selected_text: str) -> str:
    """Build the text that will replace the selection."""
    return reindent(suggested_code, base_indent_of(selected_text))
