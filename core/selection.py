"""Selection snapshot, validation, and fill-in context (SPEC v0.2 - A2/A5).

The selection is captured when the request is made and re-checked when the
user applies a suggestion. If it no longer matches, nothing is applied.
Edited ranges are never auto-corrected: rejecting and asking for a fresh
request is simpler and safer.

Two things can be done with a selection:

- analysis: the selection holds real code, so explain and improve it.
- fill-in:  the selection is a blank - empty, or a stub like a signature
            with `pass` - so write the code that belongs there. The
            selected region is what gets replaced; the lines around it
            travel with the request as context.
"""

from dataclasses import dataclass, field

from config import settings
from core.i18n import tr

# Marks the region to be written inside the context handed to the model.
FILL_MARKER = "<<<FILL HERE>>>"

# Lines that hold a place but say nothing. Compared case-insensitively
# after stripping whitespace and a trailing semicolon.
PLACEHOLDERS = {
    "pass",
    "...",
    "?",
    "return ?",
    "return",
    "return none",
    "return null",
    "return nil",
    "todo",
    "{}",
    "{ }",
    "}",
    "",
}

COMMENT_PREFIXES = ("#", "//", "/*", "*", '"""', "'''")


def is_blank_code(text: str) -> bool:
    """True when the selection is a blank waiting to be filled.

    Whitespace, comments, docstring lines and declaration headers do not
    count as content: a signature followed by `pass` is still a blank.
    A line the model would have to understand makes it real code, and
    real code gets analyzed instead.
    """
    if not text.strip():
        return True

    for line in text.split("\n"):
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith(COMMENT_PREFIXES):
            continue
        # A declaration header opens a body; the body is what matters.
        if stripped.endswith((":", "{")):
            continue
        if stripped.rstrip(";").strip().lower() in PLACEHOLDERS:
            continue
        return False

    return True


def build_fill_context(
    document_text: str,
    start: int,
    end: int | None = None,
    radius: int | None = None,
) -> str:
    """Lines around the region, with the region itself replaced by a marker.

    Generating code needs more than the blank being replaced, so a window
    of surrounding lines goes with it. Still one file - project-wide
    context remains Beta 2.
    """
    if end is None:
        end = start
    if radius is None:
        radius = settings.FILL_CONTEXT_LINES
    before = document_text[:start]
    after = document_text[end:]
    head = "\n".join(before.split("\n")[-radius:])
    tail = "\n".join(after.split("\n")[:radius])
    return f"{head}{FILL_MARKER}{tail}"


@dataclass(frozen=True)
class SelectionSnapshot:
    start: int
    end: int
    text: str
    language: str
    #: True when this request writes code instead of analyzing it.
    fill_in: bool = False
    #: Indent to put the suggestion back on.
    base_indent: str = ""
    #: Fill-in only: the context sent with the request. Re-derived at apply
    #: time, because an empty range cannot be checked by its text alone.
    context: str = field(default="", repr=False)

    @property
    def is_empty_range(self) -> bool:
        return self.start == self.end

    @property
    def line_count(self) -> int:
        return self.payload.count("\n") + 1

    @property
    def char_count(self) -> int:
        return len(self.payload)

    @property
    def payload(self) -> str:
        """What actually goes to the model."""
        return self.context if self.fill_in else self.text


def is_still_valid(document_text: str, snap: SelectionSnapshot) -> bool:
    """True if the document still matches what was captured."""
    if snap.end > len(document_text):
        return False
    if document_text[snap.start : snap.end] != snap.text:
        return False
    if snap.fill_in and snap.is_empty_range:
        # doc[start:start] is always "", so an empty range has to be
        # verified through its surroundings instead.
        return (
            build_fill_context(document_text, snap.start, snap.end)
            == snap.context
        )
    return True


def check_size(snap: SelectionSnapshot) -> str | None:
    """Return a message when the request is too large, else None. (A5)"""
    if (
        snap.line_count > settings.MAX_SELECTION_LINES
        or snap.char_count > settings.MAX_SELECTION_CHARS
    ):
        return tr(
            "err.too_large",
            lines=settings.MAX_SELECTION_LINES,
            chars=settings.MAX_SELECTION_CHARS,
        )
    return None
