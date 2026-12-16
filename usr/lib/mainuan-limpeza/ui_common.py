#!/usr/bin/python3
# -*- coding: utf-8 -*-
"""MAINUAN LIMPEZA - tema, ícones desenhados em código e componentes visuais (Qt).

Cores, barra lateral, cartões e botões seguem o visual Mainuan (gradiente turquesa do logo).

Licença: GPL-3+.
"""
import os
import html
import math
from string import Template

from i18n import t

try:
    from PySide6 import QtCore, QtGui, QtWidgets
    from PySide6.QtCore import Qt, Signal
except ImportError:  # alternativa: PyQt5
    from PyQt5 import QtCore, QtGui, QtWidgets
    from PyQt5.QtCore import Qt, pyqtSignal as Signal

THEMES = {
    "dark": dict(BG="#0A1A1E", PANEL="#0F2329", CARD="#133038", BORDER="#1E4650", TEXT="#E8F8F9",
                 MUTED="#8DB8BD", ACCENT="#0CCFD9", ACCENT2="#06ADB7", DEEP="#018993",
                 WARN="#F5B83D", DANGER="#F0604D", OK="#2ED8A0", ONACC="#04262A", TRACK="#1B3D45"),
    "light": dict(BG="#EAF5F6", PANEL="#F7FCFC", CARD="#FFFFFF", BORDER="#C3DEE1", TEXT="#0B2A2E",
                  MUTED="#527C82", ACCENT="#0899A3", ACCENT2="#06ADB7", DEEP="#018993",
                  WARN="#B87400", DANGER="#CF3A2A", OK="#0E8F66", ONACC="#FFFFFF", TRACK="#D5E9EB"),
}
T = dict(THEMES["dark"])
FONT = "sans-serif"
MONO = "monospace"
DARK = [True]


def set_theme(dark):
    DARK[0] = bool(dark)
    T.clear()
    T.update(THEMES["dark" if dark else "light"])


def set_font(name):
    global FONT
    FONT = name


def _indicator_images():
    """Imagens das caixas de seleção (marcada/vazia) para o tema atual."""
    base = os.environ.get("XDG_RUNTIME_DIR") or "/tmp"
    d = os.path.join(base, "mainuan-limpeza-ui-%d" % os.getuid())
    try:
        os.makedirs(d, mode=0o700, exist_ok=True)
    except OSError:
        return {}
    out = {}
    for state in ("on", "off", "dis"):
        fn = os.path.join(d, "chk-%s-%s.png" % ("d" if DARK[0] else "l", state))
        if not os.path.exists(fn):
            pm = QtGui.QPixmap(36, 36)
            pm.fill(Qt.GlobalColor.transparent)
            p = QtGui.QPainter(pm)
            p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            rect = QtCore.QRectF(3, 3, 30, 30)
            if state == "on":
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QtGui.QColor(T["ACCENT2"]))
                p.drawRoundedRect(rect, 7, 7)
                pen = QtGui.QPen(QtGui.QColor("#FFFFFF"), 4.2)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                p.setPen(pen)
                p.drawPolyline(QtGui.QPolygonF([QtCore.QPointF(10, 18.5), QtCore.QPointF(15.5, 24),
                                                 QtCore.QPointF(26, 12)]))
            else:
                p.setPen(QtGui.QPen(QtGui.QColor(T["MUTED"] if state == "off" else T["BORDER"]), 2.4))
                p.setBrush(QtGui.QColor(T["PANEL"]))
                p.drawRoundedRect(rect, 7, 7)
            p.end()
            pm.save(fn)
        out[state] = fn
    return out


