"""Phase 3 smoke test (offscreen).

Settings dialog (A6), prompt construction (A8/A10), defensive JSON parsing
(A4) and the HTTP-to-error mapping of the OpenAI-compatible client.

No network is used: a fake session stands in for requests.

Run: .venv\\Scripts\\python.exe tests\\smoke_phase3.py
"""

import json
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# Point %APPDATA% at a scratch dir so the real settings file is untouched.
_SCRATCH = tempfile.mkdtemp(prefix="myaide_test_")
os.environ["APPDATA"] = _SCRATCH
for _var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MYAIDE_MODEL"):
    os.environ.pop(_var, None)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import requests  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from ai import parser, prompt  # noqa: E402
from ai.client_base import (  # noqa: E402
    AIAuthError,
    AIConfigError,
    AIConnectionError,
    AIModelError,
    AIParseError,
    AITimeoutError,
)
from ai.client_openai import OpenAIClient  # noqa: E402
from config import settings  # noqa: E402
from core import i18n  # noqa: E402
from ui.main_window import MainWindow  # noqa: E402
from ui.settings_dialog import SettingsDialog  # noqa: E402

HERE = Path(__file__).resolve().parent
results: list[tuple[bool, str]] = []

GOOD_JSON = {
    "intent": "Doubles every element.",
    "warnings": ["push_back reallocates"],
    "alternative_a": {"description": "range for", "code": "for (int v : d) {}"},
    "alternative_b": {"description": "transform", "code": "std::transform(...);"},
}


def check(cond, label: str) -> None:
    results.append((bool(cond), label))


def raises(fn, exc_type, label: str) -> None:
    try:
        fn()
    except exc_type:
        check(True, label)
    except Exception as exc:  # wrong exception type
        check(False, f"{label} (got {type(exc).__name__})")
    else:
        check(False, f"{label} (no exception)")


# ----------------------------------------------------------------------
# fake HTTP
# ----------------------------------------------------------------------


class FakeResponse:
    def __init__(self, status_code=200, payload=None, content=None):
        self.status_code = status_code
        if content is not None:
            payload = {"choices": [{"message": {"content": content}}]}
        self._payload = payload

    def json(self):
        if self._payload is None:
            raise ValueError("no json")
        return self._payload


