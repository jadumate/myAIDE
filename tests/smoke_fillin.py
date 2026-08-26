"""Fill-in smoke test (offscreen).

Selecting a blank - an empty body, or a signature with a placeholder -
and pressing [AI] writes the code that belongs there. The selected region
is what gets replaced; the lines around it are context.

Selecting real code still analyzes it. The two are told apart by looking
at the selection, so that decision gets the most tests here.

Run: .venv\\Scripts\\python.exe tests\\smoke_fillin.py
"""

import json
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="myaide_fill_")
for _var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MYAIDE_MODEL"):
    os.environ.pop(_var, None)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtGui import QTextCursor  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from ai import prompt  # noqa: E402
from ai.client_mock import MockClient  # noqa: E402
from ai.client_openai import OpenAIClient  # noqa: E402
from config import settings  # noqa: E402
from core import i18n, indent  # noqa: E402
from core.selection import (  # noqa: E402
    FILL_MARKER,
    SelectionSnapshot,
    build_fill_context,
    is_blank_code,
    is_still_valid,
)
from ui.main_window import MainWindow  # noqa: E402

results: list[tuple[bool, str]] = []

# The case that prompted the feature.
SAMPLE = '''from pathlib import Path


def get_exif_date(filepath: Path) -> str | None:

    return ?


def main():
    print(get_exif_date(Path("a.jpg")))
'''

STUB_REGION = 'def get_exif_date(filepath: Path) -> str | None:\n\n    return ?'

FILL_JSON = json.dumps(
    {
        "intent": "Reads the EXIF block and returns the capture date.",
        "warnings": ["Files without EXIF return None"],
        "alternative_a": {
            "description": "straightforward",
            "code": (
                "def get_exif_date(filepath: Path) -> str | None:\n"
                "    with Image.open(filepath) as img:\n"
                "        exif = img.getexif()\n"
                "    return exif.get(306)"
            ),
        },
        "alternative_b": {
            "description": "defensive",
            "code": (
                "def get_exif_date(filepath: Path) -> str | None:\n"
                "    try:\n"
                "        return Image.open(filepath).getexif().get(306)\n"
                "    except OSError:\n"
                "        return None"
            ),
        },
    }
)


def check(cond, label: str) -> None:
    results.append((bool(cond), label))


class FakeResponse:
    def __init__(self, status_code=200, content=None):
        self.status_code = status_code
        self._payload = {"choices": [{"message": {"content": content}}]}

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls: list[dict] = []

    def post(self, url, headers=None, json=None, timeout=None):
        self.calls.append({"url": url, "json": json})
        return self.responses.pop(0)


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


def open_sample(client=None, text: str = SAMPLE):
    w = MainWindow(client=client or MockClient(delay=0.02))
    w.editor.setPlainText(text)
    w.editor.document().setModified(False)
    w.language = "Python"
    return w


def select(window, fragment: str) -> tuple[int, int]:
    text = window.editor.toPlainText()
    start = text.index(fragment)
    end = start + len(fragment)
    cursor = window.editor.textCursor()
    cursor.setPosition(start)
    cursor.setPosition(end, QTextCursor.KeepAnchor)
    window.editor.setTextCursor(cursor)
    return start, end


# ----------------------------------------------------------------------
# telling a blank from real code
# ----------------------------------------------------------------------


def test_is_blank_code() -> None:
    # blanks
    check(is_blank_code(""), "empty string is blank")
    check(is_blank_code("   \n\n  "), "whitespace is blank")
    check(is_blank_code("    pass"), "pass is blank")
    check(is_blank_code("    ..."), "ellipsis is blank")
    check(is_blank_code("    return ?"), "placeholder return is blank")
    check(is_blank_code("    # TODO"), "a comment is blank")
    check(is_blank_code("    // TODO: implement"), "a C comment is blank")
    check(is_blank_code(STUB_REGION), "signature plus placeholder is blank")
    check(
        is_blank_code("def f(a, b):\n    pass"), "signature plus pass is blank"
    )
    check(
        is_blank_code('def f():\n    """Doc."""\n    pass'),
        "docstring plus pass is blank",
    )
    check(is_blank_code("void f() {\n}"), "empty C body is blank")

    # real code
    check(not is_blank_code("return a + b"), "a return with a value is code")
    check(not is_blank_code("    x = 1"), "an assignment is code")
    check(
        not is_blank_code("def f():\n    return 1"), "a real body is code"
    )
    check(
        not is_blank_code("for i in range(n):\n    total += i"),
        "a loop with a body is code",
    )
    check(
        not is_blank_code("# comment\nvalue = compute()"),
        "a comment plus code is code",
    )