def build_qss():
    img = _indicator_images()
    ind = ""
    if img:
        ind = ("QTableWidget::indicator, QTreeWidget::indicator, QCheckBox::indicator { width: 18px; height: 18px; }\n"
               "QTableWidget::indicator:unchecked, QCheckBox::indicator:unchecked { image: url(%s); }\n"
               "QTableWidget::indicator:checked, QCheckBox::indicator:checked { image: url(%s); }\n"
               "QTableWidget::indicator:disabled, QCheckBox::indicator:disabled { image: url(%s); }\n"
               % (img["off"], img["on"], img["dis"]))
    return ind + Template("""
QWidget { background: $BG; color: $TEXT; font-family: "$FONT"; font-size: 10pt; }
QLabel { background: transparent; }
QWidget#plain { background: transparent; }
QLabel#h1 { font-size: 20pt; font-weight: bold; }
QLabel#h2 { font-size: 13pt; font-weight: bold; }
QLabel#h3 { font-size: 11pt; font-weight: bold; }
QLabel#muted { color: $MUTED; }
QLabel#small { color: $MUTED; font-size: 8.5pt; }
QLabel#caps { color: $MUTED; font-size: 8.5pt; font-weight: bold; letter-spacing: 1px; }
QLabel#kpi { font-size: 19pt; font-weight: bold; color: $ACCENT; }
QLabel#kpiwarn { font-size: 13pt; font-weight: bold; color: $WARN; }
QLabel#kpiok { font-size: 13pt; font-weight: bold; color: $TEXT; }
QLabel#mono { font-family: "$MONO"; background: $PANEL; border: 1px solid $BORDER; border-radius: 6px; padding: 6px 8px; }
QLabel#navgroup { color: $MUTED; font-size: 8pt; font-weight: bold; letter-spacing: 1px; padding: 10px 16px 2px 16px; }
QLabel#navbadge { color: $MUTED; font-size: 8.5pt; background: transparent; }
QFrame#sidebar { background: $PANEL; border-right: 1px solid $BORDER; }
QFrame#card { background: $CARD; border: 1px solid $BORDER; border-radius: 14px; }
QFrame#card QLabel { background: transparent; }
QFrame#subcard { background: $PANEL; border: 1px solid $BORDER; border-radius: 10px; }
QFrame#subcard QLabel { background: transparent; }
QFrame#hero { background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 $ACCENT2, stop:1 $DEEP);
  border: none; border-radius: 18px; }
QFrame#hero QLabel { background: transparent; color: #FFFFFF; }
QFrame#hero QLabel#herosub { color: #D6F6F8; }
QFrame#banner { background: $CARD; border: 1px solid $WARN; border-radius: 12px; }
QFrame#banner QLabel { background: transparent; }
QFrame#footer { background: $CARD; border: 1px solid $BORDER; border-radius: 12px; }
QFrame#footer QLabel { background: transparent; }
QFrame#statusbar { background: $PANEL; border-top: 1px solid $BORDER; }
QFrame#statusbar QLabel { background: transparent; }
QPushButton { background: $CARD; border: 1px solid $BORDER; border-radius: 8px; padding: 7px 14px; }
QPushButton:hover { border-color: $ACCENT2; }
QPushButton:disabled { color: $MUTED; }
QPushButton#primary { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 $ACCENT2, stop:1 $DEEP);
  color: #FFFFFF; font-weight: bold; border: none; }
QPushButton#primary:hover { background: $ACCENT2; }
QPushButton#primary:disabled { background: $BORDER; color: $MUTED; }
QPushButton#herobtn { background: #FFFFFF; color: #016E77; font-weight: bold; border: none; border-radius: 10px; padding: 9px 18px; }
QPushButton#herobtn:hover { background: #E6FBFC; }
QPushButton#herobtn:disabled { background: #7FD3D9; color: #E6FBFC; }
QPushButton#heroghost { background: rgba(255,255,255,0.18); color: #FFFFFF; font-weight: bold; border: 1px solid rgba(255,255,255,0.55); border-radius: 10px; padding: 9px 18px; }
QPushButton#heroghost:hover { background: rgba(255,255,255,0.30); }
QPushButton#heroghost:checked { background: rgba(255,255,255,0.40); }
QPushButton#heroghost:disabled { color: #BFE9EC; border-color: rgba(255,255,255,0.25); }
QPushButton#danger { border-color: $DANGER; color: $DANGER; }
QPushButton#danger:disabled { border-color: $BORDER; color: $MUTED; }
QPushButton#chip { padding: 5px 14px; border-radius: 8px; }
QPushButton#chip:checked { border: 1px solid $ACCENT; color: $ACCENT; font-weight: bold; }
QPushButton#nav { text-align: left; padding: 7px 14px; border: none; border-radius: 0; background: transparent; }
QPushButton#nav:hover { background: $CARD; }
QPushButton#nav:checked { background: $CARD; color: $ACCENT; border-left: 3px solid $ACCENT; }
QPushButton#nav[collapsed="true"] { padding: 7px 0px; text-align: center; }
QPushButton#flat { background: transparent; border: none; padding: 4px; }
QPushButton#flat:hover { background: $CARD; }
QTableWidget, QTreeWidget { background: $PANEL; alternate-background-color: $BG; border: 1px solid $BORDER;
  border-radius: 8px; selection-background-color: $DEEP; selection-color: white; }
QTreeWidget::item { padding: 4px 0; }
QHeaderView::section { background: $CARD; color: $MUTED; border: none; padding: 6px; font-weight: bold; }
QGroupBox { border: 1px solid $BORDER; border-radius: 10px; margin-top: 14px; padding: 12px; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; color: $ACCENT; }
QComboBox, QSpinBox, QLineEdit { background: $PANEL; border: 1px solid $BORDER; border-radius: 6px; padding: 5px 8px; min-height: 24px; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus { border-color: $ACCENT2; }
QComboBox QAbstractItemView { background: $PANEL; color: $TEXT; selection-background-color: $DEEP; border: 1px solid $BORDER; }
QTextBrowser, QPlainTextEdit { background: $PANEL; border: 1px solid $BORDER; border-radius: 10px; padding: 6px; }
QScrollArea { border: none; }
QRadioButton, QCheckBox { spacing: 8px; background: transparent; }
QProgressBar { background: $TRACK; border: none; border-radius: 4px; min-height: 8px; max-height: 8px; }
QProgressBar::chunk { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 $ACCENT, stop:1 $DEEP); border-radius: 4px; }
QToolTip { background: $CARD; color: $TEXT; border: 1px solid $ACCENT2; padding: 4px; }
QScrollBar:vertical { background: transparent; width: 12px; margin: 0; }
QScrollBar::handle:vertical { background: $BORDER; border-radius: 6px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: $ACCENT2; }
QScrollBar:horizontal { background: transparent; height: 12px; margin: 0; }
QScrollBar::handle:horizontal { background: $BORDER; border-radius: 6px; min-width: 30px; }
QScrollBar::handle:horizontal:hover { background: $ACCENT2; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QMessageBox, QDialog { background: $BG; }
""").substitute(FONT=FONT, MONO=MONO, **T)


