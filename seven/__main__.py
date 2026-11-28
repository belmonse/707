import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import sys

from PySide6.QtCore import QObject, QPoint, QSettings, QStandardPaths, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QDialog, QFileDialog, QFormLayout, QLabel, QMenu,
    QMessageBox, QPushButton, QSpinBox, QSystemTrayIcon,
)
from PIL.ImageQt import ImageQt

from . import startup
from .assistant import Assistant
from .bubble import Bubble
from .pet import Pet
from .sprites import EXPRESSIONS, SpriteLibrary


BUNDLED = Path(__file__).resolve().parents[1] / "assets" / "animations"


STYLE = """
QWidget { color: #fff5ed; font-size: 13px; }
QDialog, QMenu, QMessageBox { background: #211d23; }
QMenu::item:selected { background: #703137; }
QWidget#bubblePanel { background: #211d23; border: 1px solid #5d4245; border-radius: 16px; }
QTextEdit, QSpinBox { background: #29242b; selection-background-color: #81333b; }
QPushButton { background: #332930; color: #ffdc79; border: 1px solid #76514b;
              border-radius: 8px; padding: 5px; }
QPushButton:hover { background: #54313b; }
"""


def tray_icon():
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor("#231e25"))
    painter.setPen(QColor("#ed555a"))
    painter.drawRoundedRect(3, 3, 58, 58, 15, 15)
    painter.setPen(QColor("#ffdb71"))
    font = painter.font()
    font.setPixelSize(21)
    font.setBold(True)
    painter.setFont(font)
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "707")
    painter.end()
    return QIcon(pixmap)


class SpriteImport(QThread):
    result = Signal(str)

    def __init__(self, library, state, path, remove):
        super().__init__()
        self.library, self.state, self.path, self.remove = library, state, path, remove

    def run(self):
        try:
            self.library.import_image(self.state, self.path, self.remove)
        except Exception as error:
            logging.exception("Error al importar una expresión")
            self.result.emit(str(error))
        else:
            self.result.emit("")