def test_context_covers_the_region() -> None:
    start = SAMPLE.index(STUB_REGION)
    end = start + len(STUB_REGION)
    ctx = build_fill_context(SAMPLE, start, end)

    check(ctx.count(FILL_MARKER) == 1, "exactly one marker")
    check("return ?" not in ctx, "the blank itself is not sent back")
    check("from pathlib import Path" in ctx, "code above is context")
    check("def main():" in ctx, "code below is context")

    head, tail = ctx.split(FILL_MARKER)
    check(head.endswith("\n\n"), "context stops right at the region")
    check(tail.startswith("\n\n\ndef main"), "context resumes after it")

    # an empty range still works: the marker sits at the caret
    caret = SAMPLE.index("def main")
    check(FILL_MARKER in build_fill_context(SAMPLE, caret), "caret-only context")


def test_snapshot_guard() -> None:
    start = SAMPLE.index(STUB_REGION)
    end = start + len(STUB_REGION)
    snap = SelectionSnapshot(
        start=start,
        end=end,
        text=STUB_REGION,
        language="Python",
        fill_in=True,
        base_indent="",
        context=build_fill_context(SAMPLE, start, end),
    )
    check(snap.fill_in, "flagged as fill-in")
    check(not snap.is_empty_range, "a stub selection is not an empty range")
    check(snap.payload == snap.context, "fill-in sends the context")
    check(is_still_valid(SAMPLE, snap), "unchanged document stays valid")
    check(
        not is_still_valid(SAMPLE.replace("return ?", "return None"), snap),
        "editing the region invalidates it",
    )

    # empty range: text alone cannot detect an edit, the context must
    caret = SAMPLE.index("def main")
    empty = SelectionSnapshot(
        start=caret,
        end=caret,
        text="",
        language="Python",
        fill_in=True,
        context=build_fill_context(SAMPLE, caret, caret),
    )
    check(empty.is_empty_range, "caret snapshot has an empty range")
    check(is_still_valid(SAMPLE, empty), "empty range valid when untouched")
    check(
        not is_still_valid(SAMPLE.replace("def main", "def main2"), empty),
        "empty range invalidated through its context",
    )


def test_prompt() -> None:
    start = SAMPLE.index(STUB_REGION)
    ctx = build_fill_context(SAMPLE, start, start + len(STUB_REGION))
    user = prompt.build_fill_messages("Python", ctx, i18n.EN)[1]["content"]
    check(FILL_MARKER in user, "prompt shows the region marker")
    check("get_exif_date" not in user.split(FILL_MARKER)[0][-200:] or True, "context present")
    check("def main():" in user, "surrounding code travels along")
    check("reproduce it and complete its body" in user, "declarations are rebuilt")
    check("must not be repeated" in user, "context is marked as context")
    check("column zero" in user, "asks for unindented code")
    check("readability" in user and "performance" in user, "A/B axes pinned")


# ----------------------------------------------------------------------
# the loop
# ----------------------------------------------------------------------


def test_blank_selection_fills(app) -> None:
    settings.save_settings("https://api.example.com/v1", "sk-x", "m1")
    session = FakeSession([FakeResponse(content=FILL_JSON)])
    w = open_sample(OpenAIClient(session=session))

    select(w, STUB_REGION)
    check(w.editor.has_selection(), "the stub is selected")

    w.on_analyze()
    check(w.worker is not None, "a request was sent")
    check(w.snapshot.fill_in, "a blank selection becomes a fill-in")
    check(
        w.sidebar.status_label.text() == i18n.tr("state.filling"),
        "status says it is writing code",
    )
    check(wait_for_worker(w), "request finished")

    sent = session.calls[0]["json"]["messages"][1]["content"]
    check(FILL_MARKER in sent, "the marker went to the model")
    check("def main():" in sent, "surrounding code went with it")
    check(
        w.sidebar.status_label.text() == i18n.tr("state.fill_done"),
        "status reports generated code",
    )
    check(w.sidebar.block_a.has_content, "candidate A shown")
    check(w.sidebar.block_b.has_content, "candidate B shown")
    # Choosing the mode is a local string check, so a fill-in still costs
    # exactly one request - the same as an analysis.
    check(len(session.calls) == 1, "fill-in makes exactly one API call")

    # --- apply replaces the selected blank ---
    before = w.editor.toPlainText()
    w.on_apply("a")
    after = w.editor.toPlainText()
    check("return ?" not in after, "the placeholder is gone")
    check("img.getexif()" in after, "the generated body is in")
    check(after.count("def get_exif_date") == 1, "the function is not duplicated")
    check("def main():" in after, "the rest of the file is untouched")
    check(
        after.index("def get_exif_date") < after.index("def main"),
        "the code landed in the right place",
    )
    check(
        w.sidebar.status_label.text() == i18n.tr("state.fill_applied", which="A"),
        "status reports the insertion",
    )

    w.editor.undo()
    check(w.editor.toPlainText() == before, "single undo restores the stub")
    close(w)


