"""GitHub updater against a fake GitHub server on this computer."""
import hashlib
import sys
import time

import pytest

from core import updater
from core import version as V
from core.settings import Settings
from core.updater import UpdateError


def test_version_parsing():
    assert updater.parse_version("v1.2.3") == (1, 2, 3, 0)
    assert updater.parse_version("1.10") == (1, 10, 0, 0)
    assert updater.parse_version("1.10.0") > updater.parse_version("1.9.9")
    assert updater.parse_version("nightly") is None
    assert updater.version_text((1, 2, 3, 0)) == "1.2.3"


def test_hosts():
    assert updater.host_allowed("https://api.github.com/x")
    assert updater.host_allowed("https://objects.githubusercontent.com/x")
    assert not updater.host_allowed("http://github.com/x")            # no plain http
    assert not updater.host_allowed("https://evil.example.com/x")
    assert not updater.host_allowed("https://github.com.evil.com/x")


def test_newer_release_with_sidecar(github):
    sha, name = github.release("v1.1.0")
    info = updater.check_latest("o/r", "1.0.0")
    assert info.newer and info.sha256 == sha and info.asset_name == name and not info.problems
    assert info.notes == "Fixes and news"


def test_digest_field_is_used_without_downloading_a_sidecar(github):
    sha, _ = github.release("v1.1.0", sidecar=False, digest=True)
    info = updater.check_latest("o/r", "1.0.0")
    assert info.sha256 == sha
    assert not any(h.endswith(".sha256") for h in github.hits)


def test_same_or_older_version_is_not_an_update(github):
    github.release("v1.0.0")
    assert not updater.check_latest("o/r", "1.0.0").newer
    github.release("v0.9.0")
    assert not updater.check_latest("o/r", "1.0.0").newer


def test_prerelease_ignored(github):
    github.release("v2.0.0", prerelease=True)
    assert not updater.check_latest("o/r", "1.0.0").newer


def test_release_without_checksum_cannot_be_installed(github):
    github.release("v1.1.0", sidecar=False)
    info = updater.check_latest("o/r", "1.0.0")
    assert info.newer and not info.sha256 and info.problems
    with pytest.raises(UpdateError, match="checksum"):
        updater.download(info)


def test_release_without_setup_file(github):
    github.add("/repos/o/r/releases/latest", {"tag_name": "v1.1.0", "assets": []})
    info = updater.check_latest("o/r", "1.0.0")
    assert info.newer and info.problems and not info.asset_url


def test_download_verifies_and_reports_progress(github, tmp_path):
    github.release("v1.1.0")
    info = updater.check_latest("o/r", "1.0.0")
    seen = []
    path = updater.download(info, tmp_path / "dl", progress=lambda a, b: seen.append((a, b)))
    assert path.read_bytes() == b"installer-bytes" * 1000
    assert seen and seen[-1][0] == len(b"installer-bytes" * 1000)
    assert list((tmp_path / "dl").glob("*.part")) == []


def test_wrong_checksum_is_refused_and_deleted(github, tmp_path):
    github.release("v1.1.0")
    info = updater.check_latest("o/r", "1.0.0")
    info.sha256 = hashlib.sha256(b"other").hexdigest()
    with pytest.raises(UpdateError, match="does not match"):
        updater.download(info, tmp_path / "dl")
    assert list((tmp_path / "dl").iterdir()) == []


def test_incomplete_download_is_refused(github, tmp_path):
    github.release("v1.1.0", size=999999999)
    info = updater.check_latest("o/r", "1.0.0")
    with pytest.raises(UpdateError, match="incomplete"):
        updater.download(info, tmp_path / "dl")
    assert list((tmp_path / "dl").iterdir()) == []


def test_cancel_stops_download(github, tmp_path):
    github.release("v1.1.0")
    info = updater.check_latest("o/r", "1.0.0")
    with pytest.raises(UpdateError, match="cancelled"):
        updater.download(info, tmp_path / "dl", cancel=lambda: True)
    assert list((tmp_path / "dl").iterdir()) == []


def test_download_from_other_host_is_blocked(tmp_path):
    info = updater.UpdateInfo("v9", (9, 0, 0, 0), True, asset_name="PPI_Setup.exe",
                              asset_url="https://evil.example.com/PPI_Setup.exe", sha256="a" * 64)
    with pytest.raises(UpdateError, match="not on GitHub"):
        updater.download(info, tmp_path)


