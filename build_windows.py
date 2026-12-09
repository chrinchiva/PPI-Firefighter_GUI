"""Build the Windows installer:  tests -> PyInstaller -> Inno Setup.

    python build_windows.py                  everything
    python build_windows.py --skip-tests     no pytest run
    python build_windows.py --installer-only reuse dist\\PPI-FireBot, run only Inno Setup

Result: installer_output\\PPI-FireBot_Setup_<version>.exe  and  ...exe.sha256 (upload both to the GitHub release).
"""
import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

APP_VERSION = "1.1.0"          # must equal core/version.py - tools/set_version.py changes both, a test checks it
APP_NAME = "PPI FireBot Studio"
SHORT_NAME = "PPI-FireBot"
COMPANY = "PPI"

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist" / SHORT_NAME
BUILD = ROOT / "build"
ISS = ROOT / "installer" / "PPI-FireBot.iss"
OUT = ROOT / "installer_output"
SETUP_NAME = f"{SHORT_NAME}_Setup_{APP_VERSION}.exe"

INNO_PAGE = "https://jrsoftware.org/isdl.php"
INNO_PUBLISHERS = ("Pyrsys B.V.", "Jordan Russell", "Martijn Laan")     # who signs the official Inno Setup installer
WINGET_ID = "JRSoftware.InnoSetup"


class BuildError(Exception):
    pass


def say(text):
    print(text, flush=True)


# ------------------------------------------------------------------ Inno Setup discovery
def inno_candidates(env=None):
    """ISCC.exe locations in the order they are tried: Inno Setup 7, then 6; Program Files, Program Files (x86),
    %LOCALAPPDATA%\\Programs. The PATH is searched afterwards (see find_iscc)."""
    env = os.environ if env is None else env
    bases = []
    for key in ("ProgramFiles", "ProgramFiles(x86)"):
        if env.get(key):
            bases.append(Path(env[key]))
    if env.get("LOCALAPPDATA"):
        bases.append(Path(env["LOCALAPPDATA"]) / "Programs")
    return [base / f"Inno Setup {ver}" / "ISCC.exe" for ver in (7, 6) for base in bases]


def find_iscc(env=None, exists=lambda p: Path(p).is_file(), which=shutil.which):
    for candidate in inno_candidates(env):
        if exists(candidate):
            return Path(candidate)
    found = which("ISCC.exe") or which("ISCC")
    return Path(found) if found else None


# ------------------------------------------------------------------ Inno Setup download
def official_installer_url(page_text):
    """The x64 installer link on jrsoftware.org/isdl.php."""
    links = re.findall(r'href="(https://[^"]*innosetup-[\d.]+-x64\.exe)"', page_text)
    if not links:
        raise BuildError("No x64 Inno Setup installer link was found on " + INNO_PAGE)
    return links[0]


def http_text(url):
    with urllib.request.urlopen(url, timeout=30) as response:
        return response.read().decode("utf-8", "replace")


def link_works(url):
    request = urllib.request.Request(url, method="HEAD")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return 200 <= response.status < 400
    except OSError:
        return False


def http_download(url, target):
    with urllib.request.urlopen(url, timeout=120) as response, open(target, "wb") as out:
        shutil.copyfileobj(response, out)
    return target


def signature_ok(path, publishers=INNO_PUBLISHERS, run=subprocess.run):
    """True only if Get-AuthenticodeSignature says Valid AND the signer is the Inno Setup publisher."""
    script = ("$s = Get-AuthenticodeSignature -LiteralPath '%s'; "
              "Write-Output $s.Status; Write-Output $s.SignerCertificate.Subject" % str(path).replace("'", "''"))
    result = run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                 capture_output=True, text=True, timeout=120)
    lines = [ln.strip() for ln in (result.stdout or "").splitlines() if ln.strip()]
    if not lines or lines[0] != "Valid":
        return False
    subject = " ".join(lines[1:])
    return any(name.lower() in subject.lower() for name in publishers)


