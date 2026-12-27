import gc
import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(autouse=True)
def _alte_fenster_abraeumen():
    """Geschlossene Fenster hängen in Verweiskreisen. Blieben sie, würde jedes neue Fenster alle alten neu gestalten."""
    yield
    if "PySide6.QtWidgets" not in sys.modules:
        return
    from PySide6.QtCore import QCoreApplication, QEvent
    if QCoreApplication.instance():
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        gc.collect()

if sys.platform == "win32":
    from PySide6.QtCore import QCoreApplication, QSettings

    # Einstellungen liegen dort in der Registrierung: eigener Zweig je Lauf, vor jedem Test leer.
    QCoreApplication.setOrganizationName(f"BuildWatch-Test-{os.getpid()}")

    @pytest.fixture(autouse=True)
    def _leere_einstellungen():
        QSettings().clear()
        yield
        QSettings().clear()
