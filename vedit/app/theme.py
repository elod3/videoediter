"""Culorile și stilul aplicației: griurile din DaVinci Resolve 21, citite de pe capturi, ca ochiul să judece doar imaginea."""
from pathlib import Path

BG, PANEL, HEAD, LINE = "#212126", "#28282e", "#212126", "#0b0b0d"
BAR, ROW = "#17181a", "#2f3036"                       # bara de sus și cea cu paginile; rândurile de cifre
FIELD, HOVER, TEXT, DIM = "#1f1f1f", "#38383f", "#c9c9cd", "#8c8c91"
RED, AMBER, BLUE, GREEN = "#e64b3d", "#e8a33d", "#4376a1", "#8fce00"
CLIP, CLIP2, SOUND, TITLE = "#4376a1", "#5a5796", "#3d7a5c", "#a9823f"


def load_fonts() -> None:
    """Open Sans vine cu aplicația, ca literele să fie aceleași pe Linux, Mac și Windows."""
    from PySide6.QtGui import QFont, QFontDatabase
    from PySide6.QtWidgets import QApplication

    for f in sorted((Path(__file__).parent / "fonts").glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(f))
    q = QFont("Open Sans")
    q.setPixelSize(12)
    QApplication.setFont(q)


QSS = f"""
* {{ font-family: "Open Sans"; font-size: 12px; color: {TEXT}; }}
QMainWindow, QDialog {{ background: {LINE}; }}
QDialog {{ background: {PANEL}; }}
QWidget#panel {{ background: {PANEL}; }}
QWidget#head {{ background: {HEAD}; border-bottom: 1px solid {LINE}; }}
QWidget#row {{ background: {ROW}; border-bottom: 1px solid {LINE}; }}
QWidget#rowlow {{ background: {ROW}; border-top: 1px solid {LINE}; }}
QWidget#palettes {{ background: {PANEL}; border-top: 1px solid {LINE}; border-bottom: 1px solid {LINE}; }}
QWidget#bar {{ background: {BAR}; border-bottom: 1px solid {LINE}; }}
QWidget#pages {{ background: {BAR}; border-top: 1px solid {LINE}; }}
QLabel {{ background: transparent; }}
QLabel#dim, QLabel#num {{ color: {DIM}; }}
QLabel#said {{ background: {FIELD}; border-radius: 3px; padding: 7px 9px; color: #ffffff; }}
QLabel#wrong {{ color: {AMBER}; }}
QLabel#title {{ color: #dcdce0; }}
QLabel#faint {{ color: #46464d; font-size: 28px; }}
QLabel#brand {{ color: #ffffff; font-weight: 600; font-size: 13px; }}
QLabel#red {{ color: #b2443a; }}
QFrame#vline {{ background: {LINE}; border: none; }}
QToolButton, QPushButton {{ background: transparent; border: 1px solid transparent; border-radius: 3px; padding: 3px 7px; }}
QToolButton:hover, QPushButton:hover {{ color: #ffffff; }}
QToolButton:pressed, QPushButton:pressed {{ background: {FIELD}; }}
QToolButton:checked, QPushButton:checked {{ color: #ffffff; }}
QToolButton:disabled, QPushButton:disabled {{ color: #55555c; }}
QToolButton:focus, QPushButton:focus {{ border-color: #6a6a74; }}
QToolButton#icon {{ padding: 2px; border: none; }}
QToolButton#top {{ color: {DIM}; padding: 3px 10px; border: none; font-size: 13px; }}
QToolButton#top:checked, QToolButton#top:hover {{ color: #ffffff; }}
QToolButton#top:disabled {{ color: #55555c; }}
QToolButton#pal {{ border: none; border-right: 1px solid #1b1b1f; border-radius: 0; padding: 0; }}
QToolButton#chip {{ border: 1px solid #55555c; border-radius: 10px; padding: 2px 14px; color: {DIM}; }}
QToolButton#chip:hover {{ color: #ffffff; }}
QToolButton#chip:checked {{ color: #ffffff; border-color: {RED}; background: #4a2a28; }}
QPushButton {{ border: 1px solid #55555c; border-radius: 12px; padding: 4px 16px; }}
QPushButton#main {{ background: #3b3b43; padding: 6px 20px; }}
QPushButton#main:hover {{ background: #484851; }}
QToolButton#page {{ color: {DIM}; padding: 3px 0 2px 0; border-radius: 0; border: none; border-bottom: 3px solid transparent; }}
QToolButton#page:hover {{ color: #ffffff; }}
QToolButton#page:checked {{ color: #ffffff; background: #000000; border-bottom-color: {RED}; }}
QToolButton#page:disabled {{ color: #55555c; }}
QToolButton#section {{ border: none; padding: 1px 0; color: {DIM}; font-size: 13px; text-align: left; }}
QToolButton#section:hover {{ color: #ffffff; }}
QWidget#vsep {{ background: #101012; }}
QWidget#strip {{ background: #242429; }}
QWidget#sect {{ background: {PANEL}; border-bottom: 1px solid #17171a; }}
QWidget#sectline {{ border-bottom: 1px solid #38383f; }}
QToolButton#sub {{ background: #232328; border: 1px solid #0f0f10; border-radius: 0; padding: 3px 0; color: {DIM}; }}
QToolButton#sub:checked {{ background: #111113; color: #ffffff; }}
QToolButton#tab {{ border: none; border-radius: 0; border-bottom: 2px solid transparent; padding: 4px 0 3px 0; color: {DIM}; font-size: 11px; }}
QToolButton#tab:checked {{ color: #ffffff; border-bottom-color: {RED}; }}
QToolButton#tab:disabled {{ color: #4c4c52; }}
QToolButton#track {{ background: #2f3036; border: none; border-radius: 3px; padding: 1px 6px; color: #a0a0a5; font-size: 11px; }}
QToolButton#track:checked {{ background: {AMBER}; color: #111111; }}
QTreeWidget {{ background: {HEAD}; border: none; outline: 0; }}
QTreeWidget::item {{ padding: 5px 2px; color: #a0a0a5; }}
QTreeWidget::item:selected {{ background: #0f0f11; color: #ffffff; }}
QTreeWidget::branch:selected {{ background: #0f0f11; }}
QPlainTextEdit {{ background: {FIELD}; border: 1px solid #0f0f10; border-radius: 3px; padding: 4px; selection-background-color: {BLUE}; }}
QPlainTextEdit:focus {{ border-color: {RED}; }}
QMenu::separator {{ height: 1px; background: #3a3a41; margin: 4px 0; }}
QMenu::indicator {{ width: 12px; left: 6px; }}
QCheckBox::indicator {{ width: 12px; height: 12px; background: {FIELD}; border: 1px solid #55555c; border-radius: 2px; }}
QCheckBox::indicator:checked {{ background: {RED}; border-color: {RED}; }}
QToolButton::menu-indicator {{ image: none; }}
QLineEdit, QComboBox, QSpinBox {{ background: {FIELD}; border: 1px solid #0f0f10; border-radius: 3px; padding: 2px 6px; selection-background-color: {BLUE}; }}
QLineEdit:focus, QComboBox:focus {{ border-color: {RED}; }}
QLineEdit:disabled {{ color: #55555c; background: #26262b; }}
QComboBox#flat {{ background: transparent; border: none; padding: 0 4px; }}
QComboBox::drop-down {{ border: none; width: 16px; }}
QComboBox::down-arrow {{ image: url("{(Path(__file__).parent / "chevron.svg").as_posix()}"); width: 10px; height: 10px; }}
QComboBox QAbstractItemView, QMenu {{ background: #2b2b31; border: 1px solid #101012; selection-background-color: {HOVER}; }}
QMenu::item {{ padding: 5px 24px; }} QMenu::item:selected {{ background: {HOVER}; }} QMenu::item:disabled {{ color: #66666d; }}
QMenuBar {{ background: {BAR}; color: {DIM}; }} QMenuBar::item {{ padding: 2px 6px; color: #a0a0a5; background: transparent; }} QMenuBar::item:selected {{ background: {HOVER}; }}
QListWidget, QScrollArea {{ background: {PANEL}; border: none; outline: 0; }}
QListWidget::item {{ border: 1px solid transparent; padding: 2px; }}
QListWidget::item:selected {{ border-color: {RED}; background: transparent; color: #ffffff; border-radius: 3px; }}
QListWidget#bins::item:selected {{ border: none; background: {FIELD}; }}
QSplitter::handle {{ background: {LINE}; }}
QScrollBar:horizontal {{ height: 9px; background: transparent; }} QScrollBar:vertical {{ width: 9px; background: transparent; }}
QScrollBar::handle {{ background: #55565e; border-radius: 4px; min-width: 28px; min-height: 28px; margin: 1px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QToolTip {{ background: #101013; color: {TEXT}; border: 1px solid #46464f; padding: 4px; }}
QProgressBar {{ background: {FIELD}; border: none; border-radius: 2px; height: 6px; text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: {RED}; border-radius: 2px; }}
QSlider::groove:horizontal {{ height: 1px; background: #000000; }}
QSlider::handle:horizontal {{ width: 9px; height: 9px; margin: -4px 0; border-radius: 4px; background: {TEXT}; }}
"""
