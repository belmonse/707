"""Escucha local para «Oye, Seven» y captura de una sola pregunta."""
import audioop
from io import BytesIO
import json
from pathlib import Path
import re
import wave

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtMultimedia import QAudio, QAudioSource

from .audio import pcm_format

MODEL = Path(__file__).resolve().parents[1] / "assets" / "vosk-model-small-es-0.42"
RATE = 16_000
BLOCK = RATE // 20 * 2
PHRASES = ("oye seven", "oye se ven", "oye sé ben")
PREFIX = re.compile(r"^\s*oye[\s,]+(?:seven|seben|[sś][eéi]\s+(?:ven|ben))\b[\s,.¡!¿?;:—-]*", re.I)


def recognizer_for(model):
    from vosk import KaldiRecognizer
    recognizer = KaldiRecognizer(model, RATE, json.dumps([*PHRASES, "[unk]"], ensure_ascii=False))
    recognizer.SetWords(True)
    return recognizer


def is_wake_result(result):
    return result.get("text") in PHRASES and all(
        word["conf"] >= 0.6 for word in result.get("result", ())
    ) and bool(result.get("result"))


def remove_wake_phrase(text):
    return PREFIX.sub("", text).strip()


class Question:
    """Detecta el fin de una pregunta sin consultar ningún servicio."""
    def __init__(self):
        self.blocks = []
        self.quiet = 0
        self.voiced = 0

    def feed(self, block):
        self.blocks.append(block)
        if audioop.rms(block, 2) >= 240:
            self.voiced += 1
            self.quiet = 0
        else:
            self.quiet += 1
        return (self.voiced >= 4 and self.quiet >= 22
                or self.voiced < 4 and len(self.blocks) >= 120
                or len(self.blocks) >= 500)

    def wav(self):
        if self.voiced < 4:
            return b""
        output = BytesIO()
        with wave.open(output, "wb") as file:
            file.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
            file.writeframes(b"".join(self.blocks))
        return output.getvalue()


class WakeListener(QObject):
    triggered = Signal()
    question_ready = Signal(bytes)
    failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.source = None
        self.model = None
        self.question = None
        self.timer = QTimer(self, interval=50)
        self.timer.timeout.connect(self.poll)

    def start(self, device):
        if self.source is not None:
            return
        try:
            from vosk import Model, SetLogLevel

            fmt = pcm_format(RATE)
            if not device.isFormatSupported(fmt):
                preferred = device.preferredFormat()
                fmt.setSampleRate(preferred.sampleRate())
                if not device.isFormatSupported(fmt) and preferred.channelCount() == 2:
                    fmt.setChannelCount(2)
            if not device.isFormatSupported(fmt):
                raise ValueError("El micrófono no ofrece PCM de 16 bits mono o estéreo.")
            if self.model is None:
                SetLogLevel(-1)
                self.model = Model(str(MODEL))
            self.recognizer = recognizer_for(self.model)
            self.sample_rate = fmt.sampleRate()
            self.channels = fmt.channelCount()
            self.resample_state = None
            self.raw_tail = b""
            self.buffer = bytearray()
            self.source = QAudioSource(device, fmt, self)
            self.stream = self.source.start()
            if self.stream is None or self.source.error() != QAudio.Error.NoError:
                raise ValueError("No se pudo abrir el micrófono.")
            self.timer.start()
        except Exception as error:
            self.stop()
            self.failed.emit(f"No se pudo activar «Oye, Seven». {error}")

    def poll(self):
        if self.source is None:
            return
        if self.source.error() != QAudio.Error.NoError:
            self.stop()
            self.failed.emit("El micrófono de «Oye, Seven» se desconectó o dejó de responder.")
            return
        raw = self.raw_tail + bytes(self.stream.readAll())
        width = self.channels * 2
        length = len(raw) // width * width
        raw, self.raw_tail = raw[:length], raw[length:]
        if not raw:
            return
        if self.channels == 2:
            raw = audioop.tomono(raw, 2, 0.5, 0.5)
        if self.sample_rate != RATE:
            raw, self.resample_state = audioop.ratecv(raw, 2, 1, self.sample_rate, RATE, self.resample_state)
        self.buffer.extend(raw)
        while self.source is not None and len(self.buffer) >= BLOCK:
            block = bytes(self.buffer[:BLOCK])
            del self.buffer[:BLOCK]
            self.feed(block)

    def feed(self, block):
        if self.question is not None:
            if self.question.feed(block):
                data = self.question.wav()
                self.stop()
                self.question_ready.emit(data)
            return
        if self.recognizer.AcceptWaveform(block) and is_wake_result(json.loads(self.recognizer.Result())):
            self.question = Question()
            self.triggered.emit()

    def stop(self):
        self.timer.stop()
        self.question = None
        self.raw_tail = b""
        self.buffer = bytearray()
        if self.source is not None:
            source, self.source = self.source, None
            source.stop()
            source.deleteLater()