def pick_font():
    try:
        fams = set(QtGui.QFontDatabase.families())
    except TypeError:
        fams = set(QtGui.QFontDatabase().families())
    global MONO
    for f in ("JetBrains Mono", "Hack", "DejaVu Sans Mono", "Noto Sans Mono", "Ubuntu Mono", "Liberation Mono"):
        if f in fams:
            MONO = f
            break
    for f in ("Inter", "Noto Sans", "Ubuntu", "Open Sans", "Cantarell", "Segoe UI", "DejaVu Sans"):
        if f in fams:
            return f
    return "sans-serif"


def qt_is_dark():
    try:
        cs = QtGui.QGuiApplication.styleHints().colorScheme()
        if cs == Qt.ColorScheme.Dark:
            return True
        if cs == Qt.ColorScheme.Light:
            return False
    except (AttributeError, TypeError):
        pass
    return QtWidgets.QApplication.palette().color(QtGui.QPalette.ColorRole.Window).lightness() < 128


LOGO_PATHS = ["/usr/share/icons/hicolor/256x256/apps/mainuan-limpeza.png",
              os.path.join(os.path.dirname(os.path.abspath(__file__)), "logo.png")]


def logo_pixmap(size):
    for p in LOGO_PATHS:
        if os.path.exists(p):
            pm = QtGui.QPixmap(p)
            return pm.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    return QtGui.QPixmap()


