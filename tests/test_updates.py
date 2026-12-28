"""Offline update checks. No HTTP requests, installer execution or personal settings."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.request import Request

import relay
import relay_updates as updates


PAYLOAD = b"sample" * 90000
DIGEST = sha256(PAYLOAD).hexdigest()


def metadata(version="0.2.0"):
    filename = f"Relay-Setup-{version}-x64.exe"
    link = f"{updates.RELEASES}/download/v{version}/{filename}"
    assets = [dict(name=filename, state="uploaded", size=len(PAYLOAD), browser_download_url=link,
                   digest="sha256:" + DIGEST),
              dict(name=filename + ".sha256", state="uploaded", size=105,
                   browser_download_url=link + ".sha256")]
    return dict(tag_name="v" + version, body="New features", assets=assets, draft=False, prerelease=False)


class ReleaseTests(unittest.TestCase):
    def test_preference_defaults_off_and_persists(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.db"
            for expected in (False, True, False):
                history = relay.History(path)
                try:
                    self.assertEqual(history.check_updates_on_start(), expected)
                    history.set_update_checks(not expected)
                finally:
                    history.db.close()

    def test_latest_request_does_not_download(self):
        with patch.object(updates, "_open", return_value=BytesIO(json.dumps(metadata()).encode())) as request:
            release = updates.check("0.1.0")
        request.assert_called_once_with("https://api.github.com/repos/JakeLoz/Relay/releases/latest")
        self.assertEqual((release.version, release.size, release.notes), ("0.2.0", len(PAYLOAD), "New features"))

    def test_first_release_and_rate_limit(self):
        for code in (404, 403, 429, 500):
            with self.subTest(code=code), patch.object(updates, "build_opener") as create:
                create.return_value.open.side_effect = HTTPError(updates.LATEST, code, "error", {}, None)
                if code == 404:
                    self.assertIsNone(updates.check("0.1.0"))
                else:
                    with self.assertRaises(updates.UpdateError):
                        updates.check("0.1.0")

    def test_version_order_and_no_downgrades(self):
        self.assertTrue(updates.parse_release(metadata("0.10.0"), "0.9.9").size)
        for tag in ("0.1.0", "0.0.9"):
            data = metadata(tag)
            data["assets"] = []
            self.assertFalse(updates.parse_release(data, "0.1.0").size)

    def test_invalid_release_and_asset_metadata(self):
        for fields in (dict(draft=True), dict(prerelease=True), dict(tag_name="v1.0.0-rc"),
                       dict(tag_name="../setup"), dict(assets=[]), dict(assets=metadata()["assets"] * 2)):
            with self.subTest(fields=fields), self.assertRaises(updates.UpdateError):
                updates.parse_release({**metadata(), **fields}, "0.1.0")
        for field, value in (("browser_download_url", "https://example.org/wrong.exe"), ("size", -1),
                             ("name", "Other.exe"), ("size", updates.MAX_SETUP+1),
                             ("state", "starter"), ("digest", "invalid")):
            data = metadata()
            data["assets"][0][field] = value
            with self.subTest(field=field), self.assertRaises(updates.UpdateError):
                updates.parse_release(data, "0.1.0")

    def test_redirects_restricted_to_github_release_hosts(self):
        request = Request(metadata()["assets"][0]["browser_download_url"])
        redirect = updates._Redirect().redirect_request
        for url in ("http://github.com/path", "https://github.com.invalid/path",
                    "https://example.org@github.com/file", "https://example.com/file"):
            with self.assertRaises(updates.UpdateError):
                redirect(request, None, 302, "", {}, url)
        with self.assertRaises(updates.UpdateError):
            redirect(Request(updates.LATEST), None, 302, "", {}, "https://github.com/other")
        url = "https://release-assets.githubusercontent.com/path"
        self.assertEqual(redirect(request, None, 302, "", {}, url).full_url, url)


class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.release = updates.parse_release(metadata(), "0.1.0")
        self.checksum = f"{DIGEST}  {self.release.filename}\r\n".encode()
        self.cancel = threading.Event()
        self.folder = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(self.folder) / "download"
        self.enterContext(patch.object(updates.tempfile, "mkdtemp", side_effect=self.make_folder))

    def make_folder(self, **kwargs):
        self.path.mkdir()
        return str(self.path)

    def fetch(self, payload=PAYLOAD, cancel=False):
        events = []
        def progress(text, value):
            events.append((text, value))
            if cancel and value:
                self.cancel.set()
        with patch.object(updates, "_open", side_effect=[BytesIO(self.checksum), BytesIO(payload)]) as request:
            release, path = updates.download(self.release, self.cancel, progress)
        self.assertEqual([c.args[0] for c in request.call_args_list],
                         [release.url + ".sha256", release.url])
        self.assertEqual(events[-1][1], 1)
        return release, path

    def test_recheck_detects_changed_installer(self):
        release, path = self.fetch()
        self.assertEqual(path.read_bytes(), PAYLOAD)
        updates.verify(path, release, self.cancel)
        path.write_bytes(b"x" * len(PAYLOAD))
        with self.assertRaises(updates.UpdateError):
            updates.verify(path, release, self.cancel)
        updates.discard(path)
        self.assertFalse(self.path.exists())

    def test_cancel_removes_partial_download(self):
        with self.assertRaises(updates.Cancelled):
            self.fetch(cancel=True)
        self.assertFalse(self.path.exists())

    def test_truncated_oversized_and_corrupt_downloads(self):
        for payload in (PAYLOAD[:-2], PAYLOAD + b"x", b"X" + PAYLOAD[1:]):
            with self.assertRaises(updates.UpdateError):
                self.fetch(payload)
            self.assertFalse(self.path.exists())

    def test_bad_checksum_rejected_before_downloading_installer(self):
        for value in (b"", b"bad", f"{DIGEST}  not-relay.exe".encode(),
                      self.checksum.replace(DIGEST.encode(), b"f"*64)):
            with patch.object(updates, "_open", return_value=BytesIO(value)) as request:
                with self.assertRaises(updates.UpdateError):
                    updates.download(self.release, self.cancel, lambda *args: None)
                request.assert_called_once_with(self.release.url + ".sha256")
            self.assertFalse(self.path.exists())


class ManagerTests(unittest.TestCase):
    def setUp(self):
        history = relay.History(":memory:")
        self.addCleanup(history.db.close)
        self.app = Mock(root=relay.tk.Tcl(), history=history, compact=False, busy=False,
                        manager=None, unsaved=False, reading=False, closing=False)
        self.manager = relay.UpdateManager(self.app)
        self.addCleanup(self.manager.shutdown)

    def test_startup_is_opt_in_and_does_not_download(self):
        with patch.object(updates, "check", return_value=updates.parse_release(metadata(), "0.1.0")) as check, \
             patch.object(updates, "download") as fetch, patch.object(updates, "open_setup") as launch:
            self.assertIsNone(self.manager.timer)
            self.manager.startup()
            check.assert_not_called()
            self.manager.auto.set(True)
            self.manager.set_auto()
            new = relay.UpdateManager(self.app)
            self.addCleanup(new.shutdown)
            self.assertIsNotNone(new.timer)
            self.app.root.after_cancel(new.timer)
            new.startup()
            self.finish(new)
            check.assert_called_once_with(relay.APP_VERSION)
            self.assertIsNotNone(new.release)
            self.assertIsNone(new.win)
            fetch.assert_not_called()
            launch.assert_not_called()

    def finish(self, manager):
        import time
        deadline = time.monotonic() + 5
        while manager.job and time.monotonic() < deadline:
            manager.poll()
            time.sleep(.005)
        self.assertIsNone(manager.job)

    def test_setup_requires_consent_and_successful_launch_to_close(self):
        manager = self.manager
        manager.release = updates.parse_release(metadata(), "0.1.0")
        folder = self.enterContext(tempfile.TemporaryDirectory())
        manager.path = Path(folder) / manager.release.filename
        manager.path.write_bytes(PAYLOAD)
        self.app.has_drafts.return_value = True
        with patch.object(relay.messagebox, "askyesno", return_value=False) as prompt, \
             patch.object(updates, "open_setup") as launch:
            self.app.busy = True
            manager.primary()
            prompt.assert_not_called()
            self.app.busy = False
            manager.primary()
            self.assertIn("Unsent drafts", prompt.call_args.args[1])
            launch.assert_not_called()
            self.app.close.assert_not_called()
            prompt.return_value = True
            launch.side_effect = OSError("User cancelled")
            manager.primary()
            self.finish(manager)
            self.assertTrue(manager.failed)
            self.app.close.assert_not_called()
            launch.side_effect = None
            manager.primary()
            self.finish(manager)
            self.assertEqual(launch.call_count, 2)
            self.app.close.assert_called_once()
