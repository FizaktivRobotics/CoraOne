#!/usr/bin/env python3
"""
CoraOne - the desktop application.

The flow:
  1. The athlete holds their RFID card (RC522) to the reader -> the profile is loaded / created
  2. They fill in their data: sex, age, height, weight, (waist, neck, hips), training sessions
  3. Body scan: they turn 360 degrees in front of the camera
  4. BEFORE training: resting heart rate, R-R, HRV
  5. DURING training: 5 push-ups (camera: technique and tempo; AD8232: the muscle)
  6. AFTER training: heart rate recovery
  7. The results: data on the left; on the right the Sport, Progress (compared with the
     previous assessment on the same card), Nutrition (maintenance / deficit / surplus)
     and Tempo tabs

Running:
  python app.py --port COM3          with the ESP32 and the sensors
  python app.py --demo               simulated sensors, with the camera
  python app.py --demo --no-camera   no sensors and no camera
Options: --quick (shorter steps), --camera 1 (another camera)

Note: the data keys (e.g. "puls_repaus", "flotari", "nume") are kept in Romanian so that
the athlete data saved by earlier versions keeps working.
"""
import argparse
import os
import sys
import threading
import time

import cv2
import numpy as np
from PySide6.QtCore import QPointF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QColor, QDesktopServices, QFont, QImage, QKeySequence, QPainter, QPainterPath, QPen,
                           QPixmap, QShortcut)
from PySide6.QtWidgets import (QApplication, QComboBox, QDoubleSpinBox, QFormLayout, QFrame, QGridLayout,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMainWindow, QProgressBar,
                               QPushButton, QScrollArea, QSizePolicy, QSpinBox, QStackedWidget, QTableWidget,
                               QTableWidgetItem, QTabWidget, QTextBrowser, QVBoxLayout, QWidget)

import body_fat
import nutrition
import profiles
import progress
import report_pdf
import signal_proc as sp
import sports
import tempo
import vision
from server import StationServer
from ai_coach import explain
from sensors import FS, SensorHub, start_serial, start_simulator

# ============================================================================
#  Look and feel
# ============================================================================
ACCENT, GOOD, WARN, BAD = "#3dd9b3", "#3dd9b3", "#f5a524", "#ef5b5b"
STYLE = f"""
QWidget {{ background: #0e131d; color: #e6edf6; font-size: 14px; }}
QLabel#title {{ font-size: 30px; font-weight: 700; letter-spacing: 2px; }}
QLabel#h2 {{ font-size: 20px; font-weight: 700; }}
QLabel#muted, QLabel#cardTitle {{ color: #8a97ab; }}
QLabel#cardTitle {{ font-size: 12px; font-weight: 600; letter-spacing: 1px; }}
QLabel#big {{ font-size: 34px; font-weight: 700; }}
QLabel#huge {{ font-size: 56px; font-weight: 800; color: {ACCENT}; }}
QLabel#feedback {{ font-size: 18px; font-weight: 600; color: {WARN}; }}
QLabel#warn {{ color: {BAD}; font-weight: 600; }}
QFrame#card {{ background: #161e2c; border: 1px solid #232e42; border-radius: 14px; }}
QFrame#card QLabel {{ background: transparent; }}
QFrame#panel {{ background: #121927; border-radius: 16px; }}
QFrame#panel QLabel, QFrame#panel QFrame {{ background: transparent; }}
QPushButton {{ background: {ACCENT}; color: #06221b; border: none; border-radius: 10px;
               padding: 12px 22px; font-size: 15px; font-weight: 700; }}
QPushButton:hover {{ background: #5ae6c4; }}
QPushButton#ghost {{ background: transparent; color: #c5d0e0; border: 1px solid #2e3a52; }}
QPushButton:disabled {{ background: #2a3446; color: #6c7890; }}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{ background: #161e2c; border: 1px solid #2e3a52;
               border-radius: 8px; padding: 8px; font-size: 15px; }}
QComboBox QAbstractItemView {{ background: #161e2c; selection-background-color: #24304a; }}
QProgressBar {{ background: #1d2738; border: none; border-radius: 6px; height: 12px; text-align: center;
               color: transparent; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 6px; }}
QTextBrowser {{ background: #161e2c; border: 1px solid #232e42; border-radius: 14px; padding: 12px;
               font-size: 14px; }}
QScrollArea {{ border: none; }}
QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: transparent; color: #8a97ab; padding: 10px 18px; font-weight: 600;
               border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ color: #e6edf6; border-bottom: 2px solid {ACCENT}; }}
QTableWidget {{ background: #161e2c; border: 1px solid #232e42; border-radius: 10px; gridline-color: #232e42; }}
QHeaderView::section {{ background: #1d2738; color: #8a97ab; border: none; padding: 6px; font-weight: 600; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: #2e3a52; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
"""


def fmt(v, unit="", d=0):
    return "—" if v is None else f"{v:.{d}f}{unit}"


class Sparkline(QWidget):
    """A small live chart, for the pulse wave or the R-R intervals."""

    def __init__(self, color=ACCENT, dots=False):
        super().__init__()
        self.data, self.color, self.dots = np.array([]), QColor(color), dots
        self.setMinimumHeight(70)

    def set_data(self, data):
        self.data = np.asarray(data, dtype=float)
        self.update()

    def paintEvent(self, _):
        if len(self.data) < 2 or not np.isfinite(self.data).any():
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        d = self.data[np.isfinite(self.data)]
        lo, hi = float(d.min()), float(d.max())
        rng = (hi - lo) or 1.0
        w, h = self.width(), self.height()
        pts = [QPointF(i / (len(d) - 1) * w, h - 6 - (v - lo) / rng * (h - 12)) for i, v in enumerate(d)]
        path = QPainterPath(pts[0])
        for pt in pts[1:]:
            path.lineTo(pt)
        p.setPen(QPen(self.color, 2))
        p.drawPath(path)
        if self.dots:
            p.setBrush(self.color)
            for pt in pts:
                p.drawEllipse(pt, 3, 3)


class QrWidget(QWidget):
    """The QR code for the phone app (drawn directly, no images)."""

    def __init__(self, text, size=170):
        super().__init__()
        self.setFixedSize(size, size)
        self.matrix = None
        try:
            import qrcode
            q = qrcode.QRCode(border=2)
            q.add_data(text)
            q.make(fit=True)
            self.matrix = q.get_matrix()
        except ImportError:
            pass

    def paintEvent(self, _):
        if not self.matrix:
            return
        p = QPainter(self)
        n = len(self.matrix)
        cell = self.width() / n
        p.fillRect(self.rect(), QColor("white"))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("black"))
        for y, row in enumerate(self.matrix):
            for x, on in enumerate(row):
                if on:
                    p.drawRect(int(x * cell), int(y * cell), int(cell + 1), int(cell + 1))


