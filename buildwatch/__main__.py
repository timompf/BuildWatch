from __future__ import annotations

import sys


def main() -> int:
    from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator
    from PySide6.QtWidgets import QApplication

    from . import APP_ID, APP_NAME, __version__
    from .ui import theme

    if sys.platform == "win32":  # eigenes Symbol und eigene Gruppe in der Taskleiste
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    app = QApplication(sys.argv)
    app.setOrganizationName(APP_NAME)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setDesktopFileName(APP_ID)
    QLocale.setDefault(QLocale(QLocale.Language.German, QLocale.Country.Germany))
    tr = QTranslator(app)
    if tr.load("qtbase_de", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(tr)
    theme.load_fonts()
    from .ui.window import MainWindow

    args = [a for a in app.arguments()[1:] if not a.startswith("-")]
    w = MainWindow(args[0] if args else None)
    w.show()
    w.updates.start()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
