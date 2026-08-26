"""Phase 2 smoke test (offscreen).

Core loop: select -> analyze (stub) -> show A/B -> apply -> Ctrl+Z
plus A1 (async), A2 (snapshot check), A3 (reindent) and the EN/KR
output-language dropdown.

Run: .venv\\Scripts\\python.exe tests\\smoke_phase2.py
"""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtGui import QTextCursor  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from ai.client_mock import MockClient  # noqa: E402
from core import i18n, indent  # noqa: E402
from core.selection import SelectionSnapshot, check_size, is_still_valid  # noqa: E402
from ui.main_window import MainWindow  # noqa: E402

HERE = Path(__file__).resolve().parent
results: list[tuple[bool, str]] = []


def check(cond, label: str) -> None:
    results.append((bool(cond), label))


def select(editor, needle_start: str, needle_end: str) -> None:
    text = editor.toPlainText()
    start = text.index(needle_start)
    end = text.index(needle_end, start) + len(needle_end)
    cursor = editor.textCursor()
    cursor.setPosition(start)
    cursor.setPosition(end, QTextCursor.KeepAnchor)
    editor.setTextCursor(cursor)


def wait_for_worker(window, timeout_ms: int = 8000) -> bool:
    """Spin the event loop until the worker finishes."""
    loop = QEventLoop()
    timer = QTimer()
    timer.setInterval(20)
    state = {"timed_out": False}

    def tick():
        if window.worker is None or not window.worker.isRunning():
            loop.quit()

    def bail():
        state["timed_out"] = True
        loop.quit()

    timer.timeout.connect(tick)
    timer.start()
    QTimer.singleShot(timeout_ms, bail)
    loop.exec()
    timer.stop()
    QApplication.processEvents()
    return not state["timed_out"]


def close(window) -> None:
    """Close without tripping the unsaved-changes modal (A7)."""
    window.editor.document().setModified(False)
    window.close()


# ----------------------------------------------------------------------
# pure logic, no Qt needed
# ----------------------------------------------------------------------


def test_indent() -> None:
    check(indent.dedent("    a\n    b") == "a\nb", "dedent uniform")
    check(indent.dedent("  a\n    b") == "a\n  b", "dedent nested")
    check(indent.dedent("a\n  b") == "a\n  b", "dedent not needed")
    check(indent.dedent("    a\n\n    b") == "a\n\nb", "dedent keeps blank lines")

    check(indent.base_indent_of("    for x:\n        y") == "    ", "base indent spaces")
    check(indent.base_indent_of("\t\tfor x:") == "\t\t", "base indent tabs")
    check(indent.base_indent_of("for x:") == "", "base indent none")

    out = indent.apply_to_selection("for v : data {\n    use(v);\n}", "        old();")
    check(
        out == "        for v : data {\n            use(v);\n        }",
        "reindent to 8 spaces",
    )
    check(
        indent.apply_to_selection("a\n\nb", "    x") == "    a\n\n    b",
        "reindent skips blank lines",
    )
    check(indent.apply_to_selection("a\nb", "\tx") == "\ta\n\tb", "reindent keeps tabs")
    check(
        indent.apply_to_selection("a\r\nb", "  x") == "  a\n  b",
        "reindent normalizes CRLF",
    )


def test_selection_logic() -> None:
    doc = "line0\nline1\nline2\n"
    snap = SelectionSnapshot(start=6, end=11, text="line1", language="Python")
    check(is_still_valid(doc, snap), "snapshot valid")
    check(not is_still_valid("XXXX\nline1\n", snap), "snapshot mismatch detected")
    check(not is_still_valid("short", snap), "snapshot out of range detected")

    small = SelectionSnapshot(0, 5, "a\nb\nc", "Python")
    check(check_size(small) is None, "size limit ok")
    # start == end now means fill-in, so a size fixture needs a real range.
    big_text = "x\n" * 500
    big = SelectionSnapshot(0, len(big_text), big_text, "Python")
    check(check_size(big) is not None, "size limit exceeded detected")


def test_ui_is_english() -> None:
    """No Korean anywhere in the UI string table. (project rule)"""
    hangul = [
        key
        for key, text in i18n.UI_STRINGS.items()
        if any("\uac00" <= ch <= "\ud7a3" for ch in text)
    ]
    check(not hangul, f"UI strings are English only (offenders: {hangul})")


