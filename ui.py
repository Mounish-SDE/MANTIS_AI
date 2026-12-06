import math
import sys
from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QFont, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)


THEMES = [
    {
        "name": "Electric Blue",
        "status_colors": {
            "Idle": "#0284c7", "Standby": "#0ea5e9", "Loading...": "#38bdf8",
            "Listening": "#00d4ff", "Understanding": "#22d3ee", "Thinking": "#2563eb",
            "Planning": "#1d4ed8", "Executing": "#00b4d8", "Completed": "#7dd3fc",
        },
        "accent": "#00d4ff", "accent2": "#38bdf8", "halo": "#00d4ff",
        "ring1": (56, 189, 248, 180), "ring2": (125, 211, 252, 130),
        "core_inner": "#030a18", "core_mid": "#082042", "core_rim": "#7dd3fc", "core_border": "#00d4ff",
        "bar_even": "#00d4ff", "bar_odd": "#38bdf8",
        "bg_main": "#030814", "bg_panel": "#071126", "bg_btn": "#0d2147",
        "btn_primary": "#0284c7", "btn_stop": "#1d4ed8", "border": "#0369a1", "text": "#e0f2fe",
        "pill_bg": "rgba(5, 14, 34, 220)",
        "cloud_bg1": (8, 20, 48), "cloud_bg2": (3, 10, 24),
        "cloud_halo": (56, 189, 248), "cloud_rim": (0, 212, 255), "cloud_inner": (56, 189, 248),
        "smoke_outer": (2, 132, 199), "smoke_inner": (56, 189, 248),
        "scroll_bg": "rgba(5, 14, 34, 145)", "scroll_handle": "rgba(0, 212, 255, 195)",
    },
    {
        "name": "Hot Pink & Magenta",
        "status_colors": {
            "Idle": "#9d174d", "Standby": "#db2777", "Loading...": "#f472b6",
            "Listening": "#ff1e7a", "Understanding": "#ff4da6", "Thinking": "#e11d48",
            "Planning": "#be185d", "Executing": "#ff2e88", "Completed": "#fb7185",
        },
        "accent": "#ff4da6", "accent2": "#fb7185", "halo": "#f472b6",
        "ring1": (244, 114, 182, 175), "ring2": (251, 182, 206, 120),
        "core_inner": "#12030c", "core_mid": "#2a061b", "core_rim": "#ff7ab8", "core_border": "#ff4da6",
        "bar_even": "#ff1e7a", "bar_odd": "#f472b6",
        "bg_main": "#0b0208", "bg_panel": "#160410", "bg_btn": "#2b071d",
        "btn_primary": "#db2777", "btn_stop": "#be123c", "border": "#831843", "text": "#fce7f3",
        "pill_bg": "rgba(18, 4, 13, 220)",
        "cloud_bg1": (24, 5, 16), "cloud_bg2": (11, 2, 8),
        "cloud_halo": (244, 114, 182), "cloud_rim": (255, 30, 122), "cloud_inner": (244, 114, 182),
        "smoke_outer": (157, 23, 77), "smoke_inner": (244, 114, 182),
        "scroll_bg": "rgba(20, 4, 14, 140)", "scroll_handle": "rgba(255, 77, 166, 190)",
    },
    {
        "name": "Deep Crimson (#990000)",
        "status_colors": {
            "Idle": "#660000", "Standby": "#990000", "Loading...": "#cc2929",
            "Listening": "#e60000", "Understanding": "#ff3333", "Thinking": "#990000",
            "Planning": "#800000", "Executing": "#cc0000", "Completed": "#ff4d4d",
        },
        "accent": "#ff3333", "accent2": "#ff6666", "halo": "#cc2929",
        "ring1": (204, 41, 41, 175), "ring2": (255, 102, 102, 120),
        "core_inner": "#120202", "core_mid": "#2b0404", "core_rim": "#ff4d4d", "core_border": "#990000",
        "bar_even": "#e60000", "bar_odd": "#990000",
        "bg_main": "#0a0202", "bg_panel": "#140303", "bg_btn": "#260505",
        "btn_primary": "#990000", "btn_stop": "#800000", "border": "#990000", "text": "#fde8e8",
        "pill_bg": "rgba(16, 3, 3, 220)",
        "cloud_bg1": (22, 4, 4), "cloud_bg2": (10, 2, 2),
        "cloud_halo": (220, 38, 38), "cloud_rim": (153, 0, 0), "cloud_inner": (220, 38, 38),
        "smoke_outer": (153, 0, 0), "smoke_inner": (220, 38, 38),
        "scroll_bg": "rgba(18, 3, 3, 140)", "scroll_handle": "rgba(153, 0, 0, 210)",
    },
    {
        "name": "Midnight Navy & Burgundy",
        "status_colors": {
            "Idle": "#1e3a8a", "Standby": "#881337", "Loading...": "#3b82f6",
            "Listening": "#e11d48", "Understanding": "#60a5fa", "Thinking": "#9f1239",
            "Planning": "#2563eb", "Executing": "#be123c", "Completed": "#fb7185",
        },
        "accent": "#fb7185", "accent2": "#60a5fa", "halo": "#2563eb",
        "ring1": (59, 130, 246, 180), "ring2": (225, 29, 72, 145),
        "core_inner": "#060d24", "core_mid": "#3d0818", "core_rim": "#e11d48", "core_border": "#3b82f6",
        "bar_even": "#3b82f6", "bar_odd": "#be123c",
        "bg_main": "#060b1a", "bg_panel": "#0a1229", "bg_btn": "#13224d",
        "btn_primary": "#881337", "btn_stop": "#6b0f2b", "border": "#881337", "text": "#eef2ff",
        "pill_bg": "rgba(8, 15, 38, 220)",
        "cloud_bg1": (10, 20, 48), "cloud_bg2": (45, 7, 22),
        "cloud_halo": (59, 130, 246), "cloud_rim": (190, 18, 60), "cloud_inner": (96, 165, 250),
        "smoke_outer": (30, 58, 138), "smoke_inner": (190, 18, 60),
        "scroll_bg": "rgba(8, 15, 38, 145)", "scroll_handle": "rgba(159, 18, 57, 205)",
    },
    {
        "name": "Maroon, Crimson & Gold",
        "status_colors": {
            "Idle": "#670c0c", "Standby": "#b47a0f", "Loading...": "#f3c403",
            "Listening": "#f3c403", "Understanding": "#a40504", "Thinking": "#a40504",
            "Planning": "#b47a0f", "Executing": "#f3c403", "Completed": "#f3c403",
        },
        "accent": "#f3c403", "accent2": "#b47a0f", "halo": "#f3c403",
        "ring1": (243, 196, 3, 185), "ring2": (180, 122, 15, 145),
        "core_inner": "#1a0302", "core_mid": "#490a08", "core_rim": "#f3c403", "core_border": "#b47a0f",
        "bar_even": "#f3c403", "bar_odd": "#a40504",
        "bg_main": "#140302", "bg_panel": "#260504", "bg_btn": "#490a08",
        "btn_primary": "#a40504", "btn_stop": "#670c0c", "border": "#b47a0f", "text": "#fef3c7",
        "pill_bg": "rgba(38, 5, 4, 220)",
        "cloud_bg1": (73, 10, 8), "cloud_bg2": (36, 5, 4),
        "cloud_halo": (243, 196, 3), "cloud_rim": (164, 5, 4), "cloud_inner": (243, 196, 3),
        "smoke_outer": (103, 12, 12), "smoke_inner": (180, 122, 15),
        "scroll_bg": "rgba(38, 5, 4, 150)", "scroll_handle": "rgba(180, 122, 15, 205)",
    },
    {
        "name": "Wine & Plum",
        "status_colors": {
            "Idle": "#4c1d95", "Standby": "#701a75", "Loading...": "#a855f7",
            "Listening": "#be185d", "Understanding": "#c084fc", "Thinking": "#881337",
            "Planning": "#6b21a8", "Executing": "#9d174d", "Completed": "#e879f9",
        },
        "accent": "#e879f9", "accent2": "#f472b6", "halo": "#9333ea",
        "ring1": (168, 85, 247, 175), "ring2": (190, 24, 93, 145),
        "core_inner": "#170924", "core_mid": "#4a0e1f", "core_rim": "#d946ef", "core_border": "#9333ea",
        "bar_even": "#a855f7", "bar_odd": "#be185d",
        "bg_main": "#12061c", "bg_panel": "#1f0b2e", "bg_btn": "#3b103f",
        "btn_primary": "#881337", "btn_stop": "#581c87", "border": "#701a75", "text": "#fae8ff",
        "pill_bg": "rgba(25, 8, 38, 220)",
        "cloud_bg1": (38, 14, 56), "cloud_bg2": (64, 12, 28),
        "cloud_halo": (168, 85, 247), "cloud_rim": (190, 24, 93), "cloud_inner": (192, 132, 252),
        "smoke_outer": (88, 28, 135), "smoke_inner": (157, 23, 77),
        "scroll_bg": "rgba(25, 8, 38, 145)", "scroll_handle": "rgba(168, 85, 247, 190)",
    },
    {
        "name": "Imperial Red",
        "status_colors": {
            "Idle": "#7f1d1d", "Standby": "#991b1b", "Loading...": "#ef4444",
            "Listening": "#dc2626", "Understanding": "#f87171", "Thinking": "#b91c1c",
            "Planning": "#991b1b", "Executing": "#ef4444", "Completed": "#fca5a5",
        },
        "accent": "#f87171", "accent2": "#fca5a5", "halo": "#dc2626",
        "ring1": (239, 68, 68, 180), "ring2": (252, 165, 165, 125),
        "core_inner": "#1c0506", "core_mid": "#5c0d12", "core_rim": "#f87171", "core_border": "#dc2626",
        "bar_even": "#ef4444", "bar_odd": "#b91c1c",
        "bg_main": "#140405", "bg_panel": "#240709", "bg_btn": "#450a0d",
        "btn_primary": "#b91c1c", "btn_stop": "#7f1d1d", "border": "#b91c1c", "text": "#fee2e2",
        "pill_bg": "rgba(32, 6, 8, 220)",
        "cloud_bg1": (52, 10, 14), "cloud_bg2": (24, 4, 6),
        "cloud_halo": (239, 68, 68), "cloud_rim": (185, 28, 28), "cloud_inner": (248, 113, 113),
        "smoke_outer": (153, 27, 27), "smoke_inner": (239, 68, 68),
        "scroll_bg": "rgba(32, 6, 8, 145)", "scroll_handle": "rgba(220, 38, 38, 195)",
    },
    {
        "name": "Emerald Green",
        "status_colors": {
            "Idle": "#064e3b", "Standby": "#047857", "Loading...": "#34d399",
            "Listening": "#10b981", "Understanding": "#6ee7b7", "Thinking": "#059669",
            "Planning": "#047857", "Executing": "#10b981", "Completed": "#a7f3d0",
        },
        "accent": "#34d399", "accent2": "#6ee7b7", "halo": "#10b981",
        "ring1": (16, 185, 129, 180), "ring2": (110, 231, 183, 125),
        "core_inner": "#021811", "core_mid": "#064e3b", "core_rim": "#6ee7b7", "core_border": "#10b981",
        "bar_even": "#10b981", "bar_odd": "#34d399",
        "bg_main": "#02120c", "bg_panel": "#042117", "bg_btn": "#06402c",
        "btn_primary": "#059669", "btn_stop": "#065f46", "border": "#047857", "text": "#d1fae5",
        "pill_bg": "rgba(4, 28, 20, 220)",
        "cloud_bg1": (6, 48, 34), "cloud_bg2": (2, 20, 14),
        "cloud_halo": (16, 185, 129), "cloud_rim": (5, 150, 105), "cloud_inner": (52, 211, 153),
        "smoke_outer": (4, 120, 87), "smoke_inner": (52, 211, 153),
        "scroll_bg": "rgba(4, 28, 20, 145)", "scroll_handle": "rgba(16, 185, 129, 195)",
    },
    {
        "name": "Royal Purple",
        "status_colors": {
            "Idle": "#4c1d95", "Standby": "#6d28d9", "Loading...": "#a78bfa",
            "Listening": "#8b5cf6", "Understanding": "#c4b5fd", "Thinking": "#7c3aed",
            "Planning": "#5b21b6", "Executing": "#9333ea", "Completed": "#ddd6fe",
        },
        "accent": "#a78bfa", "accent2": "#c4b5fd", "halo": "#8b5cf6",
        "ring1": (139, 92, 246, 180), "ring2": (196, 181, 253, 125),
        "core_inner": "#110524", "core_mid": "#3b0e6e", "core_rim": "#c4b5fd", "core_border": "#8b5cf6",
        "bar_even": "#8b5cf6", "bar_odd": "#a78bfa",
        "bg_main": "#0c041a", "bg_panel": "#17082e", "bg_btn": "#2e1065",
        "btn_primary": "#7c3aed", "btn_stop": "#5b21b6", "border": "#6d28d9", "text": "#ede9fe",
        "pill_bg": "rgba(19, 7, 38, 220)",
        "cloud_bg1": (34, 12, 66), "cloud_bg2": (15, 5, 30),
        "cloud_halo": (139, 92, 246), "cloud_rim": (124, 58, 237), "cloud_inner": (167, 139, 250),
        "smoke_outer": (91, 33, 182), "smoke_inner": (167, 139, 250),
        "scroll_bg": "rgba(19, 7, 38, 145)", "scroll_handle": "rgba(139, 92, 246, 195)",
    },
    {
        "name": "Champagne Gold",
        "status_colors": {
            "Idle": "#856d3b", "Standby": "#b09352", "Loading...": "#e6cf98",
            "Listening": "#d6b87c", "Understanding": "#f3e5ab", "Thinking": "#c5a869",
            "Planning": "#9e8247", "Executing": "#e0c588", "Completed": "#fef0c7",
        },
        "accent": "#f3e5ab", "accent2": "#d6b87c", "halo": "#d6b87c",
        "ring1": (214, 184, 124, 180), "ring2": (243, 229, 171, 130),
        "core_inner": "#171208", "core_mid": "#3d2f14", "core_rim": "#f3e5ab", "core_border": "#d6b87c",
        "bar_even": "#d6b87c", "bar_odd": "#f3e5ab",
        "bg_main": "#120e06", "bg_panel": "#21190b", "bg_btn": "#3b2d14",
        "btn_primary": "#b09352", "btn_stop": "#856d3b", "border": "#b09352", "text": "#fef9e7",
        "pill_bg": "rgba(28, 22, 10, 220)",
        "cloud_bg1": (48, 37, 17), "cloud_bg2": (22, 17, 8),
        "cloud_halo": (214, 184, 124), "cloud_rim": (197, 168, 105), "cloud_inner": (243, 229, 171),
        "smoke_outer": (133, 109, 59), "smoke_inner": (214, 184, 124),
        "scroll_bg": "rgba(28, 22, 10, 145)", "scroll_handle": "rgba(214, 184, 124, 195)",
    },
]