# ------------------------------------------------------------------ ícones (desenhados em código)
def draw_pixmap(kind, color, size=22):
    px = size * 2
    pm = QtGui.QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    p.scale(px / 44.0, px / 44.0)
    pen = QtGui.QPen(QtGui.QColor(color), 3.2)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    P, R, PF = QtCore.QPointF, QtCore.QRectF, QtGui.QPolygonF
    s, c = 44.0, 22.0

    def poly(pts, close=False):
        pg = PF([P(x, y) for x, y in pts])
        p.drawPolygon(pg) if close else p.drawPolyline(pg)

    if kind == "menu":
        for y in (12, 22, 32):
            p.drawLine(P(8, y), P(s - 8, y))
    elif kind == "check":
        p.drawEllipse(R(5, 5, s - 10, s - 10))
        poly([(13, 23), (20, 30), (32, 15)])
    elif kind == "dash":
        p.drawRoundedRect(R(6, 6, 14, 18), 3, 3)
        p.drawRoundedRect(R(24, 6, 14, 10), 3, 3)
        p.drawRoundedRect(R(24, 20, 14, 18), 3, 3)
        p.drawRoundedRect(R(6, 28, 14, 10), 3, 3)
    elif kind == "apps":
        for x in (7, 19, 31):
            for y in (7, 19, 31):
                p.drawRoundedRect(R(x, y, 6, 6), 2, 2)
    elif kind == "package":
        poly([(22, 4), (38, 12), (38, 32), (22, 40), (6, 32), (6, 12)], True)
        poly([(6, 12), (22, 21), (38, 12)])
        p.drawLine(P(22, 21), P(22, 40))
    elif kind == "folder":
        p.drawRoundedRect(R(5, 13, 34, 24), 4, 4)
        poly([(5, 13), (5, 10), (17, 10), (21, 14)])
    elif kind == "trash":
        p.drawLine(P(8, 13), P(36, 13))
        poly([(17, 13), (17, 8), (27, 8), (27, 13)])
        poly([(11, 13), (13, 37), (31, 37), (33, 13)])
        p.drawLine(P(19, 19), P(19, 31))
        p.drawLine(P(25, 19), P(25, 31))
    elif kind == "monitor":
        p.drawRoundedRect(R(4, 7, 36, 24), 3, 3)
        p.drawLine(P(c, 31), P(c, 38))
        p.drawLine(P(14, 38), P(30, 38))
    elif kind == "chip":
        p.drawRoundedRect(R(11, 11, s - 22, s - 22), 4, 4)
        p.drawRect(R(17, 17, s - 34, s - 34))
        for v in (17, 22, 27):
            p.drawLine(P(v, 4), P(v, 11))
            p.drawLine(P(v, s - 11), P(v, s - 4))
            p.drawLine(P(4, v), P(11, v))
            p.drawLine(P(s - 11, v), P(s - 4, v))
    elif kind == "layers":
        poly([(22, 6), (39, 15), (22, 24), (5, 15)], True)
        poly([(5, 22), (22, 31), (39, 22)])
        poly([(5, 29), (22, 38), (39, 29)])
    elif kind == "globe":
        p.drawEllipse(R(5, 5, s - 10, s - 10))
        p.drawEllipse(R(c - 8, 5, 16, s - 10))
        p.drawLine(P(5, c), P(s - 5, c))
    elif kind == "pkgdown":
        poly([(6, 22), (6, 38), (38, 38), (38, 22)])
        p.drawLine(P(c, 5), P(c, 26))
        poly([(14, 18), (c, 27), (30, 18)])
    elif kind == "clock":
        p.drawEllipse(R(5, 5, s - 10, s - 10))
        poly([(22, 12), (22, 22), (30, 27)])
    elif kind == "doc":
        poly([(10, 4), (26, 4), (34, 12), (34, 40), (10, 40), (10, 4)])
        poly([(26, 4), (26, 12), (34, 12)])
        p.drawLine(P(16, 22), P(28, 22))
        p.drawLine(P(16, 29), P(28, 29))
        p.drawLine(P(16, 35), P(23, 35))
    elif kind == "filex":
        poly([(10, 4), (26, 4), (34, 12), (34, 40), (10, 40), (10, 4)])
        poly([(26, 4), (26, 12), (34, 12)])
        p.drawLine(P(16, 22), P(28, 34))
        p.drawLine(P(28, 22), P(16, 34))
    elif kind == "book":
        poly([(22, 10), (22, 38)])
        poly([(22, 10), (14, 7), (5, 7), (5, 35), (14, 35), (22, 38), (30, 35), (39, 35), (39, 7), (30, 7), (22, 10)])
    elif kind == "unlink":
        p.drawArc(R(4, 14, 18, 16), 90 * 16, 180 * 16)
        p.drawLine(P(13, 14), P(17, 14))
        p.drawLine(P(13, 30), P(17, 30))
        p.drawArc(R(22, 14, 18, 16), -90 * 16, 180 * 16)
        p.drawLine(P(27, 14), P(31, 14))
        p.drawLine(P(27, 30), P(31, 30))
        p.drawLine(P(18, 6), P(20, 10))
        p.drawLine(P(26, 34), P(24, 38))
    elif kind == "ghost":
        path = QtGui.QPainterPath()
        path.moveTo(9, 38)
        path.lineTo(9, 19)
        path.arcTo(R(9, 6, 26, 26), 180, -180)
        path.lineTo(35, 38)
        path.lineTo(30, 34)
        path.lineTo(26, 38)
        path.lineTo(22, 34)
        path.lineTo(18, 38)
        path.lineTo(14, 34)
        path.closeSubpath()
        p.drawPath(path)
        p.drawPoint(P(17, 19))
        p.drawPoint(P(27, 19))
    elif kind == "camera":
        p.drawRoundedRect(R(5, 13, 34, 23), 4, 4)
        poly([(15, 13), (18, 8), (26, 8), (29, 13)])
        p.drawEllipse(R(15, 17, 14, 14))
    elif kind == "plug":
        p.drawLine(P(16, 5), P(16, 13))
        p.drawLine(P(28, 5), P(28, 13))
        poly([(10, 13), (34, 13), (34, 20)])
        path = QtGui.QPainterPath()
        path.moveTo(34, 20)
        path.arcTo(R(10, 8, 24, 24), 0, -180)
        path.lineTo(10, 13)
        p.drawPath(path)
        p.drawLine(P(22, 32), P(22, 40))
    elif kind == "hdd":
        p.drawRoundedRect(R(4, 12, 36, 20), 4, 4)
        p.drawLine(P(4, 24), P(40, 24))
        p.drawPoint(P(33, 28))
        p.drawPoint(P(27, 28))
    elif kind == "history":
        p.drawArc(R(6, 6, 32, 32), 200 * 16, -320 * 16)
        poly([(5, 10), (7, 18), (15, 16)])
        poly([(22, 13), (22, 22), (29, 26)])
    elif kind == "bell":
        path = QtGui.QPainterPath()
        path.moveTo(10, 32)
        path.lineTo(10, 20)
        path.arcTo(R(10, 7, 24, 26), 180, -180)
        path.lineTo(34, 32)
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(P(6, 32), P(38, 32))
        p.drawArc(R(17, 31, 10, 8), 0, -180 * 16)
    elif kind == "refresh":
        p.drawArc(R(8, 8, 28, 28), 30 * 16, 280 * 16)
        poly([(34, 6), (35, 15), (26, 15)])
    elif kind == "eye":
        path = QtGui.QPainterPath()
        path.moveTo(4, 22)
        path.quadTo(22, 4, 40, 22)
        path.quadTo(22, 40, 4, 22)
        p.drawPath(path)
        p.drawEllipse(R(16, 16, 12, 12))
    elif kind == "sparkle":
        poly([(22, 3), (26.5, 17.5), (41, 22), (26.5, 26.5), (22, 41), (17.5, 26.5), (3, 22), (17.5, 17.5)], True)
    elif kind == "bolt":
        poly([(c + 4, 4), (12, c + 3), (c, c + 3), (c - 4, s - 4), (s - 12, c - 3), (c, c - 3), (c + 4, 4)])
    elif kind == "shield":
        poly([(22, 4), (38, 10), (36, 26), (22, 40), (8, 26), (6, 10)], True)
    elif kind == "moon":
        path = QtGui.QPainterPath()
        path.addEllipse(R(6, 6, 32, 32))
        cut = QtGui.QPainterPath()
        cut.addEllipse(R(16, 2, 28, 28))
        p.drawPath(path.subtracted(cut))
    elif kind == "sun":
        p.drawEllipse(R(14, 14, 16, 16))
        for a in range(0, 360, 45):
            r1, r2 = 11, 17
            x, y = math.cos(math.radians(a)), math.sin(math.radians(a))
            p.drawLine(P(c + x * r1 * 1.4, c + y * r1 * 1.4), P(c + x * r2 * 1.2, c + y * r2 * 1.2))
    elif kind == "copy":
        p.drawRoundedRect(R(14, 14, 24, 24), 3, 3)
        poly([(30, 14), (30, 6), (6, 6), (6, 30), (14, 30)])
    elif kind == "up":
        p.drawLine(P(c, 36), P(c, 8))
        poly([(10, 20), (c, 8), (34, 20)])
    elif kind == "export":
        poly([(6, 22), (6, 38), (38, 38), (38, 22)])
        p.drawLine(P(c, 28), P(c, 6))
        poly([(14, 14), (c, 6), (30, 14)])
    elif kind == "lock":
        p.drawRoundedRect(R(9, 20, 26, 19), 4, 4)
        p.drawArc(R(14, 5, 16, 20), 0, 180 * 16)
        p.drawLine(P(14, 15), P(14, 21))
        p.drawLine(P(30, 15), P(30, 21))
    elif kind == "external":
        poly([(26, 6), (38, 6), (38, 18)])
        p.drawLine(P(38, 6), P(20, 24))
        poly([(32, 26), (32, 38), (6, 38), (6, 12), (18, 12)])
    else:  # info
        p.drawEllipse(R(6, 6, s - 12, s - 12))
        p.drawPoint(P(c, 15))
        p.drawLine(P(c, 21), P(c, 31))
    p.end()
    pm.setDevicePixelRatio(2.0)
    return pm


