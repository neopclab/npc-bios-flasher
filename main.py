import argparse
import os
import sys
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QCheckBox
from neopc.deployment import app_directory, prepare
from neopc.gui import Window
from neopc.branding import BootScreen


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke-test", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.smoke_test:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = QApplication(sys.argv[:1])
    root = app_directory() / "bin"
    if args.smoke_test:
        import tempfile
        temporary = tempfile.TemporaryDirectory()
        root = Path(temporary.name) / "bin"
        root.mkdir()
        prepare(root)
    window = Window(root, start_hardware=not args.smoke_test)
    splash = BootScreen()
    splash.finished.connect(window.show)
    splash.show()
    if args.smoke_test:
        remaining = iter((english,index) for english in (True,False) for index in range(window.nav.count()))
        QTimer.singleShot(45000,lambda:app.exit(2))
        def smoke():
            if window.busy or not window.isVisible():
                QTimer.singleShot(25,smoke)
                return
            page = next(remaining,None)
            if page is not None:
                english,index = page
                if english != window.en:
                    window.en = english
                    window.menu(0)
                window.nav.setCurrentIndex(index)
                if window.grab().isNull():
                    app.exit(1)
                    return
                QTimer.singleShot(25,smoke)
                return
            window.nav.setCurrentIndex(0)
            toggle = window.scroll.widget().findChild(QCheckBox)
            toggle.click()
            enabled = window.expert
            toggle.click()
            app.exit(0 if enabled and not window.expert else 1)
        QTimer.singleShot(100,smoke)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
