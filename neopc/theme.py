"""NeoPC's burgundy palette and 24-unit, high-DPI line icons."""
from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

ACCENT = "#ff90aa"
SUBTLE = "#ccaeb9"
GREEN = "#79ed99"
AMBER = "#ffd094"
ERROR = "#ff96a1"

PATHS = {
    "shield": '<path d="M12 2 21 6v6c0 5-5 8-9 10-4-2-9-5-9-10V6Z"/><path d="m8 12 3 3 5-6"/>',
    "chip": '<rect x="5" y="5" width="14" height="14" rx="3"/><rect x="9" y="9" width="6" height="6" rx="1"/><path d="M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3"/>',
    "flash": '<path d="M14 2 4 14h7l-1 8 10-13h-7l1-7Z"/>',
    "backup": '<path d="M4 9v10a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9M9 13h6"/><rect x="2" y="3" width="20" height="5" rx="1.5"/>',
    "check": '<path d="m4 12 5 5L20 6"/>',
    "library": '<rect x="3" y="4" width="4" height="16" rx="1"/><path d="M11 4v16m4-15 4-1 3 15-4 1z"/>',
    "history": '<path d="M4 10a8.5 8.5 0 1 1 1 7M4 4v6h6m2-3v6l4 2"/>',
    "settings": '<path d="M4 6h7m4 0h5M4 12h2m4 0h10M4 18h10m4 0h2"/><circle cx="13" cy="6" r="2"/><circle cx="8" cy="12" r="2"/><circle cx="16" cy="18" r="2"/>',
    "about": '<circle cx="12" cy="12" r="9"/><path d="M12 11v6m0-10v1"/>',
    "save": '<path d="M12 3v12m-5-5 5 5 5-5M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4"/>',
    "open": '<path d="M3 18V6a2 2 0 0 1 2-2h5l3 3h6a2 2 0 0 1 2 2v1M3 18l2.2-6.2A2 2 0 0 1 7.1 10H21a1 1 0 0 1 1 1.3l-2.4 7.2A2 2 0 0 1 17.7 20H5a2 2 0 0 1-2-2Z"/>',
    "compare": '<path d="M3 7h17m-4-4 4 4-4 4m5 6H4m4 4-4-4 4-4"/>',
    "copy": '<rect x="8" y="8" width="13" height="13" rx="3"/><path d="M5 16a2 2 0 0 1-2-2V6q0-3 3-3h8a2 2 0 0 1 2 2"/>',
    "remove": '<path d="M6 6l12 12M6 18 18 6"/>',
    "upload": '<path d="M6 17H5a4 4 0 0 1-.1-8 7.1 7.1 0 0 1 13.8-1 4.8 4.8 0 0 1 .3 9h-1M12 21V10m-4 4 4-4 4 4"/>',
    "file": '<path d="M5 5a2 2 0 0 1 2-2h7l5 5v11a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2ZM14 3v6h5M9 13h6m-6 4h4"/>',
    "next": '<path d="m9 6 6 6-6 6"/>',
    "down": '<path d="m6 9 6 6 6-6"/>',
    "up": '<path d="m6 15 6-6 6 6"/>',
    "rescan": '<path d="M20 10a8 8 0 0 0-14-4L3 9m0-5v5h5M4 14a8 8 0 0 0 14 4l3-3m0 5v-5h-5"/>',
    "log": '<rect x="2" y="4" width="20" height="16" rx="3"/><path d="m6 9 3 3-3 3m6 0h5"/>',
    "search": '<circle cx="10.5" cy="10.5" r="7"/><path d="m16 16 5 5"/>',
    "language": '<circle cx="12" cy="12" r="9"/><ellipse cx="12" cy="12" rx="4" ry="9"/><path d="M3 12h18"/>',
    "update": '<path d="m7 10 5-5 5 5m-5-5v12M5 20h14"/>',
    "warning": '<path d="M10.2 4.7a2.1 2.1 0 0 1 3.6 0l8 13.6A1.9 1.9 0 0 1 20 21H4a1.9 1.9 0 0 1-1.8-2.7Z"/><path d="M12 10v4m0 3v.2"/>',
    "lock": '<rect x="5" y="10" width="14" height="11" rx="2.5"/><path d="M8 10V7a4 4 0 0 1 8 0v3m-4 5v2"/>',
    "gpu": '<path d="M2 4h2v15m0-2h16q2 0 2-2V8q0-2-2-2H4m4 14h8"/><circle cx="9" cy="11.5" r="2"/><circle cx="17" cy="11.5" r="2"/>',
    "external": '<path d="M14 4h6v6m0-6L10 14m0-9H6a2 2 0 0 0-2 2v11a2 2 0 0 0 2 2h11a2 2 0 0 0 2-2v-4"/>',
}