def card(title, value="—", sub="", big=True):
    f = QFrame(objectName="card")
    lay = QVBoxLayout(f)
    lay.setContentsMargins(16, 12, 16, 12)
    t = QLabel(title.upper(), objectName="cardTitle")
    v = QLabel(value, objectName="big" if big else "")
    if not big:
        v.setStyleSheet("font-size: 15px; font-weight: 600;")
    v.setWordWrap(True)
    s = QLabel(sub, objectName="muted")
    s.setWordWrap(True)
    lay.addWidget(t)
    lay.addWidget(v)
    if sub:
        lay.addWidget(s)
    f.value, f.sub = v, s
    return f


# ============================================================================
#  The test steps
# ============================================================================
def make_steps(quick):
    q = lambda normal, fast: fast if quick else normal
    return [
        {"key": "scan", "title": "360° body scan",
         "instr": "Stand 2–3 m from the camera, with your arms slightly apart (A shape). "
                  "When it starts, turn slowly on the spot, one full turn.",
         "dur": q(8, 4), "cam": "scan"},
        {"key": "pre", "title": "BEFORE training · resting heart rate",
         "instr": "Sit still on the chair. Pulse sensor on your finger or ear. "
                  "AD8232 electrodes on the triceps (back of the arm). Breathe normally.",
         "dur": q(15, 10), "cam": "idle"},
        {"key": "pushups", "title": "DURING training · 5 push-ups",
         "instr": "Position yourself side-on to the camera, whole body in frame. Do 5 push-ups at your "
                  "usual pace: straight body, full descent. The program also measures your tempo.",
         "reps": 5, "dur": q(30, 15), "cam": "pushups"},
        {"key": "post", "title": "AFTER training · recovery",
         "instr": "Sit down on the chair straight away and stay still, with the pulse sensor on. "
                  "We measure how fast your heart rate drops in the first 30 seconds.",
         "dur": q(30, 18), "cam": "idle"},
    ]

# ============================================================================
#  Screen 1: the RFID card
# ============================================================================
class CardPage(QWidget):
    def __init__(self, app_win):
        super().__init__()
        self.w = app_win
        lay = QVBoxLayout(self)
        lay.addStretch(2)
        t = QLabel("CORAONE", objectName="title", alignment=Qt.AlignCenter)
        s = QLabel("Body scan · heart · muscle · recommendations for your sport",
                   objectName="muted", alignment=Qt.AlignCenter)
        icon = QLabel("◉", alignment=Qt.AlignCenter)
        icon.setStyleSheet(f"font-size: 90px; color: {ACCENT};")
        self.msg = QLabel("Hold your card to the reader", objectName="h2", alignment=Qt.AlignCenter)
        self.status = QLabel("", objectName="muted", alignment=Qt.AlignCenter)
        for wdg in (t, s, icon, self.msg, self.status):
            lay.addWidget(wdg)
        if app_win.web and app_win.web.httpd:
            row = QHBoxLayout()
            row.addStretch()
            qr = QrWidget(app_win.web.url)
            row.addWidget(qr)
            info = QLabel(f"PHONE APP\nScan the QR code or open:\n{app_win.web.url}\n\n"
                          "The phone must be on the same WiFi network as the laptop.",
                          objectName="muted")
            info.setTextInteractionFlags(Qt.TextSelectableByMouse)
            row.addSpacing(16)
            row.addWidget(info)
            row.addStretch()
            lay.addSpacing(24)
            lay.addLayout(row)
        if app_win.args.demo:
            b = QPushButton("Simulate a card (demo)", objectName="ghost")
            b.clicked.connect(lambda: app_win.on_card("DEMO0001"))
            row = QHBoxLayout()
            row.addStretch(); row.addWidget(b); row.addStretch()
            lay.addSpacing(20)
            lay.addLayout(row)
        lay.addStretch(3)


# ============================================================================
#  Screen 2: the athlete profile
# ============================================================================
class ProfilePage(QWidget):
    def __init__(self, app_win):
        super().__init__()
        self.w = app_win
        outer = QHBoxLayout(self)
        outer.addStretch()
        box = QFrame(objectName="panel")
        box.setMinimumWidth(560)
        lay = QVBoxLayout(box)
        lay.setContentsMargins(32, 28, 32, 28)
        self.hello = QLabel("", objectName="h2")
        lay.addWidget(self.hello)
        lay.addWidget(QLabel("Your data helps estimate your body composition. "
                             "The optional fields (waist, neck, hips) make the estimate more accurate; "
                             "if you leave them empty, the scan estimates them.", objectName="muted", wordWrap=True))
        form = QFormLayout()
        form.setSpacing(12)
        self.name = QLineEdit()
        self.sex = QComboBox(); self.sex.addItems(["Male", "Female"])
        self.age = QSpinBox(); self.age.setRange(8, 90); self.age.setSuffix(" years")
        self.height = QSpinBox(); self.height.setRange(100, 230); self.height.setSuffix(" cm")
        self.weight = QDoubleSpinBox(); self.weight.setRange(0, 200); self.weight.setDecimals(1)
        self.weight.setSuffix(" kg"); self.weight.setSpecialValueText("— (optional)")
        self.waist, self.neck, self.hip = (self._opt() for _ in range(3))
        self.sport = QComboBox(); self.sport.addItems(list(sports.SPORTS))
        self.sessions = QSpinBox(); self.sessions.setRange(0, 14); self.sessions.setSuffix(" per week")
        for label, wdg in [("Name", self.name), ("Sex", self.sex), ("Age", self.age),
                           ("Height", self.height), ("Weight", self.weight),
                           ("Waist (at the navel)", self.waist), ("Neck", self.neck),
                           ("Hips (widest point)", self.hip), ("Your sport", self.sport),
                           ("Training sessions", self.sessions)]:
            form.addRow(QLabel(label, objectName="muted"), wdg)
        lay.addLayout(form)
        self.err = QLabel("", objectName="warn")
        lay.addWidget(self.err)
        row = QHBoxLayout()
        back = QPushButton("Back", objectName="ghost"); back.clicked.connect(app_win.reset)
        go = QPushButton("Continue to the scan  →"); go.clicked.connect(self.submit)
        row.addWidget(back); row.addStretch(); row.addWidget(go)
        lay.addLayout(row)
        outer.addWidget(box)
        outer.addStretch()

    @staticmethod
    def _opt():
        s = QDoubleSpinBox(); s.setRange(0, 200); s.setDecimals(1); s.setSuffix(" cm")
        s.setSpecialValueText("— (optional)")
        return s

    def load(self, uid, p):
        p = p or {}
        self.hello.setText(f"Welcome back, {p['nume']}!" if p.get("nume") else "New card: create your profile")
        self.name.setText(p.get("nume", ""))
        self.sex.setCurrentIndex(1 if p.get("sex") == "F" else 0)
        self.age.setValue(p.get("varsta", 18)); self.height.setValue(p.get("inaltime", 175))
        self.weight.setValue(p.get("greutate") or 0)
        self.waist.setValue(p.get("talie") or 0); self.neck.setValue(p.get("gat") or 0)
        self.hip.setValue(p.get("solduri") or 0)
        if p.get("sport") in sports.SPORTS:
            self.sport.setCurrentText(p["sport"])
        self.sessions.setValue(p.get("antrenamente", 3))
        self.err.setText("")

    def submit(self):
        if not self.name.text().strip():
            self.err.setText("Please enter your name.")
            return
        nz = lambda v: v or None
        p = {"nume": self.name.text().strip(), "sex": "F" if self.sex.currentIndex() else "M",
             "varsta": self.age.value(), "inaltime": self.height.value(), "greutate": nz(self.weight.value()),
             "talie": nz(self.waist.value()), "gat": nz(self.neck.value()), "solduri": nz(self.hip.value()),
             "sport": self.sport.currentText(), "antrenamente": self.sessions.value()}
        self.w.on_profile(p)


