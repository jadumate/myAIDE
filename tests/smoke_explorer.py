"""File explorer smoke test (offscreen).

The explorer is a convenience for opening files. It must not change what
editing or analysis do: still one file, still one selection.

Run: .venv\\Scripts\\python.exe tests\\smoke_explorer.py
"""

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="myaide_exp_")
for _var in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "MYAIDE_MODEL"):
    os.environ.pop(_var, None)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtGui import QTextCursor  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from ai.client_mock import MockClient  # noqa: E402
from ai.client_openai import OpenAIClient  # noqa: E402
from core import i18n  # noqa: E402
from ui.file_explorer import FileExplorer  # noqa: E402
from ui.main_window import MainWindow  # noqa: E402

HERE = Path(__file__).resolve().parent
results: list[tuple[bool, str]] = []


def check(cond, label: str) -> None:
    results.append((bool(cond), label))


def pump(ms: int = 300) -> None:
    """Let QFileSystemModel finish its asynchronous directory scan."""
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()
    QApplication.processEvents()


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


def same_path(a: str, b: str) -> bool:
    """Qt reports long paths with forward slashes; tempfile gives 8.3 names."""
    return Path(a).resolve() == Path(b).resolve()


def tree_names(explorer: FileExplorer) -> list[str]:
    """Visible entries directly under the tree root."""
    model = explorer.model
    root = explorer.tree.rootIndex()
    return [
        model.fileName(model.index(row, 0, root))
        for row in range(model.rowCount(root))
    ]


def make_sample_folder() -> Path:
    folder = Path(tempfile.mkdtemp(prefix="myaide_tree_"))
    (folder / "alpha.cpp").write_text("int main() {\n    return 0;\n}\n")
    (folder / "beta.py").write_text("def f():\n    return 1\n")
    (folder / "notes.bin").write_bytes(b"\x00\x01\x02")
    sub = folder / "sub"
    sub.mkdir()
    (sub / "gamma.py").write_text("x = 1\n")
    return folder


# ----------------------------------------------------------------------


def test_empty_state(app) -> None:
    w = MainWindow(client=MockClient(delay=0.02))
    check(not w.explorer.has_root(), "starts with no folder")
    check(w.explorer.stack.currentIndex() == 0, "placeholder shown, not the tree")
    check(
        w.explorer.header.text() == i18n.tr("explorer.title"), "generic header"
    )
    check(not w.act_close_folder.isEnabled(), "Close Folder disabled")
    check(w.splitter.count() == 3, "three panes")
    check(w.splitter.widget(0) is w.explorer, "explorer is the left pane")
    close(w)


def test_open_and_filter(app) -> None:
    folder = make_sample_folder()
    w = MainWindow(client=MockClient(delay=0.02))

    check(w.explorer.set_root(str(folder)), "set_root accepts a folder")
    check(not w.explorer.set_root(str(folder / "alpha.cpp")), "set_root rejects a file")
    pump()

    names = tree_names(w.explorer)
    check("alpha.cpp" in names, "source file listed")
    check("beta.py" in names, "python file listed")
    check("sub" in names, "subfolder listed")
    check("notes.bin" not in names, "unsupported file hidden by default")
    check(w.explorer.header.text() == folder.name, "header shows the folder name")
    check(w.explorer.stack.currentIndex() == 1, "tree shown")

    # show-all toggle
    w.explorer.set_show_all_files(True)
    pump()
    check("notes.bin" in tree_names(w.explorer), "show-all reveals other files")
    w.explorer.set_show_all_files(False)
    pump()
    check("notes.bin" not in tree_names(w.explorer), "filter restored")

    close(w)


def test_open_file_from_tree(app) -> None:
    folder = make_sample_folder()
    w = MainWindow(client=MockClient(delay=0.02))
    w.on_open_folder_path = None  # not used; kept explicit for clarity
    w.explorer.set_root(str(folder))
    pump()

    target = str(folder / "beta.py")
    w.explorer.fileActivated.emit(target)
    check(w.current_path == target, "activating a file opens it")
    check(w.language == "Python", "language detected from the tree file")
    check("def f():" in w.editor.toPlainText(), "content loaded")
    check(not w.editor.document().isModified(), "opened file is not modified")
    check(w.windowTitle().endswith("beta.py"), "title follows the tree")

    # re-activating the same file is a no-op, not a reload
    w.editor.insertPlainText("# edited\n")
    w.explorer.fileActivated.emit(target)
    check("# edited" in w.editor.toPlainText(), "re-activating does not reload")

    close(w)


