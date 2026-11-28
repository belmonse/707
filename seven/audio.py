import io
import wave

from PySide6.QtCore import QByteArray, QBuffer, QIODevice, QObject, QTimer
from PySide6.QtMultimedia import QAudio, QAudioFormat, QAudioSink, QAudioSource


def pcm_format(rate):
    fmt = QAudioFormat()
    fmt.setChannelCount(1)
    fmt.setSampleRate(rate)
    fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
    return fmt


class Audio(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.capture = None
        self.player = None
        self.limit = QTimer(self, singleShot=True, interval=30_000)

    def record(self, device, finish):
        fmt = pcm_format(16000)
        if not device.isFormatSupported(fmt):
            fmt.setSampleRate(device.preferredFormat().sampleRate())
            if not device.isFormatSupported(fmt):
                fmt.setChannelCount(device.preferredFormat().channelCount())
        if not device.isFormatSupported(fmt):
            raise ValueError("El micrófono no admite captura PCM de 16 bits.")
        self.capture = QAudioSource(device, fmt, self)
        self.recording = QBuffer(self)
        self.recording.open(QIODevice.OpenModeFlag.WriteOnly)
        self.capture.start(self.recording)
        self.limit.timeout.connect(finish)
        self.limit.start()

    def stop_recording(self):
        if self.capture is None:
            return b""
        self.limit.stop()
        self.limit.timeout.disconnect()
        fmt = self.capture.format()
        self.capture.stop()
        self.capture.deleteLater()
        self.capture = None
        data = bytes(self.recording.data())
        self.recording.close()
        self.recording.deleteLater()
        block = fmt.channelCount() * 2
        data = data[:len(data) - len(data) % block]
        if not data:
            return b""
        output = io.BytesIO()
        with wave.open(output, "wb") as file:
            file.setparams((fmt.channelCount(), 2, fmt.sampleRate(), 0, "NONE", "not compressed"))
            file.writeframes(data)
        return output.getvalue()

    def play(self, data, device, volume, finished):
        self.stop_playing()
        fmt = pcm_format(24000)
        if not data or not device.isFormatSupported(fmt):
            raise ValueError("La salida seleccionada no admite PCM mono a 24 kHz.")
        player = QAudioSink(device, fmt, self)
        self.player = player
        self.playback_data = QByteArray(data)
        self.playback = QBuffer(self.playback_data, self)
        self.playback.open(QIODevice.OpenModeFlag.ReadOnly)
        player.setVolume(volume)
        player.stateChanged.connect(lambda state: self.on_state(player, state, finished))
        player.start(self.playback)

    def on_state(self, player, state, finished):
        if self.player is player and state in (QAudio.State.IdleState, QAudio.State.StoppedState):
            error = player.error() != QAudio.Error.NoError
            self.stop_playing()
            finished(error)

    def stop_playing(self):
        if self.player is not None:
            player, self.player = self.player, None
            player.stop()
            player.deleteLater()
            self.playback.close()
            self.playback.deleteLater()
