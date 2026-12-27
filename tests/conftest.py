import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

if sys.platform == "win32":
    from PySide6.QtCore import QCoreApplication, QSettings

    # Einstellungen liegen dort in der Registrierung: eigener Zweig je Lauf, vor jedem Test leer.
    QCoreApplication.setOrganizationName(f"BuildWatch-Test-{os.getpid()}")

    @pytest.fixture(autouse=True)
    def _leere_einstellungen():
        QSettings().clear()
        yield
        QSettings().clear()
