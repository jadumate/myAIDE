"""Extension to programming language (SPEC v0.1 section 7)."""

from pathlib import Path

PLAIN_TEXT = "Plain Text"

EXT_MAP = {
    ".c": "C",
    ".cpp": "C++",
    ".cc": "C++",
    ".cxx": "C++",
    ".h": "C/C++ Header",
    ".hpp": "C++ Header",
    ".py": "Python",
    ".js": "JavaScript",
    ".ts": "TypeScript",
    ".java": "Java",
    ".go": "Go",
    ".rs": "Rust",
    ".php": "PHP",
    ".cs": "C#",
}


def detect_language(path: str | None) -> str:
    """Guess the language from the file path. Unknown means plain text."""
    if not path:
        return PLAIN_TEXT
    return EXT_MAP.get(Path(path).suffix.lower(), PLAIN_TEXT)
