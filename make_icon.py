# ----- make_icon: writes sensor.ico -----
import os
import sys

from PySide6.QtWidgets import QApplication

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from app.main_window import make_icon  # noqa: E402

app = QApplication(sys.argv)
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sensor.ico")
ok = make_icon(256).save(out, "ICO")
print("icon:", out if ok else "FAILED (building without a custom icon)")
