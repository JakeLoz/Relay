"""GitHub release discovery and integrity checks for the Windows edition of Relay."""
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
from typing import NamedTuple
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


RELEASES = "https://github.com/JakeLoz/Relay/releases"
LATEST = "https://api.github.com/repos/JakeLoz/Relay/releases/latest"
ASSET_HOSTS = {"github.com", "release-assets.githubusercontent.com",
               "objects.githubusercontent.com", "github-releases.githubusercontent.com"}
MAX_SETUP = 256 * 1024 * 1024


class UpdateError(Exception):
    """Safe to display. Do not expose signed asset URLs or network exceptions."""


class Cancelled(UpdateError):
    pass


class Release(NamedTuple):
    version: str
    tag: str
    notes: str
    size: int = 0
    digest: str = ""

    @property
    def filename(self):
        return f"Relay-Setup-{self.version}-x64.exe"

    @property
    def url(self):
        return f"{RELEASES}/download/{self.tag}/{self.filename}"


class _Redirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Never redirect the metadata request to another repository. Only GitHub
        # asset downloads can move to the release CDN.
        dest = urlsplit(newurl)
        if req.full_url == LATEST or dest.scheme != "https" or dest.netloc not in ASSET_HOSTS:
            raise UpdateError("GitHub redirected to an unexpected address. Download stopped.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open(url):
    request = Request(url, headers={"User-Agent": "Relay-Update-Check",
                                    "Accept": "application/vnd.github+json" if url == LATEST else "*/*"})
    try:
        return build_opener(_Redirect()).open(request, timeout=15)
    except HTTPError as exc:
        exc.close()
        if exc.code == 404 and url == LATEST:
            return None
        if exc.code in (403, 429):
            raise UpdateError("GitHub limited this request. Try again later.") from None
        raise UpdateError(f"GitHub returned HTTP {exc.code}. Try again later.") from None
    except URLError:
        raise UpdateError("Cannot reach GitHub. Check your connection and try again.") from None


def _version(value):
    if not isinstance(value, str) or not re.fullmatch(r"v?(?:0|[1-9][0-9]{0,7})(?:\.(?:0|[1-9][0-9]{0,7})){2}", value):
        raise UpdateError("The release tag must be a version such as v1.2.3.")
    return tuple(map(int, value.removeprefix("v").split(".")))


def parse_release(data, current):
    if not isinstance(data, dict) or data.get("draft") is not False or data.get("prerelease") is not False:
        raise UpdateError("GitHub did not return a published stable release.")
    tag = data.get("tag_name")
    newer = _version(tag) > _version(current)
    notes = data.get("body")
    notes = notes.strip()[:32000] if isinstance(notes, str) else ""
    release = Release(tag.removeprefix("v"), tag, notes or "No release notes were provided.")
    if not newer:
        return release

    assets = data.get("assets")
    if not isinstance(assets, list):
        raise UpdateError("The release has no Windows installer or checksum.")
    for suffix, limit in (("", MAX_SETUP), (".sha256", 1024)):
        name = release.filename + suffix
        matches = [a for a in assets if isinstance(a, dict) and a.get("name") == name]
        if len(matches) != 1 or matches[0].get("state") != "uploaded":
            raise UpdateError(f"Expected one published {name}. Check again later.")
        item = matches[0]
        size = item.get("size")
        if type(size) is not int or not 0 < size <= limit or item.get("browser_download_url") != release.url + suffix:
            raise UpdateError(f"Unexpected file size or GitHub address for {name}.")
        if not suffix:
            digest = item.get("digest")
            if digest is not None and not re.fullmatch(r"sha256:[0-9a-fA-F]{64}", str(digest)):
                raise UpdateError("GitHub returned an invalid SHA-256 digest.")
            release = release._replace(size=size, digest=digest[7:].lower() if digest else "")
    return release


def check(current):
    response = _open(LATEST)
    if response is None:
        return None
    with response:
        raw = response.read(1024 * 1024 + 1)
    if len(raw) > 1024 * 1024:
        raise UpdateError("GitHub returned too much release data.")
    try:
        return parse_release(json.loads(raw), current)
    except (ValueError, RecursionError):
        raise UpdateError("Could not read the release information from GitHub.") from None


def _cancel_if_requested(cancel):
    if cancel.is_set():
        raise Cancelled("Cancelled. Nothing was installed.")


def discard(path):
    """Only remove the file and empty directory made for this download."""
    try:
        path.unlink(missing_ok=True)
        path.parent.rmdir()
    except OSError:
        pass


def verify(path, release, cancel):
    if path.name != release.filename or path.stat().st_size != release.size:
        raise UpdateError("The installer size or name changed. Download it again.")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            _cancel_if_requested(cancel)
            digest.update(block)
    _cancel_if_requested(cancel)
    if digest.hexdigest() != release.digest:
        raise UpdateError("SHA-256 verification failed. The installer was rejected.")


def download(release, cancel, progress):
    """Fetch the companion checksum and stream the installer into a fresh private directory."""
    if not release.size:
        raise UpdateError("There is no newer Windows release to download.")
    _cancel_if_requested(cancel)
    progress("Reading the published SHA-256 checksum…", 0)
    with _open(release.url + ".sha256") as response:
        raw = response.read(1025)
    pattern = rb"([a-fA-F0-9]{64}) [ *]" + re.escape(release.filename.encode("ascii")) + rb"(?:\r?\n)?"
    match = re.fullmatch(pattern, raw)
    if not match:
        raise UpdateError("The checksum does not identify the expected Relay installer.")
    expected = match[1].decode("ascii").lower()
    if release.digest and expected != release.digest:
        raise UpdateError("GitHub and the published checksum disagree. Download stopped.")
    release = release._replace(digest=expected)
    _cancel_if_requested(cancel)
    path = Path(tempfile.mkdtemp(prefix="Relay-update-")) / release.filename
    try:
        progress("Connecting to GitHub for the installer…", 0)
        total = 0
        with _open(release.url) as response, path.open("xb") as out:
            while block := response.read(256 * 1024):
                _cancel_if_requested(cancel)
                total += len(block)
                if total > release.size:
                    raise UpdateError("The download exceeded the published file size.")
                out.write(block)
                progress(f"{total / release.size:.0%}    ·    {total / 2**20:.1f} of {release.size / 2**20:.1f} MiB",
                         total / release.size)
        _cancel_if_requested(cancel)
        progress("Verifying the saved installer against SHA-256…", 1)
        verify(path, release, cancel)
        if os.name == "nt":
            # Preserve Windows Internet-zone checks when opening a downloaded executable.
            Path(str(path) + ":Zone.Identifier").write_bytes(
                b"[ZoneTransfer]\r\nZoneId=3\r\nHostUrl=" + release.url.encode("ascii") + b"\r\n")
        _cancel_if_requested(cancel)
        return release, path
    except Exception:
        discard(path)
        raise


def open_setup(path):
    """Ask the Windows shell to open the interactive installer with normal zone checks."""
    import sys
    if not getattr(sys, "frozen", False):
        os.startfile(str(path), cwd=str(path.parent))
        return
    # The frozen app's private DLL search directory must not leak into Setup.
    import ctypes
    set_dir = ctypes.windll.kernel32.SetDllDirectoryW
    set_dir.argtypes = [ctypes.c_wchar_p]
    set_dir.restype = ctypes.c_int
    if not set_dir(None):
        raise ctypes.WinError()
    try:
        os.startfile(str(path), cwd=str(path.parent))
    finally:
        set_dir(sys._MEIPASS)
