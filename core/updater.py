"""Update from GitHub Releases.

How a release must look (tools/RELEASING in docs/RELEASING.md):
  tag                v1.1.0                      (any v<number>.<number>[.<number>])
  asset              PPI-FireBot_Setup_1.1.0.exe  (any .exe whose name contains "Setup")
  checksum           the asset's GitHub "digest" (sha256:...) OR a file PPI-FireBot_Setup_1.1.0.exe.sha256
                     OR SHA256SUMS.txt in the same release

The app downloads the Setup .exe over HTTPS from GitHub only, checks its SHA256, and only then starts it.
A release without a checksum is NEVER installed (the app offers to open the release page instead).
The checksum protects against a damaged or swapped download, not against a hacked GitHub account;
the installer itself is not code-signed.
"""
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from . import paths, proc
from . import version as V

API_BASE = "https://api.github.com"
ALLOWED_HOSTS = ("github.com", "api.github.com", "objects.githubusercontent.com",
                 "release-assets.githubusercontent.com")
SETUP_RE = re.compile(r"setup.*\.exe$", re.I)
SIDECAR_NAMES = ("sha256sums.txt", "sha256sums", "checksums.txt", "sha256.txt")
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
HEX64 = re.compile(r"^[0-9a-fA-F]{64}$")
MAX_SETUP_BYTES = 600 * 1024 * 1024
MAX_JSON_BYTES = 4 * 1024 * 1024
MAX_SIDECAR_BYTES = 64 * 1024


class UpdateError(Exception):
    """A problem the user can understand; the message is shown in the app."""


@dataclass
class UpdateInfo:
    tag: str
    version: tuple
    newer: bool
    notes: str = ""
    page_url: str = ""
    asset_name: str = ""
    asset_url: str = ""
    asset_size: int = 0
    sha256: str = ""
    problems: list = field(default_factory=list)


# ---------- version numbers ----------
def parse_version(text):
    """'v1.2.3' -> (1, 2, 3, 0). None when there is no number."""
    m = re.match(r"^\s*[vV]?(\d+)\.(\d+)(?:\.(\d+))?(?:\.(\d+))?", text or "")
    if not m:
        return None
    return tuple(int(g) if g else 0 for g in m.groups())


def version_text(parts):
    parts = list(parts)
    while len(parts) > 3 and parts[-1] == 0:
        parts.pop()
    return ".".join(str(p) for p in parts)


# ---------- network ----------
def api_base():
    return os.environ.get(V.ENV_PREFIX + "UPDATE_API", "").rstrip("/") or API_BASE


def _test_override():
    return bool(os.environ.get(V.ENV_PREFIX + "UPDATE_API"))


def host_allowed(url):
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if _test_override():
        base = urlparse(api_base())
        if host == (base.hostname or "").lower():
            return True
    return parsed.scheme == "https" and host in ALLOWED_HOSTS


def _open(url, timeout, opener=None):
    if not host_allowed(url):
        raise UpdateError("Blocked: the update address is not on GitHub.")
    request = urllib.request.Request(url, headers={
        "User-Agent": f"{V.SHORT_NAME}/{V.VERSION}", "Accept": "application/vnd.github+json, */*"})
    try:
        response = (opener or urllib.request.urlopen)(request, timeout=timeout)
        final = getattr(response, "geturl", lambda: url)()          # GitHub redirects downloads to its CDN
        if not host_allowed(final):
            response.close()
            raise UpdateError("Blocked: the download was redirected away from GitHub.")
        return response
    except UpdateError:
        raise
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise UpdateError("No release has been published yet.") from None
        if exc.code in (403, 429):
            raise UpdateError("GitHub is limiting requests right now. Try again later.") from None
        raise UpdateError(f"GitHub answered with error {exc.code}.") from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise UpdateError("Cannot reach GitHub (no internet?).") from exc


def _read_limited(response, limit):
    data = response.read(limit + 1)
    if len(data) > limit:
        raise UpdateError("The answer from GitHub is too large.")
    return data


def _get_json(url, timeout, opener=None):
    with _open(url, timeout, opener) as response:
        try:
            return json.loads(_read_limited(response, MAX_JSON_BYTES).decode("utf-8"))
        except ValueError:
            raise UpdateError("GitHub sent an answer the app cannot read.") from None


# ---------- release parsing ----------
def parse_checksum_text(text, filename):
    """Find the SHA256 of `filename` in text like 'abc...  PPI-FireBot_Setup_1.0.0.exe' (or a bare hash)."""
    bare = [ln.strip() for ln in text.splitlines() if ln.strip()]
    for line in bare:
        parts = line.replace("*", " ").split()
        if len(parts) >= 2 and HEX64.match(parts[0]) and parts[-1].split("/")[-1] == filename:
            return parts[0].lower()
    if len(bare) == 1 and HEX64.match(bare[0].split()[0]):
        return bare[0].split()[0].lower()
    return ""


def _pick_setup(assets):
    setups = [a for a in assets if SETUP_RE.search(str(a.get("name", "")))]
    setups.sort(key=lambda a: a["name"])
    return setups[0] if setups else None


def _asset_digest(asset):
    digest = str(asset.get("digest") or "")
    if digest.lower().startswith("sha256:") and HEX64.match(digest[7:]):
        return digest[7:].lower()
    return ""


