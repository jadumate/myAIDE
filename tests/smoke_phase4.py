"""Phase 4 smoke test (offscreen).

Error screens, [Retry] behaviour, the A5 size limit and the UI polish pass.

Run: .venv\\Scripts\\python.exe tests\\smoke_phase4.py
"""

import json
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="myaide_p4_")
for _var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MYAIDE_MODEL"):
    os.environ.pop(_var, None)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtGui import QTextCursor  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from ai.client_mock import MockClient  # noqa: E402
from ai.client_openai import OpenAIClient  # noqa: E402
from config import settings  # noqa: E402
from core import i18n  # noqa: E402
from ui.main_window import MainWindow  # noqa: E402

HERE = Path(__file__).resolve().parent
results: list[tuple[bool, str]] = []

GOOD_JSON = json.dumps(
    {
        "intent": "Doubles every element.",
        "warnings": ["push_back reallocates"],
        "alternative_a": {"description": "range for", "code": "for (int v : d) {}"},
        "alternative_b": {"description": "transform", "code": "std::transform(d);"},
    }
)


def check(cond, label: str) -> None:
    results.append((bool(cond), label))


class FakeResponse:
    def __init__(self, status_code=200, content=None):
        self.status_code = status_code
        self._payload = (
            {"choices": [{"message": {"content": content}}]}
            if content is not None
            else None
        )

    def json(self):
        if self._payload is None:
            raise ValueError("no json")
        return self._payload


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls: list[dict] = []

    def post(self, url, headers=None, json=None, timeout=None):
        self.calls.append({"url": url, "json": json})
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def select_loop(editor) -> None:
    text = editor.toPlainText()
    start = text.index("    for (int i")
    end = text.index("    }", start) + 5
    cursor = editor.textCursor()
    cursor.setPosition(start)
    cursor.setPosition(end, QTextCursor.KeepAnchor)
    editor.setTextCursor(cursor)


def wait_for_worker(window, timeout_ms: int = 8000) -> bool:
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
    window.editor.document().setModified(False)
    window.close()


def open_sample(client=None):
    w = MainWindow(client=client or MockClient(delay=0.02))
    w._load_file(str(HERE / "sample.cpp"))
    return w


# ----------------------------------------------------------------------
# the five error screens (SPEC v0.1 section 18)
# ----------------------------------------------------------------------


def test_five_error_screens(app) -> None:
    """Every error is reachable, worded, and leaves a way forward."""
    settings.save_settings("https://api.example.com/v1", "sk-x", "m1")

    cases = [
        ("connection", "err.connection", {}),
        ("auth", "err.auth", {}),
        ("model", "err.model", {}),
        ("timeout", "err.timeout_sec", {"sec": settings.REQUEST_TIMEOUT_SEC}),
        ("parse", "err.parse", {}),
    ]
    seen: set[str] = set()

    for mode, key, args in cases:
        w = open_sample(MockClient(mode=mode, delay=0.02))
        select_loop(w.editor)
        w.on_analyze()
        wait_for_worker(w)

        shown = w.sidebar.status_label.text()
        check(shown == i18n.tr(key, **args), f"{mode}: exact message")
        check(shown not in seen, f"{mode}: message is distinct")
        seen.add(shown)

        check(w.sidebar.retry_button.isVisibleTo(w.sidebar), f"{mode}: [Retry] shown")
        check(
            not w.sidebar.settings_button.isVisibleTo(w.sidebar),
            f"{mode}: no settings button for a runtime error",
        )
        check(w.sidebar.analyze_button.isEnabled(), f"{mode}: [AI] usable again")
        check(
            not w.sidebar.block_a.has_content and not w.sidebar.block_b.has_content,
            f"{mode}: no stale A/B left on screen",
        )
        check("#c0392b" in w.sidebar.status_label.styleSheet(), f"{mode}: error colour")
        close(w)

    # the sixth screen: configuration missing, which offers settings instead
    settings.save_settings("", "", "")
    w = open_sample(OpenAIClient(session=FakeSession([])))
    select_loop(w.editor)
    w.on_analyze()
    check(
        w.sidebar.status_label.text() == i18n.tr("err.config"), "config: exact message"
    )
    check(
        w.sidebar.settings_button.isVisibleTo(w.sidebar), "config: [Open Settings] shown"
    )
    check(
        not w.sidebar.retry_button.isVisibleTo(w.sidebar), "config: no [Retry]"
    )
    close(w)


# ----------------------------------------------------------------------
# [Retry]
# ----------------------------------------------------------------------