def make_icon(kind):
    ic = QtGui.QIcon()
    ic.addPixmap(draw_pixmap(kind, T["TEXT"]), QtGui.QIcon.Mode.Normal, QtGui.QIcon.State.Off)
    ic.addPixmap(draw_pixmap(kind, T["ACCENT"]), QtGui.QIcon.Mode.Normal, QtGui.QIcon.State.On)
    return ic


def badge_pixmap(kind, size=48, glass=False):
    px = size * 2
    pm = QtGui.QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    if glass:
        p.setBrush(QtGui.QColor(255, 255, 255, 46))
        p.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 140), 2))
        p.drawRoundedRect(QtCore.QRectF(2, 2, px - 4, px - 4), px * 0.24, px * 0.24)
    else:
        g = QtGui.QLinearGradient(0, 0, 0, px)
        g.setColorAt(0.0, QtGui.QColor(T["ACCENT"]))
        g.setColorAt(0.5, QtGui.QColor(T["ACCENT2"]))
        g.setColorAt(1.0, QtGui.QColor(T["DEEP"]))
        p.setBrush(QtGui.QBrush(g))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QtCore.QRectF(0, 0, px, px))
    glyph = draw_pixmap(kind, "#FFFFFF", int(size * 0.56))
    glyph.setDevicePixelRatio(1.0)
    off = (px - glyph.width()) // 2
    p.drawPixmap(off, off, glyph)
    p.end()
    pm.setDevicePixelRatio(2.0)
    return pm


# ------------------------------------------------------------------ widgets simples
def label(text, name=None, wrap=False):
    lab = QtWidgets.QLabel(text)
    if name:
        lab.setObjectName(name)
    lab.setWordWrap(wrap)
    return lab


def plain():
    w = QtWidgets.QWidget()
    w.setObjectName("plain")
    return w


def card(name="card"):
    f = QtWidgets.QFrame()
    f.setObjectName(name)
    return f


def button(text, name=None, icon=None):
    b = QtWidgets.QPushButton(text)
    if name:
        b.setObjectName(name)
    if icon:
        col = "#FFFFFF" if name in ("primary", "heroghost") else ("#016E77" if name == "herobtn" else T["TEXT"])
        b.setIcon(QtGui.QIcon(draw_pixmap(icon, col, 18)))
        b.setIconSize(QtCore.QSize(16, 16))
    return b


def esc(s):
    return html.escape(str(s))


def fit_dialog(dlg, w, h):
    a = QtWidgets.QApplication.primaryScreen().availableGeometry()
    dlg.resize(max(360, min(w, a.width() - 60)), max(240, min(h, a.height() - 110)))


def notify(parent, title, message, ok=True):
    dlg = QtWidgets.QDialog(parent)
    dlg.setWindowTitle(title)
    fit_dialog(dlg, 520, 320)
    lay = QtWidgets.QVBoxLayout(dlg)
    lay.setContentsMargins(30, 26, 30, 22)
    lay.setSpacing(12)
    ic = QtWidgets.QLabel()
    ic.setPixmap(draw_pixmap("check" if ok else "info", T["OK"] if ok else T["WARN"], 56))
    ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lay.addWidget(ic)
    h = label(title, "h2")
    h.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lay.addWidget(h)
    m = label(message, None, True)
    m.setAlignment(Qt.AlignmentFlag.AlignCenter)
    m.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    lay.addWidget(m)
    lay.addStretch(1)
    b = button(t("common.close"), "primary")
    b.setMinimumWidth(170)
    b.clicked.connect(dlg.accept)
    lay.addWidget(b, 0, Qt.AlignmentFlag.AlignHCenter)
    dlg.exec()


def scroll_wrap(page, min_w=600):
    page.setMinimumWidth(min_w)
    sa = QtWidgets.QScrollArea()
    sa.setWidgetResizable(True)
    sa.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
    sa.setWidget(page)
    return sa


class Task(QtCore.QThread):
    done = Signal(object, object)

    def __init__(self, fn, args, cb, parent=None):
        super().__init__(parent)
        self.fn, self.args, self.cb = fn, args, cb

    def run(self):
        try:
            res = self.fn(*self.args)
        except Exception as ex:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            res = {"error": str(ex), "__exc__": True}
        self.done.emit(self, res)


