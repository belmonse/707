from collections import deque
from datetime import datetime, timezone
from urllib.parse import quote
import os
from sqlite3 import Error as DatabaseError

from PySide6.QtCore import QObject, QThread, QTimer, Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtMultimedia import QMediaDevices
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFormLayout, QFileDialog, QInputDialog, QLabel,
    QKeySequenceEdit, QLineEdit, QMessageBox, QPushButton, QSpinBox, QTextEdit, QVBoxLayout,
)

from .audio import Audio
from .knowledge import EXTENSIONS, Knowledge
from .services import History, Services
from .wake import WakeListener, remove_wake_phrase

REGIONS = {
    "LA1": "americas", "LA2": "americas", "NA1": "americas", "BR1": "americas",
    "EUW1": "europe", "EUN1": "europe", "TR1": "europe", "RU": "europe",
    "KR": "asia", "JP1": "asia", "OC1": "sea",
}
RIOT_VERSIONS = "https://ddragon.leagueoflegends.com/api/versions.json"


class IndexWorker(QThread):
    result = Signal(int, int)

    def __init__(self, knowledge, files, parent):
        super().__init__(parent)
        self.knowledge, self.files = knowledge, files

    def run(self):
        errors = 0
        for path in self.files:
            if self.isInterruptionRequested():
                return
            try:
                self.knowledge.import_file(path)
            except (OSError, ValueError, DatabaseError):
                errors += 1
        self.result.emit(len(self.files) - errors, errors)