class AIOrbWidget(QWidget):
    """Animated glowing AI orb + audio waveform supporting live theme rotation."""

    def __init__(self, compact: bool = False, parent=None):
        super().__init__(parent)
        self.compact = compact
        if compact:
            self.setFixedSize(110, 110)
        else:
            self.setMinimumSize(260, 240)

        self.phase = 0.0
        self.audio_level = 0.05
        self.status = "Idle"
        self.theme = THEMES[0]

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._animate)
        self.timer.start(30)

    def set_theme(self, theme: dict) -> None:
        self.theme = theme
        self.update()

    def set_status(self, status: str) -> None:
        self.status = status
        self.update()

    def set_audio_level(self, level: float) -> None:
        self.audio_level = max(0.05, min(float(level), 1.0))

    def _animate(self) -> None:
        speed = 0.08 if self.status in ("Idle", "Standby") else 0.16
        self.phase += speed
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        w, h = self.width(), self.height()
        t = self.theme
        accent = QColor(t["status_colors"].get(self.status, t["accent"]))
        halo_base = QColor(t["halo"])

        if self.compact:
            cx, cy = w / 2, h / 2 - 4
            pulse = math.sin(self.phase) * 2.5 + (self.audio_level * 6)
            base_r = 22 + pulse
        else:
            cx, cy = w / 2, h / 2 - 15
            pulse = math.sin(self.phase) * 6 + (self.audio_level * 18)
            base_r = 52 + pulse

        halo = QRadialGradient(cx, cy, base_r * 1.9)
        halo_color = QColor(halo_base)
        halo_color.setAlpha(90)
        halo.setColorAt(0.0, halo_color)
        halo.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setBrush(halo)
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(int(cx - base_r * 1.9), int(cy - base_r * 1.9), int(base_r * 3.8), int(base_r * 3.8))

        painter.setPen(QPen(QColor(*t["ring1"]), 1.8 if self.compact else 2.0))
        painter.setBrush(Qt.NoBrush)
        r1 = base_r + (7 if self.compact else 14)
        start_angle1 = int((self.phase * 40) % 360) * 16
        painter.drawArc(int(cx - r1), int(cy - r1), int(r1 * 2), int(r1 * 2), start_angle1, 210 * 16)

        r2 = base_r + (12 if self.compact else 24)
        painter.setPen(QPen(QColor(*t["ring2"]), 1.3))
        start_angle2 = int((-self.phase * 30) % 360) * 16
        painter.drawArc(int(cx - r2), int(cy - r2), int(r2 * 2), int(r2 * 2), start_angle2, 160 * 16)

        core = QRadialGradient(cx - 5, cy - 5, base_r)
        core.setColorAt(0.0, QColor(t["core_inner"]))
        core.setColorAt(0.55, QColor(t["core_mid"]))
        core.setColorAt(0.85, accent)
        core.setColorAt(1.0, QColor(t["core_rim"]))
        painter.setBrush(core)
        painter.setPen(QPen(QColor(t["core_border"]), 1.2))
        painter.drawEllipse(int(cx - base_r), int(cy - base_r), int(base_r * 2), int(base_r * 2))

        if not self.compact:
            num_bars = 21
            bar_w = 4
            spacing = 8
            start_x = cx - (num_bars * spacing) / 2
            base_y = h - 22
            for i in range(num_bars):
                dist = abs(i - num_bars // 2) / (num_bars / 2)
                wave = abs(math.sin(self.phase * 1.6 + i * 0.45))
                amp = (1.0 - dist * 0.6) * (6 + self.audio_level * 26 * wave)
                if self.status in ("Idle", "Standby"):
                    amp = 4 + wave * 4
                bar_color = QColor(t["bar_even"] if i % 2 == 0 else t["bar_odd"])
                bar_color.setAlpha(205)
                painter.setBrush(bar_color)
                painter.setPen(Qt.NoPen)
                painter.drawRoundedRect(int(start_x + i * spacing), int(base_y - amp), bar_w, int(amp), 2, 2)


class FloatingOrbWindow(QWidget):
    """24/7 always-on-top compact floating AI orb docked at the bottom-right of the screen."""

    toggle_full_window = Signal()
    quit_requested = Signal()

    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(130, 138)
        self._drag_pos: QPoint | None = None
        self._moved = False
        self.theme = THEMES[0]
        self._current_status = "Idle"

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(0)
        layout.setAlignment(Qt.AlignCenter)

        self.orb = AIOrbWidget(compact=True)
        self.status_pill = QLabel("MANTIS")
        self.status_pill.setAlignment(Qt.AlignCenter)
        self.status_pill.setFont(QFont("Segoe UI", 8, QFont.Bold))

        layout.addWidget(self.orb, alignment=Qt.AlignCenter)
        layout.addWidget(self.status_pill, alignment=Qt.AlignCenter)

        self.set_theme(self.theme)
        self._dock_bottom_right()

    def _dock_bottom_right(self) -> None:
        screen = QApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            x = geo.right() - self.width() - 18
            y = geo.bottom() - self.height() - 14
            self.move(x, y)

    def set_theme(self, theme: dict) -> None:
        self.theme = theme
        self.orb.set_theme(theme)
        self.set_status(self._current_status)

    def set_status(self, status: str) -> None:
        self._current_status = status
        self.orb.set_status(status)
        t = self.theme
        color = t["status_colors"].get(status, t["accent"])
        self.status_pill.setText(status.upper() if status != "Idle" else "MANTIS")
        self.status_pill.setStyleSheet(
            f"background-color: {t['pill_bg']}; color: {color}; "
            f"border: 1px solid {t['border']}; border-radius: 8px; padding: 2px 8px;"
        )

    def set_audio_level(self, level: float) -> None:
        self.orb.set_audio_level(level)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self._moved = False
        elif event.button() == Qt.RightButton:
            menu = QMenu(self)
            menu.setStyleSheet(f"background-color: {self.theme['bg_panel']}; color: {self.theme['text']};")
            open_act = QAction("Open / Hide Console", self)
            quit_act = QAction("Quit MANTIS", self)
            open_act.triggered.connect(self.toggle_full_window.emit)
            quit_act.triggered.connect(self.quit_requested.emit)
            menu.addAction(open_act)
            menu.addAction(quit_act)
            menu.exec(event.globalPosition().toPoint())

    def mouseMoveEvent(self, event) -> None:
        if self._drag_pos is not None and event.buttons() & Qt.LeftButton:
            self._moved = True
            self.move(event.globalPosition().toPoint() - self._drag_pos)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and not self._moved:
            self.toggle_full_window.emit()
        self._drag_pos = None


class SettingsDialog(QDialog):
    """Settings modal for choosing model, speech model, wake phrase, and color theme."""

    def __init__(
        self,
        current_model: str = "qwen2.5:3b",
        current_stt: str = "base",
        current_wake: str = "Hi bro",
        current_theme: str = "Electric Blue",
        auto_rotate: bool = True,
        theme: dict | None = None,
        parent=None,
    ):
        super().__init__(parent)
        t = theme or THEMES[0]
        self.setWindowTitle("MANTIS Settings")
        self.setFixedSize(360, 250)
        self.setStyleSheet(f"background-color: {t['bg_panel']}; color: {t['text']};")

        layout = QFormLayout(self)

        self.llm_combo = QComboBox()
        self.llm_combo.addItems(["qwen2.5:3b", "llama3.2:3b"])
        self.llm_combo.setCurrentText(current_model)

        self.stt_combo = QComboBox()
        self.stt_combo.addItems(["base", "base.en", "small"])
        self.stt_combo.setCurrentText(current_stt)

        self.wake_input = QLineEdit(current_wake)

        self.theme_combo = QComboBox()
        self.theme_combo.addItems([th["name"] for th in THEMES])
        self.theme_combo.setCurrentText(current_theme)

        self.auto_rotate_chk = QCheckBox("Shuffle themes every 2 min")
        self.auto_rotate_chk.setChecked(auto_rotate)

        save_btn = QPushButton("Save")
        save_btn.setStyleSheet(f"background-color: {t['btn_primary']}; color: white; padding: 6px; border-radius: 6px;")
        save_btn.clicked.connect(self.accept)

        layout.addRow("AI Brain Model:", self.llm_combo)
        layout.addRow("Speech Model:", self.stt_combo)
        layout.addRow("Wake Word:", self.wake_input)
        layout.addRow("Color Theme:", self.theme_combo)
        layout.addRow("", self.auto_rotate_chk)
        layout.addRow(save_btn)


class MantisWindow(QMainWindow):
    """Full desktop HUD for MANTIS with live theme rotation & wired settings."""

    start_requested = Signal()
    stop_requested = Signal()
    text_submitted = Signal(str)
    settings_updated = Signal(dict)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("MANTIS — Personal AI Assistant")
        self.resize(860, 620)
        self.is_running = False
        self.llm_model = "qwen2.5:3b"
        self.stt_model = "base"
        self.wake_word = "Hi bro"
        self.auto_rotate = True
        self.theme = THEMES[0]
        self._current_status = "Idle"

        self._build_ui()
        self.set_theme(self.theme)

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(20, 16, 20, 16)
        main_layout.setSpacing(12)

        header = QHBoxLayout()
        self.title_label = QLabel("MANTIS // DESKTOP AI AGENT")
        self.title_label.setFont(QFont("Segoe UI", 14, QFont.Bold))

        self.mic_badge = QLabel("● MIC: OFF")

        self.settings_btn = QPushButton("Settings")
        self.settings_btn.clicked.connect(self._open_settings)

        header.addWidget(self.title_label)
        header.addStretch()
        header.addWidget(self.mic_badge)
        header.addSpacing(12)
        header.addWidget(self.settings_btn)
        main_layout.addLayout(header)

        self.orb = AIOrbWidget(compact=False)
        main_layout.addWidget(self.orb, stretch=2)

        self.status_label = QLabel("Status: Idle")
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setFont(QFont("Segoe UI", 11, QFont.Bold))
        main_layout.addWidget(self.status_label)

        self.chat_log = QTextEdit()
        self.chat_log.setReadOnly(True)
        main_layout.addWidget(self.chat_log, stretch=2)

        controls = QHBoxLayout()
        self.text_input = QLineEdit()
        self.text_input.setPlaceholderText("Type a command or speak using the microphone...")
        self.text_input.returnPressed.connect(self._on_send_text)

        self.send_btn = QPushButton("Send")
        self.send_btn.clicked.connect(self._on_send_text)

        self.toggle_btn = QPushButton("Start Listening")
        self.toggle_btn.clicked.connect(self._on_toggle)

        controls.addWidget(self.text_input, stretch=1)
        controls.addWidget(self.send_btn)
        controls.addWidget(self.toggle_btn)
        main_layout.addLayout(controls)

    def set_theme(self, theme: dict) -> None:
        self.theme = theme
        t = theme
        self.orb.set_theme(t)
        self.setStyleSheet(
            f"""
            QMainWindow {{ background-color: {t['bg_main']}; }}
            QLabel {{ color: {t['text']}; }}
            QTextEdit {{
                background-color: {t['bg_panel']};
                color: {t['text']};
                border: 1px solid {t['border']};
                border-radius: 10px;
                padding: 10px;
                font-size: 13px;
            }}
            QLineEdit {{
                background-color: {t['bg_panel']};
                color: {t['text']};
                border: 1px solid {t['border']};
                border-radius: 8px;
                padding: 8px 12px;
                font-size: 13px;
            }}
            """
        )
        self.title_label.setStyleSheet(f"color: {t['accent']}; letter-spacing: 2px;")
        self.settings_btn.setStyleSheet(
            f"background-color: {t['bg_btn']}; color: {t['text']}; padding: 6px 14px; border-radius: 6px; border: 1px solid {t['border']};"
        )
        self.send_btn.setStyleSheet(
            f"background-color: {t['bg_btn']}; color: {t['accent']}; padding: 8px 16px; border-radius: 8px; font-weight: bold;"
        )
        self.set_listening_ui(self.is_running)
        self.set_status(self._current_status)

    def closeEvent(self, event) -> None:
        event.ignore()
        self.hide()

    def _open_settings(self) -> None:
        dlg = SettingsDialog(
            self.llm_model,
            self.stt_model,
            self.wake_word,
            self.theme["name"],
            self.auto_rotate,
            self.theme,
            self,
        )
        if dlg.exec():
            self.llm_model = dlg.llm_combo.currentText()
            self.stt_model = dlg.stt_combo.currentText()
            self.wake_word = dlg.wake_input.text().strip() or "Hi bro"
            self.auto_rotate = dlg.auto_rotate_chk.isChecked()
            payload = {
                "llm_model": self.llm_model,
                "stt_model": self.stt_model,
                "wake_word": self.wake_word,
                "theme": dlg.theme_combo.currentText(),
                "auto_rotate": self.auto_rotate,
            }
            self.settings_updated.emit(payload)
            self.append_message(
                "SYSTEM",
                f"Settings saved (AI: {self.llm_model}, Speech: {self.stt_model}, Wake: '{self.wake_word}', Theme: {payload['theme']}).",
            )

    def set_listening_ui(self, active: bool) -> None:
        self.is_running = active
        t = self.theme
        if active:
            self.toggle_btn.setText("Stop Listening")
            self.toggle_btn.setStyleSheet(
                f"background-color: {t['btn_stop']}; color: white; padding: 8px 20px; border-radius: 8px; font-weight: bold;"
            )
            self.mic_badge.setText("● MIC: ON")
            self.mic_badge.setStyleSheet(f"color: {t['status_colors']['Listening']}; font-weight: bold;")
        else:
            self.toggle_btn.setText("Start Listening")
            self.toggle_btn.setStyleSheet(
                f"background-color: {t['btn_primary']}; color: white; padding: 8px 20px; border-radius: 8px; font-weight: bold;"
            )
            self.mic_badge.setText("● MIC: OFF")
            self.mic_badge.setStyleSheet(f"color: {t['status_colors']['Idle']}; font-weight: bold;")
            self.set_status("Idle")

    def _on_toggle(self) -> None:
        if not self.is_running:
            self.set_listening_ui(True)
            self.start_requested.emit()
        else:
            self.set_listening_ui(False)
            self.stop_requested.emit()

    def _on_send_text(self) -> None:
        text = self.text_input.text().strip()
        if text:
            self.text_input.clear()
            self.append_message("YOU", text)
            self.text_submitted.emit(text)

    def set_status(self, status: str) -> None:
        self._current_status = status
        color = self.theme["status_colors"].get(status, self.theme["accent"])
        self.status_label.setText(f"Status: {status}")
        self.status_label.setStyleSheet(f"color: {color};")
        self.orb.set_status(status)

    def append_message(self, sender: str, text: str) -> None:
        t = self.theme
        color = t["accent"] if sender == "MANTIS" else (t["accent2"] if sender == "SYSTEM" else t["text"])
        self.chat_log.append(f'<b style="color:{color};">{sender}:</b> {text}')


if __name__ == "__main__":
    app = QApplication(sys.argv)
    orb = FloatingOrbWindow()
    orb.set_status("Listening")
    orb.show()
    sys.exit(app.exec())