# ------------------------------------------------------------------ anel de saúde
def health_color(score):
    return T["DANGER"] if score < 40 else (T["WARN"] if score < 70 else T["OK"])


class HealthRing(QtWidgets.QWidget):
    def __init__(self, size=120, thickness=11, caption=""):
        super().__init__()
        self.setFixedSize(size, size)
        self.thick = thickness
        self.caption = caption
        self.target = 0
        self.value = 0.0
        self.loading = True
        self.anim = QtCore.QVariantAnimation(self)
        self.anim.setDuration(1100)
        self.anim.setEasingCurve(QtCore.QEasingCurve.Type.OutCubic)
        self.anim.valueChanged.connect(self._tick)

    def _tick(self, v):
        self.value = float(v)
        self.update()

    def set_score(self, score, loading=False):
        self.loading = loading
        if loading:
            self.update()
            return
        if score == self.target and self.value == score:
            return
        self.target = score
        self.anim.stop()
        self.anim.setStartValue(float(self.value))
        self.anim.setEndValue(float(score))
        self.anim.start()

    def paintEvent(self, _e):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        w = self.width()
        r = QtCore.QRectF(self.thick, self.thick, w - 2 * self.thick, w - 2 * self.thick)
        pen = QtGui.QPen(QtGui.QColor(T["TRACK"]), self.thick)
        p.setPen(pen)
        p.drawEllipse(r)
        if not self.loading:
            pen = QtGui.QPen(QtGui.QColor(health_color(self.target)), self.thick)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawArc(r, 90 * 16, int(-360 * 16 * self.value / 100.0))
        p.setPen(QtGui.QColor(T["TEXT"]))
        f = QtGui.QFont(FONT)
        f.setPixelSize(int(w * 0.27))
        f.setBold(True)
        p.setFont(f)
        txt = "…" if self.loading else str(int(round(self.value)))
        tr = QtCore.QRectF(0, 0, w, w * (0.92 if self.caption else 1.0))
        p.drawText(tr, Qt.AlignmentFlag.AlignCenter, txt)
        if self.caption:
            f2 = QtGui.QFont(FONT)
            f2.setPixelSize(max(9, int(w * 0.075)))
            f2.setBold(True)
            f2.setLetterSpacing(QtGui.QFont.SpacingType.AbsoluteSpacing, 1.2)
            p.setFont(f2)
            p.setPen(QtGui.QColor(T["MUTED"]))
            p.drawText(QtCore.QRectF(0, w * 0.60, w, w * 0.14), Qt.AlignmentFlag.AlignCenter, self.caption.upper())
        p.end()


class WeekChart(QtWidgets.QWidget):
    """Barras dos últimos 7 dias, com o tamanho por cima e o dia por baixo."""

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(140)
        self.data = []
        self.fmt = str

    def set_data(self, data, fmt):
        self.data, self.fmt = data, fmt
        self.update()

    def paintEvent(self, _e):
        if not self.data:
            return
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        n = len(self.data)
        mx = max(1, max(v for _l, v in self.data))
        slot = w / float(n)
        f = QtGui.QFont(FONT)
        f.setPixelSize(10)
        p.setFont(f)
        base = h - 18
        top = 30
        for i, (lab, v) in enumerate(self.data):
            x = i * slot + slot * 0.18
            bw = slot * 0.64
            bh = (base - top) * v / mx if v > 0 else 0
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QtGui.QColor(T["TRACK"]))
            p.drawRoundedRect(QtCore.QRectF(x, base - 2, bw, 2), 1, 1)
            if bh > 0:
                g = QtGui.QLinearGradient(0, base - bh, 0, base)
                g.setColorAt(0, QtGui.QColor(T["ACCENT"]))
                g.setColorAt(1, QtGui.QColor(T["DEEP"]))
                p.setBrush(QtGui.QBrush(g))
                p.drawRoundedRect(QtCore.QRectF(x, base - bh, bw, bh), 3, 3)
                p.setPen(QtGui.QColor(T["MUTED"]))
                p.drawText(QtCore.QRectF(i * slot, base - bh - 28, slot, 26),
                           Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom | Qt.TextFlag.TextWordWrap,
                           self.fmt(v))
            p.setPen(QtGui.QColor(T["MUTED"]))
            p.drawText(QtCore.QRectF(i * slot, base + 2, slot, 16), Qt.AlignmentFlag.AlignCenter, lab)
        p.end()


class UsageBar(QtWidgets.QWidget):
    """Barra de uso de um disco; a parte que a limpeza libertaria aparece tracejada."""

    def __init__(self, height=10):
        super().__init__()
        self.setFixedHeight(height)
        self.used = 0.0
        self.freeable = 0.0
        self.color = None

    def set_values(self, used_frac, freeable_frac, color=None):
        self.used = max(0.0, min(1.0, used_frac))
        self.freeable = max(0.0, min(self.used, freeable_frac))
        self.color = color
        self.update()

    def paintEvent(self, _e):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QColor(T["TRACK"]))
        p.drawRoundedRect(QtCore.QRectF(0, 0, w, h), h / 2, h / 2)
        uw = w * self.used
        if uw > 0:
            g = QtGui.QLinearGradient(0, 0, w, 0)
            g.setColorAt(0, QtGui.QColor(self.color or T["ACCENT"]))
            g.setColorAt(1, QtGui.QColor(self.color or T["DEEP"]))
            p.setBrush(QtGui.QBrush(g))
            p.drawRoundedRect(QtCore.QRectF(0, 0, uw, h), h / 2, h / 2)
            fw = w * self.freeable
            if fw > 0.5:
                br = QtGui.QBrush(QtGui.QColor(T["BG"]), Qt.BrushStyle.BDiagPattern)
                p.setBrush(br)
                p.drawRect(QtCore.QRectF(max(0, uw - fw), 0, fw, h))
        p.end()


