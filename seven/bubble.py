from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, Qt, QTimer
from PySide6.QtWidgets import QApplication, QDialog, QHBoxLayout, QPushButton, QTextEdit, QVBoxLayout, QWidget


class Bubble(QWidget):
    def __init__(self, pet):
        super().__init__(pet, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint)
        self.pet = pet
        self.setObjectName("bubble")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.text = QTextEdit(readOnly=True)
        self.text.setAccessibleName("Mensaje de Seven")
        self.text.setFrameShape(QTextEdit.Shape.NoFrame)
        buttons = QHBoxLayout()
        for label, callback in (
            ("Copiar", self.copy), ("Ampliar", self.expand), ("Cerrar", self.dismiss)
        ):
            button = QPushButton(label)
            button.clicked.connect(callback)
            buttons.addWidget(button)
        panel = QWidget(objectName="bubblePanel")
        layout = QVBoxLayout(panel)
        layout.addWidget(self.text)
        layout.addLayout(buttons)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(panel)
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(self.dismiss)
        self.fade = QPropertyAnimation(self, b"windowOpacity", self)
        self.fade.setDuration(180)
        self.fade.setEasingCurve(QEasingCurve.Type.InOutQuad)
        self.fade.finished.connect(self.finish_fade)

    def present(self, message, timeout_ms):
        self.fade.stop()
        self.text.setPlainText(message)
        self.reposition()
        self.setWindowOpacity(0 if self.pet.animated else 1)
        self.show()
        if self.pet.animated:
            self.fade.setEndValue(1.0)
            self.fade.start()
        self.timer.stop()
        if timeout_ms:
            self.timer.start(timeout_ms)

    def reposition(self):
        screen = self.pet.active_screen().availableGeometry()
        self.resize(min(320, screen.width()), min(155, screen.height()))
        pet = self.pet.frameGeometry()
        gap = 8
        x = pet.center().x() - self.width() // 2
        y = pet.top() - self.height() - gap
        if y < screen.top():
            y = pet.bottom() + gap
        if y + self.height() - 1 > screen.bottom():
            y = pet.center().y() - self.height() // 2
            x = pet.right() + gap
            if x + self.width() - 1 > screen.right():
                x = pet.left() - self.width() - gap
        self.move(QPoint(
            max(screen.left(), min(x, screen.right() - self.width() + 1)),
            max(screen.top(), min(y, screen.bottom() - self.height() + 1)),
        ))

    def dismiss(self, immediate=False):
        self.timer.stop()
        self.fade.stop()
        if self.pet.animated and self.isVisible() and not immediate:
            self.fade.setEndValue(0.0)
            self.fade.start()
        else:
            self.hide()

    def finish_fade(self):
        if self.windowOpacity() <= 0:
            self.hide()

    def copy(self):
        QApplication.clipboard().setText(self.text.toPlainText())

    def expand(self):
        self.timer.stop()
        dialog = QDialog(self)
        dialog.setWindowTitle("Mensaje de Seven")
        layout = QVBoxLayout(dialog)
        text = QTextEdit(readOnly=True)
        text.setPlainText(self.text.toPlainText())
        layout.addWidget(text)
        dialog.resize(540, 360)
        dialog.exec()
        if self.isVisible():
            self.timer.start(self.pet.bubble_seconds * 1000)
