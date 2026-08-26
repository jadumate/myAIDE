"""Development stub AI client (SPEC v0.2 section 12, Phase 2).

It completes the core loop with no API cost and no network latency, and it
reproduces the error paths. Set MYAIDE_MOCK_MODE to pick a mode:

    ok (default)  normal response
    timeout       AITimeoutError
    connection    AIConnectionError
    auth          AIAuthError
    model         AIModelError
    parse         AIParseError
    partial       alternative_b missing (this is not a failure)

The stub always answers in English and only reports which output language
was requested, so no non-English text lives in the source. Real localized
answers come from the actual provider in Phase 3.
"""

import os
import time

from ai import client_base
from ai.client_base import (
    AIAuthError,
    AIClient,
    AIConnectionError,
    AIModelError,
    AIParseError,
    AITimeoutError,
)
from config import settings
from core import i18n

MOCK_DELAY_SEC = 1.5

_CPP = {
    "intent": "Doubles each element of `data` and appends it to `result`.",
    "warnings": [
        "For large inputs, repeated push_back causes repeated reallocation "
        "and may hurt performance.",
        "`i` is int while data.size() is unsigned, which may raise a "
        "signed/unsigned comparison warning.",
    ],
    "alternative_a": {
        "description": "Uses a range-based for loop to drop the index.",
        "code": "for (int value : data) {\n    result.push_back(value * 2);\n}",
    },
    "alternative_b": {
        "description": "Reserves capacity and uses an STL algorithm.",
        "code": (
            "result.reserve(result.size() + data.size());\n"
            "std::transform(data.begin(), data.end(),\n"
            "               std::back_inserter(result),\n"
            "               [](int value) { return value * 2; });"
        ),
    },
}

_GENERIC = {
    "intent": "This is where the intent of the selected code goes.",
    "warnings": ["This is a fixed stub response, not a real analysis."],
    "alternative_a": {
        "description": "Readability-first alternative.",
        "code": "# ALTERNATIVE A (stub)\npass",
    },
    "alternative_b": {
        "description": "Performance / idiomatic alternative.",
        "code": "# ALTERNATIVE B (stub)\npass",
    },
}


class MockClient(AIClient):
    def __init__(self, mode: str | None = None, delay: float = MOCK_DELAY_SEC):
        self.mode = mode or os.environ.get("MYAIDE_MOCK_MODE", "ok")
        self.delay = delay
        self.response_language = i18n.output_language()

    def analyze_code(self, language: str, selected_code: str) -> dict:
        time.sleep(self.delay)

        if self.mode == "timeout":
            raise AITimeoutError(settings.REQUEST_TIMEOUT_SEC)
        if self.mode == "connection":
            raise AIConnectionError()
        if self.mode == "auth":
            raise AIAuthError()
        if self.mode == "model":
            raise AIModelError()
        if self.mode == "parse":
            raise AIParseError()

        source = _CPP if language.startswith("C") else _GENERIC
        result = {**client_base.EMPTY_RESULT, **source}

        # Make the [EN]/[KR] toggle observable without shipping sample text
        # in another language.
        requested = i18n.OUTPUT_LANGUAGE_NAME.get(
            self.response_language, self.response_language
        )
        result["intent"] = f"[stub, output language: {requested}] {result['intent']}"

        if self.mode == "partial":
            result["alternative_b"] = None

        return result
