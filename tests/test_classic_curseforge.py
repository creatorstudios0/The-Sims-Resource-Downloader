import json
from queue import SimpleQueue
from types import SimpleNamespace
from unittest.mock import Mock

import desktop
from desktop import DesktopApp


TSR_URL = "https://www.thesimsresource.com/downloads/123"
CURSEFORGE_URL = "https://www.curseforge.com/sims4/example"


def classic_app(tmp_path):
    app = DesktopApp.__new__(DesktopApp)
    package = tmp_path / "sample.package"
    package.touch()
    app.items = {
        "123": {"name": "TSR mod", "url": TSR_URL, "status": "Queued"},
        "cf-42-7": {"name": "CurseForge mod", "url": CURSEFORGE_URL,
                    "source": "CurseForge", "status": "Queued"},
        "cf-42-8": {"name": "Downloaded CurseForge mod", "url": CURSEFORGE_URL,
                    "source": "CurseForge", "status": "Complete", "path": str(package)},
    }
    return app


def test_classic_leaves_interrupted_curseforge_download_for_main_app(tmp_path, monkeypatch):
    shared = classic_app(tmp_path).items
    shared["123"]["status"] = shared["cf-42-7"]["status"] = "Downloading"
    state = tmp_path / "desktop-state.json"
    state.write_text(json.dumps({"legacyImported": True, "game": "", "items": shared}), encoding="utf-8")
    monkeypatch.setattr(desktop, "STATE_PATH", state)
    monkeypatch.setattr(DesktopApp, "build", Mock())
    monkeypatch.setattr(DesktopApp, "refresh", Mock())

    app = DesktopApp(Mock())
    try:
        saved = json.loads(state.read_text(encoding="utf-8"))["items"]
        assert saved["cf-42-7"] == shared["cf-42-7"]
        assert saved["123"]["status"] == "Paused"
    finally:
        app.metadata.shutdown()
        app.transfers.shutdown()


def test_classic_only_displays_tsr_work_in_queue(tmp_path):
    app = classic_app(tmp_path)
    app.search = SimpleNamespace(get=lambda: "")
    app.profile_filter = None
    app.active, app.batches, app.paused = set(), {}, True
    app.queue_tree, app.library_tree, app.install_tree = object(), object(), object()
    app.queue_status = Mock()
    app.update_table = Mock()

    app.refresh()

    queue, library, _ = app.update_table.call_args_list
    assert list(queue.args[1]) == ["123"]
    assert list(library.args[1]) == ["cf-42-8"]


def test_classic_resumes_only_tsr_work(tmp_path, monkeypatch):
    app = classic_app(tmp_path)
    monkeypatch.setattr(desktop, "SESSION_DIR", tmp_path)
    app.active, app.inspections = set(), set()
    app.paused = app.closing = False
    app.events = SimpleQueue()
    app.settings = {"workers": 2, "downloads": str(tmp_path), "organize": False}
    app.schedule, app.persist, app.refresh, app.root = Mock(), Mock(), Mock(), Mock()
    app.transfers = object()

    app.tick()

    assert app.active == {"123"}
    assert app.items["123"]["status"] == "Downloading"
    assert app.items["cf-42-7"]["status"] == "Queued"
    app.schedule.assert_called_once()
    assert app.schedule.call_args.args[4] == TSR_URL


def test_classic_exports_only_links_it_can_import(tmp_path, monkeypatch):
    app = classic_app(tmp_path)
    app.items["123"]["status"] = "Complete"
    app.library_tree = SimpleNamespace(selection=lambda: ("cf-42-8", "123"))
    output = tmp_path / "links.txt"
    monkeypatch.setattr(desktop.filedialog, "asksaveasfilename", lambda **_: str(output))

    app.export_links()

    assert output.read_text(encoding="utf-8").splitlines() == [TSR_URL]
