"""Phase 1 smoke test (offscreen).

Run: .venv\Scripts\python.exe tests\smoke_phase1.py
"""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication  # noqa: E402

from core import fileio  # noqa: E402
from core.language import detect_language  # noqa: E402
from ui.main_window import MainWindow  # noqa: E402

HERE = Path(__file__).resolve().parent
results: list[tuple[bool, str]] = []


def check(cond: bool, label: str) -> None:
    results.append((bool(cond), label))


def main() -> int:
    app = QApplication([])
    w = MainWindow()

    # initial state
    check(w.windowTitle() == "myAIDE - Untitled", "initial title")
    check(not w.editor.document().isModified(), "initial modified=False")

    # open a file
    w._load_file(str(HERE / "sample.cpp"))
    check(w.language == "C++", "language detected as C++")
    check(w.current_encoding == "UTF-8", "encoding UTF-8")
    check(
        not w.editor.document().isModified(),
        "modified=False right after open (no * in title)",
    )
    check(w.windowTitle() == "myAIDE - sample.cpp", "title after open")
    check("push_back" in w.editor.toPlainText(), "content loaded")

    # edit -> modified flag and * in title
    cursor = w.editor.textCursor()
    cursor.movePosition(cursor.MoveOperation.End)
    w.editor.setTextCursor(cursor)
    w.editor.insertPlainText("\n// edited\n")
    check(w.editor.document().isModified(), "modified=True after edit")
    check(w.windowTitle().endswith(" *"), "* in title after edit")

    # undo / redo
    w.editor.undo()
    check("// edited" not in w.editor.toPlainText(), "undo works")
    w.editor.redo()
    check("// edited" in w.editor.toPlainText(), "redo works")
    w.editor.undo()

    # selection API
    text = w.editor.toPlainText()
    start = text.index("    for (int i")
    end = text.index("}\n    return result") + 1
    cursor = w.editor.textCursor()
    cursor.setPosition(start)
    cursor.setPosition(end, cursor.MoveMode.KeepAnchor)
    w.editor.setTextCursor(cursor)
    check(w.editor.has_selection(), "selection detected")
    sel = w.editor.selected_text()
    check(sel.count("\n") >= 2, "multi-line selection (newlines restored)")
    check(
        w.editor.text_in_range(*w.editor.selection_range()) == sel,
        "selection_range matches selected_text",
    )
    check(sel.startswith("    for"), "leading indent kept in selection")

    # save as
    out = HERE / "_smoke_out.cpp"
    ok = w._write_to(str(out))
    check(ok, "save succeeded")
    check(not w.editor.document().isModified(), "modified=False after save")
    saved = out.read_bytes()
    check(b"\r\n" not in saved, "saved with LF endings")
    check(saved.decode("utf-8") == w.editor.toPlainText(), "saved content matches")
    out.unlink()

    # CP949 read
    cp = HERE / "_smoke_cp949.txt"
    # Raw CP949 bytes: this file must not contain non-ASCII literals.
    cp.write_bytes(b"\xc7\xd1\xb1\xdb // cp949 comment\n")
    text, enc = fileio.read_text(str(cp))
    check(enc == "CP949" and "cp949 comment" in text, "CP949 fallback read")
    cp.unlink()

    # language detection
    check(detect_language("a.py") == "Python", "detect .py")
    check(detect_language("a.unknown") == "Plain Text", "detect unsupported extension")
    check(detect_language(None) == "Plain Text", "detect None path")

    # closeEvent: closes straight away when unmodified
    check(w._confirm_discard_changes(), "close passes when unmodified")

    app.quit()

    failed = [label for ok_, label in results if not ok_]
    for ok_, label in results:
        print(f"  {'PASS' if ok_ else 'FAIL'}  {label}")
    print(f"\n{len(results) - len(failed)}/{len(results)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
