from PySide6.QtCore import QEasingCurve, QPoint, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QGuiApplication, QPainter, QRegion
from PySide6.QtWidgets import QApplication, QPushButton, QWidget

from .sprites import STATE_SPRITES


def clamp_position(point, size, area):
    return QPoint(
        max(area.left(), min(point.x(), area.right() - size.width() + 1)),
        max(area.top(), min(point.y(), area.bottom() - size.height() + 1)),
    )


class Pet(QWidget):
    selected = Signal()
    position_saved = Signal(QPoint)
    import_requested = Signal()

    def __init__(self):
        super().__init__()
        self.animated = True
        self.bubble_seconds = 12
        self.frames = {}
        self.sequences = {}
        self.sequence = ()
        self.frame_index = 0
        self.speaking = False
        self.frame_timer = QTimer(self, singleShot=True)
        self.frame_timer.timeout.connect(self.advance_frame)
        self.state = "IDLE"
        self.current = None
        self.previous = None
        self.progress = 1.0
        self.press = None
        self.dragging = False
        self.set_topmost(True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAccessibleName("Seven 707")
        self.setWindowTitle("Seven 707 Desktop AI")
        self.loader = QPushButton("Cargar imágenes de Seven", self)
        self.loader.clicked.connect(self.import_requested.emit)
        self.transition = QVariantAnimation(self)
        self.transition.setDuration(200)
        self.transition.setStartValue(0.0)
        self.transition.setEndValue(1.0)
        self.transition.setEasingCurve(QEasingCurve.Type.InOutQuad)
        self.transition.valueChanged.connect(self.animate)
        self.transition.finished.connect(self.finish_transition)

    def set_topmost(self, enabled):
        flags = Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
        if enabled:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        visible = self.isVisible()
        position = self.pos()
        self.setWindowFlags(flags)
        self.move(position)
        if visible:
            self.show()

    def active_screen(self):
        return QGuiApplication.screenAt(self.frameGeometry().center()) or self.screen()

    def keep_on_screen(self, screen=None):
        self.move(clamp_position(self.pos(), self.size(), (screen or self.active_screen()).availableGeometry()))

    def set_frames(self, frames, sequences=None):
        self.frames = frames
        self.sequences = sequences or {}
        self.transition.stop()
        self.current = None
        self.previous = None
        self.set_state(self.state)

    def set_state(self, state):
        key = state if state in self.frames else STATE_SPRITES.get(state, state)
        frame = self.frames.get(key) or self.frames.get("IDLE") or next(iter(self.frames.values()), None)
        self.state = state
        self.sequence = self.sequences.get(key, ())
        self.frame_timer.stop()
        self.frame_index = 0
        self.loader.setVisible(frame is None)
        if frame is not self.current:
            self.transition.stop()
            old = self.current
            self.current = frame
            if self.animated and old is not None and frame is not None:
                self.previous = old
                self.animate(0.0)
                self.refresh_mask()
                self.transition.start()
            else:
                self.finish_transition()
        if self.animated and self.isVisible() and len(self.sequence) > 1:
            self.frame_timer.start(5500 if state == "IDLE" else 260)

    def advance_frame(self):
        if not self.animated or not self.isVisible() or len(self.sequence) < 2:
            return
        self.frame_index = (self.frame_index + 1) % len(self.sequence)
        self.current = self.sequence[self.frame_index]
        self.refresh_mask()
        self.update()
        if self.frame_index or (self.state == "SPEAKING" and self.speaking):
            self.frame_timer.start(110 if self.state == "IDLE" else 145)
        elif self.state == "IDLE":
            self.frame_timer.start(5500)

    def showEvent(self, event):
        super().showEvent(event)
        if self.animated and self.state == "IDLE" and len(self.sequence) > 1:
            self.frame_timer.start(5500)

    def hideEvent(self, event):
        self.frame_timer.stop()
        super().hideEvent(event)

    def animate(self, value):
        self.progress = value
        self.update()

    def finish_transition(self):
        self.previous = None
        self.animate(1.0)
        self.refresh_mask()

    def refresh_mask(self):
        if self.current is None:
            self.clearMask()
            return
        region = QRegion()
        for frame in (self.previous, self.current):
            if frame is not None:
                scaled = frame.scaled(self.size(), Qt.AspectRatioMode.IgnoreAspectRatio,
                                      Qt.TransformationMode.SmoothTransformation)
                region |= QRegion(scaled.mask())
        if region.isEmpty():
            self.clearMask()
        else:
            self.setMask(region)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if self.previous is not None:
            painter.setOpacity(1 - self.progress)
            painter.drawPixmap(self.rect(), self.previous)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
        if self.current is not None:
            painter.setOpacity(self.progress)
            painter.drawPixmap(self.rect(), self.current)

    def resizeEvent(self, event):
        width = min(self.width() - 16, 208)
        self.loader.setGeometry((self.width() - width) // 2, (self.height() - 40) // 2, width, 40)
        self.refresh_mask()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.press = event.globalPosition().toPoint()
            self.drag_offset = self.press - self.pos()
            self.dragging = False
            event.accept()

    def mouseMoveEvent(self, event):
        if self.press is not None and event.buttons() & Qt.MouseButton.LeftButton:
            point = event.globalPosition().toPoint()
            if self.dragging or (point - self.press).manhattanLength() >= QApplication.startDragDistance():
                self.dragging = True
                self.move(point - self.drag_offset)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.press is not None:
            if self.dragging:
                self.keep_on_screen(QGuiApplication.screenAt(event.globalPosition().toPoint()))
                self.position_saved.emit(self.pos())
            else:
                self.selected.emit()
            self.press = None