class Assistant(QObject):
    def __init__(self, desktop, root):
        super().__init__(desktop)
        self.desktop = desktop
        self.pet = desktop.pet
        self.settings = desktop.settings
        self.services = Services(self)
        self.audio = Audio(self)
        self.wake = WakeListener(self)
        self.wake.triggered.connect(self.wake_detected)
        self.wake.question_ready.connect(self.wake_question)
        self.wake.failed.connect(self.wake_error)
        self.wake_fault = False
        self.wake_timer = QTimer(self, interval=400)
        self.wake_timer.timeout.connect(self.refresh_wake)
        self.wake_timer.start()
        self.services.busy_changed.connect(self.pause_wake_for_request)
        self.history = History(root / "history.sqlite3")
        self.knowledge = Knowledge(root / "documents.sqlite3")
        self.memory = deque(maxlen=16)
        self.pending = None
        self.patch = ""
        self.riot_key = ""
        self.riot_operation = None
        self.index_worker = None
        self.using_docs = False
        self.last_emotion = "IDLE"
        self.services.done.connect(self.completed)
        self.services.failed.connect(self.error)
        self.services.model = self.settings.value("assistant/model", self.services.model, str)
        self.history_enabled = self.enabled("history")
        if self.history_enabled and self.enabled("context", True):
            try:
                self.memory.extend(self.history.recent(16))
            except DatabaseError:
                self.history_enabled = False
                self.notice("No se pudo leer el historial local.")

    def enabled(self, key, default=False):
        return self.settings.value(f"assistant/{key}", default, bool)

    def notice(self, text, persistent=False):
        self.desktop.show_pet()
        self.desktop.bubble.present(text, 0 if persistent else self.pet.bubble_seconds * 1000)

    def write(self):
        if self.audio.capture is not None:
            self.notice("Termina o cancela la grabación antes de escribir.")
            return
        if self.services.reply is not None:
            self.notice("Hay una consulta en curso. Usa «Cancelar consulta o voz» para interrumpirla.", True)
            return
        text, accepted = QInputDialog.getMultiLineText(self.pet, "Escribir a Seven", "Mensaje para OpenAI")
        if accepted:
            self.submit(text)

    def submit(self, text):
        text = text.strip()
        if not text:
            return
        if len(text) > 8000:
            self.error("El mensaje supera los 8.000 caracteres.")
            return
        self.audio.stop_playing()
        self.pet.speaking = False
        sources = self.patch
        self.using_docs = False
        if self.enabled("documents"):
            try:
                excerpts = self.knowledge.search(text)
                sources += "\n" + excerpts
                self.using_docs = bool(excerpts)
            except DatabaseError:
                self.error("No se pudo consultar el índice local.")
                return
        self.desktop.idle.stop()
        self.pet.set_state("THINKING")
        self.notice("Seven está preparando la respuesta…", True)
        self.pending = text
        self.services.chat(list(self.memory) if self.enabled("context", True) else [], text, self.settings.value("assistant/humor", 1, int), sources.strip())

    def completed(self, kind, data):
        if kind.startswith("riot_"):
            self.riot_result(kind, data)
            return
        if kind == "stt":
            data = remove_wake_phrase(data)
            if data:
                self.submit(data)
            else:
                self.error("No se reconoció ninguna palabra.")
            return
        if kind == "tts":
            try:
                self.pet.speaking = True
                self.pet.set_state("SPEAKING")
                self.audio.play(data, self.device(False), self.settings.value("assistant/volume", 70, int) / 100,
                                self.playback_finished)
            except ValueError as error:
                self.error(str(error))
            return
        if kind == "patch":
            if not isinstance(data, list) or not data or not isinstance(data[0], str):
                self.error("Riot devolvió un catálogo vacío.")
                return
            checked = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
            self.patch = f"Riot Data Dragon: versión {data[0]} (consulta {checked}). Fuente: {RIOT_VERSIONS}"
            self.notice(self.patch)
            return
        question, self.pending = self.pending, None
        if question is None:
            return
        answer = data["answer"]
        self.last_emotion = emotion = data.get("emotion", "IDLE")
        if self.enabled("context", True):
            self.memory.extend(({"role": "user", "content": question}, {"role": "assistant", "content": answer}))
        if self.history_enabled:
            try:
                self.history.append(question, answer)
            except DatabaseError:
                self.history_enabled = False
                answer += "\n\nNo se pudo guardar el historial local."
        self.pet.set_state(emotion)
        spoken = self.enabled("voice")
        self.notice(answer, spoken)
        self.desktop.idle.start()
        if spoken:
            self.desktop.idle.stop()
            self.last_answer = answer
            self.services.speak(answer, self.settings.value("assistant/voice_name", "cedar", str),
                                self.settings.value("assistant/speed", 100, int) / 100)

    def playback_finished(self, error):
        self.pet.speaking = False
        self.pet.set_state(self.last_emotion)
        if self.desktop.bubble.isVisible():
            self.desktop.bubble.timer.start(self.pet.bubble_seconds * 1000)
        self.desktop.idle.start()
        if error:
            QMessageBox.warning(self.pet, "Audio", "La salida de audio se interrumpió.")

    def error(self, text):
        self.pet.speaking = False
        self.pending = None
        self.riot_operation = None
        self.pet.set_state("NERVOUS")
        if self.enabled("voice") and self.desktop.bubble.isVisible() and hasattr(self, "last_answer"):
            # La respuesta escrita se conserva incluso si falla la síntesis.
            if self.desktop.bubble.text.toPlainText() == self.last_answer:
                text = self.last_answer + "\n\n" + text
        self.notice(text)
        self.desktop.idle.start()

    def device(self, input_device):
        key = "input" if input_device else "output"
        default = QMediaDevices.defaultAudioInput() if input_device else QMediaDevices.defaultAudioOutput()
        devices = QMediaDevices.audioInputs() if input_device else QMediaDevices.audioOutputs()
        stored = self.settings.value(f"assistant/{key}", "", str)
        return next((d for d in devices if bytes(d.id()).hex() == stored), default)

    def pause_wake_for_request(self, busy):
        if busy:
            self.wake.stop()

    def refresh_wake(self):
        enabled = self.enabled("mic") and self.enabled("wake") and not self.wake_fault
        idle = self.services.reply is None and self.audio.capture is None and self.audio.player is None
        if enabled and idle:
            self.wake.start(self.device(True))
        else:
            self.wake.stop()
        suffix = " · «Oye, Seven» activo" if self.wake.source is not None else ""
        self.desktop.tray.setToolTip("Seven 707 Desktop AI" + suffix)

    def wake_detected(self):
        self.desktop.idle.stop()
        self.pet.set_state("LISTENING")
        self.notice("Te escucho. Dime tu pregunta…", True)

    def wake_question(self, data):
        if not self.enabled("mic") or not self.enabled("wake"):
            return
        if not data:
            self.pet.set_state("IDLE")
            self.notice("No escuché una pregunta.")
            return
        self.pet.set_state("THINKING")
        self.notice("Transcribiendo tu pregunta…", True)
        self.services.transcribe(data, self.settings.value("assistant/language", "es", str))

    def wake_error(self, message):
        self.wake_fault = True
        self.error(message)

    def listen(self):
        if self.audio.capture is not None:
            self.finish_listening()
            return
        if not self.enabled("mic"):
            self.notice("Activa el micrófono en «Asistente…».")
            return
        if self.services.reply is not None:
            return
        if not (self.services.key.strip() or os.environ.get("OPENAI_API_KEY", "").strip()):
            self.notice("Configura una clave API de OpenAI desde «Asistente…».")
            return
        self.start_listening()

    def push_to_talk(self):
        if not self.enabled("mic"):
            self.notice("Activa el micrófono en «Asistente…».")
            return
        dialog = QDialog(self.pet)
        dialog.setWindowTitle("Push-to-Talk")
        layout = QVBoxLayout(dialog)
        button = QPushButton("Mantén pulsado para hablar")
        button.pressed.connect(self.start_listening)
        button.released.connect(self.finish_listening)
        layout.addWidget(button)
        cancel = QPushButton("Cerrar")
        cancel.clicked.connect(dialog.reject)
        layout.addWidget(cancel)
        dialog.exec()
        if self.audio.capture is not None:
            self.cancel()
        dialog.deleteLater()

    def start_listening(self):
        if not self.enabled("mic") or self.audio.capture is not None or self.services.reply is not None:
            return
        if not (self.services.key.strip() or os.environ.get("OPENAI_API_KEY", "").strip()):
            self.notice("Configura una clave API de OpenAI desde «Asistente…».")
            return
        self.audio.stop_playing()
        self.pet.speaking = False
        self.wake.stop()
        try:
            self.audio.record(self.device(True), self.finish_listening)
        except (ValueError, RuntimeError) as error:
            self.error(str(error))
            return
        self.desktop.idle.stop()
        self.pet.set_state("LISTENING")
        self.notice("● Micrófono activo. Suelta el botón o usa el menú para terminar.", True)

    def finish_listening(self):
        if self.audio.capture is None:
            return
        wave = self.audio.stop_recording()
        if not wave or not self.enabled("mic"):
            self.error("No se capturó audio del micrófono.")
            return
        self.pet.set_state("THINKING")
        self.notice("Transcribiendo audio…", True)
        self.services.transcribe(wave, self.settings.value("assistant/language", "es", str))

    def cancel(self, show=True):
        self.wake.stop()
        self.services.cancel()
        self.pending = None
        self.riot_operation = None
        self.audio.stop_recording()
        self.audio.stop_playing()
        self.pet.speaking = False
        self.pet.set_state("IDLE")
        if show:
            self.notice("Interacción cancelada.")

    def refresh_patch(self):
        if self.audio.capture is not None:
            self.notice("Termina o cancela la grabación antes de consultar Riot.")
            return
        if self.services.request("patch", RIOT_VERSIONS):
            self.notice("Consultando la versión publicada por Riot…", True)

    def riot_lookup(self, operation):
        if self.services.reply is not None or self.audio.capture is not None:
            self.notice("Termina la interacción actual antes de consultar Riot.")
            return
        key = self.riot_key or os.environ.get("RIOT_API_KEY", "").strip()
        if not key:
            self.notice("Configura una clave de Riot en «Asistente…».")
            return
        riot_id, ok = QInputDialog.getText(self.pet, "Cuenta de Riot", "Riot ID (nombre#etiqueta)")
        if not ok:
            return
        name, sep, tag = riot_id.strip().rpartition("#")
        if not sep or not name or not tag:
            self.notice("Escribe un Riot ID con nombre#etiqueta.")
            return
        platform, ok = QInputDialog.getItem(self.pet, "Servidor de League of Legends", "Plataforma",
                                            list(REGIONS), editable=False)
        if not ok:
            return
        self.riot_operation = operation, platform, key
        host = f"https://{REGIONS[platform]}.api.riotgames.com"
        self.services.request("riot_account", f"{host}/riot/account/v1/accounts/by-riot-id/{quote(name, safe='')}/{quote(tag, safe='')}",
                              headers={b"X-Riot-Token": key.encode()})
        self.notice("Consultando el Riot ID…", True)

    def riot_result(self, kind, value):
        if self.riot_operation is None:
            return
        operation, platform, key = self.riot_operation
        if kind == "riot_account":
            if not isinstance(value, dict) or not isinstance(value.get("puuid"), str):
                self.error("Riot no devolvió un identificador de cuenta.")
                return
            puuid = quote(value["puuid"], safe="")
            if operation == "matches":
                url = f"https://{REGIONS[platform]}.api.riotgames.com/lol/match/v5/matches/by-puuid/{puuid}/ids?start=0&count=5"
            else:
                url = f"https://{platform.lower()}.api.riotgames.com/lol/spectator/v5/active-games/by-summoner/{puuid}"
            self.services.request("riot_" + operation, url, headers={b"X-Riot-Token": key.encode()})
            self.notice("Consultando datos autorizados de Riot…", True)
            return
        if kind == "riot_matches" and isinstance(value, list) and value:
            match = quote(str(value[0]), safe="")
            host = f"https://{REGIONS[platform]}.api.riotgames.com"
            self.services.request("riot_detail", f"{host}/lol/match/v5/matches/{match}",
                                  headers={b"X-Riot-Token": key.encode()})
            return
        self.riot_operation = None
        if kind == "riot_detail" and isinstance(value, dict):
            info = value.get("info", {})
            players = info.get("participants", [])
            lines = []
            for team in (100, 200):
                names = [str(p.get("championName", "?")) for p in players if p.get("teamId") == team]
                outcome = next((t.get("win") for t in info.get("teams", []) if t.get("teamId") == team), None)
                if names:
                    lines.append(f"Equipo {team} ({'victoria' if outcome else 'derrota' if outcome is False else 'sin resultado'}): "
                                 + ", ".join(names))
            self.notice(f"Última partida registrada por Riot · {info.get('gameVersion', '?')}\n"
                        + ("\n".join(lines) or "Riot no devolvió participantes."))
        elif kind == "riot_matches" and isinstance(value, list):
            self.notice("Últimas partidas registradas por Riot\n" + ("\n".join(map(str, value)) or "Sin partidas."))
        elif kind == "riot_active" and isinstance(value, dict):
            participants = value.get("participants", [])
            self.notice(f"Partida activa de Riot · {value.get('gameMode', '?')}\n"
                        f"Participantes publicados: {len(participants)}.")
        else:
            self.error("Riot devolvió datos inesperados.")

    def import_documents(self):
        if self.index_worker is not None:
            self.notice("Hay una importación en curso.")
            return
        filters = "Documentos (" + " ".join(f"*{x}" for x in sorted(EXTENSIONS)) + ")"
        files, _ = QFileDialog.getOpenFileNames(self.pet, "Importar documentos del servidor", "", filters)
        if files:
            self.index_worker = worker = IndexWorker(self.knowledge, files, self)
            worker.result.connect(self.index_finished)
            worker.finished.connect(worker.deleteLater)
            worker.start()
            self.notice("Indexando documentos…", True)

    def index_finished(self, count, errors):
        self.index_worker = None
        self.notice(f"Documentos indexados: {count}. Errores: {errors}.")

    def shutdown(self):
        self.wake_timer.stop()
        self.cancel(show=False)
        if self.index_worker is not None:
            self.index_worker.requestInterruption()
            self.index_worker.wait()

    def show_history(self):
        try:
            messages = self.history.recent() if self.history_enabled else list(self.memory)
        except DatabaseError:
            self.error("No se pudo abrir el historial local.")
            return
        dialog = QDialog(self.pet)
        dialog.setWindowTitle("Historial de conversación")
        layout = QVBoxLayout(dialog)
        view = QTextEdit(readOnly=True)
        view.setPlainText("\n\n".join(
            f"{'Tú' if m['role'] == 'user' else 'Seven'}\n{m['content']}" for m in messages
        ) or "No hay mensajes.")
        layout.addWidget(view)
        dialog.resize(540, 350)
        dialog.exec()
        dialog.deleteLater()

    def clear_history(self):
        if self.pending is not None:
            self.notice("Cancela la consulta antes de borrar el historial.")
            return
        if QMessageBox.question(self.pet, "Borrar historial", "¿Borrar los mensajes guardados y el contexto actual?") != QMessageBox.StandardButton.Yes:
            return
        try:
            self.history.clear()
        except DatabaseError:
            self.error("No se pudo borrar el historial local.")
            return
        self.memory.clear()
        self.notice("Historial borrado.")

    def clear_documents(self):
        if self.index_worker is not None or (self.using_docs and self.pending is not None):
            self.notice("Termina o cancela las operaciones con documentos antes de borrar el índice.")
            return
        if QMessageBox.question(self.pet, "Borrar índice", "¿Borrar las copias locales de los documentos importados?") != QMessageBox.StandardButton.Yes:
            return
        try:
            self.knowledge.clear()
        except OSError:
            self.error("No se pudo borrar el índice.")
            return
        self.notice("Índice local borrado.")

    def settings_dialog(self):
        dialog = QDialog(self.pet)
        dialog.setWindowTitle("Asistente")
        form = QFormLayout(dialog)
        note = QLabel("OpenAI recibe mensajes y contexto. Si activas voz o documentos, también recibe el audio o los extractos pertinentes.")
        note.setWordWrap(True)
        form.addRow(note)
        key = QLineEdit(self.services.key, echoMode=QLineEdit.EchoMode.Password)
        key.setPlaceholderText("Solo esta sesión o variable OPENAI_API_KEY")
        model = QLineEdit(self.services.model)
        riot = QLineEdit(self.riot_key, echoMode=QLineEdit.EchoMode.Password)
        riot.setPlaceholderText("Solo esta sesión o variable RIOT_API_KEY")
        shortcut = QKeySequenceEdit(QKeySequence(self.settings.value("assistant/shortcut", "Ctrl+Shift+M", str)))
        shortcut.setMaximumSequenceLength(1)
        form.addRow("Clave OpenAI", key)
        form.addRow("Clave Riot", riot)
        form.addRow("Atajo de micrófono con la mascota activa", shortcut)
        form.addRow("Modelo de OpenAI", model)
        controls = {
            "mic": QCheckBox(checked=self.enabled("mic")),
            "wake": QCheckBox(checked=self.enabled("wake")),
            "voice": QCheckBox(checked=self.enabled("voice")),
            "history": QCheckBox(checked=self.history_enabled),
            "context": QCheckBox(checked=self.enabled("context", True)),
            "documents": QCheckBox(checked=self.enabled("documents")),
        }
        for name, label in (("mic", "Micrófono"), ("voice", "Respuesta hablada"), ("history", "Guardar historial en SQLite"),
                            ("wake", "Escuchar «Oye, Seven» continuamente de forma local"),
                            ("context", "Usar mensajes previos como contexto"),
                            ("documents", "Permitir enviar extractos de documentos")):
            form.addRow(label, controls[name])
        controls["wake"].toggled.connect(lambda enabled: controls["mic"].setChecked(True) if enabled else None)
        controls["mic"].toggled.connect(lambda enabled: controls["wake"].setChecked(False) if not enabled else None)
        for name, options, label in (
            ("language", [("Español", "es"), ("Inglés", "en")], "Idioma del micrófono"),
            ("voice_name", [(voice, voice) for voice in ("cedar", "marin", "onyx", "ash", "echo")], "Voz"),
            ("input", [("Predeterminado", "")] + [(d.description(), bytes(d.id()).hex()) for d in QMediaDevices.audioInputs()], "Entrada"),
            ("output", [("Predeterminado", "")] + [(d.description(), bytes(d.id()).hex()) for d in QMediaDevices.audioOutputs()], "Salida"),
        ):
            combo = QComboBox()
            for title, value in options:
                combo.addItem(title, value)
            combo.setCurrentIndex(max(0, combo.findData(self.settings.value(f"assistant/{name}", options[0][1], str))))
            form.addRow(label, combo)
            controls[name] = combo
        for name, label, lo, hi, default in (
            ("humor", "Humor", 0, 3, 1), ("volume", "Volumen (%)", 0, 100, 70),
            ("speed", "Velocidad (%)", 50, 200, 100),
        ):
            spin = QSpinBox(minimum=lo, maximum=hi, value=self.settings.value(f"assistant/{name}", default, int))
            form.addRow(label, spin)
            controls[name] = spin
        for label, callback in (("Guardar", dialog.accept), ("Cancelar", dialog.reject)):
            button = QPushButton(label)
            button.clicked.connect(callback)
            form.addRow(button)
        if dialog.exec():
            self.cancel(show=False)
            self.desktop.bubble.dismiss(immediate=True)
            self.services.key = key.text().strip()
            self.riot_key = riot.text().strip()
            self.desktop.listen_shortcut.setKey(shortcut.keySequence())
            self.settings.setValue("assistant/shortcut", shortcut.keySequence().toString())
            self.services.model = model.text().strip() or "gpt-4.1-mini"
            self.settings.setValue("assistant/model", self.services.model)
            for name, control in controls.items():
                value = (control.isChecked() if isinstance(control, QCheckBox)
                         else control.currentData() if isinstance(control, QComboBox) else control.value())
                self.settings.setValue(f"assistant/{name}", value)
            self.wake_fault = False
            self.refresh_wake()
            self.history_enabled = controls["history"].isChecked()
            if not controls["context"].isChecked():
                self.memory.clear()
        dialog.deleteLater()