def test_unsaved_guard(app) -> None:
    """Opening from the tree goes through the same guard as File > Open."""
    folder = make_sample_folder()
    w = MainWindow(client=MockClient(delay=0.02))
    w.explorer.set_root(str(folder))
    pump()

    w.explorer.fileActivated.emit(str(folder / "alpha.cpp"))
    w.editor.insertPlainText("// dirty\n")
    check(w.editor.document().isModified(), "document is dirty")

    # Cancel: the modal would block offscreen, so stand in for it.
    original_exec = QMessageBox.exec
    QMessageBox.exec = lambda self: self.setResult(0)
    try:
        w.explorer.fileActivated.emit(str(folder / "beta.py"))
    finally:
        QMessageBox.exec = original_exec

    check(w.current_path.endswith("alpha.cpp"), "cancel keeps the current file")
    check("// dirty" in w.editor.toPlainText(), "cancel keeps the edit")

    close(w)


def test_selection_sync(app) -> None:
    folder = make_sample_folder()
    w = MainWindow(client=MockClient(delay=0.02))
    w.explorer.set_root(str(folder))
    pump()

    target = str(folder / "alpha.cpp")
    w._load_file(target)
    pump()
    current = w.explorer.tree.currentIndex()
    check(current.isValid(), "tree highlights the open file")
    check(
        same_path(w.explorer.model.filePath(current), target),
        "the highlighted row is the open file",
    )

    # a file outside the shown folder must not crash or mis-highlight
    w._load_file(str(HERE / "sample.cpp"))
    pump()
    check(w.current_path.endswith("sample.cpp"), "outside file still opens")

    close(w)


def test_close_and_toggle(app) -> None:
    folder = make_sample_folder()
    w = MainWindow(client=MockClient(delay=0.02))
    w.show()

    w.on_open_folder = lambda: None  # avoid the folder dialog
    w.explorer.set_root(str(folder))
    w.act_close_folder.setEnabled(True)
    pump()

    w.on_close_folder()
    check(not w.explorer.has_root(), "close folder clears the root")
    check(w.explorer.stack.currentIndex() == 0, "placeholder returns")
    check(not w.act_close_folder.isEnabled(), "Close Folder disabled again")

    # View > Show Explorer
    w.act_show_explorer.setChecked(False)
    check(not w.explorer.isVisibleTo(w), "explorer hidden by the View menu")
    w.act_show_explorer.setChecked(True)
    check(w.explorer.isVisibleTo(w), "explorer shown again")

    close(w)


def test_analysis_still_single_file(app) -> None:
    """The explorer must not change what analysis operates on."""
    folder = make_sample_folder()
    w = MainWindow(client=MockClient(delay=0.02))
    w.explorer.set_root(str(folder))
    pump()

    w.explorer.fileActivated.emit(str(folder / "alpha.cpp"))
    text = w.editor.toPlainText()
    start = text.index("    return 0;")
    cursor = w.editor.textCursor()
    cursor.setPosition(start)
    cursor.setPosition(start + len("    return 0;"), QTextCursor.KeepAnchor)
    w.editor.setTextCursor(cursor)

    w.on_analyze()
    check(wait_for_worker(w), "analysis runs with a folder open")
    check(w.result is not None, "result received")
    check(
        w.snapshot.text == "    return 0;",
        "analysis still uses only the current selection",
    )
    close(w)


def test_stub_is_labelled(app) -> None:
    """A stub answering must be visible on the button, not just in the text."""
    w = MainWindow(client=MockClient(delay=0.02))
    check(w.sidebar.is_stub, "sidebar knows it is a stub")
    check(w.sidebar.analyze_button.text() == i18n.tr("side.analyze_mock"),
          "button reads AI [Mock]")
    check("Mock" in w.sidebar.analyze_button.text(), "the word Mock is visible")
    check("Stub" in w.sidebar.analyze_button.toolTip(), "tooltip explains the stub")
    check(w.sidebar.analyze_button.styleSheet() != "", "button is styled apart")
    close(w)

    real = MainWindow(client=OpenAIClient(session=None))
    check(not real.sidebar.is_stub, "real client is not flagged")
    check(real.sidebar.analyze_button.text() == i18n.tr("side.analyze"),
          "real client button reads AI")
    check(real.sidebar.analyze_button.styleSheet() == "", "no stub styling")
    close(real)


def main() -> int:
    app = QApplication([])
    test_empty_state(app)
    test_open_and_filter(app)
    test_open_file_from_tree(app)
    test_unsaved_guard(app)
    test_selection_sync(app)
    test_close_and_toggle(app)
    test_analysis_still_single_file(app)
    test_stub_is_labelled(app)
    app.quit()

    failed = [label for ok, label in results if not ok]
    for ok, label in results:
        print(f"  {'PASS' if ok else 'FAIL'}  {label}")
    print(f"\n{len(results) - len(failed)}/{len(results)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
