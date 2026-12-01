"""Console tools run without a TSR account or network."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from tempfile import TemporaryDirectory
import unittest
import runpy
import time
from unittest.mock import Mock

import clipboard
import pytest

import config
import TSRSession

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


@pytest.mark.parametrize(("saved", "expected"), [
    (b"\x81", ""),
    (b"\xef\xbb\xbf sample-session \r\n", "sample-session"),
])
def test_console_starts_with_optional_tsr_session(tmp_path, monkeypatch, saved, expected):
    (tmp_path / "session").write_bytes(saved)
    monkeypatch.setattr(config, "CURRENT_DIR", str(tmp_path))
    monkeypatch.setitem(config.CONFIG, "downloadDirectory", str(tmp_path / "Downloads"))
    session = Mock(return_value=Mock(tsrdlsession=""))
    monkeypatch.setattr(TSRSession, "TSRSession", session)
    monkeypatch.setattr(clipboard, "paste", lambda: "")
    monkeypatch.setattr(time, "sleep", Mock(side_effect=KeyboardInterrupt))

    runpy.run_path(str(Path(__file__).resolve().parents[1] / "src" / "main.py"), run_name="__main__")

    session.assert_called_once_with(expected)
    assert (tmp_path / "session").read_bytes() == saved


@pytest.mark.parametrize("request_fails", [False, True])
def test_console_validation_keeps_saved_session_out_of_logs(monkeypatch, caplog, request_fails):
    session_value = "private-test-session"
    client = Mock()
    client.get.return_value.cookies = {}
    client.get.return_value.url = "https://www.thesimsresource.com/downloads/download/itemId/1646133"
    if request_fails:
        client.get.side_effect = [client.get.return_value, TSRSession.requests.exceptions.InvalidHeader(session_value)]
    monkeypatch.setattr(TSRSession.requests, "Session", lambda: client)

    with caplog.at_level("DEBUG", logger=TSRSession.logger.name):
        assert TSRSession.TSRSession(session_value).tsrdlsession == ("" if request_fails else session_value)

    assert client.get.call_args.kwargs["cookies"] == {"tsrdlsession": session_value}
    assert session_value not in caplog.text


if __name__ == "__main__":
    unittest.main()
