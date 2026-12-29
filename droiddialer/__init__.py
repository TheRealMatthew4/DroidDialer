"""DroidDialer: a phone app for Linux phones, on top of ModemManager."""
import os

VERSION = "0.1.0"
NAME = "DroidDialer"
APP_ID = "io.github.therealmatthew4.DroidDialer"

def socket_path():
    return os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp/droiddialer-%d" % os.getuid(), "droiddialer.sock")

def data_dir():
    return os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "droiddialer")
