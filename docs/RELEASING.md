# Publish a new version (so installed copies can update)

1. Change the version everywhere: `python tools/set_version.py 1.1.0` and commit.
2. Build on Windows (`Build_Windows.bat`) and test the installer on a clean PC, **or** let GitHub build it:
   `git tag v1.1.0` then `git push origin v1.1.0` - the workflow `.github/workflows/release.yml` builds and publishes.
3. By hand: on GitHub open *Releases -> Draft a new release*, tag `v1.1.0`, upload **both**
   `PPI-FireBot_Setup_1.1.0.exe` and `PPI-FireBot_Setup_1.1.0.exe.sha256`, write the notes, **Publish** (not pre-release, not draft).
4. Installed apps see it at their next check (Updates -> Check now).

Rules the app relies on: tag `v<major>.<minor>.<patch>` equal to `core/version.py`; an asset whose name contains `Setup` and ends in `.exe`;
a SHA256 (GitHub's own digest, or the `.sha256` file, or `SHA256SUMS.txt`). Without a checksum the app refuses to install.
Never change the `AppId` in `installer/PPI-FireBot.iss`.
