from pathlib import Path
from unittest.mock import Mock
import sys

import pytest

if sys.platform != "win32":
    pytest.skip("The classic desktop app is Windows-only.", allow_module_level=True)

import desktop


@pytest.mark.parametrize("custom_mods", [False, True])
def test_classic_uses_the_saved_mods_folder(tmp_path, monkeypatch, custom_mods):
    game = tmp_path / "game"
    (game / "Tray").mkdir(parents=True)
    mods = tmp_path / "custom-mods" if custom_mods else game / "Mods"
    mods.mkdir()
    source = tmp_path / "outfit.package"
    source.write_bytes(b"outfit")

    app = desktop.DesktopApp.__new__(desktop.DesktopApp)
    app.root = Mock()
    app.state = {"game": str(game)}
    app.settings = {"mods": str(mods)} if custom_mods else {}
    app.batches = {}
    app.game_var = Mock()
    app.game_var.get.return_value = str(game)
    app.game_labels = {"Mods": Mock(), "Tray": Mock()}
    app.selected_library = Mock(return_value=("outfit", {"path": str(source)}))
    app.persist = Mock()
    app.refresh = Mock()
    app.feedback = Mock()
    table = Mock()
    app.table = Mock(return_value=table)
    monkeypatch.setattr(desktop.tk, "Toplevel", Mock())
    monkeypatch.setattr(desktop.ttk, "Label", Mock())
    button = Mock()
    monkeypatch.setattr(desktop.ttk, "Button", button)
    open_folder = Mock()
    monkeypatch.setattr(desktop.os, "startfile", open_folder)

    app.show_game_paths()
    app.open_game_subfolder("Mods")
    app.preview_install()
    button.call_args.kwargs["command"]()

    app.game_labels["Mods"].configure.assert_called_once_with(text=str(mods))
    app.game_labels["Tray"].configure.assert_called_once_with(text=str(game / "Tray"))
    open_folder.assert_called_once_with(str(mods))
    table.insert.assert_called_once_with("", "end", values=(source.name, mods.name, "Copy"))
    assert (mods / source.name).read_bytes() == b"outfit"
    assert Path(next(iter(app.batches.values()))["files"][0]["path"]) == mods / source.name


@pytest.mark.parametrize("invalid_contents", [None, b"\xff"], ids=["missing-file", "invalid-utf8"])
def test_classic_reports_unreadable_link_lists(tmp_path, monkeypatch, invalid_contents):
    path = tmp_path / "links.txt"
    if invalid_contents is not None:
        path.write_bytes(invalid_contents)
    app = desktop.DesktopApp.__new__(desktop.DesktopApp)
    app.review_text = Mock()
    show_error = Mock()
    monkeypatch.setattr(desktop.filedialog, "askopenfilename", lambda **kwargs: str(path))
    monkeypatch.setattr(desktop.messagebox, "showerror", show_error)

    app.import_links()
    app.review_text.assert_not_called()
    show_error.assert_called_once()

    link = "https://www.thesimsresource.com/downloads/123/"
    path.write_text(link, encoding="utf-8-sig")
    app.import_links()
    app.review_text.assert_called_once_with(link)
