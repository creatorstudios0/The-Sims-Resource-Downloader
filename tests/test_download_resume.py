from io import BytesIO, TextIOWrapper
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import MagicMock, patch

from requests import HTTPError

from TSRDownload import TSRDownload, _print_progress


class DownloadResumeTests(TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.download_path = Path(directory)
        self.part_path = self.download_path / "mod.package.part"
        self.part_path.write_bytes(b"abc")
        self.downloader = TSRDownload(SimpleNamespace(), "")
        self.enterContext(
            patch.object(
                self.downloader,
                "_TSRDownload__getDownloadUrl",
                return_value="https://example.invalid/mod",
            )
        )
        self.enterContext(patch("TSRDownload._print_progress"))

    def mock_download_response(self, status, body, content_range=None, *, content_length=None):
        probe = MagicMock(
            headers={"Content-Disposition": 'attachment; filename="mod.package"'}
        )
        length = len(body) if content_length is None else content_length
        response = MagicMock(status_code=status, headers={"content-length": str(length)})
        if content_range is not None:
            response.headers["Content-Range"] = content_range
        response.__enter__.return_value = response
        response.iter_content.return_value = iter([body])
        return self.enterContext(
            patch.object(self.downloader.session, "get", side_effect=[probe, response])
        )

    def test_full_response_replaces_partial_file(self):
        get = self.mock_download_response(200, b"abcdef")
        path = self.downloader._attemptDownload(str(self.download_path))

        self.assertEqual(get.call_args.kwargs["headers"]["Range"], "bytes=3-")
        self.assertEqual(Path(path).read_bytes(), b"abcdef")
        self.assertFalse(self.part_path.exists())

    def test_matching_partial_response_appends(self):
        self.mock_download_response(206, b"def", "bytes 3-5/6")
        path = self.downloader._attemptDownload(str(self.download_path))

        self.assertEqual(Path(path).read_bytes(), b"abcdef")
        self.assertFalse(self.part_path.exists())

    def test_mismatched_partial_response_preserves_partial_file(self):
        self.mock_download_response(206, b"cdef", "bytes 2-5/6")

        with self.assertRaisesRegex(ValueError, "unexpected Content-Range"):
            self.downloader._attemptDownload(str(self.download_path))

        self.assertEqual(self.part_path.read_bytes(), b"abc")
        self.assertEqual(list(self.download_path.iterdir()), [self.part_path])

    def test_partial_response_with_no_content_range_preserves_partial_file(self):
        self.mock_download_response(206, b"def")

        with self.assertRaisesRegex(ValueError, "unexpected Content-Range"):
            self.downloader._attemptDownload(str(self.download_path))

        self.assertEqual(self.part_path.read_bytes(), b"abc")
        self.assertEqual(list(self.download_path.iterdir()), [self.part_path])

    def test_bounded_partial_response_saves_progress_without_finalizing(self):
        self.mock_download_response(206, b"de", "bytes 3-4/6")

        with self.assertRaisesRegex(ValueError, "Download is incomplete"):
            self.downloader._attemptDownload(str(self.download_path))

        self.assertEqual(self.part_path.read_bytes(), b"abcde")
        self.assertEqual(list(self.download_path.iterdir()), [self.part_path])

        get = self.mock_download_response(206, b"f", "bytes 5-5/6")
        path = self.downloader._attemptDownload(str(self.download_path))

        self.assertEqual(get.call_args.kwargs["headers"]["Range"], "bytes=5-")
        self.assertEqual(Path(path).read_bytes(), b"abcdef")
        self.assertFalse(self.part_path.exists())

    def test_response_body_cannot_extend_beyond_advertised_range(self):
        self.mock_download_response(206, b"defg", "bytes 3-5/6")

        with self.assertRaisesRegex(ValueError, "exceeds Content-Range"):
            self.downloader._attemptDownload(str(self.download_path))

        self.assertEqual(self.part_path.read_bytes(), b"abc")
        self.assertEqual(list(self.download_path.iterdir()), [self.part_path])

    def test_partial_response_with_unknown_total_cannot_finalize(self):
        self.mock_download_response(206, b"def", "bytes 3-5/*")

        with self.assertRaisesRegex(ValueError, "unexpected Content-Range"):
            self.downloader._attemptDownload(str(self.download_path))

        self.assertEqual(self.part_path.read_bytes(), b"abc")
        self.assertEqual(list(self.download_path.iterdir()), [self.part_path])

    def test_short_full_response_is_not_published(self):
        self.mock_download_response(200, b"abc", content_length=6)

        with self.assertRaisesRegex(ValueError, "Download is incomplete"):
            self.downloader._attemptDownload(str(self.download_path))

        self.assertEqual(self.part_path.read_bytes(), b"abc")
        self.assertEqual(list(self.download_path.iterdir()), [self.part_path])

    def test_empty_full_response_is_not_published(self):
        self.mock_download_response(200, b"")

        with self.assertRaisesRegex(ValueError, "Download is incomplete"):
            self.downloader._attemptDownload(str(self.download_path))

        self.assertEqual(list(self.download_path.iterdir()), [self.part_path])

    def test_failed_filename_probe_closes_response(self):
        probe = MagicMock()
        probe.raise_for_status.side_effect = HTTPError("Service unavailable")
        with patch.object(self.downloader.session, "get", return_value=probe) as get:
            with self.assertRaises(HTTPError):
                self.downloader._attemptDownload(str(self.download_path))

        get.assert_called_once()
        probe.close.assert_called_once_with()



class DownloadProgressTests(TestCase):
    def test_legacy_encoding_accepts_redirected_progress(self):
        capture = BytesIO()
        with TextIOWrapper(capture, encoding="cp1252") as stdout:
            with patch("sys.stdout", stdout), patch.dict("TSRDownload.CONFIG", {"colorConsole": False}):
                _print_progress("Mod \u2603.package", 3, 6)
            message = capture.getvalue().decode("cp1252")

        self.assertIn("Mod ?.package", message)
        self.assertIn("[############-------------] 50.0%", message)
