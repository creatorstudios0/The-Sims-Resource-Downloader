"""Console tools run without a TSR account or network."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from tempfile import TemporaryDirectory
from concurrent.futures import Future
import runpy
from threading import Thread, get_ident
from types import SimpleNamespace
import unittest

import pytest

from console_tools import diagnostics, queue_info, resolved_download_folder, build_parser


class ConsoleToolsTests(unittest.TestCase):
    def test_queue_ignores_invalid_and_duplicate_hosts(self):
        with TemporaryDirectory() as temp:
            saved = Path(temp) / "urls.txt"
            saved.write_text("https://www.thesimsresource.com/downloads/details/id/42\n"
                             "https://www.thesimsresource.com/downloads/details/id/42\n"
                             "https://evil.example/downloads/id/43\n")
            info = queue_info(saved)
            self.assertEqual(info["count"], 1)

    def test_missing_queue_is_empty(self):
        with TemporaryDirectory() as temp:
            self.assertEqual(queue_info(Path(temp) / "missing.txt")["count"], 0)

    def test_doctor_validates_worker_range(self):
        with TemporaryDirectory() as temp:
            rows = diagnostics({"maxActiveDownloads": 0}, Path(temp))
            self.assertFalse(rows[-1][-1])

    def test_parser_has_all_tools(self):
        for command in ("doctor", "audit", "queue", "settings"):
            self.assertEqual(build_parser().parse_args([command]).command, command)

    def test_relative_download_path_uses_project(self):
        self.assertTrue(resolved_download_folder({"downloadDirectory": "./Downloads"}).is_absolute())


def test_failed_queue_publication_keeps_previous_file(tmp_path, monkeypatch):
    import main

    queue_file = tmp_path / "urls.txt"
    queue_file.write_text("previous queue", encoding="utf-8")
    monkeypatch.setattr(main, "CURRENT_DIR", str(tmp_path))
    monkeypatch.setitem(main.CONFIG, "saveDownloadQueue", True)
    monkeypatch.setattr(main, "DETAILS_URL", "https://www.thesimsresource.com/downloads/details/id/", raising=False)
    monkeypatch.setattr(main, "runningDownloads", {42: Future()}, raising=False)
    monkeypatch.setattr(main, "downloadQueue", [43], raising=False)
    monkeypatch.setattr(main, "vipItemIds", [44], raising=False)

    def cannot_replace(self, target):
        raise PermissionError("queue file is busy")

    with monkeypatch.context() as blocked:
        blocked.setattr(Path, "replace", cannot_replace)
        with pytest.raises(PermissionError, match="queue file is busy"):
            main.updateUrlFile()
        assert queue_file.read_text(encoding="utf-8") == "previous queue"
        assert list(tmp_path.iterdir()) == [queue_file]

    main.updateUrlFile()
    assert queue_info(queue_file)["urls"] == [main.DETAILS_URL + str(item) for item in (42, 43, 44)]


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig"])
def test_console_resumes_queue_and_records_completion_on_main_thread(tmp_path, monkeypatch, encoding):
    import clipboard
    import config
    import concurrent.futures
    import time
    import TSRSession
    from TSRUrl import TSRUrl
    from logger import logger

    details = "https://www.thesimsresource.com/downloads/details/id/"
    queue_file = tmp_path / "urls.txt"
    queue_file.write_text(f"{details}42\n{details}43", encoding=encoding)
    submitted = []
    completion_threads = []

    class WorkerFuture(Future):
        def add_done_callback(self, fn):
            worker = Thread(target=fn, args=(self,))
            worker.start()
            worker.join()

    class CompletedDownloads:
        def __init__(self, max_workers):
            pass

        def submit(self, download, url, *args):
            submitted.append(url.itemId)
            future = WorkerFuture()
            future.set_result((url, True))
            return future

        def shutdown(self, wait):
            pass

    def stop_console(_delay):
        raise KeyboardInterrupt

    def track_completion(message):
        if message == "Removing 42 from queue":
            completion_threads.append(get_ident())

    monkeypatch.setattr(config, "CURRENT_DIR", str(tmp_path))
    monkeypatch.setitem(config.CONFIG, "downloadDirectory", str(tmp_path))
    monkeypatch.setitem(config.CONFIG, "saveDownloadQueue", True)
    monkeypatch.setattr(TSRSession, "TSRSession", lambda _: SimpleNamespace(tsrdlsession="test-session"))
    monkeypatch.setattr(TSRUrl, "isVipExclusive", lambda self: self.itemId == 43)
    monkeypatch.setattr(clipboard, "paste", lambda: "")
    monkeypatch.setattr(concurrent.futures, "ThreadPoolExecutor", CompletedDownloads)
    monkeypatch.setattr(time, "sleep", stop_console)
    monkeypatch.setattr(logger, "debug", track_completion)
    runpy.run_path(str(Path(__file__).resolve().parents[1] / "src" / "main.py"), run_name="__main__")

    assert submitted == [42]
    assert completion_threads == [get_ident()]
    assert queue_info(queue_file)["urls"] == [f"{details}43"]


if __name__ == "__main__":
    unittest.main()