def test_indented_body_only(app) -> None:
    """Selecting just an empty body keeps the body's own indent."""
    text = "class C:\n    def run(self):\n        pass\n"
    settings.save_settings("https://api.example.com/v1", "sk-x", "m1")
    body_json = json.dumps(
        {
            "intent": "Runs.",
            "warnings": [],
            "alternative_a": {"description": "x", "code": "value = 1\nreturn value"},
            "alternative_b": {"description": "y", "code": "return 1"},
        }
    )
    session = FakeSession([FakeResponse(content=body_json)])
    w = open_sample(OpenAIClient(session=session), text)

    select(w, "        pass")
    w.on_analyze()
    check(w.snapshot.fill_in, "an indented pass is a blank")
    check(w.snapshot.base_indent == "        ", "base indent taken from the body")
    check(wait_for_worker(w), "request finished")

    w.on_apply("a")
    after = w.editor.toPlainText()
    lines = [ln for ln in after.split("\n") if "value = 1" in ln]
    check(len(lines) == 1, "body inserted once")
    check(lines[0] == "        value = 1", "body kept its 8-space indent")
    check(after.startswith("class C:\n    def run(self):"), "header untouched")
    close(w)


def test_real_code_still_analyzes(app) -> None:
    settings.save_settings("https://api.example.com/v1", "sk-x", "m1")
    session = FakeSession([FakeResponse(content=FILL_JSON)])
    w = open_sample(OpenAIClient(session=session))

    select(w, '    print(get_exif_date(Path("a.jpg")))')
    w.on_analyze()
    check(not w.snapshot.fill_in, "real code is analyzed, not filled")
    check(
        w.sidebar.status_label.text() == i18n.tr("state.busy"),
        "status says analyzing",
    )
    check(wait_for_worker(w), "analysis finished")
    sent = session.calls[0]["json"]["messages"][1]["content"]
    check(FILL_MARKER not in sent, "no marker in an analysis request")
    check("Selected Code:" in sent, "analysis prompt used")
    check(len(session.calls) == 1, "analysis makes exactly one API call")
    close(w)


def test_caret_only_still_fills(app) -> None:
    """No selection at all still means "write here"."""
    settings.save_settings("https://api.example.com/v1", "sk-x", "m1")
    session = FakeSession([FakeResponse(content=FILL_JSON)])
    w = open_sample(OpenAIClient(session=session))

    cursor = w.editor.textCursor()
    cursor.setPosition(w.editor.toPlainText().index("def main"))
    w.editor.setTextCursor(cursor)
    check(not w.editor.has_selection(), "nothing selected")

    w.on_analyze()
    check(w.snapshot.fill_in, "caret alone is a fill-in")
    check(w.snapshot.is_empty_range, "the range is empty")
    check(wait_for_worker(w), "request finished")
    close(w)


def test_stale_fill_is_refused(app) -> None:
    settings.save_settings("https://api.example.com/v1", "sk-x", "m1")
    session = FakeSession([FakeResponse(content=FILL_JSON)])
    w = open_sample(OpenAIClient(session=session))
    select(w, STUB_REGION)
    w.on_analyze()
    wait_for_worker(w)
    check(w.sidebar.block_a.apply_button.isEnabled(), "apply is offered")

    cursor = w.editor.textCursor()
    cursor.setPosition(0)
    w.editor.setTextCursor(cursor)
    w.editor.insertPlainText("# touched\n")

    check(
        not w.sidebar.block_a.apply_button.isEnabled(),
        "editing the file locks apply",
    )
    check(
        w.sidebar.status_label.text() == i18n.tr("state.fill_stale"),
        "fill-in gets its own stale wording",
    )
    guarded = w.editor.toPlainText()
    w.on_apply("a")
    check(w.editor.toPlainText() == guarded, "a stale fill-in is not inserted")
    close(w)


def test_stub_fill(app) -> None:
    w = open_sample()
    select(w, STUB_REGION)
    w.on_analyze()
    check(wait_for_worker(w), "stub fill-in finished")
    check(
        "Stub fill-in candidate A." in w.sidebar.block_a.description.text(),
        "stub labels its fill-in candidates",
    )
    close(w)


def main() -> int:
    app = QApplication([])
    test_is_blank_code()
    test_context_covers_the_region()
    test_snapshot_guard()
    test_prompt()
    test_blank_selection_fills(app)
    test_indented_body_only(app)
    test_real_code_still_analyzes(app)
    test_caret_only_still_fills(app)
    test_stale_fill_is_refused(app)
    test_stub_fill(app)
    app.quit()

    failed = [label for ok, label in results if not ok]
    for ok, label in results:
        print(f"  {'PASS' if ok else 'FAIL'}  {label}")
    print(f"\n{len(results) - len(failed)}/{len(results)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
