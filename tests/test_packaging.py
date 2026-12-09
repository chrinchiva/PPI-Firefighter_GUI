"""Version in one place, scripts, installer script, spec, Inno discovery, build steps."""
import re
import subprocess
import sys
import types
from pathlib import Path

import pytest

import build_windows as B
from core import version as V
from tools import set_version

ROOT = Path(__file__).resolve().parent.parent
BATS = ["Build_Windows.bat", "Build_Installer_Only.bat", "Run_Tests.bat", "run_windows.bat"]


def read(name):
    return (ROOT / name).read_bytes().decode("utf-8")


def test_version_is_the_same_everywhere():
    v = V.VERSION
    assert re.fullmatch(r"\d+\.\d+\.\d+", v)
    assert B.APP_VERSION == v
    assert f'#define MyAppVersion "{v}"' in read("installer/PPI-FireBot.iss")
    assert f"Version: **{v}**" in read("README.md")
    assert f"# PPI FireBot Studio {v} - " in read("run_linux.sh")
    for bat in BATS:
        assert f"title PPI-FireBot {v} - " in read(bat), bat
    assert B.SETUP_NAME == f"PPI-FireBot_Setup_{v}.exe"
    assert f"OutputBaseFilename=PPI-FireBot_Setup_{{#MyAppVersion}}" in read("installer/PPI-FireBot.iss")


def test_set_version_changes_all_places(tmp_path):
    for name, _ in set_version.RULES:
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((ROOT / name).read_bytes())
    changed = set_version.set_version("2.3.4", root=tmp_path)
    assert len(changed) == len(set_version.RULES)
    assert 'VERSION = "2.3.4"' in (tmp_path / "core/version.py").read_text()
    assert 'APP_VERSION = "2.3.4"' in (tmp_path / "build_windows.py").read_text()
    assert b"\r\n" in (tmp_path / "Build_Windows.bat").read_bytes()          # CRLF survives
    assert b"title PPI-FireBot 2.3.4 - " in (tmp_path / "run_windows.bat").read_bytes()
    with pytest.raises(SystemExit):
        set_version.set_version("two", root=tmp_path)


@pytest.mark.parametrize("name", BATS)
def test_bat_files_are_clean(name):
    raw = (ROOT / name).read_bytes()
    assert raw.count(b"\r\n") == raw.count(b"\n"), "every line ends with CRLF"
    assert b"%*" in raw, "arguments are passed on"
    text = raw.decode("ascii")                      # pure ASCII: cmd.exe code pages
    assert "Python 3.10 or newer was not found" in text and "python.org/downloads" in text
    assert "venv" in text and "pip install" in text
    assert "cd /d \"%~dp0\"" in text


def test_build_bats_use_their_own_environment_not_the_system_python():
    assert ".venv-build" in read("Build_Windows.bat") and "requirements-dev.txt" in read("Build_Windows.bat")
    assert "--installer-only" in read("Build_Installer_Only.bat")
    assert ".venv\\Scripts" in read("run_windows.bat")


def test_linux_scripts_are_executable_and_valid():
    for name in ("run_linux.sh", "install_linux_shortcut.sh"):
        assert read(name).startswith("#!/usr/bin/env bash")
        if sys.platform != "win32":                       # Windows has no execute bit; Linux users run: bash run_linux.sh
            assert (ROOT / name).stat().st_mode & 0o111
        assert (sys.platform == "win32" or subprocess.run(["bash", "-n", str(ROOT / name)]).returncode == 0)
    assert b"\r" not in (ROOT / "run_linux.sh").read_bytes()


def test_installer_script_rules():
    iss = read("installer/PPI-FireBot.iss")
    assert "AppId={{0F3284B4-0136-4E5C-819A-E130680613D2}" in iss
    assert "PrivilegesRequired=lowest" in iss and "PrivilegesRequiredOverridesAllowed=dialog" in iss
    assert "desktopicon" in iss and "startup" in iss and "{group}" in iss
    assert "CloseApplications=yes" in iss and "taskkill" in iss.lower()
    assert "RELAUNCH" in iss
    assert "WizardImageFile" in iss and "WizardSmallImageFile" in iss
    assert "PPI-FireBot" in iss and "Run" in iss                      # autostart value is removed on uninstall
    for img in ("wizard_large.bmp", "wizard_small.bmp"):
        assert (ROOT / "installer" / img).is_file()