def test_redirect_away_from_github_is_blocked(monkeypatch):
    monkeypatch.delenv("PPIFB_UPDATE_API", raising=False)

    class Resp:
        closed = False
        def geturl(self): return "https://evil.example.com/file"
        def close(self): self.closed = True

    resp = Resp()
    with pytest.raises(UpdateError, match="redirected"):
        updater._open("https://github.com/o/r/releases/download/v1/x.exe", 5, opener=lambda r, timeout: resp)
    assert resp.closed


def test_unusual_file_names_cannot_escape_the_folder(tmp_path):
    info = updater.UpdateInfo("v9", (9, 0, 0, 0), True, asset_name="Setup.exe",
                              asset_url="https://github.com/x", sha256="a" * 64)
    info.asset_name = "..\\..\\evil Setup.exe"
    with pytest.raises(UpdateError):                              # blocked by host/network; never writes outside
        updater.download(info, tmp_path / "dl", opener=lambda r, timeout: (_ for _ in ()).throw(OSError()))
    assert not (tmp_path / "evil").exists()


def test_no_release_and_network_errors_are_friendly(github, monkeypatch):
    with pytest.raises(UpdateError, match="No release"):
        updater.check_latest("o/none", "1.0.0")
    github.add("/repos/o/r/releases/latest", b"not json")
    with pytest.raises(UpdateError, match="cannot read"):
        updater.check_latest("o/r", "1.0.0")
    monkeypatch.setenv("PPIFB_UPDATE_API", "http://127.0.0.1:9")   # nothing listens there
    with pytest.raises(UpdateError, match="Cannot reach GitHub"):
        updater.check_latest("o/r", "1.0.0", timeout=2)


def test_rate_limit_message(github):
    github.add("/repos/o/r/releases/latest", b"{}", status=403)
    with pytest.raises(UpdateError, match="limiting"):
        updater.check_latest("o/r", "1.0.0")


def test_bad_repo_name_is_rejected():
    for bad in ("", "nonsense", "a/b/c", "a b/c", "../x"):
        with pytest.raises(UpdateError):
            updater.check_latest(bad)


def test_checksum_text_formats():
    h = "ab" * 32
    assert updater.parse_checksum_text(f"{h}  Setup.exe\n", "Setup.exe") == h
    assert updater.parse_checksum_text(f"{h} *Setup.exe\n", "Setup.exe") == h
    assert updater.parse_checksum_text(f"{'cd'*32}  Other.exe\n{h}  Setup.exe\n", "Setup.exe") == h
    assert updater.parse_checksum_text(h + "\n", "Setup.exe") == h
    assert updater.parse_checksum_text(f"{h}  Other.exe\n{h}  More.exe\n", "Setup.exe") == ""
    assert updater.parse_checksum_text("garbage", "Setup.exe") == ""


def test_installer_command_and_windows_only(tmp_path):
    exe = tmp_path / "PPI-FireBot_Setup_1.1.0.exe"
    exe.write_bytes(b"x")
    cmd = updater.installer_command(exe)
    assert cmd[0] == str(exe) and "/SILENT" in cmd and "/RELAUNCH=1" in cmd and "/CLOSEAPPLICATIONS" in cmd
    with pytest.raises(UpdateError, match="Windows only"):
        updater.launch_installer(exe, platform="linux")
    with pytest.raises(UpdateError, match="missing"):
        updater.launch_installer(tmp_path / "nope.exe", platform="win32")
    seen = {}
    monkey_platform = sys.platform
    updater.launch_installer(exe, platform="win32", popen=lambda c, **kw: seen.update(cmd=c))
    assert seen["cmd"] == cmd and sys.platform == monkey_platform


def test_when_to_check():
    s = Settings()
    assert updater.should_check(s)                               # never checked
    s.set(last_update_check=time.time())
    assert not updater.should_check(s)
    assert updater.should_check(s, now=time.time() + 25 * 3600)
    s.set(auto_check_updates=False)
    assert not updater.should_check(s, now=time.time() + 99 * 3600)


def test_check_and_record_remembers_even_on_failure(github):
    s = Settings()
    s.set(update_repo="o/none")
    with pytest.raises(UpdateError):
        updater.check_and_record(s)
    assert s.get("last_update_check") > 0
    github.release("v99.0.0")
    s.set(update_repo="o/r")
    assert updater.check_and_record(s).newer