class Controller(QObject):
    def __init__(self, app, root):
        super().__init__(app)
        self.app = app
        self.settings = QSettings(str(root / "desktop.ini"), QSettings.Format.IniFormat)
        self.tray = QSystemTrayIcon(tray_icon(), self)
        self.pet = Pet()
        self.pet.setWindowIcon(self.tray.icon())
        self.app.setWindowIcon(self.tray.icon())
        self.bubble = Bubble(self.pet)
        self.library = None
        self.sprite_root = root / "sprites"
        self.pet.animated = self.settings.value("animations", True, bool)
        self.pet.bubble_seconds = self.settings.value("seconds", 12, int)
        self.pet.set_topmost(self.settings.value("topmost", True, bool))
        self.size = self.settings.value("size", 240, int)
        self.resize_pet(self.size)
        saved = self.settings.value("position")
        if isinstance(saved, QPoint):
            self.pet.move(saved)
        else:
            self.reset_position()
        self.pet.keep_on_screen()
        self.pet.position_saved.connect(self.position_changed)
        self.pet.import_requested.connect(self.import_dialog)
        self.pet.selected.connect(self.greet)
        self.idle = QTimer(self, singleShot=True, interval=30_000)
        self.idle.timeout.connect(lambda: self.pet.set_state("IDLE"))
        self.pet.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.assistant = Assistant(self, root)
        self.listen_shortcut = QShortcut(QKeySequence(self.settings.value("assistant/shortcut", "Ctrl+Shift+M", str)), self.pet)
        self.listen_shortcut.activated.connect(self.assistant.listen)
        self.cancel_shortcut = QShortcut(QKeySequence("Escape"), self.pet)
        self.cancel_shortcut.activated.connect(self.assistant.cancel)
        self.menu = self.make_menu()
        self.pet.customContextMenuRequested.connect(
            lambda point: self.menu.popup(self.pet.mapToGlobal(point))
        )
        self.tray.setToolTip("Seven 707 Desktop AI")
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self.tray_activated)
        self.tray.show()
        self.pet.show()
        self.app.screenAdded.connect(self.watch_screen)
        self.app.screenRemoved.connect(lambda _: QTimer.singleShot(0, self.fit_screen))
        for screen in self.app.screens():
            self.watch_screen(screen)
        self.app.aboutToQuit.connect(self.shutdown)
        self.reload_sprites()

    def watch_screen(self, screen):
        screen.availableGeometryChanged.connect(lambda _: self.fit_screen())

    def fit_screen(self):
        self.resize_pet(self.size)
        self.pet.keep_on_screen()
        if self.bubble.isVisible():
            self.bubble.reposition()

    def make_menu(self):
        menu = QMenu(self.pet)
        menu.addAction("Mostrar mascota", self.show_pet)
        self.hide_action = menu.addAction("Ocultar mascota", self.hide_pet)
        self.hide_action.setEnabled(self.tray.isSystemTrayAvailable())
        expressions = menu.addMenu("Expresión")
        for state, label in EXPRESSIONS.items():
            expressions.addAction(label, lambda state=state: self.change_expression(state))
        expressions.addSeparator()
        expressions.addAction("Descanso", lambda: self.change_expression("REST"))
        expressions.addAction("Movimiento de habla", lambda: self.change_expression("SPEAKING"))
        menu.addAction("Mostrar saludo", self.greet)
        menu.addAction("Escribir a Seven…", self.assistant.write)
        menu.addAction("Iniciar o terminar grabación", self.assistant.listen)
        menu.addAction("Push-to-Talk…", self.assistant.push_to_talk)
        menu.addAction("Cancelar consulta o voz", lambda: self.assistant.cancel())
        menu.addAction("Asistente…", self.assistant.settings_dialog)
        data = menu.addMenu("Historial y fuentes")
        data.addAction("Historial…", self.assistant.show_history)
        data.addAction("Borrar historial…", self.assistant.clear_history)
        data.addAction("Importar documentos de Ragnarok…", self.assistant.import_documents)
        data.addAction("Borrar índice de documentos…", self.assistant.clear_documents)
        data.addAction("Consultar versión de League of Legends", self.assistant.refresh_patch)
        data.addAction("Historial de partidas de Riot…", lambda: self.assistant.riot_lookup("matches"))
        data.addAction("Partida activa de Riot…", lambda: self.assistant.riot_lookup("active"))
        menu.addSeparator()
        menu.addAction("Cargar imágenes…", self.import_dialog)
        menu.addAction("Recargar imágenes y alineación", self.reload_sprites)
        menu.addAction("Configuración…", self.configure)
        menu.addSeparator()
        menu.addAction("Salir", self.app.quit)
        return menu

    def show_pet(self):
        self.fit_screen()
        self.pet.show()
        self.pet.raise_()

    def hide_pet(self):
        if self.tray.isSystemTrayAvailable():
            self.bubble.dismiss(immediate=True)
            self.pet.hide()

    def tray_activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.show_pet()

    def change_expression(self, state):
        self.show_pet()
        if state not in self.pet.frames:
            self.bubble.present(f"Falta la imagen de la expresión «{EXPRESSIONS.get(state, state)}».",
                                self.pet.bubble_seconds * 1000)
            return
        self.pet.set_state(state)
        self.idle.start()

    def greet(self):
        if (self.assistant.services.reply is not None or self.assistant.audio.capture is not None
                or self.assistant.audio.player is not None):
            self.show_pet()
            return
        self.show_pet()
        if "HAPPY" in self.pet.frames:
            self.pet.set_state("HAPPY")
            self.idle.start()
        self.bubble.present("¡Hola! Puedes cambiar mi expresión con el menú del clic derecho.",
                            self.pet.bubble_seconds * 1000)

    def position_changed(self, point):
        self.save_position(point)
        if self.bubble.isVisible():
            self.bubble.reposition()

    def save_position(self, point):
        self.settings.setValue("position", point)

    def reset_position(self):
        area = self.app.primaryScreen().availableGeometry()
        self.pet.move(area.right() - self.pet.width() - 24, area.bottom() - self.pet.height() - 24)
        self.fit_screen()

    def resize_pet(self, size):
        old_center = self.pet.geometry().center()
        area = self.pet.active_screen().availableGeometry()
        actual = min(size, area.width(), area.height())
        self.pet.resize(actual, actual)
        self.pet.move(old_center - self.pet.rect().center())
        self.pet.keep_on_screen()

    def reload_sprites(self):
        try:
            library = SpriteLibrary(self.sprite_root)
            custom = library.frames()
            sequences = {}
            if BUNDLED.is_dir():
                for folder in BUNDLED.iterdir():
                    if folder.is_dir() and folder.name not in custom:
                        sequence = tuple(QPixmap(str(path)) for path in sorted(folder.glob("*.png")))
                        if sequence and not any(frame.isNull() for frame in sequence):
                            sequences[folder.name] = sequence
            frames = {state: sequence[0] for state, sequence in sequences.items()}
            frames.update({state: QPixmap.fromImage(ImageQt(image)) for state, image in custom.items()})
        except (OSError, ValueError) as error:
            logging.exception("Error al recargar los sprites")
            QMessageBox.warning(self.pet, "Imágenes de Seven", str(error))
            return
        self.library = library
        self.pet.set_frames(frames, sequences)

    def import_dialog(self):
        self.show_pet()
        if self.library is None:
            self.reload_sprites()
            if self.library is None:
                return
        dialog = QDialog(self.pet)
        dialog.setWindowTitle("Imágenes de Seven")
        dialog.setWindowModality(Qt.WindowModality.ApplicationModal)
        form = QFormLayout(dialog)
        remove = QCheckBox("Quitar fondo uniforme conectado a las esquinas")
        form.addRow(remove)
        status = QLabel()
        buttons = []

        def begin(state):
            file, _ = QFileDialog.getOpenFileName(
                dialog, "Selecciona la imagen", "", "Imágenes (*.png *.jpg *.jpeg *.webp *.bmp)"
            )
            if not file:
                return
            for button in buttons:
                button.setEnabled(False)
            status.setText("Procesando imagen…")
            worker = SpriteImport(self.library, state, Path(file), remove.isChecked())
            worker.setParent(dialog)
            worker.result.connect(lambda error: status.setText(error or "Imagen importada."))
            worker.finished.connect(lambda: finish(state, worker))
            worker.start()

        def finish(state, worker):
            self.reload_sprites()
            if state in self.pet.frames:
                buttons[list(EXPRESSIONS).index(state)].setText("Reemplazar…")
                self.pet.set_state(state)
                self.idle.start()
            for button in buttons:
                button.setEnabled(True)
            worker.deleteLater()

        for index, (state, label) in enumerate(EXPRESSIONS.items(), 1):
            button = QPushButton("Reemplazar…" if (self.sprite_root / "processed" / f"{state}.png").exists() else "Cargar…")
            button.clicked.connect(lambda checked=False, state=state: begin(state))
            buttons.append(button)
            form.addRow(f"{index}. {label}", button)
        form.addRow(status)
        dialog.exec()
        for worker in dialog.findChildren(SpriteImport):
            worker.wait()
        dialog.deleteLater()
        self.reload_sprites()

    def configure(self):
        self.show_pet()
        dialog = QDialog(self.pet)
        dialog.setWindowTitle("Configuración de Seven")
        form = QFormLayout(dialog)
        size = QSpinBox(minimum=160, maximum=520, value=self.size, suffix=" px")
        seconds = QSpinBox(minimum=2, maximum=120, value=self.pet.bubble_seconds, suffix=" s")
        topmost = QCheckBox(checked=self.settings.value("topmost", True, bool))
        animated = QCheckBox(checked=self.pet.animated)
        form.addRow("Tamaño", size)
        form.addRow("Duración de la burbuja", seconds)
        form.addRow("Siempre visible", topmost)
        form.addRow("Animaciones", animated)
        launch = None
        if sys.platform == "win32":
            try:
                launch = QCheckBox(checked=startup.enabled())
                form.addRow("Iniciar con Windows", launch)
            except OSError:
                logging.exception("No se pudo leer la configuración de inicio con Windows")
        for text, callback in (
            ("Centrar en el monitor principal", self.center_pet),
            ("Abrir carpeta de sprites", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.sprite_root)))),
            ("Guardar", dialog.accept),
            ("Cancelar", dialog.reject),
        ):
            button = QPushButton(text)
            button.clicked.connect(callback)
            form.addRow(button)
        if dialog.exec():
            if launch is not None:
                try:
                    startup.configure(launch.isChecked())
                except OSError:
                    logging.exception("No se pudo configurar el inicio con Windows")
                    QMessageBox.warning(self.pet, "Inicio con Windows", "No se pudo guardar esta opción.")
            self.bubble.dismiss(immediate=True)
            self.pet.animated = animated.isChecked()
            self.pet.bubble_seconds = seconds.value()
            self.pet.set_topmost(topmost.isChecked())
            self.size = size.value()
            self.fit_screen()
            self.pet.set_state(self.pet.state)
            for key, value in (
                ("size", self.size), ("seconds", seconds.value()),
                ("topmost", topmost.isChecked()), ("animations", animated.isChecked()),
            ):
                self.settings.setValue(key, value)
        dialog.deleteLater()

    def center_pet(self):
        area = self.app.primaryScreen().availableGeometry()
        self.pet.move(area.center() - self.pet.rect().center())
        self.fit_screen()
        self.save_position(self.pet.pos())

    def shutdown(self):
        self.assistant.shutdown()
        self.save_position(self.pet.pos())
        self.settings.sync()
        self.bubble.dismiss(immediate=True)
        self.tray.hide()
        self.pet.hide()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Seven 707 Desktop AI")
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(STYLE)
    root = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation))
    root.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(root / "seven.log", maxBytes=256_000, backupCount=2, encoding="utf-8")
    logging.basicConfig(handlers=[handler], level=logging.WARNING)
    controller = Controller(app, root)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
