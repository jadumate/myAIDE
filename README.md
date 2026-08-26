# myAIDE

A small code editor that asks an AI to explain the code you selected, point
out what might be wrong with it, and offer two concrete rewrites — one that
favours readability, one that favours performance or the idiomatic style of
the language. You pick one, and only the selected region is replaced.

**myAIDE is not an IDE that writes code for you.** The AI never edits
anything on its own. Nothing changes until you press *Apply*, and one
`Ctrl+Z` puts it back.

```
select code  ->  [AI]  ->  intent / warnings / alternative A / B  ->  apply  ->  Ctrl+Z
```

Status: **Alpha v0.1 complete.** Windows 10/11, Python 3.12, PySide6.

---

## Screenshot

```
+----------------------------------+---------------------------------+
| File  Edit  AI                   | AI Analysis        [ EN v ] [AI]|
+----------------------------------+ Language: C++  (from extension) |
|                                  |                                 |
|  std::vector<int> doubled(...) { | Intent                          |
|      std::vector<int> result;    | Doubles each element of `data`  |
|      for (int i = 0; i < ...) {  | and appends it to `result`.     |
|          result.push_back(...);  |                                 |
|      }                           | Warnings                        |
|      return result;              | - repeated push_back causes     |
|  }                               |   repeated reallocation         |
|                                  |                                 |
|                                  | Alternative A (readability)     |
|                                  | [ for (int v : data) { ... } ]  |
|                                  | [ Apply to current code ]       |
|                                  |                                 |
|                                  | Alternative B (performance)     |
|                                  | [ std::transform(...) ]         |
|                                  | [ Apply to current code ]       |
+----------------------------------+---------------------------------+
 UTF-8 | C++ | Ln 6, Col 5 | Sel 3 lines / 87 chars
```

---

## Install

Requires Python 3.12 on Windows. Newer Python versions may not have a
PySide6 wheel yet, so the virtualenv is created explicitly with 3.12.

```bat
git clone https://github.com/Jadumate/myAIDE.git
cd myAIDE
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Run

```bat
myaide                     :: empty document
myaide tests\sample.cpp    :: open a file
myaide /mock               :: stub client, no API key needed
```

`myaide.bat` uses the project virtualenv. Running `python main.py` with the
system interpreter will fail with `ModuleNotFoundError: No module named
'PySide6'`.

## Configure

`File > Settings...` — three fields:

| Field | Example |
|---|---|
| API Base URL | `https://api.openai.com/v1` |
| API Key | `sk-...` |
| Model | any model that returns structured JSON reliably |

Any OpenAI-compatible `/chat/completions` endpoint works; change the base
URL. Environment variables take precedence over the saved file:
`OPENAI_BASE_URL`, `OPENAI_API_KEY`, `MYAIDE_MODEL`.

> **On the API key.** Alpha stores it as plain text in
> `%APPDATA%/myAIDE/settings.json`. This is a deliberate, temporary choice —
> secure storage is a separate review item, and key access is confined to
> two functions (`settings.load_api_key` / `save_api_key`) so the storage
> backend can be swapped without touching anything else. The file is
> `.gitignore`d.

---

## What it does

- **Analyze a selection.** Menu bar `[AI]`, the sidebar `[AI]` button, or
  `Ctrl+Shift+A`. The call runs off the UI thread, so the window stays live.
- **Two distinct alternatives.** The A/B axes are pinned in the prompt;
  without that, models tend to return the same snippet twice.
- **Apply exactly one region.** The suggestion is re-indented to match the
  selection's own indentation before it is inserted.
- **Undo in one step.** The replacement is a single undo unit.
- **Answer language.** The `EN`/`KR` dropdown changes the language the AI
  answers in. The interface itself stays English.

### Deliberately not in Alpha

No project-wide analysis, no multi-file context, no RAG, no autocomplete,
no agent, no automatic edits. Also no line numbers and no syntax
highlighting — Alpha is about making one loop trustworthy, not about
competing with an IDE.

---

## Design notes

Two decisions carry most of the weight:

**The selection is snapshotted, not tracked.** When you press `[AI]`, the
start offset, end offset and exact text are recorded. When you press
*Apply*, that range is compared against the document again. If it no longer
matches — you typed something while the request was in flight — the apply is
refused and you are asked to analyze again. Silently overwriting the wrong
lines is the worst thing this program could do, so it declines rather than
guessing.

**Suggestions are re-indented, never pasted verbatim.** Real code lives
inside functions. The leading whitespace of the selection's first line
becomes the base indent; the suggestion is dedented and re-indented onto it.
Blank lines stay blank.

Provider code is isolated behind one interface:

```python
analyze_code(language, selected_code) -> dict
```

`ui/` never imports a concrete client — only `ai/client_base`. HTTP status
codes never reach the UI; they are mapped to five errors it understands.

```
main.py
ui/     main_window · editor · ai_sidebar · settings_dialog
ai/     client_base · client_openai · client_mock · worker · prompt · parser
core/   selection · indent · language · fileio · i18n
config/ settings
```

---

## Tests

239 offscreen smoke tests, no network and no API key required.

```bat
.venv\Scripts\python.exe tests\smoke_phase1.py   :: editor, files, encoding
.venv\Scripts\python.exe tests\smoke_phase2.py   :: the core loop, via the stub
.venv\Scripts\python.exe tests\smoke_phase3.py   :: parser, prompt, HTTP mapping
.venv\Scripts\python.exe tests\smoke_phase4.py   :: errors, retry, limits, polish
```

The HTTP layer is exercised with a fake session, so the suite never calls a
real endpoint and never touches your real settings file.

## Documents

| File | |
|---|---|
| `IDEA_myAIDE.txt` | original Alpha design (Korean) |
| `SPEC_myAIDE_Alpha_v0.2.txt` | revised spec: what was added and why (Korean) |
| `updates.txt` | development log and remaining work (Korean) |

## Roadmap

Beta 1 is planned around an intent router — EXPLAIN / DEBUG / OPTIMIZE /
REFACTOR / CONVERT / REVIEW — followed by project-wide context. None of it
starts until the Alpha loop is boring and reliable.

## License

MIT — see [LICENSE](LICENSE).