# ------------------------------------------------------------------ tabela de linhas (páginas de limpeza)
ROLE_ROW = int(Qt.ItemDataRole.UserRole) + 1
ROLE_NOTE = int(Qt.ItemDataRole.UserRole) + 2
ROLE_RISK = int(Qt.ItemDataRole.UserRole) + 3


class NameDelegate(QtWidgets.QStyledItemDelegate):
    """Nome em destaque e, por baixo, a nota em letra pequena."""

    def paint(self, painter, option, index):
        opt = QtWidgets.QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        note = index.data(ROLE_NOTE)
        style = opt.widget.style() if opt.widget else QtWidgets.QApplication.style()
        text = opt.text
        opt.text = ""
        style.drawControl(QtWidgets.QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget)
        r = opt.rect.adjusted(6, 4, -6, -4)
        painter.save()
        f = QtGui.QFont(opt.font)
        f.setBold(True)
        painter.setFont(f)
        fm = QtGui.QFontMetrics(f)
        painter.setPen(QtGui.QColor(T["TEXT"]) if index.data(ROLE_RISK) != "protected" else QtGui.QColor(T["MUTED"]))
        top = r.top() if note else r.top() + (r.height() - fm.height()) // 2
        painter.drawText(QtCore.QRect(r.left(), top, r.width(), fm.height()),
                         int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                         fm.elidedText(text, Qt.TextElideMode.ElideMiddle, r.width()))
        if note:
            f2 = QtGui.QFont(opt.font)
            f2.setPointSizeF(max(7.0, opt.font.pointSizeF() * 0.86))
            painter.setFont(f2)
            painter.setPen(QtGui.QColor(T["MUTED"]))
            fm2 = QtGui.QFontMetrics(f2)
            painter.drawText(QtCore.QRect(r.left(), top + fm.height() + 1, r.width(), fm2.height() + 2),
                             int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop),
                             fm2.elidedText(note, Qt.TextElideMode.ElideRight, r.width()))
        painter.restore()


class RiskDelegate(QtWidgets.QStyledItemDelegate):
    def paint(self, painter, option, index):
        opt = QtWidgets.QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        txt = opt.text
        opt.text = ""
        style = opt.widget.style() if opt.widget else QtWidgets.QApplication.style()
        style.drawControl(QtWidgets.QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget)
        risk = index.data(ROLE_RISK)
        col = QtGui.QColor({"safe": T["OK"], "review": T["WARN"], "protected": T["DANGER"]}.get(risk, T["MUTED"]))
        painter.save()
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        f = QtGui.QFont(opt.font)
        f.setPointSizeF(max(7.0, opt.font.pointSizeF() * 0.86))
        painter.setFont(f)
        fm = QtGui.QFontMetrics(f)
        bw = fm.horizontalAdvance(txt) + 14
        bh = fm.height() + 4
        x = opt.rect.left() + 4
        y = opt.rect.top() + (opt.rect.height() - bh) // 2
        rr = QtCore.QRectF(x, y, bw, bh)
        fill = QtGui.QColor(col)
        fill.setAlpha(36)
        painter.setBrush(fill)
        painter.setPen(QtGui.QPen(col, 1))
        painter.drawRoundedRect(rr, bh / 2, bh / 2)
        painter.setPen(col)
        painter.drawText(rr, Qt.AlignmentFlag.AlignCenter, txt)
        painter.restore()

    def sizeHint(self, option, index):
        s = super().sizeHint(option, index)
        return QtCore.QSize(s.width() + 22, s.height())


class SizeItem(QtWidgets.QTableWidgetItem):
    def __lt__(self, other):
        a = self.data(int(Qt.ItemDataRole.UserRole) + 9)
        b = other.data(int(Qt.ItemDataRole.UserRole) + 9)
        try:
            return (a or 0) < (b or 0)
        except TypeError:
            return super().__lt__(other)