def test_app_id_is_new_and_differs_from_other_projects():
    guid = re.search(r"AppId=\{\{([0-9A-F-]+)\}", read("installer/PPI-FireBot.iss")).group(1)
    assert re.fullmatch(r"[0-9A-F]{8}(-[0-9A-F]{4}){3}-[0-9A-F]{12}", guid)
    assert guid != "00000000-0000-0000-0000-000000000000"


def test_spec_rules():
    spec = read("PPI-FireBot.spec")
    assert "console=False" in spec and "exclude_binaries=True" in spec and "COLLECT" in spec
    assert 'collect_data_files("customtkinter")' in spec
    assert "version=" in spec and "icon=" in spec and "V.EXE_NAME" in spec
    assert (ROOT / "assets" / "defaults" / "icon.ico").is_file()
    assert (ROOT / "assets" / "lang" / "km.json").is_file()


def test_requirements_cover_the_imports():
    req = read("requirements.txt").lower()
    for pkg in ("customtkinter", "pyserial", "pillow"):
        assert pkg in req
    dev = read("requirements-dev.txt").lower()
    assert "pyinstaller" in dev and "pytest" in dev and "-r requirements.txt" in dev


# ---- Inno Setup discovery and installation ----
def test_inno_search_order():
    env = {"ProgramFiles": r"C:\PF", "ProgramFiles(x86)": r"C:\PF86", "LOCALAPPDATA": r"C:\Local"}
    found = [str(p).replace("\\", "/") for p in B.inno_candidates(env)]
    assert found[0].endswith("PF/Inno Setup 7/ISCC.exe")
    assert found.index(next(p for p in found if "Inno Setup 6" in p)) > found.index(next(p for p in found if "Local" in p and "Setup 7" in p))
    assert any("PF86" in p for p in found) and any("Local/Programs" in p for p in found)


def test_find_iscc_prefers_7_then_6_then_path():
    env = {"ProgramFiles": "/pf"}
    both = lambda p: True
    assert "Inno Setup 7" in str(B.find_iscc(env, exists=both, which=lambda n: None))
    only6 = lambda p: "Inno Setup 6" in str(p)
    assert "Inno Setup 6" in str(B.find_iscc(env, exists=only6, which=lambda n: None))
    assert str(B.find_iscc(env, exists=lambda p: False, which=lambda n: "/x/ISCC.exe")).endswith("ISCC.exe")
    assert B.find_iscc(env, exists=lambda p: False, which=lambda n: None) is None


PAGE = '<a href="https://github.com/jrsoftware/issrc/releases/download/is-7_1_1/innosetup-7.1.1-x64.exe">x64</a>'


def test_official_link_is_found_on_the_download_page():
    assert B.official_installer_url(PAGE).endswith("innosetup-7.1.1-x64.exe")
    with pytest.raises(B.BuildError):
        B.official_installer_url("<html>nothing</html>")


def _ensure(tmp_path, *, signed, link_ok=True, winget_ok=True, installed_after=()):
    calls, state = [], {"found": None}

    def find():
        return state["found"]

    def fake_run(cmd, **kw):
        calls.append(cmd)
        if cmd[0] == "winget" and not winget_ok:
            raise OSError("no winget")
        if cmd[0] in installed_after or (cmd[0] == "winget" and winget_ok and "winget" in installed_after):
            state["found"] = Path("C:/Inno/ISCC.exe")
        return types.SimpleNamespace(returncode=0)

    def download(url, target):
        Path(target).parent.mkdir(parents=True, exist_ok=True)
        Path(target).write_bytes(b"MZ")
        return target

    logs = []
    try:
        result = B.ensure_inno(find=find, fetch_page=lambda u: PAGE, check_link=lambda u: link_ok, download=download,
                               verify=lambda p: signed, run=fake_run, workdir=tmp_path, log=logs.append)
    except B.BuildError as exc:
        result = exc
    return result, calls, logs


def test_unsigned_download_is_never_run(tmp_path):
    result, calls, _ = _ensure(tmp_path, signed=False, winget_ok=False)
    assert isinstance(result, B.BuildError)
    assert not any(str(c[0]).endswith("x64.exe") for c in calls)      # the downloaded file was NOT executed


def test_signed_download_is_run_silently_per_user(tmp_path):
    exe = str(tmp_path / "innosetup-7.1.1-x64.exe")
    result, calls, _ = _ensure(tmp_path, signed=True, installed_after=(exe,))
    assert result == Path("C:/Inno/ISCC.exe")
    cmd = next(c for c in calls if str(c[0]).endswith("x64.exe"))
    assert "/VERYSILENT" in cmd and "/CURRENTUSER" in cmd and "/SUPPRESSMSGBOXES" in cmd


