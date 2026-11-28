from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from threading import Event, Thread

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from seven.__main__ import Controller
from seven.knowledge import Knowledge
from seven.services import History, Services


def response(answer="Prueba de respuesta", emotion="HAPPY"):
    return {"status": "completed", "output": [{"type": "message", "content": [
        {"type": "output_text", "text": json.dumps({"answer": answer, "emotion": emotion})}
    ]}]}


def test_network_reply_and_abort():
    app = QApplication.instance() or QApplication([])
    slow_started, release = Event(), Event()

    class Server(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/slow":
                slow_started.set()
                release.wait(3)
            self.send_response(200)
            self.end_headers()
            try:
                self.wfile.write(json.dumps(response()).encode())
            except (ConnectionError, OSError):
                pass

        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Server) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            service = Services(app)
            result, errors = [], []
            service.done.connect(lambda kind, data: result.append((kind, data)))
            service.failed.connect(errors.append)
            root = f"http://127.0.0.1:{server.server_port}"
            assert service.request("chat", root)
            for _ in range(100):
                QTest.qWait(10)
                if result:
                    break
            assert result == [("chat", {"answer": "Prueba de respuesta", "emotion": "HAPPY"})]
            assert service.request("chat", root + "/slow")
            for _ in range(100):
                QTest.qWait(10)
                if slow_started.is_set():
                    break
            assert slow_started.is_set()
            service.cancel()
            release.set()
            QTest.qWait(50)
            assert len(result) == 1 and not errors
        finally:
            release.set()
            server.shutdown()
            thread.join()


def test_assistant_presents_answer_and_saves_only_if_enabled(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    controller = Controller(app, tmp_path)
    assistant = controller.assistant
    requests = []
    monkeypatch.setattr(assistant.services, "chat", lambda *args: requests.append(args))
    assistant.submit("¿Qué tal?")
    assert controller.pet.state == "THINKING"
    assistant.completed("chat", {"answer": "¡Todo bien!", "emotion": "HAPPY"})
    assert controller.bubble.text.toPlainText() == "¡Todo bien!"
    assert controller.pet.state == "HAPPY"
    assert not assistant.history.path.exists()
    assistant.history_enabled = True
    assistant.submit("Otra pregunta")
    assert requests[-1][0][-1]["content"] == "¡Todo bien!"
    assistant.completed("chat", {"answer": "Otra respuesta", "emotion": "IDLE"})
    assert assistant.history.recent()[-1]["content"] == "Otra respuesta"
    controller.shutdown()


def test_history_and_document_replacement(tmp_path):
    history = History(tmp_path / "history.db")
    history.append("hola", "qué tal")
    history.clear()
    assert not history.recent()
    knowledge = Knowledge(tmp_path / "docs.db")
    source = tmp_path / "npc.txt"
    source.write_text("La recompensa es una manzana.", encoding="utf-8")
    knowledge.import_file(source)
    assert "npc.txt" in knowledge.search("recompensa")
    source.write_text("La recompensa es una espada.", encoding="utf-8")
    knowledge.import_file(source)
    assert "manzana" not in knowledge.search("recompensa")
    assert "espada" in knowledge.search("recompensa")
    knowledge.clear()
    assert not knowledge.search("recompensa")


def test_openai_requests_and_audio_upload_in_memory(monkeypatch):
    app = QApplication.instance() or QApplication([])
    service = Services(app)
    service.key = "example"
    requests = []
    monkeypatch.setattr(service, "request", lambda *args, **kwargs: requests.append((args, kwargs)) or True)
    assert service.chat([], "hola", 2, "fuente")
    assert service.transcribe(b"RIFF-example", "es")
    assert service.speak("Hola", "cedar", 1.1)
    assert requests[0][0] == ("chat", "https://api.openai.com/v1/responses")
    payload = json.loads(requests[0][1]["data"])
    assert payload["store"] is False
    assert payload["input"][-1]["content"] == "hola"
    assert "fuente" in payload["instructions"]
    assert requests[1][1]["content_type"].startswith("multipart/form-data; boundary=")
    assert b"RIFF-example" in requests[1][1]["data"]
    assert json.loads(requests[2][1]["data"])["response_format"] == "pcm"
