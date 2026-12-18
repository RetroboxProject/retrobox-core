"""The Qt binding: PySide6 if installed, else PyQt6.

Both expose the same Qt 6 API for what this UI uses; only the signal class
is named differently. Everything else imports Qt from here.

Raises:
    ImportError: If neither binding is installed.
"""

# pylint: disable=unused-import,no-name-in-module,import-error

from __future__ import annotations

try:
    from PySide6.QtCore import QRegularExpression, QSize, Qt, QTimer
    from PySide6.QtGui import (
        QColor,
        QFont,
        QFontMetrics,
        QIcon,
        QKeySequence,
        QRegularExpressionValidator,
        QShortcut,
    )
    from PySide6.QtWidgets import (
        QAbstractItemView,
        QApplication,
        QCheckBox,
        QColorDialog,
        QComboBox,
        QDoubleSpinBox,
        QFileDialog,
        QFrame,
        QGridLayout,
        QGroupBox,
        QHBoxLayout,
        QHeaderView,
        QLabel,
        QLineEdit,
        QListWidget,
        QListWidgetItem,
        QMainWindow,
        QMessageBox,
        QPushButton,
        QScrollArea,
        QSizePolicy,
        QSpinBox,
        QStackedWidget,
        QTableWidget,
        QTableWidgetItem,
        QToolButton,
        QVBoxLayout,
        QWidget,
    )

except ImportError:
    from PyQt6.QtCore import QRegularExpression, QSize, Qt, QTimer  # type: ignore[no-redef]
    from PyQt6.QtGui import (  # type: ignore[no-redef]
        QColor,
        QFont,
        QFontMetrics,
        QIcon,
        QKeySequence,
        QRegularExpressionValidator,
        QShortcut,
    )
    from PyQt6.QtWidgets import (  # type: ignore[no-redef]
        QAbstractItemView,
        QApplication,
        QCheckBox,
        QColorDialog,
        QComboBox,
        QDoubleSpinBox,
        QFileDialog,
        QFrame,
        QGridLayout,
        QGroupBox,
        QHBoxLayout,
        QHeaderView,
        QLabel,
        QLineEdit,
        QListWidget,
        QListWidgetItem,
        QMainWindow,
        QMessageBox,
        QPushButton,
        QScrollArea,
        QSizePolicy,
        QSpinBox,
        QStackedWidget,
        QTableWidget,
        QTableWidgetItem,
        QToolButton,
        QVBoxLayout,
        QWidget,
    )

