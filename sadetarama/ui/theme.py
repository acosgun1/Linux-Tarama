"""Koyu, sade tema."""
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

ACCENT = "#3d8bfd"

STYLE = f"""
QWidget {{ color: #e6e8ee; font-size: 10.5pt; }}
QMainWindow, #root {{ background: #111318; }}
#sidebar {{ background: #1a1d24; border-right: 1px solid #262a33; }}
#title {{ font-size: 17pt; font-weight: 700; color: #ffffff; }}
#subtitle {{ color: #8b93a5; font-size: 9.5pt; }}
#hint {{ color: #aab1c2; }}
#status {{ color: #cfd5e2; background: #20242d; border-radius: 8px; padding: 8px 10px; }}
#sectionTitle {{ color: #8b93a5; font-size: 9pt; font-weight: 600; letter-spacing: 1px; }}

#step {{ background: #20242d; border-radius: 9px; padding: 7px 10px; color: #8b93a5; }}
#step[state="active"] {{ background: {ACCENT}; color: white; font-weight: 600; }}
#step[state="done"] {{ background: #243049; color: #b9cdf7; }}

QPushButton {{ background: #262a33; border: 1px solid #323744; border-radius: 8px; padding: 7px 12px; }}
QPushButton:hover {{ background: #2e3340; border-color: #3c4252; }}
QPushButton:pressed {{ background: #232731; }}
QPushButton:disabled {{ color: #5d6475; background: #1f222a; }}
QPushButton#primary {{ background: {ACCENT}; border-color: {ACCENT}; color: white; font-weight: 600; }}
QPushButton#primary:hover {{ background: #5a9cff; }}
QPushButton#tool {{ text-align: left; padding: 8px 10px; }}
QPushButton#tool:checked {{ background: #2b3a57; border-color: {ACCENT}; color: #ffffff; }}
QPushButton#big {{ font-size: 12pt; padding: 14px; }}

QComboBox, QDoubleSpinBox, QSpinBox, QLineEdit {{ background: #111318; border: 1px solid #323744;
    border-radius: 7px; padding: 5px 8px; selection-background-color: {ACCENT}; }}
QComboBox:focus, QDoubleSpinBox:focus, QLineEdit:focus {{ border-color: {ACCENT}; }}
QComboBox QAbstractItemView {{ background: #1a1d24; border: 1px solid #323744; selection-background-color: {ACCENT}; }}

QTreeWidget {{ background: #14161b; border: 1px solid #262a33; border-radius: 8px; padding: 4px; }}
QTreeWidget::item {{ padding: 4px 2px; }}
QTreeWidget::item:selected {{ background: #2b3a57; color: white; }}
QHeaderView::section {{ background: #1a1d24; color: #8b93a5; border: none; padding: 4px; }}
QPlainTextEdit {{ background: #14161b; border: 1px solid #262a33; border-radius: 8px;
    font-family: monospace; font-size: 10pt; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: #333846; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QToolTip {{ background: #262a33; color: #e6e8ee; border: 1px solid #3c4252; }}
QMessageBox, QDialog {{ background: #1a1d24; }}
"""


def apply(app: QApplication) -> None:
    app.setStyle("Fusion")
    pal = QPalette()
    pal.setColor(QPalette.Window, QColor("#1a1d24"))
    pal.setColor(QPalette.WindowText, QColor("#e6e8ee"))
    pal.setColor(QPalette.Base, QColor("#111318"))
    pal.setColor(QPalette.AlternateBase, QColor("#1a1d24"))
    pal.setColor(QPalette.Text, QColor("#e6e8ee"))
    pal.setColor(QPalette.Button, QColor("#262a33"))
    pal.setColor(QPalette.ButtonText, QColor("#e6e8ee"))
    pal.setColor(QPalette.Highlight, QColor(ACCENT))
    pal.setColor(QPalette.HighlightedText, QColor("#ffffff"))
    pal.setColor(QPalette.ToolTipBase, QColor("#262a33"))
    pal.setColor(QPalette.ToolTipText, QColor("#e6e8ee"))
    pal.setColor(QPalette.PlaceholderText, QColor("#6b7285"))
    app.setPalette(pal)
    app.setStyleSheet(STYLE)
