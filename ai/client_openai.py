"""OpenAI-compatible client (SPEC v0.1 section 9 / SPEC v0.2 - A1, A4).

Any server that speaks POST /chat/completions works: change the base URL.
The requests library is used directly rather than a vendor SDK so that HTTP
failures map onto the five UI-facing errors without a second translation
layer.

This module runs on the worker thread, never on the UI thread.
"""

import requests

from ai import parser, prompt
from ai.client_base import (
    AIAuthError,
    AIClient,
    AIConfigError,
    AIConnectionError,
    AIModelError,
    AIParseError,
    AITimeoutError,
)
from config import settings
from core import i18n

# Servers that do not implement response_format reject the request outright.
# We retry once without it rather than giving up. (SPEC v0.2 - A4)
JSON_MODE = {"type": "json_object"}


class OpenAIClient(AIClient):
    def __init__(self, timeout: int | None = None, session=None):
        self.timeout = timeout or settings.REQUEST_TIMEOUT_SEC
        self.response_language = i18n.output_language()
        self._session = session or requests
        self._supports_json_mode = True

    # ------------------------------------------------------------------

    def is_ready(self) -> bool:
        return settings.is_configured()

    def analyze_code(self, language: str, selected_code: str) -> dict:
        return self._request(
            prompt.build_messages(
                language, selected_code, self.response_language
            )
        )

    def fill_code(self, language: str, context: str) -> dict:
        return self._request(
            prompt.build_fill_messages(
                language, context, self.response_language
            )
        )

    def _request(self, messages: list[dict]) -> dict:
        config = settings.load_settings()
        if not (config["api_key"] and config["model"] and config["base_url"]):
            raise AIConfigError()

        response = self._post(config, messages, json_mode=self._supports_json_mode)

        # A server that does not know response_format answers 400.
        if response.status_code == 400 and self._supports_json_mode:
            self._supports_json_mode = False
            response = self._post(config, messages, json_mode=False)

        self._raise_for_status(response)
        return parser.parse_response(self._content_of(response))

    # ------------------------------------------------------------------

    def _post(self, config: dict, messages: list[dict], json_mode: bool):
        payload = {
            "model": config["model"],
            "messages": messages,
            "temperature": 0.2,
        }
        if json_mode:
            payload["response_format"] = JSON_MODE

        url = config["base_url"].rstrip("/") + "/chat/completions"
        headers = {
            "Authorization": f"Bearer {config['api_key']}",
            "Content-Type": "application/json",
        }

        try:
            return self._session.post(
                url, headers=headers, json=payload, timeout=self.timeout
            )
        except requests.Timeout:
            raise AITimeoutError(self.timeout) from None
        except requests.RequestException:
            raise AIConnectionError() from None

    @staticmethod
    def _raise_for_status(response) -> None:
        status = response.status_code
        if status < 400:
            return
        if status in (401, 403):
            raise AIAuthError()
        if status in (404, 400, 422):
            # An unknown model is the common cause of all three here.
            raise AIModelError()
        if status == 408 or status == 504:
            raise AITimeoutError()
        raise AIConnectionError()

    @staticmethod
    def _content_of(response) -> str:
        try:
            data = response.json()
            return data["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError):
            raise AIParseError() from None