def ensure_inno(find=find_iscc, fetch_page=http_text, check_link=link_works, download=http_download,
                verify=signature_ok, run=subprocess.run, workdir=None, log=say):
    """Return the path of ISCC.exe. Install Inno Setup if it is missing:
    1. official installer from jrsoftware.org (link checked; run ONLY if the signature is Valid and the publisher matches)
    2. winget (JRSoftware.InnoSetup)."""
    iscc = find()
    if iscc:
        return iscc
    log("Inno Setup was not found. Trying the official installer from jrsoftware.org ...")
    try:
        url = official_installer_url(fetch_page(INNO_PAGE))
        if not check_link(url):
            raise BuildError("The download link does not work: " + url)
        folder = Path(workdir or tempfile.mkdtemp(prefix="innosetup_"))
        target = download(url, folder / url.rsplit("/", 1)[-1])
        if not verify(target):
            raise BuildError("The downloaded file is NOT validly signed by the Inno Setup publisher. It was not run.")
        log("Signature is valid. Installing Inno Setup for the current user ...")
        run([str(target), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CURRENTUSER"], check=True)
        iscc = find()
    except (BuildError, OSError, subprocess.SubprocessError) as exc:
        log(f"Official installer route failed: {exc}")
    if iscc:
        return iscc
    log("Trying winget ...")
    try:
        run(["winget", "install", "--id", WINGET_ID, "-e", "--silent",
             "--accept-package-agreements", "--accept-source-agreements"], check=True)
    except (OSError, subprocess.SubprocessError) as exc:
        log(f"winget failed: {exc}")
    iscc = find()
    if not iscc:
        raise BuildError("Inno Setup could not be installed automatically.\n"
                         "Install it by hand from https://jrsoftware.org/isdl.php and run Build_Installer_Only.bat.")
    return iscc


# ------------------------------------------------------------------ steps
def run_tests(run=subprocess.run):
    say("== 1/4  Running the tests ==")
    if run([sys.executable, "-m", "pytest", "-q"], cwd=ROOT).returncode != 0:
        raise BuildError("Tests failed. Fix them first (or use --skip-tests).")


def make_assets(run=subprocess.run):
    say("== 2/4  Making icon and installer pictures from assets/defaults/logo.png ==")
    run([sys.executable, str(ROOT / "tools" / "make_assets.py")], cwd=ROOT, check=True)


def version_tuple(text):
    nums = [int(x) for x in re.findall(r"\d+", text)][:4]
    return tuple(nums + [0] * (4 - len(nums)))


def write_version_info(path=BUILD / "version_info.txt"):
    """The 'Details' tab of the .exe properties."""
    v = version_tuple(APP_VERSION)
    text = f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={v}, prodvers={v}, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', '{COMPANY}'),
      StringStruct('FileDescription', '{APP_NAME}'),
      StringStruct('FileVersion', '{APP_VERSION}'),
      StringStruct('InternalName', '{SHORT_NAME}'),
      StringStruct('OriginalFilename', '{SHORT_NAME}.exe'),
      StringStruct('ProductName', '{APP_NAME}'),
      StringStruct('ProductVersion', '{APP_VERSION}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def run_pyinstaller(run=subprocess.run):
    say("== 3/4  PyInstaller (one-folder, windowed) ==")
    write_version_info()
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
           "--distpath", str(ROOT / "dist"), "--workpath", str(BUILD / "pyinstaller"), str(ROOT / "PPI-FireBot.spec")]
    if run(cmd, cwd=ROOT).returncode != 0:
        raise BuildError("PyInstaller failed. Send me the log.")
    if not (DIST / (SHORT_NAME + (".exe" if sys.platform == "win32" else ""))).exists():
        raise BuildError(f"PyInstaller did not make {DIST}")


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run_inno(iscc=None, run=subprocess.run, ensure=ensure_inno):
    say("== 4/4  Inno Setup ==")
    if not DIST.exists():
        raise BuildError(f"{DIST} does not exist. Run the full build first.")
    iscc = iscc or ensure()
    if run([str(iscc), str(ISS)], cwd=ROOT).returncode != 0:
        raise BuildError("Inno Setup failed. Send me the log.")
    setup = OUT / SETUP_NAME
    if not setup.exists():
        raise BuildError(f"{setup} was not made.")
    digest = sha256_file(setup)
    (OUT / (SETUP_NAME + ".sha256")).write_text(f"{digest}  {SETUP_NAME}\n", encoding="ascii")
    say(f"\nInstaller : {setup}\nSHA256    : {digest}\nUpload both {SETUP_NAME} and {SETUP_NAME}.sha256 to the GitHub release.")
    return setup


def plan(args):
    """The steps that will run, in order (tested)."""
    if args.installer_only:
        return ["inno"]
    steps = [] if args.skip_tests else ["tests"]
    return steps + ["assets", "pyinstaller", "inno"]


def main(argv=None, steps=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--skip-tests", action="store_true", help="do not run pytest")
    parser.add_argument("--installer-only", action="store_true", help="only run Inno Setup on the existing dist folder")
    args = parser.parse_args(argv)
    table = steps or {"tests": run_tests, "assets": make_assets, "pyinstaller": run_pyinstaller, "inno": run_inno}
    say(f"{APP_NAME} {APP_VERSION}")
    try:
        for name in plan(args):
            table[name]()
    except BuildError as exc:
        say(f"\nBUILD FAILED: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
