"""``python3 -m retrobox.settingsui`` (what ``retrobox --settings`` runs)."""

from __future__ import annotations

import sys
from typing import Final

MISSING_QT: Final = (
    "the settings window needs Qt for Python: install PySide6 "
    "(Debian/Ubuntu: python3-pyside6.qtwidgets; Fedora: python3-pyside6) "
    "or PyQt6 (python3-pyqt6)."
)


def main(argv: list[str] | None = None) -> int:  # pylint: disable=too-many-locals
    """Show the settings window; returns the exit status."""
    try:
        from .qt import QApplication, QIcon  # pylint: disable=import-outside-toplevel
    except ImportError:
        print(f"retrobox: {MISSING_QT}", file=sys.stderr)
        return 1

    # pylint: disable=import-outside-toplevel  # only once Qt is known to be there
    from retrobox.utils.es_settings import read_es_settings
    from retrobox.paths import ES_SETTINGS_CFG, SHARE_DIR
    from retrobox.settings.model import SettingsModel
    from retrobox.settings.systems import available_systems

    from .i18n import Translator
    from .window import SettingsWindow, shown_pages

    icon = SHARE_DIR / "icons" / "retrobox_logo.png"  # the application menu entry's logo
    app = QApplication(sys.argv if argv is None else argv)
    app.setApplicationName("retrobox-settings")
    # Wayland app_id: the desktop entry that gives the window its name and icon
    app.setDesktopFileName("retrobox")
    if icon.is_file():
        app.setWindowIcon(QIcon(str(icon)))

    pages = shown_pages()
    translate = Translator(read_es_settings(ES_SETTINGS_CFG).get("Language", ""))
    app.setApplicationDisplayName(translate("window.title"))
    window = SettingsWindow(
        {page.ini: SettingsModel(ini=page.ini, dropins=page.dropins) for page in pages},
        translate,
        available_systems(),
        pages,
    )
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
