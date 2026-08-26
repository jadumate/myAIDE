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
    "intent": (
        "Builds a new sequence in which every element of the input is "
        "doubled. The fragment reads from the vector `data` and appends to "
        "`result`, which is expected to already exist in the surrounding "
        "scope. It walks `data` by index, from 0 up to but not including "
        "`data.size()`, so every element is visited exactly once and the "
        "original order is preserved. On each step it reads `data[i]`, "
        "multiplies it by two, and pushes the product onto the back of "
        "`result`. Nothing is removed or reordered, and `data` itself is "
        "left untouched. The loop has no early exit and no error handling, "
        "so an empty input simply produces no appends. It assumes `result` "
        "is a container supporting push_back and that the doubled values "
        "still fit in the element type."
    ),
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
    "intent": (
        "This is the stub explanation, shown in place of a real analysis. "
        "It is deliberately several sentences long so the sidebar layout "
        "can be checked without spending an API call. The real client "
        "returns the same shape: what the code produces, the inputs it "
        "reads, the outputs or side effects it causes, and how it gets "
        "there step by step. It also covers control flow that is not "
        "obvious at a glance and the assumptions the fragment makes. "
        "Nothing here reflects the code you actually selected."
    ),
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
    is_stub = True

    def __init__(self, mode: str | None = None, delay: float = MOCK_DELAY_SEC):
        self.mode = mode or os.environ.get("MYAIDE_MOCK_MODE", "ok")
        self.delay = delay
        self.response_language = i18n.output_language()

    def fill_code(self, language: str, context: str) -> dict:
        result = self.analyze_code(language, context)
        if result.get("alternative_a"):
            result["alternative_a"] = dict(
                result["alternative_a"], description="Stub fill-in candidate A."
            )
        if result.get("alternative_b"):
            result["alternative_b"] = dict(
                result["alternative_b"], description="Stub fill-in candidate B."
            )
        return result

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