# ============================================================================
#  Screen 3: the test (camera + live data)
# ============================================================================
class TestPage(QWidget):
    def __init__(self, app_win):
        super().__init__()
        self.w = app_win
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        self.video = QLabel(alignment=Qt.AlignCenter)
        self.video.setMinimumSize(640, 480)
        self.video.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.video.setStyleSheet("background: #05080d; border-radius: 16px;")
        lay.addWidget(self.video, 3)

        side = QFrame(objectName="panel")
        side.setFixedWidth(400)
        s = QVBoxLayout(side)
        s.setContentsMargins(24, 24, 24, 24)
        self.step_no = QLabel("", objectName="muted")
        self.step_title = QLabel("", objectName="h2")
        self.instr = QLabel("", wordWrap=True)
        self.progress = QProgressBar(); self.progress.setRange(0, 1000)
        self.start_btn = QPushButton("Start the step  (Space)")
        self.start_btn.clicked.connect(app_win.start_step)
        self.coverage = QLabel("", objectName="muted")
        for wdg in (self.step_no, self.step_title, self.instr, self.progress, self.start_btn, self.coverage):
            s.addWidget(wdg)
        s.addSpacing(16)
        s.addWidget(QLabel("HEART RATE", objectName="cardTitle"))
        self.bpm = QLabel("— BPM", objectName="big")
        s.addWidget(self.bpm)
        self.wave = Sparkline("#ef5b7a")
        s.addWidget(self.wave)
        s.addWidget(QLabel("MUSCLE ACTIVATION (AD8232)", objectName="cardTitle"))
        self.emg = QProgressBar(); self.emg.setRange(0, 100)
        s.addWidget(self.emg)
        s.addSpacing(8)
        self.reps = QLabel("", objectName="huge")
        self.feedback = QLabel("", objectName="feedback", wordWrap=True)
        self.warn = QLabel("", objectName="warn", wordWrap=True)
        s.addWidget(self.reps); s.addWidget(self.feedback); s.addStretch(); s.addWidget(self.warn)
        lay.addWidget(side)
        self.emg_max = 1.0

    def show_frame(self, frame_bgr):
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        h, w = rgb.shape[:2]
        img = QImage(rgb.data, w, h, 3 * w, QImage.Format_RGB888).copy()
        self.video.setPixmap(QPixmap.fromImage(img).scaled(self.video.size(), Qt.KeepAspectRatio,
                                                           Qt.SmoothTransformation))

    def update_live(self, hub):
        pulse, emg = hub.recent(8)
        bpm = sp.live_bpm(pulse) if len(pulse) > FS * 4 else None
        self.bpm.setText(f"{bpm:.0f} BPM" if bpm else "— BPM")
        clean = sp.clean_pulse(pulse[-FS * 4:]) if len(pulse) > FS * 4 else None
        if clean is not None:
            self.wave.set_data(clean[::2])
        level = sp.emg_live_level(emg)
        self.emg_max = max(self.emg_max * 0.999, level, 80.0)
        self.emg.setValue(int(100 * level / self.emg_max))
        self.w.live_vals.update(bpm=round(bpm) if bpm else None, muschi=int(100 * level / self.emg_max),
                                unda=[round(float(v), 1) for v in clean[::10]] if clean is not None else [])
        warns = []
        if hub.error:
            warns.append(f"Serial port error: {hub.error}")
        if hub.lead_off:
            warns.append("AD8232 electrode detached: check the electrodes.")
        if bpm is None and len(pulse) > FS * 6:
            warns.append("No pulse detected: keep the sensor firmly on your finger or ear, and stay still.")
        self.warn.setText("\n".join(warns))


