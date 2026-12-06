import math
import random

from PySide6.QtCore import QPointF, QRect, QRectF, QTimer, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QApplication, QLabel, QScrollArea, QVBoxLayout, QWidget

from ui import THEMES


class ThoughtCloudPopup(QWidget):
    """HUD thought cloud that emerges from curling smoke and supports live theme rotation."""

    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)

        self._base_x = 0
        self._base_y = 0
        self._phase = 0.0
        self._emerge = 0.0
        self._ribbons: list[dict] = []
        self._wisps: list[dict] = []
        self.theme = THEMES[0]

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self._close_cloud)

        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(25)
        self._anim_timer.timeout.connect(self._animate_step)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 20, 22, 52)
        layout.setSpacing(6)

        self.title_label = QLabel("MANTIS")
        self.title_label.setFont(QFont("Segoe UI", 9, QFont.Bold))

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)

        self.body_label = QLabel("")
        self.body_label.setFont(QFont("Segoe UI", 10))
        self.body_label.setWordWrap(True)
        self.body_label.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.scroll.setWidget(self.body_label)

        layout.addWidget(self.title_label)
        layout.addWidget(self.scroll)

        self.set_theme(self.theme)

    def set_theme(self, theme: dict) -> None:
        self.theme = theme
        t = theme
        self.title_label.setStyleSheet(f"color: {t['accent']}; letter-spacing: 2px; background: transparent;")
        self.scroll.setStyleSheet(
            "QScrollArea { background: transparent; }"
            f"QScrollBar:vertical {{ width: 7px; background: {t['scroll_bg']}; border-radius: 3px; }}"
            f"QScrollBar::handle:vertical {{ background: {t['scroll_handle']}; border-radius: 3px; min-height: 24px; }}"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }"
        )
        self.body_label.setStyleSheet(f"color: {t['text']}; background: transparent; padding-right: 6px;")
        self.update()

    def _spawn_smoke(self) -> None:
        self._ribbons = []
        self._wisps = []
        ox = self.width() - 36.0
        oy = self.height() - 10.0

        for i in range(9):
            self._ribbons.append(
                {
                    "ox": ox + random.uniform(-14, 10),
                    "oy": oy,
                    "spread_x": random.uniform(-self.width() * 0.72, 16.0),
                    "height": random.uniform(self.height() * 0.55, self.height() * 0.92),
                    "freq": random.uniform(1.8, 3.2),
                    "seed": random.uniform(0.0, 6.28),
                    "width": random.uniform(22.0, 42.0),
                    "alpha": random.uniform(42.0, 72.0),
                    "delay": i * 0.03,
                }
            )

        for i in range(28):
            self._wisps.append(
                {
                    "x": ox + random.uniform(-16, 12),
                    "y": oy + random.uniform(-8, 4),
                    "vx": random.uniform(-4.5, 0.8),
                    "vy": random.uniform(-6.2, -1.8),
                    "rx": random.uniform(26, 54),
                    "ry": random.uniform(8, 16),
                    "angle": random.uniform(-48, 25),
                    "v_angle": random.uniform(-1.2, 1.2),
                    "alpha": random.uniform(48, 95),
                    "grow": random.uniform(1.1, 2.0),
                    "delay": i // 5,
                }
            )

    def _animate_step(self) -> None:
        self._phase += 0.10
        if self._emerge < 1.0:
            self._emerge = min(1.0, self._emerge + 0.08)
            t_panel = max(0.0, (self._emerge - 0.12) / 0.88)
            eased = 1.0 - (1.0 - t_panel) ** 3
            offset_y = int((1.0 - eased) * 28)
        else:
            offset_y = int(round(math.sin(self._phase) * 4.0))

        for r in self._ribbons:
            r["alpha"] = max(0.0, r["alpha"] - 1.15)
        self._ribbons = [r for r in self._ribbons if r["alpha"] > 1.5]

        alive_wisps = []
        for w in self._wisps:
            if w["delay"] > 0:
                w["delay"] -= 1
                alive_wisps.append(w)
                continue
            w["x"] += w["vx"] + math.sin(self._phase + w["y"] * 0.03) * 0.8
            w["y"] += w["vy"]
            w["vx"] *= 0.96
            w["vy"] *= 0.96
            w["rx"] += w["grow"]
            w["ry"] += w["grow"] * 0.35
            w["angle"] += w["v_angle"]
            w["alpha"] -= 2.4
            if w["alpha"] > 2.0:
                alive_wisps.append(w)
        self._wisps = alive_wisps

        self.move(self._base_x, self._base_y + offset_y)
        self.update()

    def _close_cloud(self) -> None:
        self._anim_timer.stop()
        self.hide()

    def _draw_smoke_ribbons(self, painter: QPainter) -> None:
        t_col = self.theme
        so = t_col["smoke_outer"]
        si = t_col["smoke_inner"]
        for rb in self._ribbons:
            prog = max(0.0, min(1.0, (self._emerge - rb["delay"]) * 1.8))
            if prog <= 0.02:
                continue

            path = QPainterPath()
            steps = 16
            for s in range(steps + 1):
                t = (s / steps) * prog
                curl = math.sin(t * math.pi * rb["freq"] + self._phase * 1.1 + rb["seed"]) * (24.0 * t + 6.0)
                px = rb["ox"] + rb["spread_x"] * (t ** 1.15) + curl
                py = rb["oy"] - rb["height"] * t
                if s == 0:
                    path.moveTo(px, py)
                else:
                    path.lineTo(px, py)

            a = int(rb["alpha"])
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(*so, int(a * 0.58)), rb["width"] * 1.45, Qt.SolidLine, Qt.RoundCap))
            painter.drawPath(path)
            painter.setPen(QPen(QColor(*si, int(a * 0.78)), rb["width"] * 0.55, Qt.SolidLine, Qt.RoundCap))
            painter.drawPath(path)

    def _draw_wisps(self, painter: QPainter) -> None:
        t_col = self.theme
        so = t_col["smoke_outer"]
        si = t_col["smoke_inner"]
        bg2 = t_col["cloud_bg2"]
        for w in self._wisps:
            if w["delay"] > 0:
                continue
            painter.save()
            painter.translate(w["x"], w["y"])
            painter.rotate(w["angle"])
            painter.scale(1.0, w["ry"] / max(1.0, w["rx"]))

            grad = QRadialGradient(0, 0, w["rx"])
            a = int(w["alpha"])
            grad.setColorAt(0.0, QColor(*si, a))
            grad.setColorAt(0.45, QColor(*so, int(a * 0.58)))
            grad.setColorAt(1.0, QColor(*bg2, 0))
            painter.setPen(Qt.NoPen)
            painter.setBrush(grad)
            painter.drawEllipse(QPointF(0, 0), w["rx"], w["rx"])
            painter.restore()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        t = self.theme
        t_panel = max(0.0, (self._emerge - 0.12) / 0.88)
        eased = 1.0 - (1.0 - t_panel) ** 3
        full_rect = QRectF(8, 8, self.width() - 16, self.height() - 46)

        self._draw_smoke_ribbons(painter)
        self._draw_wisps(painter)

        if eased > 0.02:
            cur_w = max(75.0, full_rect.width() * (0.28 + 0.72 * eased))
            cur_h = max(42.0, full_rect.height() * (0.22 + 0.78 * eased))
            panel = QRectF(
                full_rect.right() - cur_w,
                full_rect.bottom() - cur_h,
                cur_w,
                cur_h,
            )

            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(*t["cloud_halo"], int(55 * eased)), 6.0))
            painter.drawRoundedRect(panel, 24, 24)

            bg_grad = QLinearGradient(panel.topLeft(), panel.bottomRight())
            bg_grad.setColorAt(0.0, QColor(*t["cloud_bg1"], int(242 * eased)))
            bg_grad.setColorAt(1.0, QColor(*t["cloud_bg2"], int(246 * eased)))
            painter.setBrush(bg_grad)
            painter.setPen(QPen(QColor(*t["cloud_rim"], int(230 * eased)), 1.8))
            painter.drawRoundedRect(panel, 24, 24)

            inner = panel.adjusted(5, 5, -5, -5)
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(*t["cloud_inner"], int(95 * eased)), 1.0))
            painter.drawRoundedRect(inner, 20, 20)

            if eased > 0.72:
                div_y = panel.top() + 34
                painter.setPen(QPen(QColor(*t["cloud_inner"], 110), 1.0))
                painter.drawLine(QPointF(panel.left() + 20, div_y), QPointF(panel.right() - 20, div_y))

            painter.setPen(QPen(QColor(*t["cloud_inner"], 220), 1.8))
            painter.setBrush(QColor(*t["cloud_bg1"], 225))
            painter.drawEllipse(QPointF(panel.right() - 44, panel.bottom() + 9), 7.5, 7.5)
            painter.drawEllipse(QPointF(panel.right() - 25, panel.bottom() + 23), 4.5, 4.5)

    def mousePressEvent(self, event):
        if not self.scroll.geometry().contains(event.pos()):
            self._hide_timer.stop()
            self._close_cloud()

    def show_message(self, text: str, orb_rect: QRect | None = None, duration_ms: int | None = None) -> None:
        clean = (text or "").strip()
        if not clean:
            return

        if len(clean) > 260:
            target_w = 480
        elif len(clean) > 120:
            target_w = 390
        else:
            target_w = 320

        self.body_label.setFixedWidth(target_w - 60)
        self.body_label.setText(clean)
        self.body_label.adjustSize()

        content_h = self.body_label.sizeHint().height()
        scroll_h = max(36, min(content_h + 12, 420))
        self.scroll.setFixedSize(target_w - 44, scroll_h)
        self.scroll.verticalScrollBar().setValue(0)

        total_w = target_w
        total_h = scroll_h + 100
        self.setFixedSize(total_w, total_h)

        screen = QApplication.primaryScreen().availableGeometry()
        if orb_rect is not None and orb_rect.isValid():
            x = orb_rect.right() - total_w + 10
            y = orb_rect.top() - total_h - 6
        else:
            x = screen.right() - total_w - 28
            y = screen.bottom() - total_h - 130

        self._base_x = max(screen.left() + 12, min(x, screen.right() - total_w - 12))
        self._base_y = max(screen.top() + 12, min(y, screen.bottom() - total_h - 12))
        self._phase = 0.0
        self._emerge = 0.15
        self._spawn_smoke()

        self.setWindowOpacity(1.0)
        self.move(self._base_x, self._base_y + 24)
        self.show()
        self.raise_()
        self._anim_timer.start()

        if duration_ms is None:
            duration_ms = 16000 if len(clean) > 220 else 9000
        self._hide_timer.start(duration_ms)