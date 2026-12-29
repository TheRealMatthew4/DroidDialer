"""DroidDialer: a phone app for Linux phones, on top of ModemManager."""
import os, subprocess, sys

VERSION = "0.1.2"
NAME = "DroidDialer"
APP_ID = "io.github.therealmatthew4.DroidDialer"

FLATPAK = os.path.exists("/.flatpak-info")

def socket_path():
    folder = os.environ.get("XDG_RUNTIME_DIR") or "/tmp/droiddialer-%d" % os.getuid()
    if FLATPAK:                                         # the one place that the app and the service both see
        folder = os.path.join(folder, "app", APP_ID)
    return os.path.join(folder, "droiddialer.sock")

def launch(*args):
    """Start the app, or with --service the part that waits for calls, so that it outlives the program starting it."""
    if FLATPAK:                                         # a sandbox of its own: this one ends with its first program
        return subprocess.Popen(["flatpak-spawn", "droiddialer", *args], start_new_session=True)
    return subprocess.Popen([sys.executable, "-m", "droiddialer", *args], start_new_session=True,
                            env=dict(os.environ, PYTHONPATH=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

def data_dir():
    return os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "droiddialer")
