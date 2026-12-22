"""
Stack Chat - Qt edition (PySide6)
------------------------------------------
Same features as the CustomTkinter dashboard, rebuilt on Qt so resizing,
maximising, the settings drawer and the light/dark switch are smooth
(Qt prepares each frame fully before showing it).

The sending engine, database loading and settings live in wa_core.py
(unchanged from the original dashboard).

Needs:   pip install PySide6 selenium mysql-connector-python
Run:     python whatsapp_dashboard_qt.py
"""

import os
import queue
import random
import sys
import threading
import time

try:
    from PySide6.QtCore import (Qt, QTimer, QPoint, QRectF, QSize, QEvent, QAbstractAnimation,
                                QPropertyAnimation, QEasingCurve, QParallelAnimationGroup,
                                Property)
    from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QIcon, QPixmap
    from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QFrame, QLabel,
                                   QPushButton, QPlainTextEdit, QVBoxLayout, QHBoxLayout,
                                   QSlider, QCheckBox, QFileDialog, QMessageBox,
                                   QGraphicsOpacityEffect, QScrollArea, QSizePolicy,
                                   QButtonGroup, QProgressBar, QLineEdit, QDialog,
                                   QComboBox, QGridLayout, QSystemTrayIcon)
except ImportError:
    print("This dashboard needs PySide6. Run:  pip install PySide6")
    input("Press Enter to close...")
    sys.exit(1)

from wa_direct import DirectEngine
from wa_core import (WhatsAppEngine, SELENIUM_OK, app_dir, migrate_old_data, parse_numbers, format_number,
                     normalize_number,
                     get_app_setting, set_app_setting, load_db_config,
                     fetch_numbers_from_db, fetch_contact_details, db_label, set_country_code,
                     save_db_config, DB_TYPES, parse_emails, fetch_emails_from_db,
                     GmailSender, gmail_credentials, save_gmail_credentials,
                     gmail_sent_today, gmail_add_sent, GMAIL_DAILY_LIMIT,
                     wa_sent_today, wa_add_sent, fill_name, has_name_tag)

# ================================================================ theme
ACCENTS = dict(PRIMARY="#16A34A", PRIMARY_H="#15803D", BLUE="#2563EB", BLUE_H="#1D4ED8",
               RED="#DC2626", RED_H="#B91C1C", VIOLET="#7C3AED", VIOLET_H="#6D28D9",
               AMBER="#D97706", AMBER_H="#B45309")

LIGHT = dict(ACCENTS, BG="#F4F6FB", CARD="#FFFFFF", DRAWER="#FFFFFF", BORDER="#E5E9F2",
             INPUT="#F8FAFC", TEXT="#0F172A", MUTED="#64748B", SOFT="#EEF2F7",
             DISABLED="#CBD5E1", TINT_G="#DCFCE7", TINT_B="#DBEAFE", TINT_R="#FEE2E2",
             TINT_A="#FEF3C7", TPL_HOVER="#BBF7D0", T_GREEN="#15803D", T_BLUE="#1D4ED8",
             T_RED="#B91C1C", T_AMBER="#B45309", SCRIM="rgba(15,23,42,0.22)")

DARK = dict(ACCENTS, BG="#0B1120", CARD="#1A2233", DRAWER="#111827", BORDER="#273247",
            INPUT="#0F172A", TEXT="#E5E7EB", MUTED="#94A3B8", SOFT="#232D40",
            DISABLED="#334155", TINT_G="#14532D", TINT_B="#1E3A8A", TINT_R="#7F1D1D",
            TINT_A="#78350F", TPL_HOVER="#166534", T_GREEN="#86EFAC", T_BLUE="#93C5FD",
            T_RED="#FCA5A5", T_AMBER="#FCD34D", SCRIM="rgba(0,0,0,0.40)")


def build_qss(P):
    return f"""
    QWidget#root {{ background: {P['BG']}; }}
    QLabel {{ color: {P['TEXT']}; background: transparent; }}
    QLabel[role="muted"] {{ color: {P['MUTED']}; }}
    QLabel[role="caption"] {{ color: {P['MUTED']}; font-size: 11px; font-weight: 700; }}
    QLabel[role="h1"] {{ font-size: 26px; font-weight: 700; }}
    QLabel[role="h2"] {{ font-size: 18px; font-weight: 700; }}
    QLabel[role="h3"] {{ font-size: 14px; font-weight: 700; }}
    QLabel[role="accent"] {{ color: {P['PRIMARY']}; font-weight: 700; }}

    QFrame#card {{ background: {P['CARD']}; border: 1px solid {P['BORDER']}; border-radius: 18px; }}
    QFrame#chip {{ background: {P['CARD']}; border: 1px solid {P['BORDER']}; border-radius: 12px; }}
    QFrame#drawer {{ background: {P['DRAWER']}; border-right: 1px solid {P['BORDER']}; }}
    QFrame#accCard {{ background: {P['SOFT']}; border-radius: 16px; }}
    QFrame#tip {{ background: {P['TINT_G']}; border-radius: 14px; }}
    QFrame#attBox {{ background: {P['SOFT']}; border: 2px solid {P['BORDER']}; border-radius: 14px; }}
    QFrame#fileRow {{ background: {P['CARD']}; border: 1px solid {P['BORDER']}; border-radius: 10px; }}
    QFrame#segWrap {{ background: {P['SOFT']}; border-radius: 11px; }}

    QLabel#chipVal[tone="blue"]   {{ color: {P['BLUE']};   font-size: 18px; font-weight: 700; }}
    QLabel#chipVal[tone="green"]  {{ color: {P['PRIMARY']}; font-size: 18px; font-weight: 700; }}
    QLabel#chipVal[tone="red"]    {{ color: {P['RED']};    font-size: 18px; font-weight: 700; }}
    QLabel#chipVal[tone="violet"] {{ color: {P['VIOLET']}; font-size: 18px; font-weight: 700; }}
    QFrame#chipBar[tone="blue"]   {{ background: {P['BLUE']};   border-radius: 2px; }}
    QFrame#chipBar[tone="green"]  {{ background: {P['PRIMARY']}; border-radius: 2px; }}
    QFrame#chipBar[tone="red"]    {{ background: {P['RED']};    border-radius: 2px; }}
    QFrame#chipBar[tone="violet"] {{ background: {P['VIOLET']}; border-radius: 2px; }}

    QLabel#logo {{ background: {P['PRIMARY']}; color: white; border-radius: 14px; font-size: 22px; }}
    QLabel#pill {{ border-radius: 10px; padding: 3px 12px; font-size: 12px; font-weight: 700; }}
    QLabel#pill[kind="green"] {{ background: {P['TINT_G']}; color: {P['T_GREEN']}; }}
    QLabel#pill[kind="red"]   {{ background: {P['TINT_R']}; color: {P['T_RED']}; }}
    QLabel#pill[kind="amber"] {{ background: {P['TINT_A']}; color: {P['T_AMBER']}; }}
    QLabel#pill[kind="grey"]  {{ background: {P['SOFT']}; color: {P['MUTED']}; }}
    QLabel#badge {{ background: {P['TINT_B']}; color: {P['T_BLUE']}; border-radius: 8px;
                    padding: 2px 10px; font-size: 12px; font-weight: 700; }}
    QFrame#sendCard {{ background: {P['CARD']}; border: 1px solid {P['BORDER']}; border-radius: 22px; }}
    QLabel#scAvatar {{ background: {P['TINT_G']}; color: {P['T_GREEN']}; border-radius: 30px;
                       font-size: 22px; font-weight: 800; }}
    QLabel#scAvatar[state="ok"]   {{ background: {P['PRIMARY']}; color: white; }}
    QLabel#scAvatar[state="fail"] {{ background: {P['RED']}; color: white; }}
    QLabel#scName {{ font-size: 19px; font-weight: 800; }}
    QLabel#scLine {{ color: {P['MUTED']}; font-size: 13px; }}
    QLabel#scStep {{ color: {P['MUTED']}; font-size: 11px; font-weight: 800; }}
    QLabel#scStatus {{ border-radius: 12px; padding: 6px 14px; font-size: 13px; font-weight: 700; }}
    QLabel#scStatus[kind="amber"] {{ background: {P['TINT_A']}; color: {P['T_AMBER']}; }}
    QLabel#scStatus[kind="green"] {{ background: {P['TINT_G']}; color: {P['T_GREEN']}; }}
    QLabel#scStatus[kind="red"]   {{ background: {P['TINT_R']}; color: {P['T_RED']}; }}
    QLabel#toast {{ color: white; border-radius: 12px; padding: 12px 18px; font-size: 13px; font-weight: 600; }}
    QLabel#toast[kind="info"]    {{ background: {P['BLUE']}; }}
    QLabel#toast[kind="success"] {{ background: {P['PRIMARY']}; }}
    QLabel#toast[kind="warn"]    {{ background: {P['AMBER']}; }}
    QLabel#toast[kind="error"]   {{ background: {P['RED']}; }}

    QPlainTextEdit {{ background: {P['INPUT']}; color: {P['TEXT']}; border: 1px solid {P['BORDER']};
                      border-radius: 12px; padding: 8px; font-size: 14px;
                      selection-background-color: {P['PRIMARY']}; selection-color: white; }}
    QPlainTextEdit:focus {{ border: 1px solid {P['PRIMARY']}; }}
    QPlainTextEdit[error="true"] {{ border: 2px solid {P['RED']}; }}
    QLineEdit {{ background: {P['INPUT']}; color: {P['TEXT']}; border: 1px solid {P['BORDER']};
                 border-radius: 10px; padding: 6px 8px; font-size: 14px; font-weight: 600;
                 selection-background-color: {P['PRIMARY']}; selection-color: white; }}
    QLineEdit:focus {{ border: 1px solid {P['PRIMARY']}; }}
    QDialog {{ background: {P['CARD']}; }}
    QComboBox {{ background: {P['INPUT']}; color: {P['TEXT']}; border: 1px solid {P['BORDER']};
                 border-radius: 10px; padding: 6px 10px; font-size: 14px; }}
    QComboBox:focus {{ border: 1px solid {P['PRIMARY']}; }}
    QComboBox QAbstractItemView {{ background: {P['CARD']}; color: {P['TEXT']};
                                   selection-background-color: {P['PRIMARY']}; selection-color: white; }}

    QPushButton {{ border: none; border-radius: 10px; padding: 8px 14px; font-size: 13px; font-weight: 600; }}
    QLabel#tagline {{ font-size: 11px; font-style: italic; }}
    QMessageBox {{ background: {P['CARD']}; }}
    QMessageBox QLabel {{ color: {P['TEXT']}; font-size: 13px; }}
    QMessageBox QPushButton {{ background: {P['SOFT']}; color: {P['TEXT']}; min-width: 84px; }}
    QMessageBox QPushButton:hover {{ background: {P['BORDER']}; }}
    QMessageBox QPushButton:default {{ background: {P['PRIMARY']}; color: white; }}
    QPushButton:disabled {{ background: {P['DISABLED']}; color: {P['MUTED']}; }}
    QPushButton#primary, QPushButton#send {{ background: {P['PRIMARY']}; color: white; }}
    QPushButton#primary:hover, QPushButton#send:hover {{ background: {P['PRIMARY_H']}; }}
    QPushButton#send {{ font-size: 15px; border-radius: 14px; }}
    QPushButton#send[mode="stop"] {{ background: {P['RED']}; }}
    QPushButton#send[mode="stop"]:hover {{ background: {P['RED_H']}; }}
    QPushButton#connect {{ color: white; font-size: 14px; border-radius: 12px; }}
    QPushButton#connect[kind="blue"]  {{ background: {P['BLUE']}; }}
    QPushButton#connect[kind="blue"]:hover {{ background: {P['BLUE_H']}; }}
    QPushButton#connect[kind="green"] {{ background: {P['PRIMARY']}; }}
    QPushButton#connect[kind="green"]:hover {{ background: {P['PRIMARY_H']}; }}
    QPushButton#connect[kind="amber"] {{ background: {P['AMBER']}; }}
    QPushButton#soft {{ background: {P['SOFT']}; color: {P['TEXT']}; }}
    QPushButton#soft:hover {{ background: {P['BORDER']}; }}
    QPushButton#ghost {{ background: transparent; color: {P['MUTED']}; font-weight: 500; }}
    QPushButton#ghost:hover {{ background: {P['SOFT']}; }}
    QPushButton#tpl {{ background: {P['TINT_G']}; color: {P['T_GREEN']}; border-radius: 13px;
                       padding: 5px 12px; font-size: 12px; }}
    QPushButton#tpl:hover {{ background: {P['TPL_HOVER']}; }}
    QPushButton#violet {{ background: {P['VIOLET']}; color: white; }}
    QPushButton#violet:hover {{ background: {P['VIOLET_H']}; }}
    QPushButton#menu {{ background: {P['CARD']}; color: {P['TEXT']}; border: 1px solid {P['BORDER']};
                        border-radius: 12px; font-size: 18px; padding: 0px; }}
    QPushButton#menu:hover {{ background: {P['SOFT']}; }}
    QPushButton#close {{ background: {P['SOFT']}; color: {P['TEXT']}; border-radius: 10px; padding: 0px; font-size: 14px; }}
    QPushButton#close:hover {{ background: {P['BORDER']}; }}
    QPushButton#seg {{ background: transparent; color: {P['TEXT']}; border-radius: 9px; padding: 7px 10px; }}
    QPushButton#seg:checked {{ background: {P['PRIMARY']}; color: white; }}
    QPushButton#remove {{ background: transparent; color: {P['RED']}; font-size: 14px; padding: 2px 8px; }}
    QPushButton#remove:hover {{ background: {P['TINT_R']}; }}

    QSlider::groove:horizontal {{ height: 6px; background: {P['BORDER']}; border-radius: 3px; }}
    QSlider::sub-page:horizontal {{ background: {P['PRIMARY']}; border-radius: 3px; }}
    QSlider::handle:horizontal {{ background: {P['PRIMARY']}; width: 18px; height: 18px;
                                  margin: -6px 0; border-radius: 9px; }}

    QScrollArea {{ background: transparent; border: none; }}
    QScrollArea > QWidget > QWidget {{ background: transparent; }}
    QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
    QScrollBar::handle:vertical {{ background: {P['BORDER']}; border-radius: 4px; min-height: 30px; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
    QScrollArea#drawerScroll QScrollBar::handle:vertical {{ background: {P['PRIMARY']}; }}
    QScrollArea#drawerScroll QScrollBar::handle:vertical:hover {{ background: {P['PRIMARY_H']}; }}

    QProgressBar {{ background: {P['SOFT']}; border: none; border-radius: 2px; }}
    QProgressBar::chunk {{ background: {P['PRIMARY']}; border-radius: 2px; }}
    """