class RowsTable(QtWidgets.QTableWidget):
    """Tabela com caixa de seleção, nome (com nota), colunas de texto, tamanho e risco."""
    selection_changed = Signal()

    def __init__(self):
        super().__init__(0, 0)
        self.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.NoSelection)
        self.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.verticalHeader().setVisible(False)
        self.setAlternatingRowColors(True)
        self.setShowGrid(False)
        self.setWordWrap(True)
        self.setSortingEnabled(False)
        self.horizontalHeader().setSortIndicatorShown(True)
        self.horizontalHeader().sectionClicked.connect(self._sort)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.name_delegate = NameDelegate(self)
        self.risk_delegate = RiskDelegate(self)
        self.rows = []
        self._filling = False
        self.itemChanged.connect(self._changed)
        self.cellClicked.connect(self._clicked)

    def _sort(self, col):
        if col == 0:
            return
        hh = self.horizontalHeader()
        order = hh.sortIndicatorOrder()
        self._filling = True
        self.sortItems(col, order)
        self._filling = False

    def _clicked(self, r, c):
        if c == 0:
            return
        it = self.item(r, 0)
        if it is not None and bool(it.flags() & Qt.ItemFlag.ItemIsUserCheckable):
            it.setCheckState(Qt.CheckState.Unchecked if it.checkState() == Qt.CheckState.Checked
                             else Qt.CheckState.Checked)

    def _changed(self, _it):
        if not self._filling:
            self.selection_changed.emit()

    def setup(self, headers):
        """headers: títulos das colunas de texto; acrescenta Tamanho e Risco."""
        heads = [""] + headers + [t("cols.size"), t("cols.risk")]
        self.setColumnCount(len(heads))
        self.setHorizontalHeaderLabels(heads)
        hh = self.horizontalHeader()
        RM = QtWidgets.QHeaderView.ResizeMode
        hh.setSectionResizeMode(0, RM.Fixed)
        self.setColumnWidth(0, 34)
        for i in range(1, len(heads)):
            hh.setSectionResizeMode(i, RM.Interactive)
        hh.setSectionResizeMode(1, RM.Stretch)
        if len(headers) >= 2:
            hh.setSectionResizeMode(2, RM.Stretch)
        hh.setSectionResizeMode(len(heads) - 2, RM.ResizeToContents)
        hh.setSectionResizeMode(len(heads) - 1, RM.ResizeToContents)
        for i in range(3, len(heads) - 2):
            hh.setSectionResizeMode(i, RM.ResizeToContents)
        self.setItemDelegateForColumn(1, self.name_delegate)
        self.setItemDelegateForColumn(len(heads) - 1, self.risk_delegate)

    def fill(self, rows, texts, keep_checked=None):
        """rows: linhas; texts(row) -> (nome, nota, [outras colunas], tamanho_txt, risco_txt)."""
        self._filling = True
        self.setSortingEnabled(False)
        self.rows = rows
        self.setRowCount(len(rows))
        ncol = self.columnCount()
        for r, row in enumerate(rows):
            name, note, cols, size_txt, risk_txt = texts(row)
            enabled = row["risk"] != "protected"
            chk = QtWidgets.QTableWidgetItem()
            flags = Qt.ItemFlag.ItemIsEnabled
            if enabled:
                flags |= Qt.ItemFlag.ItemIsUserCheckable
            chk.setFlags(flags)
            on = enabled and keep_checked is not None and row["id"] in keep_checked
            if enabled:
                chk.setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
            chk.setData(ROLE_ROW, r)
            self.setItem(r, 0, chk)
            it = QtWidgets.QTableWidgetItem(name)
            it.setData(ROLE_NOTE, note or "")
            it.setData(ROLE_RISK, row["risk"])
            it.setData(ROLE_ROW, r)
            it.setToolTip(name + ("\n" + note if note else ""))
            self.setItem(r, 1, it)
            for i, txt in enumerate(cols):
                ci = QtWidgets.QTableWidgetItem(txt)
                ci.setToolTip(txt)
                if not enabled:
                    ci.setForeground(QtGui.QBrush(QtGui.QColor(T["MUTED"])))
                self.setItem(r, 2 + i, ci)
            si = SizeItem(size_txt)
            si.setData(int(Qt.ItemDataRole.UserRole) + 9, row["sizeBytes"])
            si.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.setItem(r, ncol - 2, si)
            ri = QtWidgets.QTableWidgetItem(risk_txt)
            ri.setData(ROLE_RISK, row["risk"])
            self.setItem(r, ncol - 1, ri)
            self.setRowHeight(r, 44 if note else 34)
        self._filling = False
        self.selection_changed.emit()

    def row_of(self, r):
        it = self.item(r, 0)
        idx = it.data(ROLE_ROW) if it is not None else None
        return self.rows[idx] if idx is not None and idx < len(self.rows) else None

    def checked(self):
        out = []
        for r in range(self.rowCount()):
            it = self.item(r, 0)
            if it is not None and bool(it.flags() & Qt.ItemFlag.ItemIsUserCheckable) and \
                    it.checkState() == Qt.CheckState.Checked:
                row = self.row_of(r)
                if row:
                    out.append(row)
        return out

    def set_checked(self, pred):
        self._filling = True
        for r in range(self.rowCount()):
            it = self.item(r, 0)
            row = self.row_of(r)
            if it is None or row is None or not bool(it.flags() & Qt.ItemFlag.ItemIsUserCheckable):
                continue
            if self.isRowHidden(r) and pred(row):
                continue
            it.setCheckState(Qt.CheckState.Checked if pred(row) else Qt.CheckState.Unchecked)
        self._filling = False
        self.selection_changed.emit()

    def apply_filter(self, risk, text):
        tl = text.strip().lower()
        for r in range(self.rowCount()):
            row = self.row_of(r)
            show = row is not None and (not risk or row["risk"] == risk)
            if show and tl:
                show = any(self.item(r, c) is not None and tl in (self.item(r, c).text() or "").lower()
                           for c in range(1, self.columnCount()))
                if not show and self.item(r, 1) is not None:
                    show = tl in (self.item(r, 1).data(ROLE_NOTE) or "").lower()
            self.setRowHidden(r, not show)