class FakeSession:
    """Records requests and replays a queued list of responses."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls: list[dict] = []

    def post(self, url, headers=None, json=None, timeout=None):
        self.calls.append(
            {"url": url, "headers": headers, "json": json, "timeout": timeout}
        )
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def configure(base_url="https://api.example.com/v1", key="sk-test", model="m1"):
    settings.save_settings(base_url, key, model)


# ----------------------------------------------------------------------
# A4: parser
# ----------------------------------------------------------------------


def test_parser() -> None:
    raw = json.dumps(GOOD_JSON)
    out = parser.parse_response(raw)
    check(out["intent"] == GOOD_JSON["intent"], "parse plain JSON")
    check(out["alternative_a"]["code"] == "for (int v : d) {}", "parse code field")

    fenced = f"```json\n{raw}\n```"
    check(parser.parse_response(fenced)["intent"], "parse fenced JSON")
    check(parser.parse_response(f"```\n{raw}\n```")["intent"], "parse bare fence")

    chatty = f"Sure! Here is the analysis:\n{raw}\nHope this helps."
    check(parser.parse_response(chatty)["intent"], "parse with surrounding prose")

    # warnings as a single string
    single = dict(GOOD_JSON, warnings="only one")
    check(
        parser.parse_response(json.dumps(single))["warnings"] == ["only one"],
        "warnings string wrapped into a list",
    )
    # warnings missing entirely
    no_warn = {k: v for k, v in GOOD_JSON.items() if k != "warnings"}
    check(
        parser.parse_response(json.dumps(no_warn))["warnings"] == [],
        "missing warnings is empty, not a failure",
    )
    # alternative_b missing
    partial = {k: v for k, v in GOOD_JSON.items() if k != "alternative_b"}
    parsed = parser.parse_response(json.dumps(partial))
    check(parsed["alternative_a"] is not None, "partial keeps A")
    check(parsed["alternative_b"] is None, "partial drops B without failing")
    # empty code means no usable alternative
    empty_code = dict(GOOD_JSON, alternative_b={"description": "x", "code": "  "})
    check(
        parser.parse_response(json.dumps(empty_code))["alternative_b"] is None,
        "blank code treated as absent",
    )
    # intent missing but alternatives present
    no_intent = {k: v for k, v in GOOD_JSON.items() if k != "intent"}
    check(parser.parse_response(json.dumps(no_intent))["intent"] == "", "missing intent")

    # real failures
    raises(lambda: parser.parse_response(""), AIParseError, "empty response fails")
    raises(
        lambda: parser.parse_response("I cannot help with that."),
        AIParseError,
        "prose-only response fails",
    )
    raises(
        lambda: parser.parse_response("{not valid json"),
        AIParseError,
        "broken JSON fails",
    )
    raises(
        lambda: parser.parse_response("[1, 2, 3]"),
        AIParseError,
        "non-object JSON fails",
    )
    raises(
        lambda: parser.parse_response('{"unrelated": 1}'),
        AIParseError,
        "JSON with nothing usable fails",
    )


# ----------------------------------------------------------------------
# A8 / A10: prompt
# ----------------------------------------------------------------------


def test_prompt() -> None:
    messages = prompt.build_messages("C++", "for (int i = 0; ...) {}", i18n.EN)
    check(len(messages) == 2, "prompt has system + user")
    check(messages[0]["role"] == "system", "system message first")
    user = messages[1]["content"]
    check("Language: C++" in user, "prompt names the language")
    check("for (int i = 0; ...) {}" in user, "prompt carries the code")
    check("readability" in user and "performance" in user, "prompt pins A/B axes")
    check("5 to 10 sentences" in user, "prompt asks for a 5-10 sentence intent")
    check(
        "step by step" in user and "assumptions" in user,
        "prompt says what the explanation must cover",
    )
    check(
        "description` fields short" in user,
        "prompt keeps the A/B descriptions short",
    )
    check("English" in user, "prompt asks for English")

    ko = prompt.build_messages("Python", "pass", i18n.KO)[1]["content"]
    check("Korean" in ko, "prompt asks for Korean")
    check("English" not in ko, "prompt does not ask for two languages at once")


# ----------------------------------------------------------------------
# client: HTTP status to error mapping
# ----------------------------------------------------------------------


def test_client_success() -> None:
    configure()
    session = FakeSession([FakeResponse(content=json.dumps(GOOD_JSON))])
    client = OpenAIClient(session=session)
    client.set_response_language(i18n.KO)

    out = client.analyze_code("C++", "for (int i = 0; ...) {}")
    check(out["intent"] == GOOD_JSON["intent"], "client returns parsed result")

    call = session.calls[0]
    check(call["url"].endswith("/chat/completions"), "endpoint path")
    check(
        call["headers"]["Authorization"] == "Bearer sk-test", "bearer token sent"
    )
    check(call["json"]["model"] == "m1", "model sent")
    check(call["json"]["response_format"] == {"type": "json_object"}, "json mode on")
    check(call["timeout"] == settings.REQUEST_TIMEOUT_SEC, "timeout passed")
    check("Korean" in call["json"]["messages"][1]["content"], "output language in prompt")

    # trailing slash on the base URL must not double up
    configure(base_url="https://api.example.com/v1/")
    session2 = FakeSession([FakeResponse(content=json.dumps(GOOD_JSON))])
    OpenAIClient(session=session2).analyze_code("C++", "x")
    check(
        session2.calls[0]["url"] == "https://api.example.com/v1/chat/completions",
        "base URL slash normalized",
    )
    configure()


def test_client_json_mode_fallback() -> None:
    """A server that rejects response_format must be retried without it."""
    configure()
    session = FakeSession(
        [FakeResponse(400), FakeResponse(content=json.dumps(GOOD_JSON))]
    )
    client = OpenAIClient(session=session)
    out = client.analyze_code("C++", "x")
    check(out["intent"] == GOOD_JSON["intent"], "fallback retry succeeds")
    check(len(session.calls) == 2, "exactly one retry")
    check("response_format" not in session.calls[1]["json"], "retry drops json mode")
    check(not client._supports_json_mode, "json mode disabled for later calls")

    # and it must not retry forever on a second 400
    session2 = FakeSession([FakeResponse(400), FakeResponse(400)])
    raises(
        lambda: OpenAIClient(session=session2).analyze_code("C++", "x"),
        AIModelError,
        "second 400 surfaces as a model error",
    )


def test_client_errors() -> None:
    configure()
    cases = [
        (FakeResponse(401), AIAuthError, "401 -> auth error"),
        (FakeResponse(403), AIAuthError, "403 -> auth error"),
        (FakeResponse(404), AIModelError, "404 -> model error"),
        (FakeResponse(500), AIConnectionError, "500 -> connection error"),
        (FakeResponse(504), AITimeoutError, "504 -> timeout error"),
        (requests.Timeout(), AITimeoutError, "socket timeout -> timeout error"),
        (
            requests.ConnectionError(),
            AIConnectionError,
            "socket failure -> connection error",
        ),
    ]
    for response, exc_type, label in cases:
        session = FakeSession([response])
        raises(
            lambda s=session: OpenAIClient(session=s).analyze_code("C++", "x"),
            exc_type,
            label,
        )

    # 200 with a body that is not chat-completions shaped
    session = FakeSession([FakeResponse(200, payload={"unexpected": True})])
    raises(
        lambda: OpenAIClient(session=session).analyze_code("C++", "x"),
        AIParseError,
        "malformed success body -> parse error",
    )

    # unconfigured
    settings.save_settings("", "", "")
    session = FakeSession([FakeResponse(content=json.dumps(GOOD_JSON))])
    client = OpenAIClient(session=session)
    check(not client.is_ready(), "unconfigured client is not ready")
    raises(
        lambda: client.analyze_code("C++", "x"),
        AIConfigError,
        "unconfigured -> config error",
    )
    check(not session.calls, "unconfigured client sends nothing")


# ----------------------------------------------------------------------
# A6: settings dialog and the config gate
# ----------------------------------------------------------------------


def test_settings_dialog(app) -> None:
    # The incomplete-input path opens a modal, which would block offscreen.
    warned: list[str] = []
    original_warning = QMessageBox.warning
    QMessageBox.warning = staticmethod(
        lambda *args, **kwargs: warned.append(args[2] if len(args) > 2 else "")
    )
    try:
        _run_settings_dialog_checks(warned)
    finally:
        QMessageBox.warning = original_warning


def _run_settings_dialog_checks(warned: list[str]) -> None:
    settings.save_settings("", "", "")
    dialog = SettingsDialog()
    check(dialog.base_url_edit.text() == settings.DEFAULT_BASE_URL, "default base URL")
    check(dialog.api_key_edit.echoMode().name == "Password", "API key field masked")

    # incomplete input must not save
    dialog.base_url_edit.setText("https://api.example.com/v1")
    dialog.api_key_edit.setText("")
    dialog.model_edit.setText("m1")
    dialog.on_save()
    check(dialog.result() != SettingsDialog.Accepted, "incomplete input rejected")
    check(not settings.is_configured(), "incomplete input not persisted")
    check(warned == [i18n.tr("settings.incomplete")], "incomplete input warns once")

    dialog.api_key_edit.setText("sk-dialog")
    dialog.on_save()
    check(dialog.result() == SettingsDialog.Accepted, "complete input accepted")
    check(settings.is_configured(), "settings persisted")
    check(settings.load_api_key() == "sk-dialog", "api key round trip")
    check(settings.config_path().parent.name == "myAIDE", "stored under %APPDATA%")

    # values are re-read on the next open
    reopened = SettingsDialog()
    check(reopened.model_edit.text() == "m1", "dialog reloads saved values")

    # environment variables win over the file
    os.environ["MYAIDE_MODEL"] = "env-model"
    check(settings.load_settings()["model"] == "env-model", "env var overrides file")
    del os.environ["MYAIDE_MODEL"]


def test_config_gate(app) -> None:
    """No API settings: analysis is refused and the dialog is offered."""
    settings.save_settings("", "", "")
    session = FakeSession([])
    w = MainWindow(client=OpenAIClient(session=session))
    w._load_file(str(HERE / "sample.cpp"))

    text = w.editor.toPlainText()
    cursor = w.editor.textCursor()
    cursor.setPosition(text.index("    for (int i"))
    cursor.setPosition(text.index("    }") + 5, cursor.MoveMode.KeepAnchor)
    w.editor.setTextCursor(cursor)

    w.on_analyze()
    check(w.worker is None, "no request without settings")
    check(w.sidebar.status_label.text() == i18n.tr("err.config"), "config notice shown")
    check(
        w.sidebar.settings_button.isVisibleTo(w.sidebar), "[Open Settings] offered"
    )
    check(not session.calls, "nothing sent to the network")

    check(w.act_settings in w.menuBar().actions()[0].menu().actions(), "File > Settings")

    w.editor.document().setModified(False)
    w.close()


def test_size_limit(app) -> None:
    """A5: an oversized selection is refused before any request."""
    configure()
    session = FakeSession([])
    w = MainWindow(client=OpenAIClient(session=session))
    w.editor.setPlainText("x = 1\n" * (settings.MAX_SELECTION_LINES + 10))
    w.editor.selectAll()

    w.on_analyze()
    check(w.worker is None, "oversized selection sends nothing")
    check("too large" in w.sidebar.status_label.text(), "size limit notice shown")
    check(w.snapshot is None, "no snapshot kept for a refused request")

    w.editor.document().setModified(False)
    w.close()


def main() -> int:
    app = QApplication([])
    test_parser()
    test_prompt()
    test_client_success()
    test_client_json_mode_fallback()
    test_client_errors()
    test_settings_dialog(app)
    test_config_gate(app)
    test_size_limit(app)
    app.quit()

    failed = [label for ok, label in results if not ok]
    for ok, label in results:
        print(f"  {'PASS' if ok else 'FAIL'}  {label}")
    print(f"\n{len(results) - len(failed)}/{len(results)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