# ----------------------------------------------------------------------
# UI loop
# ----------------------------------------------------------------------


def test_loop(app) -> None:
    w = MainWindow(client=MockClient(delay=0.05))
    w._load_file(str(HERE / "sample.cpp"))
    original = w.editor.toPlainText()

    # An empty selection is a fill-in request, not an error. Let it finish
    # so it does not block the analysis that follows.
    cursor = w.editor.textCursor()
    cursor.clearSelection()
    w.editor.setTextCursor(cursor)
    w.on_analyze()
    check(w.worker is not None, "an empty selection starts a fill-in")
    check(w.snapshot.fill_in, "the empty-selection request is a fill-in")
    check(
        w.sidebar.status_label.text() == i18n.tr("state.filling"),
        "fill-in status shown",
    )
    check(wait_for_worker(w), "fill-in finished")

    # select the indented for loop
    select(w.editor, "    for (int i", "    }")
    snap_text = w.editor.text_in_range(*w.editor.selection_range())
    check(snap_text.startswith("    for"), "selection includes indent")

    w.on_analyze()
    check(w.worker is not None and w.worker.isRunning(), "worker runs off the UI thread")
    check(not w.sidebar.analyze_button.isEnabled(), "analyze disabled while busy")
    check(w.sidebar.status_label.text() == i18n.tr("state.busy"), "busy status shown")

    running = w.worker
    w.on_analyze()
    check(w.worker is running, "duplicate request blocked")

    check(wait_for_worker(w), "worker finished")
    check(w.result is not None, "result received")
    check(w.sidebar.status_label.text() == i18n.tr("state.done"), "done status shown")
    check(w.sidebar.analyze_button.isEnabled(), "analyze re-enabled")
    check(w.sidebar.block_a.has_content and w.sidebar.block_b.has_content, "A/B shown")
    check(w.sidebar.block_a.apply_button.isEnabled(), "apply enabled")
    check("readability" in w.sidebar.block_a.title.text(), "A titled by axis")
    check("performance" in w.sidebar.block_b.title.text(), "B titled by axis")
    check(len(w.sidebar.warning_label.text()) > 0, "warnings shown")

    # --- apply (A3) ---
    w.on_apply("a")
    after = w.editor.toPlainText()
    check(after != original, "apply changed the code")
    applied = [ln for ln in after.split("\n") if "result.push_back(value * 2)" in ln]
    check(len(applied) == 1, "suggestion inserted once")
    check(applied[0].startswith("        result.push_back"), "body indent kept (8)")
    check(
        any(ln.startswith("    for (int value : data)") for ln in after.split("\n")),
        "first line indent kept (4)",
    )
    check(not w.sidebar.block_a.apply_button.isEnabled(), "apply locked after use")
    check(w.snapshot is None, "snapshot consumed")

    # --- one Ctrl+Z restores everything (done criteria 9/10) ---
    w.editor.undo()
    check(w.editor.toPlainText() == original, "single undo restores original")
    w.editor.redo()
    check(w.editor.toPlainText() == after, "redo re-applies")
    w.editor.undo()

    # --- A2: editing after the analysis rejects the apply ---
    select(w.editor, "    for (int i", "    }")
    w.on_analyze()
    check(wait_for_worker(w), "second analysis finished")
    cursor = w.editor.textCursor()
    cursor.setPosition(0)
    w.editor.setTextCursor(cursor)
    w.editor.insertPlainText("// touched\n")
    check(not w.sidebar.block_a.apply_button.isEnabled(), "apply locked after edit")
    check(w.sidebar.status_label.text() == i18n.tr("state.stale"), "stale notice shown")

    before_reject = w.editor.toPlainText()
    w.on_apply("a")
    check(w.editor.toPlainText() == before_reject, "stale snapshot is not applied")

    close(w)