TEMPLATES = [
    ("👋  Greeting", "Hello! Hope you're doing well. "),
    ("📅  Reminder", "Gentle reminder about our meeting on ____ at ____. "),
    ("🙏  Thank you", "Thank you so much for your time and support! "),
    ("📎  Sharing a file", "Please find the attached file below. "),
]

MEDIA_EXT = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".mp4", ".3gp", ".mov", ".avi", ".mkv"}
DRAWER_W = 340


def file_icon(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in {".jpg", ".jpeg", ".png", ".gif", ".webp"}:
        return "🖼️"
    if ext in {".mp4", ".3gp", ".mov", ".avi", ".mkv"}:
        return "🎬"
    if ext == ".pdf":
        return "📕"
    if ext in {".doc", ".docx", ".txt"}:
        return "📄"
    if ext in {".xls", ".xlsx", ".csv"}:
        return "📊"
    if ext in {".ppt", ".pptx"}:
        return "📽️"
    if ext in {".mp3", ".wav", ".m4a", ".ogg"}:
        return "🎵"
    if ext in {".zip", ".rar", ".7z"}:
        return "🗜️"
    return "📁"


def human_size(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


def repolish(w):
    """Re-apply the stylesheet after changing a dynamic property."""
    w.style().unpolish(w)
    w.style().polish(w)
    w.update()


def label(text, role=None, wrap=False):
    lbl = QLabel(text)
    if role:
        lbl.setProperty("role", role)
    lbl.setWordWrap(wrap)
    return lbl


def button(text, name, slot=None, height=None):
    b = QPushButton(text)
    b.setObjectName(name)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    if height:
        b.setFixedHeight(height)
    if slot:
        # call the handler without Qt's extra "checked" argument
        b.clicked.connect(lambda checked=False, f=slot: f())
    return b


# ================================================================ toggle switch
class Toggle(QCheckBox):
    """iOS-style switch with an animated knob."""

    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self._pos = 0.0
        self.on_color = QColor(ACCENTS["PRIMARY"])
        self.off_color = QColor(LIGHT["DISABLED"])
        self.text_color = QColor(LIGHT["TEXT"])
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._anim = QPropertyAnimation(self, b"knob", self)
        self._anim.setDuration(170)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.toggled.connect(self._animate)

    def _animate(self, checked):
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def set_now(self, checked):
        self.blockSignals(True)
        self.setChecked(checked)
        self.blockSignals(False)
        self._pos = 1.0 if checked else 0.0
        self.update()

    def get_knob(self):
        return self._pos

    def set_knob(self, value):
        self._pos = value
        self.update()

    knob = Property(float, get_knob, set_knob)

    def set_colors(self, off_color, text_color):
        self.off_color = QColor(off_color)
        self.text_color = QColor(text_color)
        self.update()

    def sizeHint(self):
        return QSize(56 + self.fontMetrics().horizontalAdvance(self.text()), 28)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        top = (self.height() - 22) / 2
        a, b = self.off_color, self.on_color
        k = self._pos
        track = QColor(int(a.red() + (b.red() - a.red()) * k),
                       int(a.green() + (b.green() - a.green()) * k),
                       int(a.blue() + (b.blue() - a.blue()) * k))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(QRectF(0, top, 42, 22), 11, 11)
        p.setBrush(QColor("white"))
        p.drawEllipse(QRectF(3 + k * 20, top + 3, 16, 16))
        p.setPen(self.text_color)
        p.drawText(QRectF(52, 0, self.width() - 52, self.height()),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())
        p.end()


class DbSettingsDialog(QDialog):
    """In-app form for the contacts database (replaces editing db_config.ini by hand)."""

    TYPES = ["mysql", "mssql", "postgres", "oracle", "sqlite"]

    def __init__(self, parent, cfg, palette):
        super().__init__(parent)
        self.setWindowTitle("Database settings")
        self.setModal(True)
        self.setMinimumWidth(520)
        self.palette_ = palette
        self._test_result = None
        g = lambda k, d="": (cfg.get(k, d) if cfg is not None else d) or d

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(12)
        title = QLabel("Database settings")
        title.setStyleSheet("font-size: 18px; font-weight: 700;")
        lay.addWidget(title)
        lay.addWidget(label("Load phone numbers from your own database. "
                            "The password is saved encrypted on this PC.", "muted", wrap=True))

        self.enabled = Toggle("Use a database for contacts")
        self.enabled.set_now(str(g("enabled", "no")).lower() in ("yes", "true", "1"))
        lay.addWidget(self.enabled)

        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        row = 0

        def add(text, widget, span=False):
            nonlocal row
            grid.addWidget(label(text), row, 0)
            grid.addWidget(widget, row, 1, 1, 2 if span else 1)
            row += 1

        self.type_box = QComboBox()
        for t in self.TYPES:
            self.type_box.addItem(DB_TYPES[t][0], t)
        try:
            from wa_core import db_type
            cur = db_type(cfg) if cfg is not None else "mysql"
        except Exception:
            cur = "mysql"
        self.type_box.setCurrentIndex(self.TYPES.index(cur) if cur in self.TYPES else 0)
        add("Database type", self.type_box, span=True)

        self.host = QLineEdit(g("host", "localhost"))
        self.port = QLineEdit(g("port", ""))
        self.port.setFixedWidth(90)
        hp = QHBoxLayout()
        hp.setSpacing(8)
        hp.addWidget(self.host, 1)
        hp.addWidget(label("Port"))
        hp.addWidget(self.port)
        grid.addWidget(label("Server (host)"), row, 0)
        grid.addLayout(hp, row, 1, 1, 2)
        row += 1

        self.user = QLineEdit(g("user", ""))
        add("Username", self.user, span=True)

        self.password = QLineEdit(g("password", ""))
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.btn_eye = button("👁", "soft", self._toggle_password, 34)
        self.btn_eye.setFixedWidth(44)
        pw = QHBoxLayout()
        pw.setSpacing(8)
        pw.addWidget(self.password, 1)
        pw.addWidget(self.btn_eye)
        grid.addWidget(label("Password"), row, 0)
        grid.addLayout(pw, row, 1, 1, 2)
        row += 1

        self.database = QLineEdit(g("database", ""))
        self.btn_browse = button("Browse…", "soft", self._browse, 34)
        db = QHBoxLayout()
        db.setSpacing(8)
        db.addWidget(self.database, 1)
        db.addWidget(self.btn_browse)
        self.db_label = label("Database name")
        grid.addWidget(self.db_label, row, 0)
        grid.addLayout(db, row, 1, 1, 2)
        row += 1

        self.table = QLineEdit(g("table", "contacts"))
        add("Table", self.table, span=True)
        self.column = QLineEdit(g("phone_column", "phone"))
        add("Phone column", self.column, span=True)
        self.email_col = QLineEdit(g("email_column", "email"))
        add("Email column", self.email_col, span=True)
        self.where = QLineEdit(g("where", ""))
        self.where.setPlaceholderText("optional, e.g.  status = 'active'")
        add("Filter (WHERE)", self.where, span=True)
        self.query = QLineEdit(g("query", ""))
        self.query.setPlaceholderText("optional: your own SELECT (first column = phone)")
        add("Custom query", self.query, span=True)
        lay.addLayout(grid)

        self.trusted = Toggle("Use Windows login (SQL Server)")
        self.trusted.set_now(str(g("trusted_connection", "no")).lower() in ("yes", "true", "1"))
        lay.addWidget(self.trusted)
        self.auto = Toggle("Load contacts when the app opens")
        self.auto.set_now(str(g("auto_load", "yes")).lower() in ("yes", "true", "1"))
        lay.addWidget(self.auto)

        self.status = label("", "muted", wrap=True)
        lay.addWidget(self.status)

        btns = QHBoxLayout()
        btns.setSpacing(8)
        self.btn_test = button("🔌  Test", "soft", self._test, 40)
        btns.addWidget(self.btn_test)
        btns.addStretch(1)
        btns.addWidget(button("Cancel", "ghost", self.reject, 40))
        self.btn_save = button("💾  Save", "primary", self._save, 40)
        btns.addWidget(self.btn_save)
        lay.addLayout(btns)

        for t in (self.enabled, self.trusted, self.auto):
            t.set_colors(palette["DISABLED"], palette["TEXT"])
        self.type_box.currentIndexChanged.connect(self._on_type)
        self.trusted.toggled.connect(lambda _=None: self._on_type())
        self._on_type()

        self._poll = QTimer(self)
        self._poll.timeout.connect(self._check_test)

    # ---- helpers
    def kind(self):
        k = self.type_box.currentData()
        return k if k in self.TYPES else "mysql"

    def values(self):
        return {
            "enabled": "yes" if self.enabled.isChecked() else "no",
            "type": self.kind(),
            "host": self.host.text().strip(),
            "port": "".join(ch for ch in self.port.text() if ch.isdigit()),
            "user": self.user.text().strip(),
            "password": self.password.text(),
            "database": self.database.text().strip(),
            "table": self.table.text().strip() or "contacts",
            "phone_column": self.column.text().strip() or "phone",
            "email_column": self.email_col.text().strip() or "email",
            "where": self.where.text().strip(),
            "query": self.query.text().strip(),
            "trusted_connection": "yes" if self.trusted.isChecked() else "no",
            "auto_load": "yes" if self.auto.isChecked() else "no",
        }

    def _on_type(self, *_):
        k = self.kind()
        is_sqlite = k == "sqlite"
        win_login = k == "mssql" and self.trusted.isChecked()
        for w in (self.host, self.port):
            w.setEnabled(not is_sqlite)
        for w in (self.user, self.password, self.btn_eye):
            w.setEnabled(not is_sqlite and not win_login)
        self.btn_browse.setVisible(is_sqlite)
        self.trusted.setVisible(k == "mssql")
        self.db_label.setText({"oracle": "Service name", "sqlite": "Database file"}.get(k, "Database name"))
        default = DB_TYPES[k][1]
        self.port.setPlaceholderText(str(default) if default else "")

    def _toggle_password(self):
        hidden = self.password.echoMode() == QLineEdit.EchoMode.Password
        self.password.setEchoMode(QLineEdit.EchoMode.Normal if hidden else QLineEdit.EchoMode.Password)

    def _browse(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose SQLite database", "",
                                              "SQLite database (*.db *.sqlite *.sqlite3);;All files (*)")
        if path:
            self.database.setText(path)

    def _section(self):
        import configparser
        cp = configparser.ConfigParser(interpolation=None)
        cp["database"] = {k: str(v) for k, v in self.values().items()}
        return cp["database"]

    def _test(self):
        self.btn_test.setEnabled(False)
        self.btn_test.setText("⏳  Testing...")
        self.status.setText("Connecting...")
        self._test_result = None
        sec = self._section()

        def work():
            try:
                nums, rows = fetch_numbers_from_db(sec)
                self._test_result = (True, f"✓  Connected to {db_label(sec)} — {len(nums)} numbers found.")
            except Exception as e:
                msg = str(e).splitlines()[0] if str(e) else type(e).__name__
                self._test_result = (False, f"✗  {msg}")
        threading.Thread(target=work, daemon=True).start()
        self._poll.start(150)

    def _check_test(self):
        if self._test_result is None:
            return
        self._poll.stop()
        ok, msg = self._test_result
        self.status.setText(msg)
        self.status.setStyleSheet(f"color: {self.palette_['PRIMARY'] if ok else self.palette_['RED']};")
        self.btn_test.setEnabled(True)
        self.btn_test.setText("🔌  Test")

    def _save(self):
        try:
            self.saved_path = save_db_config(self.values())
        except Exception as e:
            self.status.setText(f"✗  Couldn't save: {e}")
            self.status.setStyleSheet(f"color: {self.palette_['RED']};")
            return
        self.accept()


class GmailDialog(QDialog):
    """Gmail address + App Password, with a Test button."""

    def __init__(self, parent, palette):
        super().__init__(parent)
        self.setWindowTitle("Gmail account")
        self.setModal(True)
        self.setMinimumWidth(500)
        self.palette_ = palette
        self._test_result = None
        user, pw = gmail_credentials()

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(10)
        title = QLabel("Gmail account")
        title.setStyleSheet("font-size: 18px; font-weight: 700;")
        lay.addWidget(title)
        lay.addWidget(label("Emails are sent from this Gmail account. Use an App Password, "
                            "not your normal Google password.", "muted", wrap=True))
        steps = label("How to get an App Password:\n"
                      "1. Turn on 2-Step Verification in your Google Account.\n"
                      "2. Open myaccount.google.com/apppasswords\n"
                      "3. Create one named \"Stack Chat\" and copy the 16-letter code here.",
                      "muted", wrap=True)
        steps.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(steps)

        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        self.user = QLineEdit(user)
        self.user.setPlaceholderText("you@gmail.com")
        grid.addWidget(label("Gmail address"), 0, 0)
        grid.addWidget(self.user, 0, 1)
        self.pw = QLineEdit(pw)
        self.pw.setPlaceholderText("abcd efgh ijkl mnop")
        self.pw.setEchoMode(QLineEdit.EchoMode.Password)
        eye = button("👁", "soft", self._toggle_pw, 34)
        eye.setFixedWidth(44)
        pr = QHBoxLayout()
        pr.setSpacing(8)
        pr.addWidget(self.pw, 1)
        pr.addWidget(eye)
        grid.addWidget(label("App Password"), 1, 0)
        grid.addLayout(pr, 1, 1)
        lay.addLayout(grid)

        self.status = label("", "muted", wrap=True)
        lay.addWidget(self.status)
        btns = QHBoxLayout()
        btns.setSpacing(8)
        self.btn_test = button("🔌  Test", "soft", self._test, 40)
        btns.addWidget(self.btn_test)
        btns.addStretch(1)
        btns.addWidget(button("Cancel", "ghost", self.reject, 40))
        btns.addWidget(button("💾  Save", "primary", self._save, 40))
        lay.addLayout(btns)
        self._poll = QTimer(self)
        self._poll.timeout.connect(self._check)

    def _toggle_pw(self):
        hidden = self.pw.echoMode() == QLineEdit.EchoMode.Password
        self.pw.setEchoMode(QLineEdit.EchoMode.Normal if hidden else QLineEdit.EchoMode.Password)

    def _test(self):
        user, pw = self.user.text().strip(), self.pw.text().strip()
        self.btn_test.setEnabled(False)
        self.btn_test.setText("⏳  Testing...")
        self.status.setText("Signing in to Gmail...")
        self._test_result = None

        def work():
            g = GmailSender(user, pw)
            try:
                g.connect()
                self._test_result = (True, f"✓  Signed in as {user}. Ready to send.")
            except Exception as e:
                self._test_result = (False, f"✗  {e}")
            finally:
                g.close()
        threading.Thread(target=work, daemon=True).start()
        self._poll.start(150)

    def _check(self):
        if self._test_result is None:
            return
        self._poll.stop()
        ok, msg = self._test_result
        self.status.setText(msg)
        self.status.setStyleSheet(f"color: {self.palette_['PRIMARY'] if ok else self.palette_['RED']};")
        self.btn_test.setEnabled(True)
        self.btn_test.setText("🔌  Test")

    def _save(self):
        user = self.user.text().strip()
        if user and not parse_emails(user):
            self.status.setText("✗  That doesn't look like an email address.")
            self.status.setStyleSheet(f"color: {self.palette_['RED']};")
            return
        save_gmail_credentials(user, self.pw.text())
        self.saved_user = user or "(cleared)"
        self.accept()


class QrDialog(QDialog):
    """Shows WhatsApp's QR code inside Stack Chat (Direct mode)."""

    def __init__(self, parent, on_cancel):
        super().__init__(parent)
        self.setWindowTitle("Link WhatsApp")
        self.setModal(False)
        self._on_cancel = on_cancel
        self._done = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(10)
        title = QLabel("Scan to link WhatsApp")
        title.setStyleSheet("font-size: 18px; font-weight: 700;")
        lay.addWidget(title)
        lay.addWidget(label("On your phone open WhatsApp → Linked devices → Link a device, "
                            "then point the camera at this code.", "muted", wrap=True))
        self.img = QLabel("Getting a QR code…")
        self.img.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.img.setFixedSize(300, 300)
        self.img.setStyleSheet("background: white; border-radius: 12px; color: #444;")
        lay.addWidget(self.img, 0, Qt.AlignmentFlag.AlignHCenter)
        lay.addWidget(label("The code refreshes by itself every ~20 seconds.", "muted", wrap=True))
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(button("Cancel", "ghost", self.reject, 38))
        lay.addLayout(row)

    def set_qr(self, png):
        pm = QPixmap()
        if pm.loadFromData(png):
            self.img.setPixmap(pm.scaled(290, 290, Qt.AspectRatioMode.KeepAspectRatio,
                                         Qt.TransformationMode.SmoothTransformation))

    def finish(self):
        self._done = True
        self.accept()

    def reject(self):
        if not self._done and self._on_cancel:
            self._on_cancel()
        super().reject()


class SendCard(QWidget):
    """'Now sending' pop-up: one card per contact that slides in, gets ticked when the
    message is delivered, then slides away as the next contact's card arrives."""

    W = 380

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.fx = QGraphicsOpacityEffect(self)
        self.fx.setOpacity(0.0)
        self.setGraphicsEffect(self.fx)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.frame = QFrame()
        self.frame.setObjectName("sendCard")
        outer.addWidget(self.frame)
        lay = QVBoxLayout(self.frame)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(10)
        self.step = QLabel("SENDING")
        self.step.setObjectName("scStep")
        lay.addWidget(self.step)
        row = QHBoxLayout()
        row.setSpacing(14)
        self.avatar = QLabel("?")
        self.avatar.setObjectName("scAvatar")
        self.avatar.setFixedSize(60, 60)
        self.avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self.avatar, 0, Qt.AlignmentFlag.AlignTop)
        info = QVBoxLayout()
        info.setSpacing(3)
        self.name = QLabel()
        self.name.setObjectName("scName")
        self.phone = QLabel()
        self.phone.setObjectName("scLine")
        self.email = QLabel()
        self.email.setObjectName("scLine")
        for w in (self.name, self.phone, self.email):
            w.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
            info.addWidget(w)
        row.addLayout(info, 1)
        lay.addLayout(row)
        self.status = QLabel()
        self.status.setObjectName("scStatus")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        self.footer = QLabel("")
        self.footer.setObjectName("scLine")
        lay.addWidget(self.footer)
        self.setFixedWidth(self.W)
        self.hide()

        self._anim = None
        self._pending = None
        self._tick = QTimer(self)
        self._tick.setInterval(1000)
        self._tick.timeout.connect(self._countdown)
        self._left = 0
        self._dots = 0
        self._busy_timer = QTimer(self)
        self._busy_timer.setInterval(450)
        self._busy_timer.timeout.connect(self._animate_dots)
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.dismiss)

    # ---- placement
    anchor = None      # widget the card sits beside (the database badge)

    def home_pos(self):
        r = self.parentWidget().rect()
        self.adjustSize()
        a = self.anchor
        if a is not None and a.isVisible():
            p = a.mapTo(self.parentWidget(), QPoint(a.width(), 0))
            x = min(p.x() + 16, r.width() - self.width() - 16)
            y = max(12, min(p.y() - 26, r.height() - self.height() - 16))
            return QPoint(max(16, x), y)
        x = (r.width() - self.width()) // 2
        y = max(90, min((r.height() - self.height()) // 2 - 30, r.height() - self.height() - 150))
        return QPoint(x, y)

    def reposition(self):
        if self.isVisible() and (self._anim is None or
                                 self._anim.state() != QAbstractAnimation.State.Running):
            self.move(self.home_pos())

    # ---- animation helpers
    def _run(self, start_pos, end_pos, start_op, end_op, ms, curve, done=None):
        if self._anim is not None:
            self._anim.stop()
        group = QParallelAnimationGroup(self)
        slide = QPropertyAnimation(self, b"pos")
        slide.setDuration(ms)
        slide.setStartValue(start_pos)
        slide.setEndValue(end_pos)
        slide.setEasingCurve(curve)
        fade = QPropertyAnimation(self.fx, b"opacity")
        fade.setDuration(ms)
        fade.setStartValue(start_op)
        fade.setEndValue(end_op)
        fade.setEasingCurve(curve)
        group.addAnimation(slide)
        group.addAnimation(fade)
        if done:
            group.finished.connect(done)
        self._anim = group
        group.start()

    # ---- public API
    def show_contact(self, title, phone, email, idx, total, verb):
        """Bring in the card for the contact that's being sent to now."""
        self._hide_timer.stop()
        self._tick.stop()
        self._pending = (title, phone, email, idx, total, verb)
        if self.isVisible() and self.fx.opacity() > 0.05:
            home = self.home_pos()
            self._run(self.pos(), home - QPoint(70, 0), self.fx.opacity(), 0.0, 200,
                      QEasingCurve.Type.InCubic, self._enter)
        else:
            self._enter(from_below=True)

    def _enter(self, from_below=False):
        if not self._pending:
            return
        title, phone, email, idx, total, verb = self._pending
        self._pending = None
        self._fill(title, phone, email, idx, total, verb)
        self.show()
        self.raise_()
        home = self.home_pos()
        start = home + (QPoint(0, 28) if from_below else QPoint(70, 0))
        self.move(start)
        self._run(start, home, 0.0, 1.0, 320, QEasingCurve.Type.OutCubic)

    def _fill(self, title, phone, email, idx, total, verb):
        self.step.setText(f"{verb.upper()}  ·  {idx} OF {total}")
        self.name.setText(title)
        self.phone.setText("Not in your contacts" if phone and title == phone
                           else (f"📞  {phone}" if phone else "📞  —"))
        self.email.setText(f"✉  {email}" if email else "✉  No email")
        words = [w for w in title.replace("+", " ").split() if w[:1].isalpha()]
        self.avatar.setText(("".join(w[0] for w in words[:2]) or "#").upper())
        self._set_state("busy", "amber", f"{verb}")
        self.footer.setText("")
        self._dots = 0
        self._busy_timer.start()

    def _set_state(self, avatar_state, kind, text):
        self.avatar.setProperty("state", avatar_state)
        repolish(self.avatar)
        self.status.setProperty("kind", kind)
        repolish(self.status)
        self.status.setText(text)
        self._busy_text = text

    def set_typing(self, on, verb="Sending"):
        if self.isVisible() and self._busy_timer.isActive():
            self._busy_text = "Typing" if on else verb
            self.status.setText(self._busy_text)

    def _animate_dots(self):
        self._dots = (self._dots + 1) % 4
        self.status.setText(self._busy_text + "." * self._dots)

    def mark(self, ok, why, done_text, next_in):
        """Tick (or cross) the current contact, with a small bounce."""
        self._busy_timer.stop()
        if ok:
            self.avatar.setText("✓")
            self._set_state("ok", "green", "✓  " + done_text)
        else:
            self.avatar.setText("✗")
            self._set_state("fail", "red", "✗  Failed" + (f" — {why}" if why else ""))
        self.adjustSize()
        home = self.home_pos()
        self._run(home - QPoint(0, 6), home, 1.0, 1.0, 260, QEasingCurve.Type.OutBack)
        self._left = int(next_in)
        if self._left > 0:
            self._countdown(first=True)
            self._tick.start()

    def _countdown(self, first=False):
        if not first:
            self._left -= 1
        if self._left <= 0:
            self._tick.stop()
            self.footer.setText("Next contact coming up…")
        else:
            self.footer.setText(f"Next contact in {self._left} s")

    def finish(self, text):
        """End of the run: show the summary briefly, then fade away."""
        self._busy_timer.stop()
        self._tick.stop()
        self._pending = None
        if not self.isVisible():
            return
        self.footer.setText(text)
        self._hide_timer.start(2200)

    def dismiss(self):
        if not self.isVisible():
            return
        home = self.pos()
        self._run(home, home + QPoint(0, 22), self.fx.opacity(), 0.0, 260,
                  QEasingCurve.Type.InCubic, self.hide)


class Scrim(QWidget):
    """Dimmed background behind the drawer; clicking it closes the drawer.
    Painted directly (one translucent fill) so fading it is cheap."""

    def __init__(self, parent, on_click):
        super().__init__(parent)
        self._on_click = on_click
        self._level = 0.0
        self._rgba = (15, 23, 42, 56)

    def set_dark(self, dark):
        self._rgba = (0, 0, 0, 102) if dark else (15, 23, 42, 56)
        self.update()

    def get_level(self):
        return self._level

    def set_level(self, v):
        self._level = v
        self.update()

    level = Property(float, get_level, set_level)

    def paintEvent(self, event):
        r, g, b, a = self._rgba
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(r, g, b, int(a * self._level)))
        p.end()

    def mousePressEvent(self, event):
        self._on_click()


class FadePixmap(QWidget):
    """Shows a snapshot and fades it out by painting with transparency
    (much cheaper than an opacity effect over the whole window)."""

    def __init__(self, parent, pixmap):
        super().__init__(parent)
        self._pix = pixmap
        self._opacity = 1.0
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def get_opacity(self):
        return self._opacity

    def set_opacity(self, v):
        self._opacity = v
        self.update()

    opacity = Property(float, get_opacity, set_opacity)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setOpacity(self._opacity)
        p.drawPixmap(self.rect(), self._pix)
        p.end()


# ================================================================ main window
class Dashboard(QMainWindow):
    def __init__(self):
        super().__init__()
        self.q = queue.Queue()
        self.wa_mode = "direct" if get_app_setting("wa_engine", "chrome") == "direct" else "chrome"
        self.qr_dialog = None
        self.tray = None
        self.contact_info = {}          # phone/email -> name, phone, email (for the sending card)
        self.engine = self._new_engine()
        self.is_busy = False
        self.busy_mode = None
        self.connected = False
        self.stats = {"total": 0, "sent": 0, "failed": 0}
        self.attachments = []
        self.stop_event = threading.Event()
        self._send_started = 0.0
        self._drawer_open = False
        self._drawer_anim = None
        self._theme_anim = None
        self._anim_dots = 0
        self.dark = get_app_setting("theme", "light") == "dark"
        self.palette_ = DARK if self.dark else LIGHT

        try:
            self.delay_value = max(3, min(60, int(get_app_setting("delay", "6"))))
        except ValueError:
            self.delay_value = 6
        self.random_delay = get_app_setting("random_delay", "yes") == "yes"
        self.allow_dupes = False          # testing only - never saved, off on every start
        try:
            self.daily_cap = max(0, min(1000, int(get_app_setting("daily_cap", "200"))))
        except ValueError:
            self.daily_cap = 200
        set_country_code(get_app_setting("country_code", "91"))
        self.db_name = "Database"
        self.db_target = "Database"
        self.channel = "gmail" if get_app_setting("channel", "whatsapp") == "gmail" else "whatsapp"
        self._rec_buffers = {"whatsapp": "", "gmail": ""}
        self.wa_account_text = "Connect to detect"

        self.setWindowTitle(APP_NAME)
        self.resize(1280, 820)
        self.setMinimumSize(1080, 700)

        self.root = QWidget()
        self.root.setObjectName("root")
        self.root.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setCentralWidget(self.root)
        self.build_main()
        self.build_drawer()
        self.build_toast()
        self.send_card = SendCard(self.root)
        self.send_card.anchor = self.db_chip

        self.apply_theme(animated=False)
        self.set_channel(self.channel, initial=True)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.process_queue)
        self.timer.start(100)
        self.dots_timer = QTimer(self)
        self.dots_timer.timeout.connect(self._tick_dots)

        for edit in (self.recipients, self.message):
            edit.installEventFilter(self)

        self.post_log("Welcome! Connect WhatsApp to get started.", "info")
        if not SELENIUM_OK and self.wa_mode == "chrome":
            self.post_log("Selenium is missing. Run: pip install selenium", "error")
        if self.wa_mode == "direct":
            self.post_log("Direct mode is on — WhatsApp connects without Chrome (beta).", "info")
        if get_app_setting("sidebar", "hidden") == "shown":
            QTimer.singleShot(250, lambda: self.set_drawer(True, animated=False))
        QTimer.singleShot(600, lambda: self.start_db_load(auto=True))
        QTimer.singleShot(300, self.auto_connect_on_start)

    # ------------------------------------------------------------ layout: main
    def build_main(self):
        outer = QVBoxLayout(self.root)
        outer.setContentsMargins(26, 20, 26, 20)
        outer.setSpacing(16)

        # header
        hdr = QHBoxLayout()
        hdr.setSpacing(14)
        self.btn_menu = button("☰", "menu", self.toggle_drawer)
        self.btn_menu.setFixedSize(44, 44)
        hdr.addWidget(self.btn_menu)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        hour = time.localtime().tm_hour
        greet = ("Working late" if hour < 5 else "Good morning" if hour < 12 else
                 "Good afternoon" if hour < 17 else "Good evening")
        titles.addWidget(label(f"{greet} 👋", "h1"))
        titles.addWidget(label(time.strftime("%A, %d %B %Y") +
                               "  ·  Send messages and files in a few clicks", "muted"))
        hdr.addLayout(titles)
        hdr.addSpacing(18)
        chan = QFrame()
        chan.setObjectName("segWrap")
        chan_l = QHBoxLayout(chan)
        chan_l.setContentsMargins(4, 4, 4, 4)
        chan_l.setSpacing(4)
        self.btn_ch_wa = button("💬  WhatsApp", "seg")
        self.btn_ch_gm = button("✉  Gmail", "seg")
        ch_group = QButtonGroup(self)
        for b in (self.btn_ch_wa, self.btn_ch_gm):
            b.setCheckable(True)
            ch_group.addButton(b)
            chan_l.addWidget(b)
        ch_group.setExclusive(True)
        (self.btn_ch_gm if self.channel == "gmail" else self.btn_ch_wa).setChecked(True)
        self.btn_ch_wa.clicked.connect(lambda: self.set_channel("whatsapp"))
        self.btn_ch_gm.clicked.connect(lambda: self.set_channel("gmail"))
        hdr.addWidget(chan, 0, Qt.AlignmentFlag.AlignVCenter)
        hdr.addStretch(1)
        self.stat_labels = {}
        for key, title, tone in [("total", "Recipients", "blue"), ("sent", "Delivered", "green"),
                                 ("failed", "Failed", "red"), ("rate", "Success", "violet")]:
            chip = QFrame()
            chip.setObjectName("chip")
            row = QHBoxLayout(chip)
            row.setContentsMargins(12, 8, 14, 8)
            row.setSpacing(8)
            bar = QFrame()
            bar.setObjectName("chipBar")
            bar.setProperty("tone", tone)
            bar.setFixedSize(4, 22)
            val = QLabel("—" if key == "rate" else "0")
            val.setObjectName("chipVal")
            val.setProperty("tone", tone)
            row.addWidget(bar)
            row.addWidget(val)
            row.addWidget(label(title, "muted"))
            hdr.addWidget(chip)
            self.stat_labels[key] = val
        outer.addLayout(hdr)

        # thin progress line (visible only while sending)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(4)
        self.progress.setRange(0, 100)
        self.progress.setVisible(False)
        outer.addWidget(self.progress)

        # compose card
        card = QFrame()
        card.setObjectName("card")
        card_l = QVBoxLayout(card)
        card_l.setContentsMargins(8, 8, 8, 18)
        card_l.setSpacing(6)
        outer.addWidget(card, 1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        body_l = QVBoxLayout(body)
        body_l.setContentsMargins(18, 10, 18, 6)
        body_l.setSpacing(8)
        scroll.setWidget(body)
        card_l.addWidget(scroll, 1)

        body_l.addWidget(label("New broadcast", "h2"))

        # 1. recipients
        r = QHBoxLayout()
        r.addWidget(label("1. Recipients", "h3"))
        self.rec_hint = label("   one per line or comma-separated · +91 added automatically", "muted")
        r.addWidget(self.rec_hint)
        r.addStretch(1)
        self.count_badge = QLabel("0 numbers")
        self.count_badge.setObjectName("badge")
        r.addWidget(self.count_badge)
        body_l.addSpacing(6)
        body_l.addLayout(r)
        tools = QHBoxLayout()
        tools.setSpacing(6)
        self.btn_import = button("📂", "soft", self.load_file)
        self.btn_import.setToolTip("Import CSV / TXT")
        self.btn_type = button("✏️", "soft", lambda: self.toggle_number_box())
        self.btn_type.setToolTip("Type numbers manually")
        self.btn_clear = button("Clear list", "ghost", lambda: self.recipients.clear())
        self.btn_db = button("🔄", "soft", lambda: self.start_db_load())
        self.btn_db.setToolTip("Reload from DB")
        for b in (self.btn_import, self.btn_type, self.btn_clear, self.btn_db):
            tools.addWidget(b)
        self.db_chip = QLabel("🗄  No database")
        self.db_chip.setObjectName("pill")
        self.db_chip.setProperty("kind", "grey")
        tools.addWidget(self.db_chip)
        tools.addStretch(1)
        body_l.addLayout(tools)
        self.recipients = QPlainTextEdit()
        self.recipients.setPlaceholderText("+91 98765 43210")
        self.recipients.setFixedHeight(96)
        self.recipients.textChanged.connect(self.update_counts)
        body_l.addWidget(self.recipients)
        self.recipients.hide()          # hidden until ✏️ opens it; loaded numbers still go in
        self.rec_hint.hide()

        # 2. message
        m = QHBoxLayout()
        m.addWidget(label("2. Message", "h3"))
        m.addStretch(1)
        self.char_label = label("0 characters", "muted")
        m.addWidget(self.char_label)
        body_l.addSpacing(8)
        body_l.addLayout(m)
        chips = QHBoxLayout()
        chips.setSpacing(6)
        chips.addWidget(label("Quick templates:", "muted"))
        for text, tpl in TEMPLATES:
            chips.addWidget(button(text, "tpl", lambda _=False, t=tpl: self.insert_template(t)))
        name_chip = button("👤  {name}", "tpl", lambda: self.insert_template("{name}"))
        name_chip.setToolTip("Puts each contact's name here when sending (from your database)")
        chips.addWidget(name_chip)
        chips.addStretch(1)
        body_l.addLayout(chips)
        self.subject = QLineEdit()
        self.subject.setPlaceholderText("Email subject")
        self.subject.setVisible(False)
        body_l.addWidget(self.subject)
        self.message = QPlainTextEdit()
        self.message.setPlaceholderText("Type your message...")
        self.message.setMinimumHeight(150)
        self.message.textChanged.connect(self.update_counts)
        body_l.addWidget(self.message, 1)

        # 3. attachments (fixed above the buttons)
        att = QFrame()
        att.setObjectName("attBox")
        att_l = QVBoxLayout(att)
        att_l.setContentsMargins(16, 12, 16, 12)
        att_l.setSpacing(8)
        top = QHBoxLayout()
        icon = QLabel("📎")
        icon.setStyleSheet("font-size: 22px;")
        top.addWidget(icon)
        txt = QVBoxLayout()
        txt.setSpacing(0)
        txt.addWidget(label("3. Attachments  (optional)", "h3"))
        self.att_sub = label("Photos & videos go as media, PDFs and other files as documents",
                             "muted")
        txt.addWidget(self.att_sub)
        top.addLayout(txt)
        top.addStretch(1)
        self.btn_add = button("＋  Add files", "violet", self.add_attachments, 38)
        top.addWidget(self.btn_add)
        att_l.addLayout(top)
        self.file_list = QVBoxLayout()
        self.file_list.setSpacing(6)
        att_l.addLayout(self.file_list)
        att_row = QHBoxLayout()
        att_row.setContentsMargins(18, 4, 18, 0)
        att_row.addWidget(att)
        card_l.addLayout(att_row)

        actions = QHBoxLayout()
        actions.setContentsMargins(18, 8, 18, 0)
        actions.setSpacing(10)
        self.btn_send = button("🚀   Send now   (Ctrl + Enter)", "send", self.on_send_click, 52)
        self.btn_send.setProperty("mode", "send")
        self.btn_reset = button("↺  Reset", "soft", self.clear_form, 52)
        self.btn_reset.setFixedWidth(130)
        actions.addWidget(self.btn_send, 1)
        actions.addWidget(self.btn_reset)
        card_l.addLayout(actions)

        tagline = label(TAGLINE, "muted")
        tagline.setObjectName("tagline")
        tagline.setAlignment(Qt.AlignmentFlag.AlignCenter)
        tagline.setContentsMargins(0, 8, 0, 0)
        card_l.addWidget(tagline)

    # ------------------------------------------------------------ layout: drawer
    def build_drawer(self):
        self.scrim = Scrim(self.root, lambda: self.set_drawer(False))
        self.scrim.hide()

        d = QFrame(self.root)
        d.setObjectName("drawer")
        d.setFixedWidth(DRAWER_W)
        d.hide()
        self.drawer = d
        outer = QVBoxLayout(d)                      # scrollable, so small screens never squash it
        outer.setContentsMargins(0, 0, 0, 0)
        d_scroll = QScrollArea()
        d_scroll.setObjectName("drawerScroll")
        d_scroll.setWidgetResizable(True)
        d_scroll.setFrameShape(QFrame.Shape.NoFrame)
        d_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        d_inner = QWidget()
        d_scroll.setWidget(d_inner)
        outer.addWidget(d_scroll)
        lay = QVBoxLayout(d_inner)
        lay.setContentsMargins(20, 24, 20, 18)
        lay.setSpacing(10)

        brand = QHBoxLayout()
        logo = QLabel("💬")
        logo.setObjectName("logo")
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setFixedSize(46, 46)
        icon_path = resource_path(ICON_FILE)
        if os.path.exists(icon_path):        # Stack Chat logo instead of the emoji
            logo.setText("")
            logo.setStyleSheet("background: transparent;")
            logo.setPixmap(QIcon(icon_path).pixmap(46, 46))
        brand.addWidget(logo)
        brand.addStretch(1)
        close = button("✕", "close", lambda: self.set_drawer(False))
        close.setFixedSize(36, 36)
        brand.addWidget(close)
        lay.addLayout(brand)
        lay.addSpacing(8)

        acc = QFrame()
        acc.setObjectName("accCard")
        acc_l = QVBoxLayout(acc)
        acc_l.setContentsMargins(16, 14, 16, 14)
        acc_l.setSpacing(4)
        self.acc_caption = label("SENDING FROM", "caption")
        acc_l.addWidget(self.acc_caption)
        self.account_label = label("Connect to detect", "h2")
        self.account_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        acc_l.addWidget(self.account_label)
        self.pill = QLabel("●  Not connected")
        self.pill.setObjectName("pill")
        self.pill.setProperty("kind", "red")
        pill_row = QHBoxLayout()
        pill_row.addWidget(self.pill)
        pill_row.addStretch(1)
        acc_l.addLayout(pill_row)
        lay.addWidget(acc)

        self.btn_connect = button("🔗   Connect WhatsApp", "connect", self.on_connect_click, 46)
        self.btn_connect.setProperty("kind", "blue")
        lay.addWidget(self.btn_connect)
        self.btn_gmail_card = button("✉   Connect Gmail", "connect", self.on_gmail_settings, 46)
        self.btn_gmail_card.setProperty("kind", "blue")
        self.btn_gmail_card.hide()
        lay.addWidget(self.btn_gmail_card)

        lay.addSpacing(10)
        lay.addWidget(label("SETTINGS", "caption"))
        row = QHBoxLayout()
        row.addWidget(label("Delay between messages"))
        row.addStretch(1)
        self.delay_label = label(self._delay_text(), "accent")
        row.addWidget(self.delay_label)
        lay.addLayout(row)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(3, 60)
        self.slider.setValue(self.delay_value)
        self.slider.setCursor(Qt.CursorShape.PointingHandCursor)
        self.slider.valueChanged.connect(self.on_delay)
        lay.addWidget(self.slider)
        lay.addWidget(label("Longer delays look more natural to WhatsApp.", "muted", wrap=True))
        self.random_toggle = Toggle("🎲  Random delay")
        self.random_toggle.set_now(self.random_delay)
        self.random_toggle.toggled.connect(self.on_random_toggle)
        lay.addWidget(self.random_toggle)
        lay.addWidget(label("Each gap is different — between half and 1½× the delay — "
                            "so it doesn't look like a robot.", "muted", wrap=True))

        cap_row = QHBoxLayout()
        cap_row.addWidget(label("Daily limit (WhatsApp)"))
        cap_row.addStretch(1)
        self.cap_label = label(self._cap_text(), "accent")
        cap_row.addWidget(self.cap_label)
        lay.addLayout(cap_row)
        self.cap_slider = QSlider(Qt.Orientation.Horizontal)
        self.cap_slider.setRange(0, 100)              # × 10 messages; 0 = no limit
        self.cap_slider.setValue(self.daily_cap // 10)
        self.cap_slider.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cap_slider.valueChanged.connect(self.on_cap)
        lay.addWidget(self.cap_slider)
        self.sent_today_label = label("", "muted", wrap=True)
        lay.addWidget(self.sent_today_label)
        self.refresh_sent_today()

        self.direct_toggle = Toggle("Direct mode — no Chrome (beta)")
        self.direct_toggle.set_now(self.wa_mode == "direct")
        self.direct_toggle.toggled.connect(self.on_direct_toggle)
        lay.addWidget(self.direct_toggle)
        lay.addWidget(label("Sends without Chrome. Turn off to go back to Chrome.", "muted", wrap=True))
        self.typing_toggle = Toggle("⌨  Show “typing…” first")
        self.typing_toggle.set_now(get_app_setting("typing", "yes") == "yes")
        self.typing_toggle.toggled.connect(self.on_typing_toggle)
        lay.addWidget(self.typing_toggle)
        self.typing_hint = label("Contacts see “typing…” for a few seconds before each "
                                 "message, like a real person (Direct mode).", "muted", wrap=True)
        lay.addWidget(self.typing_hint)
        self.dupes_toggle = Toggle("🧪  Allow duplicate numbers (testing)")
        self.dupes_toggle.set_now(False)
        self.dupes_toggle.toggled.connect(self.on_dupes_toggle)
        lay.addWidget(self.dupes_toggle)
        lay.addWidget(label("A number listed many times gets the message that many times. "
                            "Turns itself off when Stack Chat is closed.", "muted", wrap=True))

        self.bg_toggle = Toggle("Run Chrome in background")
        self.bg_toggle.set_now(self.engine.background)
        self.bg_toggle.toggled.connect(self.on_background_toggle)
        lay.addWidget(self.bg_toggle)
        self.btn_show = button("👁   Show Chrome window", "soft", self.on_show_chrome, 36)
        lay.addWidget(self.btn_show)
        self.auto_toggle = Toggle("Connect WhatsApp on start")
        self.auto_toggle.set_now(get_app_setting("auto_connect", "yes") == "yes")
        self.auto_toggle.toggled.connect(self.on_auto_connect_toggle)
        lay.addWidget(self.auto_toggle)
        self._apply_wa_mode_ui()

        cc_row = QHBoxLayout()
        cc_row.addWidget(label("Default country code"))
        cc_row.addStretch(1)
        cc_row.addWidget(label("+", "muted"))
        self.cc_edit = QLineEdit(get_app_setting("country_code", "91"))
        self.cc_edit.setMaxLength(4)
        self.cc_edit.setFixedWidth(64)
        self.cc_edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cc_edit.setPlaceholderText("none")
        self.cc_edit.editingFinished.connect(self.on_country_code)
        cc_row.addWidget(self.cc_edit)
        lay.addLayout(cc_row)
        lay.addWidget(label("Added to numbers typed without a country code. "
                            "Leave empty if every number already has one.", "muted", wrap=True))

        lay.addSpacing(10)
        lay.addWidget(label("DATABASE", "caption"))
        db_row = QHBoxLayout()
        db_row.setSpacing(8)
        self.btn_db_settings = button("⚙  Settings", "soft", self.on_db_settings_dialog, 36)
        self.btn_db_test = button("🔌  Test connection", "soft", self.on_test_db, 36)
        db_row.addWidget(self.btn_db_settings)
        db_row.addWidget(self.btn_db_test)
        lay.addLayout(db_row)

        lay.addSpacing(10)
        lay.addWidget(label("GMAIL", "caption"))
        gm_row = QHBoxLayout()
        gm_row.setSpacing(8)
        gm_row.addWidget(button("✉  Gmail account", "soft", self.on_gmail_settings, 36))
        lay.addLayout(gm_row)
        self.gmail_status = label("", "muted", wrap=True)
        lay.addWidget(self.gmail_status)
        self.refresh_gmail_status()

        lay.addSpacing(10)
        lay.addWidget(label("FILES", "caption"))
        files_row = QHBoxLayout()
        files_row.setSpacing(8)
        files_row.addWidget(button("📄  Open log", "soft", self.on_open_log, 36))
        files_row.addWidget(button("📂  App folder", "soft", self.on_open_data_folder, 36))
        lay.addLayout(files_row)

        lay.addSpacing(10)
        lay.addWidget(label("APPEARANCE", "caption"))
        seg = QFrame()
        seg.setObjectName("segWrap")
        seg_l = QHBoxLayout(seg)
        seg_l.setContentsMargins(4, 4, 4, 4)
        seg_l.setSpacing(4)
        self.btn_light = button("☀  Light", "seg")
        self.btn_dark = button("🌙  Dark", "seg")
        group = QButtonGroup(self)
        for b in (self.btn_light, self.btn_dark):
            b.setCheckable(True)
            group.addButton(b)
            seg_l.addWidget(b)
        group.setExclusive(True)
        (self.btn_dark if self.dark else self.btn_light).setChecked(True)
        self.btn_light.clicked.connect(lambda: self.set_theme(False))
        self.btn_dark.clicked.connect(lambda: self.set_theme(True))
        lay.addWidget(seg)

        lay.addStretch(1)
        tip = QFrame()
        tip.setObjectName("tip")
        tip_l = QVBoxLayout(tip)
        tip_l.setContentsMargins(14, 12, 14, 12)
        tip_l.addWidget(label("💡  Tip", "accent"))
        tip_l.addWidget(label("Message people who know you. Bulk messages to unsaved numbers "
                              "can get your account banned.", wrap=True))
        lay.addWidget(tip)
        ver = label(f"{APP_NAME} v{APP_VERSION}", "muted")
        ver.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(ver)

    # ------------------------------------------------------------ toast
    def build_toast(self):
        self.toast_lbl = QLabel(self.root)
        self.toast_lbl.setObjectName("toast")
        self.toast_lbl.setProperty("kind", "info")
        self.toast_lbl.setWordWrap(True)
        self.toast_lbl.setMaximumWidth(460)
        self.toast_lbl.hide()
        self.toast_fx = QGraphicsOpacityEffect(self.toast_lbl)
        self.toast_lbl.setGraphicsEffect(self.toast_fx)
        self.toast_anim = QPropertyAnimation(self.toast_fx, b"opacity", self)
        self.toast_anim.finished.connect(
            lambda: self.toast_fx.opacity() < 0.05 and self.toast_lbl.hide())
        self.toast_timer = QTimer(self)
        self.toast_timer.setSingleShot(True)
        self.toast_timer.timeout.connect(self._hide_toast)

    def toast(self, text, kind="info", ms=3500):
        self.toast_lbl.setProperty("kind", kind)
        repolish(self.toast_lbl)
        self.toast_lbl.setText(text)
        self.toast_lbl.adjustSize()
        was_visible = self.toast_lbl.isVisible()
        self._place_overlays()
        if not was_visible:
            self.toast_fx.setOpacity(0.0)
        self.toast_lbl.show()
        self.toast_lbl.raise_()
        self.toast_anim.stop()
        self.toast_anim.setDuration(180)
        self.toast_anim.setStartValue(self.toast_fx.opacity())
        self.toast_anim.setEndValue(1.0)
        self.toast_anim.start()
        self.toast_timer.start(ms)

    def _hide_toast(self):
        self.toast_anim.stop()
        self.toast_anim.setDuration(260)
        self.toast_anim.setStartValue(self.toast_fx.opacity())
        self.toast_anim.setEndValue(0.0)
        self.toast_anim.start()

    def _place_overlays(self):
        r = self.root.rect()
        self.scrim.setGeometry(r)
        self.drawer.setFixedHeight(r.height())
        if self._drawer_open and (self._drawer_anim is None or
                                  self._drawer_anim.state() != QAbstractAnimation.State.Running):
            self.drawer.move(0, 0)
        if hasattr(self, "send_card"):
            self.send_card.reposition()
        if self.toast_lbl.isVisible() or self.toast_lbl.text():
            self.toast_lbl.adjustSize()
            self.toast_lbl.move(r.width() - self.toast_lbl.width() - 28,
                                r.height() - self.toast_lbl.height() - 28)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._place_overlays()

    # ------------------------------------------------------------ drawer animation
    def toggle_drawer(self):
        self.set_drawer(not self._drawer_open)

    def _drawer_snapshot(self):
        """Picture of the drawer at its current size (works while it's hidden)."""
        self.drawer.setFixedHeight(self.root.height())
        if self.drawer.layout() is not None:
            self.drawer.layout().activate()
        return self.drawer.grab()

    def set_drawer(self, open_, animated=True):
        if self._drawer_anim is not None and self._drawer_anim.state() == QAbstractAnimation.State.Running:
            return
        self._drawer_open = open_
        set_app_setting("sidebar", "shown" if open_ else "hidden")
        self._place_overlays()

        if not animated:
            self.scrim.set_level(1.0 if open_ else 0.0)
            self.scrim.setVisible(open_)
            self.drawer.setVisible(open_)
            if open_:
                self.drawer.move(0, 0)
                self.scrim.raise_()
                self.drawer.raise_()
                self.toast_lbl.raise_()
            return

        # slide one image of the panel - one cheap blit per frame, no widget repaints
        pix = self._drawer_snapshot()
        ghost = QLabel(self.root)
        ghost.setPixmap(pix)
        ghost.setFixedSize(self.drawer.width(), self.root.height())
        start = QPoint(-DRAWER_W, 0) if open_ else QPoint(0, 0)
        end = QPoint(0, 0) if open_ else QPoint(-DRAWER_W, 0)
        ghost.move(start)
        if open_:
            self.scrim.set_level(0.0)
            self.scrim.show()
        else:
            self.drawer.hide()
        self.scrim.raise_()
        ghost.show()
        ghost.raise_()
        self.toast_lbl.raise_()

        group = QParallelAnimationGroup(self)
        slide = QPropertyAnimation(ghost, b"pos")
        slide.setDuration(240)
        slide.setStartValue(start)
        slide.setEndValue(end)
        slide.setEasingCurve(QEasingCurve.Type.OutCubic if open_ else QEasingCurve.Type.InCubic)
        fade = QPropertyAnimation(self.scrim, b"level")
        fade.setDuration(240)
        fade.setStartValue(0.0 if open_ else 1.0)
        fade.setEndValue(1.0 if open_ else 0.0)
        group.addAnimation(slide)
        group.addAnimation(fade)

        def finished():
            if open_:
                self.drawer.move(0, 0)
                self.drawer.show()
                self.drawer.raise_()
                self.toast_lbl.raise_()
            else:
                self.scrim.hide()
            ghost.deleteLater()

        group.finished.connect(finished)
        self._drawer_anim = group
        group.start()

    # ------------------------------------------------------------ theme
    def set_theme(self, dark):
        if dark == self.dark:
            return
        self.dark = dark
        set_app_setting("theme", "dark" if dark else "light")
        self.apply_theme(animated=True)

    def apply_theme(self, animated=True):
        P = DARK if self.dark else LIGHT
        self.palette_ = P
        overlay = None
        if animated and self.root.isVisible():
            # snapshot of the current look, faded out over the new theme
            overlay = FadePixmap(self.root, self.root.grab())
            overlay.setGeometry(self.root.rect())
            overlay.show()
            overlay.raise_()
        QApplication.instance().setStyleSheet(build_qss(P))
        for t in (self.direct_toggle, self.bg_toggle, self.auto_toggle, self.random_toggle,
                  self.typing_toggle, self.dupes_toggle):
            t.set_colors(P["DISABLED"], P["TEXT"])
        self._set_titlebar_dark(self.dark)
        self.scrim.set_dark(self.dark)
        if overlay is not None:
            anim = QPropertyAnimation(overlay, b"opacity", self)
            anim.setDuration(380)
            anim.setStartValue(1.0)
            anim.setEndValue(0.0)
            anim.setEasingCurve(QEasingCurve.Type.InOutQuad)
            anim.finished.connect(overlay.deleteLater)
            self._theme_anim = anim
            anim.start()

    def _set_titlebar_dark(self, dark):
        if not sys.platform.startswith("win"):
            return
        try:
            import ctypes
            hwnd = int(self.winId())
            value = ctypes.c_int(1 if dark else 0)
            for attr in (20, 19):
                if ctypes.windll.dwmapi.DwmSetWindowAttribute(
                        hwnd, attr, ctypes.byref(value), ctypes.sizeof(value)) == 0:
                    break
        except Exception:
            pass

    # ------------------------------------------------------------ keyboard
    def eventFilter(self, obj, event):
        if (event.type() == QEvent.Type.KeyPress and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
                and event.modifiers() & Qt.KeyboardModifier.ControlModifier):
            if not self.is_busy:
                self.start_send()
            return True                      # never stops a running batch
        return super().eventFilter(obj, event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if not self.is_busy:
                self.start_send()
            return
        super().keyPressEvent(event)

    # ------------------------------------------------------------ logging
    def post_log(self, text, tag="info"):
        """Thread-safe: queue a log line for the UI thread."""
        self.q.put(("log", text, tag))

    def write_log(self, text, tag):
        path = os.path.join(app_dir(), "activity_log.txt")
        try:
            if os.path.exists(path) and os.path.getsize(path) > 1_000_000:
                with open(path, encoding="utf-8", errors="ignore") as f:
                    keep = f.read()[-300_000:]
                with open(path, "w", encoding="utf-8") as f:
                    f.write(keep)
            with open(path, "a", encoding="utf-8") as f:
                f.write(time.strftime("%Y-%m-%d %H:%M:%S") + f"  [{tag}]  {text}\n")
        except OSError:
            pass
        if tag == "error":
            self.toast(text, "error", 6000)

    # ------------------------------------------------------------ small UI helpers
    def parse_recipients(self, text=None):
        text = self.recipients.toPlainText() if text is None else text
        return parse_emails(text) if self.channel == "gmail" else parse_numbers(text, self.allow_dupes)

    def update_counts(self):
        n = len(self.parse_recipients())
        unit = "email" if self.channel == "gmail" else "number"
        self.count_badge.setText(f"{n} {unit}{'s' if n != 1 else ''}")
        self.char_label.setText(f"{len(self.message.toPlainText())} characters")
        if not self.is_busy:
            self.stat_labels["total"].setText(str(n))

    def refresh_stats(self):
        s = self.stats
        self.stat_labels["total"].setText(str(s["total"]))
        self.stat_labels["sent"].setText(str(s["sent"]))
        self.stat_labels["failed"].setText(str(s["failed"]))
        done = s["sent"] + s["failed"]
        self.stat_labels["rate"].setText(f"{round(100 * s['sent'] / done)}%" if done else "—")

    def insert_template(self, text):
        self.message.insertPlainText(text)
        self.message.setFocus()

    def flash(self, edit):
        edit.setProperty("error", True)
        repolish(edit)
        edit.setFocus()

        def clear():
            edit.setProperty("error", False)
            repolish(edit)

        QTimer.singleShot(1800, clear)

    def set_connected(self, ok):
        self.connected = ok
        self.refresh_account_card()
        if not self.is_busy:
            self.restore_buttons()

    def restore_buttons(self):
        self.dots_timer.stop()
        self.btn_connect.setEnabled(True)
        self.btn_connect.setText("✓   WhatsApp connected" if self.connected else "🔗   Connect WhatsApp")
        self.btn_connect.setProperty("kind", "green" if self.connected else "blue")
        repolish(self.btn_connect)
        self.btn_send.setEnabled(True)
        self.btn_send.setText("🚀   Send now   (Ctrl + Enter)")
        self.btn_send.setProperty("mode", "send")
        repolish(self.btn_send)
        for b in (self.btn_reset, self.btn_add, self.btn_import, self.btn_clear, self.btn_db,
                  self.btn_ch_wa, self.btn_ch_gm):
            b.setEnabled(True)
        if self.channel == "gmail":
            self.btn_send.setText("✉   Send emails   (Ctrl + Enter)")

    def set_busy(self, busy, mode=None):
        self.is_busy = busy
        self.busy_mode = mode if busy else None
        if not busy:
            self.progress.setVisible(False)
            self.restore_buttons()
            return
        if mode != "connect":
            for b in (self.btn_reset, self.btn_add, self.btn_import, self.btn_clear, self.btn_db,
                      self.btn_ch_wa, self.btn_ch_gm):
                b.setEnabled(False)
        if mode == "connect":
            self.btn_connect.setProperty("kind", "amber")
            repolish(self.btn_connect)
            self._anim_dots = 0
            self.dots_timer.start(350)
            self.btn_send.setEnabled(False)
            if self.channel != "gmail":
                self.pill.setText("●  Connecting...")
                self.pill.setProperty("kind", "amber")
                repolish(self.pill)
        else:
            self.btn_connect.setEnabled(False)
            self.btn_send.setText("■   Stop sending")
            self.btn_send.setProperty("mode", "stop")
            repolish(self.btn_send)
            self.progress.setValue(0)
            self.progress.setVisible(True)

    def _tick_dots(self):
        self._anim_dots += 1
        self.btn_connect.setText("⏳   Connecting" + "." * (self._anim_dots % 4))

    # ------------------------------------------------------------ settings
    def on_delay(self, value):
        self.delay_value = int(value)
        self.delay_label.setText(self._delay_text())
        set_app_setting("delay", str(self.delay_value))

    def _delay_range(self):
        d = self.delay_value
        return (max(2, round(d * 0.5)), round(d * 1.5)) if self.random_delay else (d, d)

    def _delay_text(self):
        lo, hi = self._delay_range()
        return f"{lo}–{hi} s" if lo != hi else f"{lo} s"

    def next_gap(self):
        """Seconds to wait before the next WhatsApp message."""
        lo, hi = self._delay_range()
        return random.randint(lo, hi)

    def on_dupes_toggle(self, on):
        if self.is_busy:
            self.dupes_toggle.set_now(not on)
            self.toast("Please wait — busy right now.", "warn")
            return
        self.allow_dupes = bool(on)
        if on:
            self.toast("🧪  Duplicates allowed until Stack Chat is closed.",
                       "warn", 5000)
            self.post_log("Testing: duplicate numbers allowed (off again on next start).", "warn")
        else:
            self.toast("Duplicates are removed again.", "info")
        self.update_counts()
        if self.channel != "gmail" and self.db_chip.property("kind") == "green":
            self.start_db_load()                 # reload so the database's repeats show up

    def on_typing_toggle(self, on):
        set_app_setting("typing", "yes" if on else "no")
        if hasattr(self.engine, "typing"):
            self.engine.typing = bool(on)

    def on_random_toggle(self, on):
        self.random_delay = bool(on)
        set_app_setting("random_delay", "yes" if on else "no")
        self.delay_label.setText(self._delay_text())

    def _cap_text(self):
        return f"{self.daily_cap} / day" if self.daily_cap else "No limit"

    def on_cap(self, value):
        self.daily_cap = int(value) * 10
        self.cap_label.setText(self._cap_text())
        set_app_setting("daily_cap", str(self.daily_cap))
        self.refresh_sent_today()

    def refresh_sent_today(self):
        n = wa_sent_today()
        left = f" · {max(0, self.daily_cap - n)} left" if self.daily_cap else ""
        self.sent_today_label.setText(f"Sent today: {n}{left}")

    def on_background_toggle(self, on):
        self.engine.background = on
        set_app_setting("background", "yes" if on else "no")
        if self.engine.alive():
            threading.Thread(target=self.engine.hide if on else self.engine.show,
                             daemon=True).start()
        self.toast("Chrome will run in the background." if on
                   else "Chrome will stay visible on screen.", "info")

    def on_country_code(self):
        raw = self.cc_edit.text()
        code = set_country_code(raw)
        if self.cc_edit.text() != code:
            self.cc_edit.setText(code)
        if get_app_setting("country_code", "91") == code:
            return
        set_app_setting("country_code", code)
        self.toast(f"Numbers without a country code will get +{code}." if code
                   else "No country code will be added — include it in every number.", "info")

    def _open_path(self, path):
        try:
            if os.name == "nt":
                os.startfile(path)
            else:
                import subprocess
                subprocess.Popen(["xdg-open", path])
            return True
        except Exception as e:
            self.toast(f"Couldn't open {path}: {e}", "error", 6000)
            return False

    def on_open_log(self):
        """Opens activity_log.txt (send history and errors) in Notepad."""
        path = os.path.join(app_dir(), "activity_log.txt")
        if not os.path.exists(path):
            try:
                open(path, "a", encoding="utf-8").close()
            except OSError:
                pass
        self._open_path(path)

    def on_open_data_folder(self):
        """Opens the folder with the WhatsApp login, settings and log."""
        self._open_path(app_dir())

    def on_db_settings_dialog(self):
        """Opens the in-app Database settings window."""
        cfg, path = load_db_config()
        P = DARK if self.dark else LIGHT
        dlg = DbSettingsDialog(self, cfg, P)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.post_log(f"Database settings saved ({getattr(dlg, 'saved_path', path)})", "info")
            cfg, _ = load_db_config()
            if cfg is not None and cfg.getboolean("enabled", fallback=False):
                self.toast("Database settings saved — loading contacts...", "success")
                self.start_db_load()
            else:
                self.set_db_chip("grey", "No database", "Set one up in ☰ → ⚙ Settings")
                self.toast("Database settings saved. Database loading is off.", "info")

    def on_open_db_settings(self):
        """Opens db_config.ini (the one the app actually uses) in Notepad / default editor."""
        cfg, path = load_db_config()          # creates the template if it's missing
        try:
            if os.name == "nt":
                os.startfile(path)
            else:
                import subprocess
                subprocess.Popen(["xdg-open", path])
            self.toast("Edit the file, save it, then click Test connection.", "info", 5000)
        except Exception as e:
            self.toast(f"Couldn't open {path}: {e}", "error", 6000)

    def on_test_db(self):
        cfg, path = load_db_config()
        if cfg is None:
            self.toast("Fill in the database settings first (⚙ Settings).", "warn", 5000)
            return
        self.btn_db_test.setEnabled(False)
        self.btn_db_test.setText("⏳  Testing...")
        threading.Thread(target=self.worker_db_test, args=(cfg,), daemon=True).start()

    def worker_db_test(self, cfg):
        try:
            nums, rows = fetch_numbers_from_db(cfg)
            self.q.put(("dbtest", db_label(cfg), len(nums), None))
        except Exception as e:
            self.q.put(("dbtest", db_label(cfg), 0, str(e).splitlines()[0] if str(e) else type(e).__name__))

    def on_db_test_result(self, name, count, err):
        self.btn_db_test.setEnabled(True)
        self.btn_db_test.setText("🔌  Test connection")
        if err:
            self.post_log(f"{name} test failed: {err}", "error")
        else:
            self.post_log(f"✓ {name} connection OK — {count} numbers found", "success")
            self.toast(f"✓  Connected to {name} — {count} numbers found", "success", 4500)

    # ------------------------------------------------------------ WhatsApp engine
    def _new_engine(self):
        if self.wa_mode == "direct":
            eng = DirectEngine(self.post_log)
            eng.on_qr = lambda png: self.q.put(("qr", png))
            eng.on_login = lambda: self.q.put(("qr_done",))
            eng.typing = get_app_setting("typing", "yes") == "yes"
            eng.on_typing = lambda on: self.q.put(("typing", on))
        else:
            eng = WhatsAppEngine(self.post_log)
        eng.background = get_app_setting("background", "yes") == "yes"
        return eng

    def _engine_ready(self):
        return self.wa_mode == "direct" or SELENIUM_OK

    def _apply_wa_mode_ui(self):
        chrome = self.wa_mode == "chrome"
        for w in (self.bg_toggle, self.btn_show):
            w.setVisible(chrome)
        for w in (self.typing_toggle, self.typing_hint):
            w.setVisible(not chrome)

    def on_direct_toggle(self, on):
        if self.is_busy:
            self.direct_toggle.set_now(not on)
            self.toast("Please wait — busy right now.", "warn")
            return
        old = self.engine
        self.wa_mode = "direct" if on else "chrome"
        set_app_setting("wa_engine", self.wa_mode)
        self.engine = self._new_engine()
        threading.Thread(target=old.quit, daemon=True).start()
        self.wa_account_text = "Connect to detect"
        self.set_connected(False)
        self._apply_wa_mode_ui()
        self.post_log("Switched to Direct mode (no Chrome, beta)." if on
                      else "Switched back to Chrome mode.", "info")
        self.toast("⚡  Direct mode on — click Connect WhatsApp and scan the QR in Stack Chat." if on
                   else "Chrome mode on — your old Chrome login is still there.", "info", 5000)

    def _show_qr(self, png):
        if self.qr_dialog is None:
            self.qr_dialog = QrDialog(self, self._cancel_qr)
            self.qr_dialog.finished.connect(self._qr_closed)
            self.qr_dialog.show()
        self.qr_dialog.set_qr(png)

    def _cancel_qr(self):
        self.engine.cancel = True

    def _qr_closed(self, *_):
        self.qr_dialog = None

    def _close_qr(self):
        if self.qr_dialog is not None:
            self.qr_dialog.finish()

    def on_auto_connect_toggle(self, on):
        set_app_setting("auto_connect", "yes" if on else "no")
        self.toast("WhatsApp will connect automatically when the dashboard opens." if on
                   else "Auto-connect is off — click Connect WhatsApp when you need it.", "info")

    def on_show_chrome(self):
        if self.wa_mode == "direct":
            self.toast("Direct mode has no Chrome window.", "info")
            return
        if not self.engine.alive():
            self.toast("Chrome isn't open yet — click Connect WhatsApp first.", "warn")
            return
        threading.Thread(target=self.engine.show, daemon=True).start()

    # ------------------------------------------------------------ files / numbers
    def load_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose a file with phone numbers", "",
                                              "Text / CSV (*.txt *.csv);;All files (*.*)")
        if not path:
            return
        try:
            with open(path, encoding="utf-8-sig", errors="ignore") as f:
                items = self.parse_recipients(f.read())
        except OSError as e:
            QMessageBox.critical(self, "Error", f"Could not read file:\n{e}")
            return
        if self.channel == "gmail":
            self.recipients.setPlainText("\n".join(items))
            self.post_log(f"Loaded {len(items)} emails from {os.path.basename(path)}", "info")
        else:
            self.recipients.setPlainText("\n".join("+" + n for n in items))
            self.post_log(f"Loaded {len(items)} numbers from {os.path.basename(path)}", "info")

    def add_attachments(self):
        if self.is_busy:
            return
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Choose files to send", "",
            "All supported (*.jpg *.jpeg *.png *.gif *.webp *.mp4 *.mov *.3gp *.avi *.mkv "
            "*.pdf *.doc *.docx *.xls *.xlsx *.ppt *.pptx *.txt *.csv *.zip *.mp3);;All files (*.*)")
        added = 0
        for p in paths:
            p = os.path.abspath(p)
            if p not in self.attachments:
                self.attachments.append(p)
                added += 1
        self.refresh_attachments()
        if added:
            self.post_log(f"Attached {added} file(s)", "info")

    def remove_attachment(self, path):
        if self.is_busy:
            return
        if path in self.attachments:
            self.attachments.remove(path)
        self.refresh_attachments()

    def refresh_attachments(self):
        while self.file_list.count():
            item = self.file_list.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        if not self.attachments:
            self.att_sub.setText("Photos & videos go as media, PDFs and other files as documents")
            return
        total = 0
        for p in self.attachments:
            size = os.path.getsize(p) if os.path.exists(p) else 0
            total += size
            row = QFrame()
            row.setObjectName("fileRow")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(10, 6, 8, 6)
            icon = QLabel(file_icon(p))
            icon.setStyleSheet("font-size: 16px;")
            rl.addWidget(icon)
            name = os.path.basename(p)
            if len(name) > 60:
                name = name[:57] + "..."
            nm = label(name, "h3")
            rl.addWidget(nm)
            kind = "media" if os.path.splitext(p)[1].lower() in MEDIA_EXT else "document"
            rl.addWidget(label(f"{human_size(size)} · {kind}", "muted"))
            rl.addStretch(1)
            rl.addWidget(button("✕", "remove", lambda _=False, x=p: self.remove_attachment(x)))
            self.file_list.addWidget(row)
        self.att_sub.setText(f"{len(self.attachments)} file(s) attached · {human_size(total)} total")

    def clear_form(self):
        if self.is_busy:
            return
        self.recipients.clear()
        self.message.clear()
        self.attachments = []
        self.refresh_attachments()
        self.stats = {"total": 0, "sent": 0, "failed": 0}
        self.refresh_stats()
        self.update_counts()

    # ------------------------------------------------------------ database (MySQL, SQL Server, PostgreSQL, Oracle, SQLite)
    def set_db_chip(self, kind, text, tip=""):
        """Badge next to Reload from DB showing which database is in use."""
        self.db_chip.setText("🗄  " + text)
        self.db_chip.setProperty("kind", kind)
        self.db_chip.setToolTip(tip)
        repolish(self.db_chip)

    def _db_target(self, cfg):
        name = (cfg.get("database", "") or "").strip()
        try:
            from wa_core import db_type
            if db_type(cfg) == "sqlite":
                name = os.path.basename(name) or "contacts.db"
        except Exception:
            pass
        return f"{db_label(cfg)} · {name}" if name else db_label(cfg)

    def start_db_load(self, auto=False):
        if self.is_busy and self.busy_mode == "send":
            self.toast("Please wait — busy right now.", "warn")
            return
        cfg, path = load_db_config()
        name = os.path.basename(path)
        if cfg is None or not cfg.getboolean("enabled", fallback=False):
            self.set_db_chip("grey", "No database", "Set one up in ☰ → ⚙ Settings")
            if not auto:
                self.toast(f"Set up {path} and set enabled = yes.", "warn", 8000)
            self.post_log(f"Database not set up yet — fill in {path} "
                          "and set enabled = yes.", "warn")
            return
        if auto and not cfg.getboolean("auto_load", fallback=True):
            self.set_db_chip("grey", self._db_target(cfg) + " · not loaded",
                             "Click Reload from DB to load contacts")
            return
        self.btn_db.setEnabled(False)
        self.btn_db.setText("⏳")
        self.db_name = db_label(cfg)
        self.db_target = self._db_target(cfg)
        self.set_db_chip("amber", self.db_target + " · connecting…")
        self.post_log(f"Loading numbers from {self.db_name} ({cfg.get('database', '')})...", "info")
        threading.Thread(target=self.worker_db, args=(cfg,), daemon=True).start()

    def worker_db(self, cfg):
        try:
            if self.channel == "gmail":
                nums, rows = fetch_emails_from_db(cfg)
            else:
                nums, rows = fetch_numbers_from_db(cfg, self.allow_dupes)
            try:
                details = fetch_contact_details(cfg)
            except Exception:
                details = {}
            self.q.put(("db", nums, rows, None, details))
        except Exception as e:
            self.q.put(("db", [], 0, str(e).splitlines()[0] if str(e) else type(e).__name__))

    def on_db_result(self, nums, rows, err):
        self.btn_db.setEnabled(not self.is_busy)
        self.btn_db.setText("🔄")
        target = getattr(self, "db_target", "Database")
        if err:
            self.set_db_chip("red", target + " · not connected", err)
            self.post_log(f"{getattr(self, 'db_name', 'Database')} error: {err}", "error")
            return
        is_mail = self.channel == "gmail"
        what = "emails" if is_mail else "numbers"
        self.set_db_chip("green", f"{target} · {len(nums)} {'emails' if is_mail else 'contacts'}",
                         "Connected — click Reload from DB to refresh")
        self.recipients.setPlainText("\n".join(nums if is_mail else ("+" + n for n in nums)))
        skipped = rows - len(nums)
        extra = f" ({skipped} empty/invalid or duplicate rows skipped)" if skipped > 0 else ""
        src = getattr(self, "db_name", "the database")
        self.post_log(f"✓ Loaded {len(nums)} {what} from {src}{extra}", "success")
        self.toast(f"✓  Loaded {len(nums)} {what} from {src}", "success")

    # ------------------------------------------------------------ connect / send
    def auto_connect_on_start(self):
        if get_app_setting("auto_connect", "yes") != "yes" or not self._engine_ready():
            return
        if self.is_busy or (self.connected and self.engine.alive()):
            return
        self.post_log("Connecting to WhatsApp automatically...", "info")
        self.start_connect()

    def on_connect_click(self):
        if self.is_busy:
            self.toast("Please wait — busy right now.", "warn")
        elif self.connected and self.engine.alive():
            self.toast("✓  WhatsApp is already connected.", "success")
        else:
            self.start_connect()

    def start_connect(self):
        if self.is_busy:
            return
        if not self._engine_ready():
            self.toast("Selenium is missing. Run: pip install selenium", "error", 6000)
            return
        self.set_busy(True, "connect")
        threading.Thread(target=self.worker_connect, daemon=True).start()

    def worker_connect(self):
        try:
            ok = self.engine.connect()
        except Exception as e:
            ok = False
            self.post_log(f"Could not connect: {e}", "error")
        if ok:
            self.q.put(("account", self.engine.account))
        self.q.put(("connected", ok))
        self.q.put(("done", "Connected" if ok else "Not connected"))

    def on_send_click(self):
        if self.is_busy and self.busy_mode == "send":
            if time.time() - self._send_started < 2:
                return                                   # accidental double-click
            if QMessageBox.question(self, "Stop sending?",
                                    "Stop after the current message?\n\n"
                                    "Recipients not reached yet will be skipped.") \
                    == QMessageBox.StandardButton.Yes:
                self.stop_event.set()
                self.post_log("Stop requested — finishing the current message.", "warn")
                self.btn_send.setEnabled(False)
                self.btn_send.setText("⏹   Stopping after this one...")
                self.toast("Stopping after the current message...", "warn")
        elif self.is_busy:
            self.toast("Please wait — still connecting to WhatsApp...", "warn")
        else:
            self.start_send()

    def start_send(self):
        if self.is_busy:
            return
        if self.channel == "gmail":
            return self.start_send_gmail()
        if not self._engine_ready():
            self.toast("Selenium is missing. Run: pip install selenium", "error", 6000)
            return
        numbers = parse_numbers(self.recipients.toPlainText(), self.allow_dupes)
        message = self.message.toPlainText().strip()
        if not numbers:
            self.toggle_number_box(True)
            self.flash(self.recipients)
            self.toast("No contacts loaded — click 🔄 to load them from your database, "
                       "click 📂 to import a CSV / TXT, or type them in the box.", "warn", 6000)
            return
        missing = [p for p in self.attachments if not os.path.exists(p)]
        if missing:
            QMessageBox.critical(self, "File missing",
                                 "These files no longer exist:\n" + "\n".join(missing))
            return
        if not message and not self.attachments:
            self.flash(self.message)
            self.toast("Type a message or attach a file.", "warn")
            return
        if self.daily_cap:
            left = self.daily_cap - wa_sent_today()
            if left <= 0:
                QMessageBox.warning(self, "Daily limit reached",
                                    f"You've sent {self.daily_cap} WhatsApp messages today, your daily "
                                    "limit. Continue tomorrow, or raise the limit in ☰ → Settings.")
                return
            if len(numbers) > left:
                if QMessageBox.question(
                        self, "Daily limit",
                        f"Your daily limit is {self.daily_cap} messages; {left} left today.\n\n"
                        f"Send to the first {left} now? The other {len(numbers) - left} can be "
                        "sent tomorrow.") != QMessageBox.StandardButton.Yes:
                    return
                numbers = numbers[:left]
        names = {n: self.contact_info.get(n, {}).get("name", "") for n in numbers}
        if not self._names_ok(message, names):
            return
        if len(numbers) > 20 and QMessageBox.question(
                self, "Many recipients",
                f"You're about to message {len(numbers)} people.\n\n"
                "Sending to many people who haven't saved your number can get your "
                "WhatsApp account banned. Continue?") != QMessageBox.StandardButton.Yes:
            return

        self.stop_event.clear()
        self._send_started = time.time()
        self.stats = {"total": len(numbers), "sent": 0, "failed": 0}
        self.refresh_stats()
        self.set_busy(True, "send")
        self.toast(f"🚀  Sending to {len(numbers)} recipient(s)...", "info")
        threading.Thread(target=self.worker_send,
                         args=(numbers, message, names, list(self.attachments)),
                         daemon=True).start()

    # ------------------------------------------------------------ Gmail
    def set_channel(self, channel, initial=False):
        """Switches the whole compose screen between WhatsApp and Gmail."""
        if self.is_busy and not initial:
            return
        if not initial and channel == self.channel:
            return
        if not initial:
            self._rec_buffers[self.channel] = self.recipients.toPlainText()
        self.channel = channel
        set_app_setting("channel", channel)
        is_mail = channel == "gmail"
        (self.btn_ch_gm if is_mail else self.btn_ch_wa).setChecked(True)
        self.subject.setVisible(is_mail)
        self.rec_hint.setText("   one email per line or comma-separated" if is_mail else
                              "   one per line or comma-separated · +91 added automatically")
        self.recipients.setPlaceholderText("name@example.com" if is_mail else "+91 98765 43210")
        if hasattr(self, "btn_type"):
            what = "email" if is_mail else "number"
            self.btn_type.setToolTip(f"Hide the {what} box" if self.recipients.isVisible()
                                     else f"Type {what}s manually")
        if not initial:
            self.recipients.setPlainText(self._rec_buffers.get(channel, ""))
        self.btn_send.setText("✉   Send emails   (Ctrl + Enter)" if is_mail
                              else "🚀   Send now   (Ctrl + Enter)")
        self.update_counts()
        self.refresh_account_card()
        if not initial:
            self.toast("✉  Gmail mode — emails go from your Gmail account." if is_mail
                       else "💬  WhatsApp mode", "info")
            if not self.recipients.toPlainText().strip():
                cfg, _ = load_db_config()
                if cfg is not None and cfg.getboolean("enabled", fallback=False):
                    self.start_db_load()

    def refresh_gmail_status(self):
        user, pw = gmail_credentials()
        if user and pw:
            self.gmail_status.setText(f"Connected as {user}  ·  {gmail_sent_today()}/"
                                      f"{GMAIL_DAILY_LIMIT} sent today")
        else:
            self.gmail_status.setText("Not set up — add your Gmail address and App Password.")
        self.refresh_account_card()

    def refresh_account_card(self):
        """'Sending from' card: WhatsApp number in WhatsApp mode, Gmail address in Gmail mode."""
        if not hasattr(self, "account_label") or not hasattr(self, "pill"):
            return
        if self.channel == "gmail":
            user, pw = gmail_credentials()
            ok = bool(user and pw)
            self.acc_caption.setText("SENDING FROM  ·  GMAIL")
            text = user if ok else "Gmail not set up"
            f = QFont(self.account_label.font())
            f.setPixelSize(15)
            f.setBold(True)
            self.account_label.setStyleSheet("font-size: 15px;")
            self.account_label.setText(QFontMetrics(f).elidedText(
                text, Qt.TextElideMode.ElideMiddle, DRAWER_W - 84))
            self.account_label.setToolTip(text)
            self.pill.setText("●  Ready" if ok else "●  Not set up")
            if hasattr(self, "btn_gmail_card"):
                self.btn_connect.hide()
                self.btn_gmail_card.setText("✓   Gmail connected" if ok else "✉   Connect Gmail")
                self.btn_gmail_card.setProperty("kind", "green" if ok else "blue")
                repolish(self.btn_gmail_card)
                self.btn_gmail_card.show()
        else:
            ok = bool(getattr(self, "connected", False))
            self.acc_caption.setText("SENDING FROM  ·  WHATSAPP")
            self.account_label.setStyleSheet("")
            self.account_label.setToolTip("")
            self.account_label.setText(self.wa_account_text)
            self.pill.setText("●  Connected" if ok else "●  Not connected")
            if hasattr(self, "btn_gmail_card"):
                self.btn_gmail_card.hide()
                self.btn_connect.show()
        self.pill.setProperty("kind", "green" if ok else "red")
        repolish(self.pill)

    def on_gmail_settings(self):
        P = DARK if self.dark else LIGHT
        dlg = GmailDialog(self, P)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.refresh_gmail_status()
            self.post_log(f"Gmail account saved ({dlg.saved_user})", "info")
            self.toast("✓  Gmail account saved", "success")

    def start_send_gmail(self):
        user, pw = gmail_credentials()
        if not (user and pw):
            self.toast("Set up your Gmail account first (☰ → ✉ Gmail account).", "warn", 5000)
            self.on_gmail_settings()
            return
        emails = parse_emails(self.recipients.toPlainText())
        subject = self.subject.text().strip()
        message = self.message.toPlainText().strip()
        if not emails:
            self.toggle_number_box(True)
            self.flash(self.recipients)
            self.toast("No email addresses loaded — click 🔄 to load them from your "
                       "database, click 📂 to import a CSV / TXT, or type them in the box.", "warn", 6000)
            return
        missing = [p for p in self.attachments if not os.path.exists(p)]
        if missing:
            QMessageBox.critical(self, "File missing",
                                 "These files no longer exist:\n" + "\n".join(missing))
            return
        if not message and not self.attachments:
            self.flash(self.message)
            self.toast("Type a message or attach a file.", "warn")
            return
        size = sum(os.path.getsize(p) for p in self.attachments)
        if size > 24 * 1024 * 1024:
            QMessageBox.warning(self, "Attachments too big",
                                f"Gmail allows about 25 MB per email; these files are "
                                f"{size / 1048576:.1f} MB. Remove some and try again.")
            return
        if not subject and QMessageBox.question(
                self, "No subject", "Send without a subject?") != QMessageBox.StandardButton.Yes:
            self.subject.setFocus()
            return
        left = GMAIL_DAILY_LIMIT - gmail_sent_today()
        if left <= 0:
            QMessageBox.warning(self, "Daily limit reached",
                                f"You've sent {GMAIL_DAILY_LIMIT} emails today, Gmail's daily limit. "
                                "Try again tomorrow.")
            return
        trimmed = len(emails) > left
        if trimmed:
            if QMessageBox.question(
                    self, "Daily limit",
                    f"Gmail allows about {GMAIL_DAILY_LIMIT} emails a day; {left} left today.\n\n"
                    f"Send to the first {left} now?") != QMessageBox.StandardButton.Yes:
                return
            emails = emails[:left]
        names = {e: self.contact_info.get(e.lower(), {}).get("name", "") for e in emails}
        if not self._names_ok(subject + "\n" + message, names):
            return
        if not trimmed and len(emails) > 50 and QMessageBox.question(
                self, "Many recipients",
                f"You're about to email {len(emails)} people.\n\n"
                "Mass email to people who don't know you can land in spam or get your "
                "Gmail account restricted. Continue?") != QMessageBox.StandardButton.Yes:
            return

        self.stop_event.clear()
        self._send_started = time.time()
        self.stats = {"total": len(emails), "sent": 0, "failed": 0}
        self.refresh_stats()
        self.set_busy(True, "send")
        self.toast(f"✉  Emailing {len(emails)} recipient(s)...", "info")
        threading.Thread(target=self.worker_send_gmail,
                         args=(user, pw, emails, subject, message, list(self.attachments), names),
                         daemon=True).start()

    def worker_send_gmail(self, user, pw, emails, subject, message, attachments, names=None):
        names = names or {}
        sender = GmailSender(user, pw)
        try:
            try:
                sender.connect()
            except Exception as e:
                self.post_log(f"Gmail: {e}", "error")
                self.q.put(("done", "Could not connect to Gmail"))
                return
            self.post_log(f"Gmail connected as {user}", "success")
            n = len(emails)
            for i, addr in enumerate(emails, 1):
                if self.stop_event.is_set():
                    self.q.put(("done", "Stopped"))
                    return
                self.q.put(("progress", (i - 1) / n))
                self.q.put(("sending", addr, i, n))
                t0 = time.time()
                try:
                    who = names.get(addr, "")
                    ok, why = sender.send(addr, fill_name(subject, who), fill_name(message, who),
                                          attachments)
                except Exception as e:
                    ok, why = False, (str(e).splitlines() or ["error"])[0]
                self.q.put(("result", ok, why, 2 if i < n else 0))
                took = time.time() - t0
                if ok:
                    gmail_add_sent(1)
                    self.post_log(f"✓  Emailed {addr}  ({took:.1f} s)", "success")
                else:
                    self.post_log(f"✗  {addr}: {why}  ({took:.1f} s)", "error")
                self.q.put(("progress", i / n))
                if i < n:
                    for _ in range(20):            # 2 s between emails
                        if self.stop_event.is_set():
                            break
                        time.sleep(0.1)
            self.q.put(("done", "Finished"))
        except Exception as e:
            self.post_log(f"Unexpected error: {e}", "error")
            self.q.put(("done", "Stopped because of an error"))
        finally:
            sender.close()
            self.q.put(("gmail_status",))

    def worker_send(self, numbers, message, names, attachments):
        try:
            if not self.engine.connect():
                self.q.put(("connected", False))
                self.q.put(("done", "Could not connect"))
                return
            self.q.put(("account", self.engine.account))
            self.q.put(("connected", True))
            n = len(numbers)
            for i, num in enumerate(numbers, 1):
                if self.stop_event.is_set():
                    self.q.put(("done", "Stopped"))
                    return
                self.q.put(("progress", (i - 1) / n))
                self.q.put(("sending", num, i, n))
                t_send = time.time()
                try:
                    ok, why = self.engine.send(num, fill_name(message, names.get(num, "")), attachments)
                except Exception as e:
                    ok, why = False, (str(e).splitlines() or ["error"])[0]
                    if not self.engine.alive():
                        self.q.put(("connected", False))
                if ok:
                    wa_add_sent(1)
                gap = self.next_gap() if i < n else 0
                self.q.put(("result", ok, why, gap))
                took = time.time() - t_send
                if ok:
                    self.post_log(f"✓  Delivered to +{num}  ({took:.1f} s)", "success")
                else:
                    self.post_log(f"✗  +{num}: {why}  ({took:.1f} s)", "error")
                self.q.put(("progress", i / n))
                if i < n:
                    for _ in range(int(gap * 10)):
                        if self.stop_event.is_set():
                            break
                        time.sleep(0.1)
            self.q.put(("done", "Finished"))
        except Exception as e:
            self.post_log(f"Unexpected error: {e}", "error")
            self.q.put(("done", "Stopped because of an error"))
        finally:
            off = getattr(self.engine, "go_offline", None)
            if off:
                try:
                    off()
                except Exception:
                    pass

    # ------------------------------------------------------------ queue pump
    def process_queue(self):
        try:
            while True:
                item = self.q.get_nowait()
                kind = item[0]
                if kind == "log":
                    self.write_log(item[1], item[2])
                elif kind == "connected":
                    self.set_connected(item[1])
                elif kind == "account":
                    self.wa_account_text = format_number(item[1])
                    self.refresh_account_card()
                elif kind == "db":
                    self.on_db_result(item[1], item[2], item[3])
                    if len(item) > 4 and not item[3]:
                        self.contact_info = item[4] or {}
                elif kind == "dbtest":
                    self.on_db_test_result(item[1], item[2], item[3])
                elif kind == "gmail_status":
                    self.refresh_gmail_status()
                elif kind == "qr":
                    self._show_qr(item[1])
                elif kind == "qr_done":
                    self._close_qr()
                elif kind == "result":
                    self.stats["sent" if item[1] else "failed"] += 1
                    self.refresh_stats()
                    self._card_result(item[1], item[2] if len(item) > 2 else "",
                                      item[3] if len(item) > 3 else None)
                    if self.channel != "gmail":
                        self.refresh_sent_today()
                elif kind == "typing":
                    self.send_card.set_typing(item[1])
                elif kind == "sending":
                    self._card_sending(item[1], item[2], item[3])
                elif kind == "progress":
                    self.progress.setValue(int(item[1] * 100))
                elif kind == "done":
                    self._close_qr()
                    was_send = self.busy_mode == "send"
                    if was_send:
                        s0 = self.stats
                        self.send_card.finish(f"{item[1]}  ·  {s0['sent']} delivered, {s0['failed']} failed")
                    self.set_busy(False)
                    s = self.stats
                    if was_send and s["total"]:
                        summary = f"{item[1]}  ·  {s['sent']} delivered, {s['failed']} failed"
                        good = item[1] == "Finished" and not s["failed"]
                        self.write_log(summary, "success" if good else "warn")
                        self.toast(("✅  " if good else "⚠️  ") + summary,
                                   "success" if good else "warn", 6000)
                        self.notify_finished(s["sent"], s["failed"], item[1], good)
                    elif item[1] == "Connected":
                        self.toast("✓  WhatsApp connected — you're ready to send.", "success")
                        if self.engine.background:
                            QTimer.singleShot(300, self._bring_to_front)
                    elif not was_send:
                        self.toast("Couldn't connect — see activity_log.txt for details.",
                                   "error", 5000)
        except queue.Empty:
            pass

    # ------------------------------------------------------------ Windows pop-up
    def notify_finished(self, sent, failed, how, good):
        """Windows notification when a broadcast ends - shows even if Stack Chat is minimised."""
        try:
            if self.tray is None:
                if not QSystemTrayIcon.isSystemTrayAvailable():
                    return
                self.tray = QSystemTrayIcon(QApplication.windowIcon(), self)
                self.tray.setToolTip(APP_NAME)
                self.tray.messageClicked.connect(self._bring_to_front)
                self.tray.activated.connect(lambda *_: self._bring_to_front())
                self.tray.show()
            what = "Emails" if self.channel == "gmail" else "WhatsApp messages"
            if how == "Finished":
                title = f"✅ {what} sent" if good else f"⚠️ {what} finished with failures"
            elif how == "Stopped":
                title = "⏹ Sending stopped"
            else:
                title = f"⚠️ {how}"
            body = f"{sent} delivered, {failed} failed"
            if failed:
                body += " — open Stack Chat to see which ones."
            logo = QApplication.windowIcon()
            if logo is not None and not logo.isNull():
                self.tray.showMessage(title, body, logo, 8000)      # Stack Chat logo
            else:
                icon = (QSystemTrayIcon.MessageIcon.Information if good
                        else QSystemTrayIcon.MessageIcon.Warning)
                self.tray.showMessage(title, body, icon, 8000)
        except Exception:
            pass                         # a pop-up is a nice-to-have; never break sending

    # ------------------------------------------------------------ "now sending" card
    def _card_sending(self, key, idx, total):
        is_mail = "@" in str(key)
        rec = self.contact_info.get(str(key).lower() if is_mail else str(key), {})
        if is_mail:
            email = str(key)
            ph = "".join(ch for ch in rec.get("phone", "") if ch.isdigit())
            phone = format_number(normalize_number(ph)) if len(ph) >= 10 else ""
        else:
            phone = format_number(str(key))
            email = rec.get("email", "")
        title = rec.get("name") or (email if is_mail else phone)
        self._card_total = total
        self._card_idx = idx
        self.send_card.show_contact(title, phone, email, idx, total,
                                    "Emailing" if is_mail else "Sending")

    def toggle_number_box(self, show=None):
        show = (not self.recipients.isVisible()) if show is None else show
        self.recipients.setVisible(show)
        self.rec_hint.setVisible(show)
        what = "emails" if self.channel == "gmail" else "numbers"
        self.btn_type.setToolTip(f"Hide the {what[:-1]} box" if show else f"Type {what} manually")
        if show:
            self.recipients.setFocus()

    def _names_ok(self, text, names):
        """If the message uses {name} but some contacts have no name, say so first."""
        if not has_name_tag(text):
            return True
        missing = sum(1 for v in names.values() if not v)
        if not missing:
            return True
        if missing == len(names):
            msg = ("None of these contacts has a name saved, so {name} will be left out "
                   "(\"Hi {name},\" becomes \"Hi,\").\n\nSend anyway?")
        else:
            msg = (f"{missing} of {len(names)} contacts {'has' if missing == 1 else 'have'} "
                   f"no name saved — for them {{name}} "
                   "will be left out (\"Hi {name},\" becomes \"Hi,\").\n\nSend anyway?")
        return QMessageBox.question(self, "Missing names", msg) == QMessageBox.StandardButton.Yes

    def _card_result(self, ok, why, gap=None):
        is_mail = self.channel == "gmail"
        more = getattr(self, "_card_idx", 0) < getattr(self, "_card_total", 0)
        if gap is None:
            gap = (2 if is_mail else self.delay_value) if more else 0
        self.send_card.mark(ok, why, "Email sent" if is_mail else "Delivered", gap)

    def _bring_to_front(self):
        self.showNormal() if self.isMinimized() else None
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        if self.is_busy and self.busy_mode == "send":
            if QMessageBox.question(self, "Quit?",
                                    "Messages are still being sent. Quit anyway?") != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
        self.hide()                      # disappear instantly
        if self.tray is not None:
            self.tray.hide()             # no ghost icon left in the taskbar corner
        QApplication.processEvents()
        self.engine.quit()               # Chrome closes in the background
        event.accept()


APP_NAME = "Stack Chat"
APP_VERSION = "2.7"
TAGLINE = "Built on Earth by a human called Adil Hussain"
ICON_FILE = "stack_chat.ico"


def resource_path(name):
    """Path to a file bundled inside the exe (or next to the .py when run directly)."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def register_windows_identity(icon):
    """Tell Windows the name and logo for our AppUserModelID, so notifications
    say "Stack Chat" with its logo instead of "StackChat.App"."""
    if os.name != "nt":
        return
    try:
        import winreg
        png = os.path.join(app_dir(), "stack_chat_256.png")
        if icon is not None and not icon.isNull() and not os.path.exists(png):
            icon.pixmap(256, 256).save(png, "PNG")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,
                              r"Software\Classes\AppUserModelId\StackChat.App") as k:
            winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, APP_NAME)
            if os.path.exists(png):
                winreg.SetValueEx(k, "IconUri", 0, winreg.REG_SZ, png)
    except Exception:
        pass                              # cosmetic only


_INSTANCE_LOCK = None


def already_running():
    """True if another Stack Chat is open on this PC. Two copies would fight over the
    WhatsApp login and could message everyone twice, so only one may run. The open
    window is brought to the front instead."""
    global _INSTANCE_LOCK
    if os.name != "nt":
        return False
    try:
        import ctypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        u32 = ctypes.windll.user32
        k32.CreateMutexW.restype = ctypes.c_void_p
        _INSTANCE_LOCK = k32.CreateMutexW(None, False, "Local\\StackChat.SingleInstance")
        if ctypes.get_last_error() != 183:     # ERROR_ALREADY_EXISTS
            return False
        u32.FindWindowW.restype = ctypes.c_void_p
        hwnd = u32.FindWindowW(None, APP_NAME)
        if hwnd:
            u32.ShowWindow(ctypes.c_void_p(hwnd), 9)          # SW_RESTORE
            u32.SetForegroundWindow(ctypes.c_void_p(hwnd))
        else:
            u32.MessageBoxW(None,
                            "Stack Chat is already running.\n\nIf you can't see it, it may still be "
                            "closing — wait a few seconds and open it again, or end StackChat.exe "
                            "in Task Manager.", APP_NAME, 0x40)
        return True
    except Exception:
        return False                            # never block the app because of the check


def main():
    if already_running():
        sys.exit(0)
    if os.name == "nt":   # own taskbar identity, so Windows shows our logo instead of Python's
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("StackChat.App")
        except Exception:
            pass
    migrate_old_data()     # keep the login from older versions that stored it next to the exe
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    icon_path = resource_path(ICON_FILE)
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))
        register_windows_identity(app.windowIcon())
    app.setFont(QFont("Segoe UI", 10))
    win = Dashboard()
    win.show()
    code = app.exec()
    # End the process for real: Direct mode's WhatsApp connection runs in a native
    # thread that would otherwise keep StackChat.exe alive (and locked) in the background.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.flush()
        except Exception:
            pass
    os._exit(code)


if __name__ == "__main__":
    main()