def info_from_release(release, current=V.VERSION, timeout=10, opener=None):
    tag = str(release.get("tag_name", ""))
    version = parse_version(tag)
    if version is None:
        raise UpdateError(f"The release name '{tag}' is not a version number.")
    cur = parse_version(current) or (0, 0, 0, 0)
    info = UpdateInfo(tag=tag, version=version, newer=version > cur,
                      notes=str(release.get("body") or "").strip(),
                      page_url=str(release.get("html_url") or ""))
    if release.get("draft") or release.get("prerelease"):
        info.newer = False
        info.problems.append("pre-release ignored")
    assets = release.get("assets") or []
    setup = _pick_setup(assets)
    if setup is None:
        if info.newer:
            info.problems.append("This release has no Setup .exe file.")
        return info
    info.asset_name = os.path.basename(str(setup["name"]))
    info.asset_url = str(setup.get("browser_download_url") or "")
    info.asset_size = int(setup.get("size") or 0)
    info.sha256 = _asset_digest(setup)
    if not info.sha256 and info.newer:
        for a in assets:
            low = str(a.get("name", "")).lower()
            if low == info.asset_name.lower() + ".sha256" or low in SIDECAR_NAMES:
                try:
                    with _open(str(a.get("browser_download_url")), timeout, opener) as response:
                        text = _read_limited(response, MAX_SIDECAR_BYTES).decode("utf-8", "replace")
                    info.sha256 = parse_checksum_text(text, info.asset_name)
                except UpdateError as exc:
                    info.problems.append(str(exc))
                if info.sha256:
                    break
    if info.newer and not info.sha256:
        info.problems.append("This release has no SHA256 checksum, so it cannot be installed from the app.")
    return info


def check_latest(repo=V.UPDATE_REPO, current=V.VERSION, timeout=10, opener=None):
    if not REPO_RE.match(repo or ""):
        raise UpdateError("The GitHub repository name must look like owner/name.")
    release = _get_json(f"{api_base()}/repos/{repo}/releases/latest", timeout, opener)
    if not isinstance(release, dict):
        raise UpdateError("GitHub sent an answer the app cannot read.")
    return info_from_release(release, current, timeout, opener)


# ---------- download and install ----------
def download(info, dest_dir=None, progress=None, cancel=None, timeout=20, opener=None):
    """Download the Setup .exe, verify its SHA256, return the path. Nothing unverified is ever left under the final name."""
    if not info.asset_url:
        raise UpdateError("This release has no Setup .exe file.")
    if not info.sha256:
        raise UpdateError("This release has no SHA256 checksum, so the app will not install it.")
    name = re.sub(r"[^A-Za-z0-9._-]", "_", info.asset_name or "Setup.exe")
    if not name.lower().endswith(".exe"):
        raise UpdateError("The release file is not a Setup .exe.")
    folder = Path(dest_dir) if dest_dir else paths.update_dir()
    folder.mkdir(parents=True, exist_ok=True)
    final, part = folder / name, folder / (name + ".part")
    digest, received = hashlib.sha256(), 0
    try:
        with _open(info.asset_url, timeout, opener) as response, open(part, "wb") as out:
            total = int(response.headers.get("Content-Length") or info.asset_size or 0)
            if total > MAX_SETUP_BYTES:
                raise UpdateError("The download is larger than expected.")
            while True:
                if cancel and cancel():
                    raise UpdateError("Download cancelled.")
                chunk = response.read(64 * 1024)
                if not chunk:
                    break
                received += len(chunk)
                if received > MAX_SETUP_BYTES:
                    raise UpdateError("The download is larger than expected.")
                digest.update(chunk)
                out.write(chunk)
                if progress:
                    progress(received, total)
        if info.asset_size and received != info.asset_size:
            raise UpdateError("The download is incomplete. Try again.")
        if digest.hexdigest().lower() != info.sha256.lower():
            raise UpdateError("The download does not match its SHA256 checksum and was deleted.")
        os.replace(part, final)
        return final
    except UpdateError:
        raise
    except (OSError, TimeoutError) as exc:
        raise UpdateError("The download was interrupted.") from exc
    finally:
        if part.exists():
            try:
                part.unlink()
            except OSError:
                pass


def installer_command(path, silent=True):
    cmd = [str(path)]
    if silent:
        cmd += ["/SILENT", "/NORESTART", "/SUPPRESSMSGBOXES", "/CLOSEAPPLICATIONS", "/RELAUNCH=1"]
    return cmd


def launch_installer(path, silent=True, platform=None, popen=None):
    """Start the verified installer (Windows only). The caller then closes the app."""
    platform = platform or sys.platform
    if platform != "win32":
        raise UpdateError("Installing an update from the app works on Windows only. Open the release page.")
    path = Path(path)
    if path.suffix.lower() != ".exe" or not path.is_file():
        raise UpdateError("The installer file is missing.")
    kw = {"popen": popen} if popen else {}
    return proc.start_background(installer_command(path, silent), detached=True, **kw)


# ---------- when to check ----------
def should_check(settings, now=None):
    if not settings.get("auto_check_updates"):
        return False
    hours = max(1, int(settings.get("check_interval_hours") or 24))
    return (now or time.time()) - float(settings.get("last_update_check") or 0) >= hours * 3600


def check_and_record(settings, opener=None):
    """Check now and remember when. Raises UpdateError (already user-friendly)."""
    try:
        return check_latest(settings.get("update_repo"), V.VERSION, opener=opener)
    finally:
        settings.set(last_update_check=time.time())