def test_broken_link_falls_back_to_winget(tmp_path):
    result, calls, logs = _ensure(tmp_path, signed=True, link_ok=False, installed_after=("winget",))
    assert result == Path("C:/Inno/ISCC.exe")
    assert calls[0][0] == "winget" and "JRSoftware.InnoSetup" in calls[0]
    assert not any(str(c[0]).endswith("x64.exe") for c in calls)


def test_nothing_works_gives_manual_instructions(tmp_path):
    result, _, _ = _ensure(tmp_path, signed=False, link_ok=False, winget_ok=False)
    assert isinstance(result, B.BuildError) and "isdl.php" in str(result)


def test_signature_check_needs_valid_and_right_publisher():
    def runner(output):
        return lambda *a, **k: types.SimpleNamespace(stdout=output, returncode=0)
    ok = "Valid\nCN=Pyrsys B.V., O=Pyrsys B.V., C=NL\n"
    assert B.signature_ok("x.exe", run=runner(ok))
    assert not B.signature_ok("x.exe", run=runner("Valid\nCN=Somebody Else\n"))
    assert not B.signature_ok("x.exe", run=runner("NotSigned\n\n"))
    assert not B.signature_ok("x.exe", run=runner(""))


def test_build_plan():
    parse = lambda *a: types.SimpleNamespace(installer_only=("--installer-only" in a), skip_tests=("--skip-tests" in a))
    assert B.plan(parse()) == ["tests", "assets", "pyinstaller", "inno"]
    assert B.plan(parse("--skip-tests")) == ["assets", "pyinstaller", "inno"]
    assert B.plan(parse("--installer-only")) == ["inno"]


def test_main_runs_steps_in_order_and_stops_at_first_failure(capsys):
    order = []
    def step(name, fail=False):
        def run():
            order.append(name)
            if fail:
                raise B.BuildError("boom")
        return run
    steps = {n: step(n) for n in ("tests", "assets", "pyinstaller", "inno")}
    assert B.main([], steps) == 0 and order == ["tests", "assets", "pyinstaller", "inno"]
    order.clear()
    steps["pyinstaller"] = step("pyinstaller", fail=True)
    assert B.main([], steps) == 1 and order == ["tests", "assets", "pyinstaller"]
    assert "BUILD FAILED: boom" in capsys.readouterr().out
    order.clear()
    assert B.main(["--installer-only"], {**steps, "inno": step("inno")}) == 0 and order == ["inno"]


def test_inno_step_writes_sha256_file(tmp_path, monkeypatch):
    dist, out = tmp_path / "dist", tmp_path / "out"
    dist.mkdir(); out.mkdir()
    monkeypatch.setattr(B, "DIST", dist)
    monkeypatch.setattr(B, "OUT", out)
    def fake_run(cmd, **kw):
        (out / B.SETUP_NAME).write_bytes(b"setup")
        return types.SimpleNamespace(returncode=0)
    path = B.run_inno(iscc="ISCC.exe", run=fake_run)
    side = (out / (B.SETUP_NAME + ".sha256")).read_text()
    import hashlib
    assert side == f"{hashlib.sha256(b'setup').hexdigest()}  {B.SETUP_NAME}\n" and path.name == B.SETUP_NAME


def test_inno_step_without_dist_says_so(tmp_path, monkeypatch):
    monkeypatch.setattr(B, "DIST", tmp_path / "missing")
    with pytest.raises(B.BuildError, match="does not exist"):
        B.run_inno(iscc="x", run=None)


def test_version_info_numbers():
    assert B.version_tuple("1.2.3") == (1, 2, 3, 0)


def test_release_workflow_matches_updater_expectations():
    wf = read(".github/workflows/release.yml")
    assert "tags" in wf and "v*" in wf and "check_tag.py" in wf
    assert "PPI-FireBot_Setup_*.exe.sha256" in wf and "windows-latest" in wf


def test_wifi_socket_url_handler_is_bundled():
    """Bug from the first Windows run: 'invalid URL, protocol socket not known'.
    pyserial imports serial.urlhandler.protocol_socket by name, so PyInstaller needs it listed."""
    spec = read("PPI-FireBot.spec")
    assert '"serial.urlhandler.protocol_socket"' in spec
    from firebot.link import WIFI_PORT
    assert WIFI_PORT.startswith("socket://")


def test_socket_url_opens_in_development():
    import socket
    import serial
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    port = serial.serial_for_url(f"socket://127.0.0.1:{server.getsockname()[1]}", timeout=0.1)
    try:
        assert port.is_open
    finally:
        port.close()
        server.close()
