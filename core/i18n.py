"""UI strings and AI output language.

Two separate concerns live here:

1. UI_STRINGS - every user-visible string in the application.
   The UI is English only. No Korean literals in source or UI.
   They are centralized here so no widget hardcodes its own text.

2. Output language - the language the AI is asked to answer in.
   The EN/KR dropdown at the top right of the sidebar changes this.
   It affects the AI response only, never the UI.
"""

KO = "ko"
EN = "en"
OUTPUT_LANGUAGES = (EN, KO)

# Name handed to the AI in the prompt: "Answer in <name>."
OUTPUT_LANGUAGE_NAME = {KO: "Korean", EN: "English"}

# Label shown in the dropdown.
OUTPUT_LANGUAGE_LABEL = {KO: "KR", EN: "EN"}

UI_STRINGS: dict[str, str] = {
    # --- menus ---
    "menu.file": "&File",
    "menu.open": "&Open File...",
    "menu.open_folder": "Open &Folder...",
    "menu.close_folder": "Close Folder",
    "menu.save": "&Save",
    "menu.save_as": "Save &As...",
    "menu.exit": "E&xit",
    "menu.edit": "&Edit",
    "menu.undo": "&Undo",
    "menu.redo": "&Redo",
    "menu.cut": "Cu&t",
    "menu.copy": "&Copy",
    "menu.paste": "&Paste",
    "menu.view": "&View",
    "menu.show_explorer": "Show &Explorer",
    "menu.show_all_files": "Show &All Files",
    "menu.ai": "AI",
    "menu.settings": "Se&ttings...",
    # --- sidebar ---
    "side.heading": "AI Analysis",
    "side.analyze": "AI",
    "side.analyze_tip": "Analyze the selected code with AI (Ctrl+Shift+A)",
    "side.analyze_mock": "AI [Mock]",
    "side.analyze_mock_tip": (
        "Stub client: canned answers, no API call.\n"
        "Restart without /mock to use the real AI."
    ),
    "side.output_tip": "Language the AI answers in",
    "side.retry": "Retry",
    "side.open_settings": "Open Settings",
    "side.language": "Language: {lang}   (from file extension)",
    "side.output_language": "Output: {lang}",
    "side.intent": "Intent",
    "side.warnings": "Warnings",
    "side.title_a": "Alternative A (readability first)",
    "side.title_b": "Alternative B (performance / idiomatic)",
    "side.apply": "Apply to current code",
    "side.no_warning": "No particular issues were found.",
    "side.no_intent": "No explanation was provided.",
    # --- status (SPEC v0.1 section 17) ---
    "state.busy": "Analyzing...",
    "state.filling": "Writing code for the selection...",
    "state.fill_done": "Generated code for the selection",
    "state.fill_stale": (
        "The code around the selection changed. Please run it again."
    ),
    "state.fill_applied": "Inserted candidate {which}. (Ctrl+Z to undo)",
    "state.done": "Analysis complete",
    "state.stale": "The code changed after the analysis. Please analyze again.",
    "state.applied": "Applied alternative {which}. (Ctrl+Z to undo)",
    "state.select_first": "Select the code you want to analyze first.",
    # --- errors (SPEC v0.1 section 18) ---
    "err.connection": "Cannot connect to the AI server.",
    "err.auth": "API authentication failed.",
    "err.model": "The specified model is not available.",
    "err.timeout": "The AI server did not respond.",
    "err.timeout_sec": "The AI server did not respond. (over {sec}s)",
    "err.parse": "Could not process the AI response.\nPlease try again.",
    "err.config": "AI settings are required.",
    "err.unexpected": "An error occurred during the AI request.\n\n{detail}",
    "err.too_large": (
        "The selection is too large. (max {lines} lines / {chars} chars)\n"
        "Please select a smaller range."
    ),
    # --- explorer ---
    "explorer.title": "Explorer",
    "explorer.empty": "No folder opened.",
    "explorer.open_button": "Open Folder...",
    "explorer.open_title": "Open Folder",
    "explorer.filtered": "Source files only",
    "explorer.all_files": "All files",
    # --- files ---
    "file.open_title": "Open File",
    "file.save_as_title": "Save As",
    "file.filter": "Source files ({exts});;All files (*.*)",
    "file.untitled": "Untitled",
    "file.saved": "Saved.",
    "file.read_error": "Cannot read the file. (unsupported encoding)",
    "file.open_error": "Cannot open the file.\n\n{detail}",
    "file.save_error": "Cannot save the file.\n\n{detail}",
    # --- settings dialog (SPEC v0.2 - A6) ---
    "settings.title": "Settings",
    "settings.base_url": "API Base URL",
    "settings.api_key": "API Key",
    "settings.model": "Model",
    "settings.note": (
        "* The API key is stored in plain text in the local settings file:\n"
        "  {path}"
    ),
    "settings.env_note": (
        "* Environment variables override these values "
        "(OPENAI_BASE_URL / OPENAI_API_KEY / MYAIDE_MODEL)."
    ),
    "settings.save": "Save",
    "settings.cancel": "Cancel",
    "settings.saved": "Settings saved.",
    "settings.incomplete": "Fill in the base URL, API key and model.",
    # --- unsaved-changes modal (SPEC v0.2 - A7) ---
    "confirm.text": "Do you want to save your changes?",
    "confirm.save": "Save",
    "confirm.discard": "Don't Save",
    "confirm.cancel": "Cancel",
    # --- status bar ---
    "status.position": "{enc}   |   {lang}   |   Ln {line}, Col {col}",
    "status.selection": "   |   Sel {lines} lines / {chars} chars",
}

_output_language = EN
_listeners: list = []


def tr(key: str, **kwargs) -> str:
    """Look up a UI string. Unknown keys return the key itself."""
    text = UI_STRINGS.get(key)
    if text is None:
        return key
    return text.format(**kwargs) if kwargs else text


# ----------------------------------------------------------------------
# AI output language
# ----------------------------------------------------------------------


def output_language() -> str:
    return _output_language


def set_output_language(lang: str) -> None:
    """Change the AI output language and notify listeners."""
    global _output_language
    if lang not in OUTPUT_LANGUAGES or lang == _output_language:
        return
    _output_language = lang
    for callback in list(_listeners):
        callback(lang)


def on_output_language_change(callback) -> None:
    _listeners.append(callback)


def clear_listeners() -> None:
    """Drop stale callbacks. Used by tests that build many windows."""
    _listeners.clear()


def output_language_name() -> str:
    """Language name to put in the prompt."""
    return OUTPUT_LANGUAGE_NAME[_output_language]