def test_output_language_toggle(app) -> None:
    i18n.set_output_language(i18n.EN)
    w = MainWindow(client=MockClient(delay=0.02))
    w._load_file(str(HERE / "sample.cpp"))

    check(w.sidebar.lang_combo.currentData() == i18n.EN, "EN selected by default")
    check(w.client.response_language == i18n.EN, "client starts in EN")

    # switching to KR changes the AI output language, not the UI
    heading_before = w.sidebar.heading.text()
    w.on_output_language_changed(i18n.KO)
    check(i18n.output_language() == i18n.KO, "output language switched to KR")
    check(w.client.response_language == i18n.KO, "client follows the toggle")
    check(w.sidebar.lang_combo.currentData() == i18n.KO, "dropdown shows KR")
    check(w.sidebar.heading.text() == heading_before, "UI text stays English")
    check(i18n.output_language_name() == "Korean", "prompt language name is Korean")

    select(w.editor, "    for (int i", "    }")
    w.on_analyze()
    wait_for_worker(w)
    check("Korean" in w.sidebar.intent_label.text(), "stub reports requested language")

    # selecting the already-active item must not re-emit
    emitted: list[str] = []
    w.sidebar.lang_combo.languageChanged.connect(emitted.append)
    w.sidebar.lang_combo.setCurrentIndex(w.sidebar.lang_combo.findData(i18n.KO))
    check(not emitted, "re-selecting KR emits nothing")
    check(w.sidebar.lang_combo.currentData() == i18n.KO, "dropdown stays on KR")

    # picking EN from the dropdown drives the change end to end
    w.sidebar.lang_combo.setCurrentIndex(w.sidebar.lang_combo.findData(i18n.EN))
    check(emitted == [i18n.EN], "dropdown emits on real change")
    check(i18n.output_language() == i18n.EN, "dropdown switched output to EN")
    check(w.client.response_language == i18n.EN, "client followed the dropdown")

    close(w)
    i18n.set_output_language(i18n.EN)


def test_menu_bar_ai(app) -> None:
    """[AI] on the menu bar triggers the analysis directly."""
    w = MainWindow(client=MockClient(delay=0.02))
    w._load_file(str(HERE / "sample.cpp"))

    check(w.act_analyze in w.menuBar().actions(), "[AI] sits on the menu bar")
    # These windows use the stub, so the button carries the [Mock] label.
    check(
        w.sidebar.analyze_button.text() == i18n.tr("side.analyze_mock"),
        "sidebar button is labelled AI [Mock] for the stub",
    )
    check(w.act_analyze.menu() is None, "[AI] has no submenu")
    check(w.act_analyze.text() == i18n.tr("menu.ai"), "[AI] label")

    select(w.editor, "    for (int i", "    }")
    w.act_analyze.trigger()
    check(w.worker is not None, "[AI] starts an analysis")
    wait_for_worker(w)
    check(w.result is not None, "[AI] produced a result")

    close(w)


def test_error_paths(app) -> None:
    for mode, key in [
        ("timeout", "err.timeout_sec"),
        ("connection", "err.connection"),
        ("auth", "err.auth"),
        ("model", "err.model"),
        ("parse", "err.parse"),
    ]:
        w = MainWindow(client=MockClient(mode=mode, delay=0.02))
        w._load_file(str(HERE / "sample.cpp"))
        select(w.editor, "    for (int i", "    }")
        w.on_analyze()
        wait_for_worker(w)
        expected = i18n.tr(key, sec=60) if key.endswith("_sec") else i18n.tr(key)
        check(w.sidebar.status_label.text() == expected, f"error shown: {mode}")
        check(w.sidebar.retry_button.isVisibleTo(w.sidebar), f"retry offered: {mode}")
        check(w.sidebar.analyze_button.isEnabled(), f"button restored: {mode}")
        close(w)

    # partial: a missing alternative_b is not a failure
    w = MainWindow(client=MockClient(mode="partial", delay=0.02))
    w._load_file(str(HERE / "sample.cpp"))
    select(w.editor, "    for (int i", "    }")
    w.on_analyze()
    wait_for_worker(w)
    check(w.sidebar.block_a.has_content, "partial: A shown")
    check(not w.sidebar.block_b.has_content, "partial: B hidden")
    check(
        w.sidebar.status_label.text() == i18n.tr("state.done"),
        "partial: not treated as a failure",
    )
    close(w)


def main() -> int:
    app = QApplication([])
    test_indent()
    test_selection_logic()
    test_ui_is_english()
    test_loop(app)
    test_output_language_toggle(app)
    test_menu_bar_ai(app)
    test_error_paths(app)
    app.quit()

    failed = [label for ok, label in results if not ok]
    for ok, label in results:
        print(f"  {'PASS' if ok else 'FAIL'}  {label}")
    print(f"\n{len(results) - len(failed)}/{len(results)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