@lru_cache(maxsize=96)
def icon(name, color=SUBTLE, *, trailing=False):
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" '
           f'fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
           + PATHS[name] + '</svg>')
    pixmap = QPixmap(80 if trailing else 64,64)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(QByteArray(svg.encode())).render(painter,QRectF(0,0,64,64))
    painter.end()
    return QIcon(pixmap)


STYLE = """
QWidget {
    color: #fff2f5; font-family: 'Segoe UI'; font-size: 13px;
    selection-background-color: #893450; selection-color: #fff6f9;
}
QMainWindow, QDialog, QWidget#body, QScrollArea, QWidget#panel {background: #170e14;}
QWidget#mast {background: #25131d; border-bottom: 1px solid #422230;}
QWidget#mast QLabel, QLabel, QCheckBox, QWidget#verificationCell {background: transparent;}
QLabel#brand {font-size: 21px; font-weight: 700; color: #fff6f8;}
QLabel#product {font-size: 12px; color: #d5aabb;}
QTabBar {background: transparent;}
QTabBar::tab {
    font-size: 14px; font-weight: 600; color: #cdb1bd; background: transparent;
    padding: 19px 15px 17px 15px; margin: 0 2px; border-bottom: 3px solid transparent;
}
QTabBar::tab:selected {color: #ff9eb6; border-bottom: 3px solid #f97497;}
QTabBar::tab:hover:!selected {background: #351b28; color: #ffeaf0;}
QTabBar::tab:disabled {color: #9c7e8c;}
QLabel#title {font-size: 21px; font-weight: 600;}
QLabel#section {font-size: 16px; font-weight: 600;}
QLabel#muted {color: #c6a7b5;}
QLabel#eyebrow {color: #f1a4b8; font-size: 13px; font-weight: 600;}
QLabel#cardTitle {color: #fff5f8; font-size: 19px; font-weight: 600;}
QLabel#fileName {font-weight: 600; font-size: 15px;}
QLabel#fine {font-size: 12px; color: #c2a4b1;}
QLabel#hashText {font-family: Consolas; font-size: 13px; color: #e2afc0;}
QLabel#warning {color: #ffca94;}
QLabel#danger {color: #ff9daa;}
QLabel#success {color: #8fe0b0;}
QWidget#group, QWidget#detailCard {
    background: #25161f; border: 1px solid #422735; border-radius: 14px;
}
QWidget#detailCard {border-radius: 11px; background: #281721;}
QFrame#separator {background: #472936; border: none;}
QWidget#drop {
    background: #301925; border: 1px dashed #955069; border-radius: 12px;
}
QWidget#drop[loaded="true"] {background: #311b26; border: 1px solid #694052;}
QWidget#drop[active="true"] {background: #522037; border: 2px dashed #ff94af;}
QLabel#fileIcon, QLabel#settingIcon {background: #502439; border-radius: 13px;}
QLabel#settingIcon {border-radius: 10px;}
QLineEdit,QComboBox,QPlainTextEdit {
    background: #281820; border: 1px solid #51303e; border-radius: 9px;
    padding: 7px 10px; min-height: 18px; color: #fae9ef;
}
QLineEdit:focus, QComboBox:focus {border-color: #ed7999;}
QLineEdit:hover, QComboBox:hover {border-color: #905166;}
QComboBox {padding-right: 27px;}
QComboBox[customArrow="true"]::drop-down {width: 24px; border: 0;}
QComboBox[customArrow="true"]::down-arrow {image: none; width: 0; height: 0;}
QComboBox QAbstractItemView {background: #341c28; border: 1px solid #704056; padding: 4px; outline: none;}
QComboBox QAbstractItemView::item {min-height: 28px; padding: 3px 9px;}
QComboBox QAbstractItemView::item:selected {background: #703044; color: #fff3f6;}
QComboBox#cardDevice {
    font-size: 19px; font-weight: 600; padding: 0 22px 0 0; border: none;
    border-radius: 5px; background: transparent; min-height: 26px;
}
QComboBox#cardDevice:hover, QComboBox#cardDevice:focus {background: #5e253c;}
QComboBox#cardDevice QAbstractItemView {font-size: 13px; font-weight: 400;}
QPlainTextEdit {font-family: Consolas; font-size: 12px; padding: 8px;}
QPlainTextEdit#live {background: #1a1017; border: none; border-radius: 8px; padding: 5px 9px; color: #e1c6cf;}
QTreeWidget {
    background: #22141d; alternate-background-color: #271720;
    border: 1px solid #482838; border-radius: 11px;
    selection-background-color: #61243b; selection-color: #fff6fa; outline: none;
}
QTreeWidget::item {padding: 0 6px; min-height: 36px;}
QTreeWidget::item:hover {background: #41202f;}
QTreeWidget::item:selected {background: #61243b; color: #fff6fa;}
QTreeWidget QHeaderView, QTreeWidget QHeaderView::section {
    background: #381d2a; color: #e2bfcc; border: none;
    padding: 8px 6px; font-weight: 600; font-size: 12px;
}
QTreeWidget QHeaderView {padding: 0;}
QWidget#verifiedBiosFrame {color: #79ed99; background: #193c2c; border: 1px solid #498962; border-radius: 5px;}
QWidget#verifiedBiosFrame QLabel {color: #79ed99; background: transparent; padding: 0; font-weight: 600; font-size: 12px;}
QPushButton {
    background: #402433; color: #fce7ee; border: 1px solid #63364a;
    border-radius: 9px; padding: 7px 13px; min-height: 18px; font-weight: 600;
}
QPushButton:hover {background: #582c41; border-color: #91516a;}
QPushButton:pressed {background: #371926;}
QPushButton:focus {border-color: #ffbbcc;}
QPushButton:disabled {background: #33202a; color: #a68896; border-color: #4a2d3c;}
QPushButton#primary:enabled {background: #ff90aa; color: #35101e; border-color: #ff90aa;}
QPushButton#primary:hover {background: #ffadc0; border-color: #ffadc0;}
QPushButton#primary:pressed {background: #e57494;}
QPushButton#primary:focus {border-color: #fff0f5;}
QPushButton#tertiary, QPushButton#iconButton, QPushButton#logButton {
    background: transparent; border: 1px solid transparent; color: #ffc0d1;
    padding: 5px 9px; border-radius: 7px;
}
QPushButton#tertiary:hover, QPushButton#iconButton:hover, QPushButton#logButton:hover {background: #4e2739;}
QPushButton#tertiary:focus, QPushButton#iconButton:focus, QPushButton#logButton:focus {border-color: #eb92ac;}
QPushButton#tertiary:disabled, QPushButton#iconButton:disabled {color: #997887; background: transparent;}
QPushButton#iconButton {padding: 4px;}
QPushButton#logButton {padding: 4px 7px; color: #f7dce7;}
QCheckBox {spacing: 9px;}
QCheckBox:disabled {color: #a98b99;}
QScrollArea {border: none;}
QScrollBar:vertical {background: transparent; width: 10px; margin: 1px 0;}
QScrollBar:horizontal {background: transparent; height: 10px; margin: 0 1px;}
QScrollBar::handle {background: #714053; border-radius: 4px; min-height: 24px; min-width: 24px;}
QScrollBar::handle:hover {background: #9f5973;}
QScrollBar::add-line, QScrollBar::sub-line {width: 0; height: 0; border: none;}
QScrollBar::add-page, QScrollBar::sub-page {background: transparent;}
QMenu {background: #341c28; border: 1px solid #704056; padding: 4px;}
QMenu::item {padding: 6px 22px;}
QMenu::item:selected {background: #703044; border-radius: 5px;}
QMenu::item:disabled {color: #af8b9b;}
QMenu::separator {height: 1px; background: #603347; margin: 4px 7px;}
QToolTip {background: #442434; color: #fff3f6; border: 1px solid #87526a; padding: 6px;}
"""
