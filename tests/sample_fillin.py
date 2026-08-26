"""Sample for the fill-in flow.

Select the whole `get_exif_date` stub - signature, blank line and the
placeholder return - then press [AI]. The selection is a blank, so myAIDE
writes the code that belongs there instead of reviewing it.
"""

from pathlib import Path


def get_exif_date(filepath: Path) -> str | None:

    return ?


def newest_photo(folder: Path) -> Path | None:
    """Real code: selecting this gets analyzed, not filled."""
    newest = None
    for candidate in folder.glob("*.jpg"):
        if newest is None or candidate.stat().st_mtime > newest.stat().st_mtime:
            newest = candidate
    return newest


def main():
    print(get_exif_date(Path("a.jpg")))