def test_retry(app) -> None:
    settings.save_settings("https://api.example.com/v1", "sk-x", "m1")

    # fail once, then succeed on retry
    session = FakeSession([FakeResponse(500), FakeResponse(content=GOOD_JSON)])
    w = open_sample(OpenAIClient(session=session))
    select_loop(w.editor)
    sent_code = w.editor.text_in_range(*w.editor.selection_range())

    w.on_analyze()
    wait_for_worker(w)
    check(w.sidebar.status_label.text() == i18n.tr("err.connection"), "retry: failed")

    w.on_retry()
    check(wait_for_worker(w), "retry: second request finished")
    check(w.result is not None, "retry: succeeded")
    check(w.sidebar.status_label.text() == i18n.tr("state.done"), "retry: done shown")
    check(len(session.calls) == 2, "retry: exactly two requests")
    check(
        session.calls[0]["json"]["messages"] == session.calls[1]["json"]["messages"],
        "retry: resends the identical prompt",
    )
    check(sent_code in session.calls[1]["json"]["messages"][1]["content"],
          "retry: resends the original code")
    close(w)

    # moving the caret must not make retry analyze something else
    session = FakeSession([FakeResponse(500), FakeResponse(content=GOOD_JSON)])
    w = open_sample(OpenAIClient(session=session))
    select_loop(w.editor)
    original_snapshot = None
    w.on_analyze()
    wait_for_worker(w)
    original_snapshot = w.snapshot

    cursor = w.editor.textCursor()
    cursor.setPosition(0)  # caret moves, selection is lost
    w.editor.setTextCursor(cursor)
    check(not w.editor.has_selection(), "retry: selection cleared")

    w.on_retry()
    wait_for_worker(w)
    check(w.result is not None, "retry: still works without a live selection")
    check(w.snapshot is original_snapshot, "retry: reuses the original snapshot")
    close(w)

    # if the code itself changed, retry falls back and refuses politely
    session = FakeSession([FakeResponse(500)])
    w = open_sample(OpenAIClient(session=session))
    select_loop(w.editor)
    w.on_analyze()
    wait_for_worker(w)

    cursor = w.editor.textCursor()
    cursor.setPosition(0)
    w.editor.setTextCursor(cursor)
    w.editor.insertPlainText("// edited\n")
    w.on_retry()
    check(w.worker is None, "retry: no request when the code changed")
    check(
        w.sidebar.status_label.text() == i18n.tr("state.select_first"),
        "retry: asks for a fresh selection",
    )
    check(len(session.calls) == 1, "retry: nothing extra sent")
    close(w)


# ----------------------------------------------------------------------
# A5 size limit
# ----------------------------------------------------------------------


def test_size_limit(app) -> None:
    settings.save_settings("https://api.example.com/v1", "sk-x", "m1")

    # too many lines
    session = FakeSession([])
    w = MainWindow(client=OpenAIClient(session=session))
    w.editor.setPlainText("x = 1\n" * (settings.MAX_SELECTION_LINES + 5))
    w.editor.selectAll()
    w.on_analyze()
    check(w.worker is None, "line limit: nothing sent")
    expected = i18n.tr(
        "err.too_large",
        lines=settings.MAX_SELECTION_LINES,
        chars=settings.MAX_SELECTION_CHARS,
    )
    check(w.sidebar.status_label.text() == expected, "line limit: exact message")
    check(not w.sidebar.retry_button.isVisibleTo(w.sidebar), "line limit: no [Retry]")
    check(w.snapshot is None, "line limit: no snapshot kept")
    close(w)

    # too many characters on few lines
    session = FakeSession([])
    w = MainWindow(client=OpenAIClient(session=session))
    w.editor.setPlainText("y" * (settings.MAX_SELECTION_CHARS + 100))
    w.editor.selectAll()
    w.on_analyze()
    check(w.worker is None, "char limit: nothing sent")
    check(w.sidebar.status_label.text() == expected, "char limit: exact message")
    close(w)

    # just under the limit still goes through
    session = FakeSession([FakeResponse(content=GOOD_JSON)])
    w = MainWindow(client=OpenAIClient(session=session))
    w.editor.setPlainText("z = 1\n" * (settings.MAX_SELECTION_LINES - 5))
    w.editor.selectAll()
    w.on_analyze()
    check(w.worker is not None, "under the limit: request sent")
    wait_for_worker(w)
    close(w)


# ----------------------------------------------------------------------
# UI polish
# ----------------------------------------------------------------------


def test_ui_polish(app) -> None:
    w = open_sample()

    # panes cannot be dragged shut
    check(not w.splitter.childrenCollapsible(), "splitter: panes cannot collapse")
    check(w.editor.minimumWidth() > 0, "splitter: editor has a minimum width")
    check(w.sidebar.minimumWidth() > 0, "splitter: sidebar has a minimum width")

    # status bar reports the selection size, so the A5 limit is predictable
    check("Sel" not in w.status_label.text(), "status: no selection info when idle")
    select_loop(w.editor)
    check("Sel 3 lines" in w.status_label.text(), "status: selection lines shown")
    check("chars" in w.status_label.text(), "status: selection chars shown")

    # focus returns to the editor after applying, so Ctrl+Z lands there
    w.on_analyze()
    wait_for_worker(w)
    w.sidebar.block_a.apply_button.setFocus()
    w.on_apply("a")
    # hasFocus() needs an active window, which offscreen never has;
    # focusWidget() reports the focus target inside the window regardless.
    check(w.focusWidget() is w.editor, "apply: focus returns to the editor")

    # a fresh result scrolls back to the top
    w.editor.undo()  # put the original loop back before selecting it again
    w.sidebar.scroll.verticalScrollBar().setValue(999)
    select_loop(w.editor)
    w.on_analyze()
    wait_for_worker(w)
    check(
        w.sidebar.scroll.verticalScrollBar().value() == 0,
        "sidebar: new result starts at the top",
    )

    close(w)


def main() -> int:
    app = QApplication([])
    test_five_error_screens(app)
    test_retry(app)
    test_size_limit(app)
    test_ui_polish(app)
    app.quit()

    failed = [label for ok, label in results if not ok]
    for ok, label in results:
        print(f"  {'PASS' if ok else 'FAIL'}  {label}")
    print(f"\n{len(results) - len(failed)}/{len(results)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