# ============================================================================
#  Screen 4: the results, split in two
# ============================================================================
class ResultsPage(QWidget):
    ai_ready = Signal(str, str, str)   # sport, text, source

    VERDICT = {"progres": (GOOD, "▲ improved"), "regres": (BAD, "▼ declined"),
               "stabil": ("#8a97ab", "● stable"), "schimbare": ("#8a97ab", "◆ changed")}

    def __init__(self, app_win):
        super().__init__()
        self.w = app_win
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 12, 16, 12)
        top = QHBoxLayout()
        self.title = QLabel("", objectName="h2")
        self.saved = QLabel("", objectName="muted")
        new = QPushButton("New session", objectName="ghost"); new.clicked.connect(app_win.reset)
        pdf = QPushButton("⬇  Download the PDF report"); pdf.clicked.connect(app_win.download_report)
        top.addWidget(self.title); top.addSpacing(16); top.addWidget(self.saved); top.addStretch()
        top.addWidget(pdf); top.addSpacing(8); top.addWidget(new)
        root.addLayout(top)

        split = QHBoxLayout()
        # ---------------- left: the data
        left = QFrame(objectName="panel")
        lv = QVBoxLayout(left); lv.setContentsMargins(20, 16, 20, 16)
        lv.addWidget(QLabel("YOUR DATA · BEFORE, DURING AND AFTER TRAINING", objectName="cardTitle"))
        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        self.left_body = QWidget(); self.grid = QGridLayout(self.left_body); self.grid.setSpacing(12)
        scroll.setWidget(self.left_body)
        lv.addWidget(scroll)

        # ---------------- right: tabs
        right = QFrame(objectName="panel")
        rv = QVBoxLayout(right); rv.setContentsMargins(20, 16, 20, 16)
        row = QHBoxLayout()
        row.addWidget(QLabel("YOUR SPORT", objectName="cardTitle"))
        self.sport = QComboBox(); self.sport.addItems(list(sports.SPORTS))
        self.sport.currentTextChanged.connect(self.update_sport)
        row.addWidget(self.sport, 1)
        rv.addLayout(row)
        self.tabs = QTabWidget()
        rv.addWidget(self.tabs, 1)

        # Sport tab
        t1 = QWidget(); v1 = QVBoxLayout(t1); v1.setContentsMargins(0, 12, 0, 0)
        fit_row = QHBoxLayout()
        self.fit = QLabel("—", objectName="huge")
        fit_row.addWidget(self.fit)
        fit_row.addWidget(QLabel("fit with the demands of the sport\n(out of 100)", objectName="muted"))
        fit_row.addStretch()
        v1.addLayout(fit_row)
        self.areas = QVBoxLayout()
        v1.addLayout(self.areas)
        v1.addWidget(QLabel("WHERE TO IMPROVE", objectName="cardTitle"))
        self.text = QTextBrowser()
        v1.addWidget(self.text, 1)
        self.src = QLabel("", objectName="muted")
        v1.addWidget(self.src)
        self.tabs.addTab(t1, "Sport")

        # Progress tab
        t2 = QWidget(); v2 = QVBoxLayout(t2); v2.setContentsMargins(0, 12, 0, 0)
        self.evo_head = QLabel("", objectName="h2", wordWrap=True)
        self.evo_sub = QLabel("", objectName="muted", wordWrap=True)
        self.evo_table = self._table(["Value", "Last time", "Now", "Difference", "Verdict"])
        v2.addWidget(self.evo_head); v2.addWidget(self.evo_sub); v2.addWidget(self.evo_table, 1)
        self.tabs.addTab(t2, "Progress")

        # Nutrition tab
        t3 = QWidget(); v3 = QVBoxLayout(t3); v3.setContentsMargins(0, 12, 0, 0)
        self.kcal = QLabel("—", objectName="huge")
        self.kcal_sub = QLabel("", objectName="muted", wordWrap=True)
        self.nutri = QTextBrowser()
        v3.addWidget(self.kcal); v3.addWidget(self.kcal_sub); v3.addWidget(self.nutri, 1)
        self.tabs.addTab(t3, "Nutrition")

        # Tempo tab
        t4 = QWidget(); v4 = QVBoxLayout(t4); v4.setContentsMargins(0, 12, 0, 0)
        self.tempo_big = QLabel("—", objectName="huge")
        self.tempo_sub = QLabel("down – bottom – up – top (seconds) · target for control: 2 – 0 – 1 – 0",
                                objectName="muted", wordWrap=True)
        self.tempo_table = self._table(["Repetition", "Down", "Bottom", "Up", "Top", "Total"])
        self.tempo_table.setMaximumHeight(220)
        self.tempo_text = QTextBrowser()
        v4.addWidget(self.tempo_big); v4.addWidget(self.tempo_sub)
        v4.addWidget(self.tempo_table); v4.addWidget(self.tempo_text, 1)
        self.tabs.addTab(t4, "Tempo")

        split.addWidget(left, 1)
        split.addWidget(right, 1)
        root.addLayout(split, 1)
        self.ai_ready.connect(self._on_ai)
        self.r, self.profile, self.prev = None, None, None

    @staticmethod
    def _table(headers):
        t = QTableWidget(0, len(headers))
        t.setHorizontalHeaderLabels(headers)
        t.verticalHeader().setVisible(False)
        t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        t.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        t.setEditTriggers(QTableWidget.NoEditTriggers)
        t.setSelectionMode(QTableWidget.NoSelection)
        t.setFocusPolicy(Qt.NoFocus)
        return t

    @staticmethod
    def _cell(text, color=None, bold=False):
        it = QTableWidgetItem(text)
        if color:
            it.setForeground(QColor(color))
        if bold:
            f = it.font(); f.setBold(True); it.setFont(f)
        return it

    # ---------------- left
    def show_results(self, results, profile, prev):
        self.r, self.profile, self.prev = results, profile, prev
        self.title.setText(f"Results · {profile['nume']}")
        while self.grid.count():
            item = self.grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        r = results
        bf = r.get("body_fat") or {}
        sc = r.get("scanare") or {}
        pf, emg = r.get("flotari") or {}, r.get("emg") or {}
        t = pf.get("tempo") or {}

        rr_card = card("Before · R-R intervals", fmt(r.get("rr_mediu"), " ms"),
                       f"HRV (RMSSD): {fmt(r.get('hrv'), ' ms')}")
        spark = Sparkline(ACCENT, dots=True); spark.set_data(r.get("rr_ms", [])[-40:])
        rr_card.layout().addWidget(spark)
        bf_sub = ""
        if bf:
            lo, hi = bf["interval"]
            bf_sub = (f"likely range {lo:.0f}–{hi:.0f}% · {bf['categorie']}\n"
                      + " · ".join(f"{k}: {v:.1f}%" for k, v in bf["metode"].items())
                      + "\nA rough estimate, not a medical measurement.")
        cards = [
            card("Before · resting heart rate", fmt(r.get("puls_repaus"), " BPM")),
            rr_card,
            card("During · push-ups", f"{pf.get('repetari', 0)} / 5",
                 f"incomplete: {pf.get('partiale', 0)} · elbow at bottom {fmt(pf.get('cot_min_mediu'), '°')} (ideal ≤ 90°)"
                 f" · body {fmt(pf.get('corp_drept_min'), '°')} (ideal ≥ 165°)"),
            card("During · tempo", tempo.notation(t) if t else "—",
                 (f"down – bottom – up – top (s) · score {fmt(r.get('tempo_scor'))}/100 · "
                  f"rhythm variation {t['cv'] * 100:.0f}%") if t else "no repetitions analysed"),
            card("During · muscle (AD8232)",
                 fmt(emg.get("activation_vs_rest"), "×", 1) if emg.get("ok") else "—",
                 f"activation compared with rest · fatigue {fmt(emg.get('fatigue_index'), '', 2)} (1 = no fatigue)"
                 if emg.get("ok") else "insufficient signal: check the electrodes"),
            card("After · recovery", ("−" + fmt(r.get("scadere_puls"), " BPM")) if r.get("scadere_puls") else "—",
                 f"right after {fmt(r.get('puls_dupa_efort'), ' BPM')} → at the end {fmt(r.get('puls_final'), ' BPM')}"
                 f" · HRV after {fmt(r.get('hrv_dupa'), ' ms')} (before {fmt(r.get('hrv'), ' ms')})"),
            card("Body fat (estimated)", fmt(bf.get("procent"), " %", 1), bf_sub),
            card("Circumferences (scan)",
                 f"neck {fmt(sc.get('gat_circ_cm'), ' cm')}  ·  chest {fmt(sc.get('piept_circ_cm'), ' cm')}\n"
                 f"waist {fmt(sc.get('talie_circ_cm'), ' cm')}  ·  hips {fmt(sc.get('solduri_circ_cm'), ' cm')}",
                 "estimated from width (front) and depth (profile)"
                 + ("" if sc.get("profil_vazut", True) else " · the profile was not seen, the depth is approximated"),
                 big=False),
            card("Posture and proportions",
                 f"shoulders {fmt(sc.get('umeri_latime_cm'), ' cm')} · shoulders/hips {fmt(sc.get('raport_umeri_solduri'), '', 2)}\n"
                 f"shoulder tilt {fmt(sc.get('inclinare_umeri_grade'), '°', 1)} · pelvis {fmt(sc.get('inclinare_bazin_grade'), '°', 1)}",
                 f"waist / height: {fmt(sc.get('talie_pe_inaltime'), '', 2)}", big=False),
        ]
        cards[3].value.setStyleSheet("font-size: 24px; font-weight: 700;")   # the tempo notation, on one line
        for i, c in enumerate(cards):
            self.grid.addWidget(c, i // 2, i % 2)
        self.grid.setRowStretch(len(cards) // 2 + 1, 1)

        self.sport.blockSignals(True)
        self.sport.setCurrentText(profile.get("sport", list(sports.SPORTS)[0]))
        self.sport.blockSignals(False)
        self.tabs.setCurrentIndex(0)
        self.update_sport(self.sport.currentText())

    # ---------------- right
    def update_sport(self, sport):
        if not self.r:
            return
        sex = self.profile["sex"]
        bf_range = sports.SPORTS[sport]["bf"][0 if sex == "M" else 1]
        recs = sports.recommendations(self.r, sport, sex)
        self.r["potrivire"], self.r["sport"] = recs["potrivire"], sport
        self._show_sport(recs, sport)
        self._show_evolution(bf_range)
        self._show_nutrition(bf_range)
        self._show_tempo(sport)
        self.last = {"sport": sport, "recs": recs}
        self.text.setMarkdown(f"*Preparing the explanation for {sport.lower()}...*")
        self.src.setText("")
        threading.Thread(target=self._ai_worker, args=(sport, recs), daemon=True).start()

    def _show_sport(self, recs, sport):
        self.fit.setText(fmt(recs["potrivire"]))
        while self.areas.count():
            lay = self.areas.takeAt(0).layout()
            if lay:
                while lay.count():
                    w = lay.takeAt(0).widget()
                    if w:
                        w.deleteLater()
        for name, val in recs["scoruri"].items():
            if val is None:
                continue                      # the area was not measured in this test
            row = QHBoxLayout()
            lab = QLabel(name); lab.setFixedWidth(240)
            bar = QProgressBar(); bar.setRange(0, 100); bar.setValue(int(val))
            color = GOOD if val >= 75 else WARN if val >= 50 else BAD
            bar.setStyleSheet(f"QProgressBar::chunk {{ background: {color}; border-radius: 6px; }}")
            num = QLabel(fmt(val)); num.setFixedWidth(34)
            row.addWidget(lab); row.addWidget(bar); row.addWidget(num)
            self.areas.addLayout(row)

    def _show_evolution(self, bf_range):
        cur = progress.session_record(self.r, self.profile)
        cmp = progress.compare(self.prev, cur, bf_range)
        self.last_cmp = cmp
        self.r["evolutie"] = {k: cmp[k] for k in ("progres", "regres", "stabil", "data")}
        self.r["evolutie"]["detalii"] = [(x["eticheta"], x["verdict"]) for x in cmp["rows"]]
        t = self.evo_table
        t.setRowCount(0)
        if not self.prev:
            self.evo_head.setText("First assessment on this card")
            self.evo_sub.setText("Today's results have been saved. At your next assessment you will see here "
                                 "whether each value improved or declined.")
            return
        when = (cmp["data"] or "").replace("T", " ")
        p, rg, st = cmp["progres"], cmp["regres"], cmp["stabil"]
        self.evo_head.setText(f"{p} improved · {rg} declined · {st} stable")
        self.evo_sub.setText(f"Compared with the assessment on {when}. Small differences count as “stable”, "
                             "because the measurements have a margin of error.")
        for row in cmp["rows"]:
            i = t.rowCount(); t.insertRow(i)
            d, u = row["zecimale"], row["unitate"]
            color, word = self.VERDICT.get(row["verdict"], ("#8a97ab", row["verdict"]))
            dr = round(row["diferenta"], d)
            diff_txt = "0" if dr == 0 else f"{'+' if dr > 0 else ''}{dr:.{d}f}{u}"
            t.setItem(i, 0, self._cell(row["eticheta"]))
            t.setItem(i, 1, self._cell(f"{row['anterior']:.{d}f}{u}"))
            t.setItem(i, 2, self._cell(f"{row['acum']:.{d}f}{u}", bold=True))
            t.setItem(i, 3, self._cell(diff_txt, color))
            t.setItem(i, 4, self._cell(word, color, bold=True))

    def _show_nutrition(self, bf_range):
        plan = nutrition.plan(self.profile, self.r.get("body_fat"), bf_range)
        self.last_plan = plan
        self.r["nutritie"] = {k: v for k, v in plan.items() if k != "motive"}
        if not plan["ok"]:
            self.kcal.setText("—"); self.kcal_sub.setText(plan["motiv"]); self.nutri.setMarkdown("")
            return
        goal = {"deficit": "calorie deficit", "surplus": "calorie surplus", "mentinere": "maintenance"}[plan["obiectiv"]]
        diff = plan["diferenta"]
        self.kcal.setText(f"{plan['kcal']} kcal/day")
        self.kcal_sub.setText(f"Recommendation: {goal}"
                              + (f" ({'+' if diff > 0 else '−'}{abs(diff)} kcal compared with maintenance)" if diff else ""))
        lo_p, hi_p = plan["proteine_g"]
        md = "\n\n".join(plan["motive"]) + f"""

| | kcal / day |
|---|---|
| Basal metabolic rate (at rest) | {plan['bmr']} |
| Maintenance needs ({plan['activitate']}) | {plan['tdee']} |
| **Recommended target** | **{plan['kcal']}** |

**Protein, indicative for athletes:** {lo_p}–{hi_p} g per day (1.4–2.0 g per kg of body weight).

*Prototype estimates: metabolism with the Mifflin-St Jeor formula, and body fat from the scan
can be off by a few percent. For a meal plan, talk to a nutritionist.*"""
        self.nutri.setMarkdown(md)

    def _show_tempo(self, sport):
        t = (self.r.get("flotari") or {}).get("tempo")
        tb = self.tempo_table
        tb.setRowCount(0)
        if not t:
            self.tempo_big.setText("—")
            self.tempo_text.setMarkdown("\n\n".join(tempo.suggestions(None)))
            return
        self.tempo_big.setText(tempo.notation(t))
        f = lambda v: "—" if v is None else f"{v:.1f} s"
        for n, rep in enumerate(t["per_repetare"], 1):
            i = tb.rowCount(); tb.insertRow(i)
            for col, val in enumerate([str(n), f(rep["coborare"]), f(rep["jos"]), f(rep["urcare"]),
                                       f(rep["sus"]), f(rep["durata"])]):
                tb.setItem(i, col, self._cell(val, bold=(col == 5)))
        tips = tempo.suggestions(t, sport)
        self.tempo_text.setMarkdown(
            f"**Tempo score: {fmt(self.r.get('tempo_scor'))}/100** · rhythm variation {t['cv'] * 100:.0f}% · "
            f"last repetitions compared with the first: ×{t['incetinire']:.2f}\n\n"
            + "\n".join(f"- {x}" for x in tips))

    def export_summary(self, ai_text=None):
        """The full result, in the format for the phone app (JSON types only)."""
        r = self.r
        num = lambda v: None if v is None else round(float(v), 2)
        pf = r.get("flotari") or {}
        t = pf.get("tempo") or {}
        emg = r.get("emg") or {}
        bf = r.get("body_fat") or {}
        sc = r.get("scanare") or {}
        recs = self.last["recs"]
        cmp = self.last_cmp
        return {
            "data": time.strftime("%Y-%m-%dT%H:%M"),
            "sport": self.last["sport"],
            "potrivire": num(recs["potrivire"]),
            "scoruri": {k: num(v) for k, v in recs["scoruri"].items() if v is not None},
            "puncte_forte": recs["puncte_forte"],
            "de_imbunatatit": [{"zona": x["zona"], "scor": num(x["scor"]), "sfat": x["sfat"]}
                               for x in recs["de_imbunatatit"]],
            "inainte": {"puls": num(r.get("puls_repaus")), "hrv": num(r.get("hrv")),
                        "rr_mediu": num(r.get("rr_mediu")), "rr": [num(v) for v in r.get("rr_ms", [])[-40:]]},
            "in_timpul": {
                "flotari": pf.get("repetari", 0), "incomplete": pf.get("partiale", 0),
                "cot": num(pf.get("cot_min_mediu")), "corp": num(pf.get("corp_drept_min")),
                "muschi_activare": num(emg.get("activation_vs_rest")) if emg.get("ok") else None,
                "muschi_oboseala": num(emg.get("fatigue_index")) if emg.get("ok") else None,
            },
            "dupa": {"scadere_puls": num(r.get("scadere_puls")), "puls_imediat": num(r.get("puls_dupa_efort")),
                     "puls_final": num(r.get("puls_final")), "hrv": num(r.get("hrv_dupa"))},
            "tempo": {
                "notatie": tempo.notation(t) if t else None, "scor": num(r.get("tempo_scor")),
                "cv": num(t.get("cv")), "incetinire": num(t.get("incetinire")),
                "repetari": [{k: num(rep[k]) for k in ("coborare", "jos", "urcare", "sus", "durata")}
                             for rep in t.get("per_repetare", [])],
                "sugestii": tempo.suggestions(t, self.last["sport"]) if t else [],
            },
            "body_fat": {"procent": num(bf.get("procent")),
                         "interval": [num(x) for x in bf["interval"]] if bf else None,
                         "categorie": bf.get("categorie")},
            "scanare": {k: num(sc.get(k)) for k in ("gat_circ_cm", "piept_circ_cm", "talie_circ_cm",
                                                     "solduri_circ_cm", "umeri_latime_cm",
                                                     "inclinare_umeri_grade", "inclinare_bazin_grade")},
            "nutritie": {k: v for k, v in self.last_plan.items()},
            "evolutie": [{"eticheta": x["eticheta"], "anterior": num(x["anterior"]), "acum": num(x["acum"]),
                          "diferenta": num(x["diferenta"]), "unitate": x["unitate"], "verdict": x["verdict"]}
                         for x in cmp["rows"]],
            "evolutie_rezumat": {k: cmp[k] for k in ("progres", "regres", "stabil", "data")} if self.prev else None,
            "explicatie_ai": ai_text,
        }

    def _ai_worker(self, sport, recs):
        text, src = explain(self.profile, self.r, sport, recs)
        self.ai_ready.emit(sport, text, src)

    def _on_ai(self, sport, text, src):
        if sport == self.sport.currentText():
            self.text.setMarkdown(text)
            self.src.setText(f"Explanation: {src}")
            # also send the explanation to the phone app (only for the sport in the profile)
            if sport == self.profile.get("sport") and self.w.uid:
                self.w.save_latest(text)


# ============================================================================
#  The main window: connects the screens, the camera and the sensors
# ============================================================================
class MainWindow(QMainWindow):
    def __init__(self, args):
        super().__init__()
        self.args = args
        self.setWindowTitle("CoraOne")
        self.resize(1400, 860)
        self.live_vals = {}
        self.live_cache = {"pagina": "start"}   # the state for the phone, updated from the main thread
        self.web = None
        if not args.no_server:
            self.web = StationServer(lambda: dict(self.live_cache), args.web_port)
            self.web.start()
        self.hub = SensorHub()
        (start_simulator if args.demo else lambda h: start_serial(h, args.port))(self.hub)

        self.fake = vision.FakeCamera() if args.no_camera else None
        self.cap, self.tracker = None, None
        if not args.no_camera:
            self.tracker = vision.PoseTracker()
            self.cap = cv2.VideoCapture(args.camera)

        self.pages = QStackedWidget()
        self.card_page, self.profile_page = CardPage(self), ProfilePage(self)
        self.test_page, self.results_page = TestPage(self), ResultsPage(self)
        for p in (self.card_page, self.profile_page, self.test_page, self.results_page):
            self.pages.addWidget(p)
        self.setCentralWidget(self.pages)
        QShortcut(QKeySequence(Qt.Key_Space), self, activated=self.start_step)
        QShortcut(QKeySequence(Qt.Key_Escape), self, activated=self.reset)

        self.t0 = time.time()
        self.timer = QTimer(self, timeout=self.tick); self.timer.start(33)
        self.live_timer = QTimer(self, timeout=self.refresh_live)
        self.live_timer.start(300)
        self.uid, self.profile = None, None
        self.reset()

    def refresh_live(self):
        if self.pages.currentWidget() is self.test_page:
            self.test_page.update_live(self.hub)
        try:
            self.live_cache = self.live_state()
        except AttributeError:          # at startup, before all the screens exist
            pass

    # ---------- the live state for the phone (computed in the main thread, read by the server)
    def live_state(self):
        page = self.pages.currentWidget()
        name = {self.card_page: "start", self.profile_page: "profil",
                self.test_page: "test", self.results_page: "rezultate"}.get(page, "start")
        st = {"pagina": name, "sportiv": (self.profile or {}).get("nume") if name != "start" else None,
              "uid": self.uid if name != "start" else None, "ruleaza": False}
        if name == "test" and getattr(self, "steps", None):
            step = self.steps[min(self.step_i, len(self.steps) - 1)]
            tp = self.test_page
            st.update(pas=step["title"], pas_nr=self.step_i + 1, total=len(self.steps),
                      instructiune=step["instr"], ruleaza=self.running,
                      progres=tp.progress.value() / 1000, repetari=len(self.pushups.reps) if step["key"] == "pushups" else None,
                      tinta=step.get("reps"), feedback=tp.feedback.text() or None,
                      ramas=max(step["dur"] - (time.time() - self.t_step), 0) if self.running else None,
                      **self.live_vals)
        return st

    # ---------- navigation
    def reset(self):
        self.running, self.step_i = False, 0
        self.hub.sim_effort = self.hub.sim_muscle = 0.0
        self.pages.setCurrentWidget(self.card_page)

    def update_card_status(self):
        """On the start screen: shows whether the app is receiving data from the ESP32."""
        st = self.card_page.status
        if self.args.demo:
            st.setText("Demo mode: simulated sensors, the RFID reader is not used")
            return
        n = self.hub.index()
        if self.hub.error:
            st.setText(f"✗ Serial port error: {self.hub.error}")
            st.setStyleSheet(f"color: {BAD};")
        elif n == 0 and self.hub.raw_lines > 0:
            st.setText(f"⚠ Receiving data, but not in the app's format: “{self.hub.last_raw[:40]}”. "
                       "Upload the final program to the ESP32 with PLOTTER_MODE false.")
            st.setStyleSheet(f"color: {WARN};")
        elif n == 0:
            st.setText(f"… Port {self.args.port} is open, but the ESP32 is not sending anything. "
                       "Press the EN button on the board; check that the final program is uploaded.")
            st.setStyleSheet(f"color: {WARN};")
        else:
            last = self.hub.info[-1] if self.hub.info else ""
            st.setText(f"✓ ESP32 connected on {self.args.port}" + (f"  ·  {last}" if last else ""))
            st.setStyleSheet(f"color: {GOOD};")

    def on_card(self, uid):
        if self.pages.currentWidget() is not self.card_page:
            return
        self.uid = uid
        self.profile_page.load(uid, profiles.get(uid))
        self.pages.setCurrentWidget(self.profile_page)

    def on_profile(self, p):
        profiles.save(self.uid, p)
        self.profile = profiles.get(self.uid)
        self.steps = make_steps(self.args.quick)
        self.step_i, self.running, self.bounds = 0, False, {}
        self.scanner = vision.BodyScanner()
        self.pushups = vision.PushupCounter()
        self.show_step()
        self.pages.setCurrentWidget(self.test_page)

    def show_step(self):
        st, tp = self.steps[self.step_i], self.test_page
        tp.step_no.setText(f"STEP {self.step_i + 1} OF {len(self.steps)}")
        tp.step_title.setText(st["title"])
        tp.instr.setText(st["instr"])
        tp.progress.setValue(0)
        tp.start_btn.setEnabled(True)
        tp.reps.setText(""); tp.feedback.setText(""); tp.coverage.setText("")
        if self.args.auto:
            QTimer.singleShot(300, self.start_step)

    def start_step(self):
        if self.pages.currentWidget() is not self.test_page or self.running:
            return
        st = self.steps[self.step_i]
        self.running, self.t_step = True, time.time()
        self.bounds[st["key"]] = [self.hub.index(), None]
        self.hub.sim_effort = 0.8 if st["key"] == "pushups" else 0.0
        if self.fake:
            self.fake.set_mode(st["cam"], time.time() - self.t0)
        self.test_page.start_btn.setEnabled(False)

    def finish_step(self):
        st = self.steps[self.step_i]
        self.bounds[st["key"]][1] = self.hub.index()
        self.running = False
        self.hub.sim_effort = self.hub.sim_muscle = 0.0
        if self.fake:
            self.fake.set_mode("idle", time.time() - self.t0)
        self.step_i += 1
        if self.step_i < len(self.steps):
            self.show_step()
        else:
            self.compute_results()

    # ---------- the main loop (~30 frames per second)
    def tick(self):
        if self.pages.currentWidget() is self.card_page:
            self.update_card_status()
            uid = self.hub.next_card()
            if uid:
                self.on_card(uid)
            return
        if self.pages.currentWidget() is not self.test_page:
            return
        now = time.time() - self.t0
        if self.fake:
            frame, lms, mask = self.fake.frame(now)
        else:
            ok, frame = self.cap.read()
            if not ok:
                return
            frame = cv2.flip(frame, 1)
            lms, mask = self.tracker.process(frame, now * 1000)

        tp = self.test_page
        if self.running:
            st = self.steps[self.step_i]
            el = time.time() - self.t_step
            done = False
            if st["key"] == "scan":
                self.scanner.update(lms, mask)
                vision.draw_mask(frame, mask)
                tp.coverage.setText(("✓ front" if self.scanner.seen_front else "○ front") + "    "
                                    + ("✓ side" if self.scanner.seen_side else "○ side"))
                tp.progress.setValue(int(1000 * min(el / st["dur"], 1)))
                done = el >= st["dur"] and (self.scanner.coverage_ok() or el >= st["dur"] * 1.6)
            elif st["key"] == "pushups":
                c = self.pushups
                c.update(lms, el)
                self.hub.sim_muscle = c.level
                n = len(c.reps)
                tp.reps.setText(f"{n} / {st['reps']}")
                fb = c.feedback
                if c.reps:
                    last = c.reps[-1]
                    fb += (f"\nLast one: down {last['coborare']:.1f} s · bottom {last['jos']:.1f} s"
                           f" · up {last['urcare']:.1f} s")
                tp.feedback.setText(fb)
                tp.progress.setValue(int(1000 * min(n / st["reps"], 1)))
                done = n >= st["reps"] or el >= st["dur"]
            else:
                tp.progress.setValue(int(1000 * min(el / st["dur"], 1)))
                tp.reps.setText(f"{max(st['dur'] - el, 0):.0f} s")
                done = el >= st["dur"]
            if done:
                self.finish_step()
        vision.draw_pose(frame, lms)
        tp.show_frame(frame)

    # ---------- computing the results
    def compute_results(self):
        r = {}
        # BEFORE: resting heart rate, R-R, HRV
        pulse_pre, emg_pre = self.hub.segment(*self.bounds["pre"])
        m = sp.pulse_metrics(pulse_pre)
        if m:
            r.update(puls_repaus=m["bpm"], hrv=m["rmssd"], rr_ms=m["rr_ms"],
                     rr_mediu=float(np.mean(m["rr_ms"])))
        # DURING: push-ups (camera: repetitions, technique, tempo) + muscle (AD8232)
        _, emg_push = self.hub.segment(*self.bounds["pushups"])
        r["emg"] = sp.emg_metrics(emg_push, emg_pre)
        r["flotari"] = self.pushups.summary()
        r["tempo_scor"] = tempo.score((r["flotari"] or {}).get("tempo"))
        # AFTER: heart rate recovery and HRV after exercise
        pulse_post, _ = self.hub.segment(*self.bounds["post"])
        r["scadere_puls"], r["puls_dupa_efort"], r["puls_final"] = sp.heart_rate_recovery(pulse_post)
        m2 = sp.pulse_metrics(pulse_post[-FS * 15:])
        r["hrv_dupa"] = m2["rmssd"] if m2 else None
        # SCAN + BODY FAT
        r["scanare"] = self.scanner.summary(self.profile["inaltime"])
        r["body_fat"] = body_fat.estimate(self.profile, r["scanare"])

        prev = profiles.last_session(self.uid)          # the previous assessment, for comparison
        self.results = r
        self.results_page.show_results(r, self.profile, prev)
        profiles.add_session(self.uid, progress.session_record(r, self.profile))
        self.save_latest()                               # the full result + the PDF report
        n = len((profiles.get(self.uid) or {}).get("sesiuni", []))
        self.results_page.saved.setText(f"saved on card {self.uid} · assessment no. {n}")
        self.pages.setCurrentWidget(self.results_page)

    # ---------- the full result and the PDF report
    def save_latest(self, ai_text=None):
        """Saves the latest result (for the phone) and generates the PDF report."""
        try:
            summary = self.results_page.export_summary(ai_text)
            profiles.set_latest(self.uid, summary)
            report_pdf.build_pdf(summary, profiles.get(self.uid), report_pdf.latest_path(self.uid))
        except Exception as e:
            print("[REPORT] could not save the result:", e)

    def download_report(self):
        """Copies the report to Documents and opens it."""
        import shutil
        src = report_pdf.latest_path(self.uid) if self.uid else None
        if not src or not os.path.exists(src):
            self.results_page.saved.setText("The report is not ready yet.")
            return
        folder = os.path.join(os.path.expanduser("~"), "Documents", report_pdf.PRODUCT_NAME.replace(" ", "_"))
        os.makedirs(folder, exist_ok=True)
        name = "".join(ch if ch.isalnum() else "_" for ch in self.profile.get("nume", "athlete"))
        dst = os.path.join(folder, f"Report_{name}_{time.strftime('%Y-%m-%d_%H-%M')}.pdf")
        shutil.copyfile(src, dst)
        self.results_page.saved.setText(f"Report saved: {dst}")
        QDesktopServices.openUrl(QUrl.fromLocalFile(dst))

    def closeEvent(self, e):
        self.hub.stop()
        if self.web:
            self.web.stop()
        if self.cap is not None:
            self.cap.release()
        super().closeEvent(e)


def main():
    ap = argparse.ArgumentParser(description="CoraOne")
    ap.add_argument("--port", help="the ESP32 port (e.g. COM3, /dev/ttyUSB0)")
    ap.add_argument("--demo", action="store_true", help="simulated sensors")
    ap.add_argument("--no-camera", action="store_true", help="simulated camera")
    ap.add_argument("--camera", type=int, default=0)
    ap.add_argument("--quick", action="store_true", help="shorter steps, for testing")
    ap.add_argument("--auto", action="store_true", help="the steps start by themselves")
    ap.add_argument("--fullscreen", action="store_true")
    ap.add_argument("--no-server", action="store_true", help="without the phone app")
    ap.add_argument("--web-port", type=int, default=8000, help="the phone app port")
    args = ap.parse_args()
    if not args.demo and not args.port:
        ap.error("give --port COMx (with sensors) or --demo (without sensors)")
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLE)
    app.setFont(QFont("Segoe UI", 10))
    win = MainWindow(args)
    win.showFullScreen() if args.fullscreen else win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
