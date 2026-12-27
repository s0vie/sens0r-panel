# ----- sensor_gui: s0vie::sensor v2 -----

import argparse
import ctypes
import os
import sys

# --windowed builds have no stdout/stderr
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")


def main():
    p = argparse.ArgumentParser(description="s0vie::sensor -- Afterburner-powered sensor panel.")
    p.add_argument("--compact", action="store_true", help="start in widget mode")
    p.add_argument("--startup", action="store_true", help=argparse.SUPPRESS)
    args, _ = p.parse_known_args()

    # only one copy at a time
    ctypes.windll.kernel32.CreateMutexW(None, False, "s0vie.sensor.2.instance")
    if ctypes.windll.kernel32.GetLastError() == 183:      # ERROR_ALREADY_EXISTS
        ctypes.windll.user32.MessageBoxW(None, "s0vie::sensor is already running (check the system tray).",
                                         "s0vie::sensor", 0x40)
        return

    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("s0vie.sensor.2")
    except Exception:
        pass

    from PySide6.QtWidgets import QApplication
    from app.storage import Store
    from app.main_window import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName("s0vie sensor")
    app.setQuitOnLastWindowClosed(False)
    win = MainWindow(Store(), args)
    win.start()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
