"""PPI FireBot Studio.

    python main.py                 start the app
    python main.py --version       print the version and exit
    python main.py --data-dir      print the data folder and exit
    python main.py --check-update  ask GitHub for the newest release and exit
"""
import sys

from core import version as V


def _attach_console():
    """A windowed .exe has no console: borrow the one it was started from, so --version can print."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        if ctypes.windll.kernel32.AttachConsole(-1):
            sys.stdout = open("CONOUT$", "w", encoding="utf-8")
            sys.stderr = sys.stdout
    except Exception:
        pass


def cli(argv):
    """Handle the no-window options. Returns an exit code, or None to start the app."""
    if "--version" in argv:
        _attach_console()
        print(f"{V.APP_NAME} {V.VERSION}")
        return 0
    if "--data-dir" in argv:
        _attach_console()
        from core import paths
        print(paths.data_dir())
        return 0
    if "--check-update" in argv:
        _attach_console()
        from core import settings, updater
        try:
            info = updater.check_latest(settings.Settings().get("update_repo"), V.VERSION)
        except updater.UpdateError as exc:
            print(f"Update check failed: {exc}")
            return 2
        print(f"Installed: v{V.VERSION}   Latest: {info.tag}")
        print("A new version is available." if info.newer else "You have the latest version.")
        for problem in info.problems:
            print(f"Note: {problem}")
        return 0
    return None


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    code = cli(argv)
    if code is not None:
        return code
    from core import logs, i18n, paths
    from core.settings import Settings
    logs.setup()
    paths.first_run_setup()
    settings = Settings()
    i18n.set_language(settings.get("language"))
    try:
        import customtkinter  # noqa: F401
        import serial  # noqa: F401
    except ImportError as exc:
        print(f"Missing package: {exc.name}\nInstall with:  pip install -r requirements.txt")
        return 1
    from firebot.app import App

    def report(self, exc, value, trace):      # a bug in a button handler: log it, keep the app running
        logs.LOG.error("Unhandled error in the app", exc_info=(exc, value, trace))
    App.report_callback_exception = report
    sys.excepthook = lambda *a: logs.LOG.error("Unhandled error", exc_info=a)
    App(settings).mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
