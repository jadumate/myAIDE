"""File I/O and encoding (SPEC v0.2 - A5).

Read:  try UTF-8, fall back to CP949, raise if both fail.
Write: always UTF-8 (no BOM) with LF line endings.
"""

from config import settings


class EncodingError(Exception):
    """Unsupported encoding."""


def read_text(path: str) -> tuple[str, str]:
    """Return (text, encoding used).

    Line endings are normalized to LF for editing. (SPEC v0.2 - A3/A5)
    """
    with open(path, "rb") as f:
        raw = f.read()

    for enc in settings.READ_ENCODINGS:
        try:
            text = raw.decode(enc)
        except UnicodeDecodeError:
            continue
        return text.replace("\r\n", "\n").replace("\r", "\n"), enc.upper()

    raise EncodingError("unsupported encoding")


def write_text(path: str, text: str) -> str:
    """Write as UTF-8 / LF and return the encoding used."""
    data = text.replace("\r\n", "\n").replace("\r", "\n")
    with open(path, "w", encoding=settings.WRITE_ENCODING, newline="\n") as f:
        f.write(data)
    return settings.WRITE_ENCODING.upper()
