from pathlib import Path
import wave

from vosk import Model, SetLogLevel

from seven.wake import BLOCK, MODEL, RATE, Question, WakeListener


def test_wakes_only_for_the_phrase_in_sample_audio():
    SetLogLevel(-1)
    model = Model(str(MODEL))
    from seven.wake import recognizer_for

    base = Path(__file__).with_name("audio")
    for name, expected in (("oye-seven", True), ("oye-se-vende", False)):
        listener = WakeListener()
        listener.recognizer = recognizer_for(model)
        with wave.open(str(base / f"{name}.wav"), "rb") as file:
            data = file.readframes(file.getnframes())
        data += b"\0" * RATE * 2
        for start in range(0, len(data), BLOCK):
            listener.feed(data[start:start + BLOCK])
            if listener.question is not None:
                break
        assert (listener.question is not None) is expected


def test_question_sends_only_speech_after_activation():
    silence = bytes(BLOCK)
    question = Question()
    for _ in range(119):
        assert not question.feed(silence)
    assert question.feed(silence)
    assert not question.wav()

    question = Question()
    for _ in range(8):
        assert not question.feed(b"\x00\x04" * (BLOCK // 2))
    for _ in range(21):
        assert not question.feed(silence)
    assert question.feed(silence)
    assert question.wav().startswith(b"RIFF")
