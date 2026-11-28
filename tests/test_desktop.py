from PIL import Image
from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from seven.__main__ import Controller
from seven.pet import clamp_position


def test_position_on_negative_coordinate_monitor():
    assert clamp_position(QPoint(-50, 880), QSize(200, 200),
                          QRect(-1280, -90, 1280, 900)) == QPoint(-200, 610)


def test_start_import_drag_bubble_and_restore(tmp_path, monkeypatch):
    monkeypatch.setattr("seven.__main__.BUNDLED", tmp_path / "missing")
    app = QApplication.instance() or QApplication([])
    controller = Controller(app, tmp_path)
    pet = controller.pet
    pet.animated = False
    assert pet.loader.isVisible()
    for state, color in (("IDLE", "orange"), ("HAPPY", "red")):
        source = tmp_path / f"{state}.png"
        Image.new("RGBA", (80, 120), color).save(source)
        controller.library.import_image(state, source)
    controller.reload_sprites()
    assert not pet.loader.isVisible()
    assert pet.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    assert not pet.mask().isEmpty()
    pet.move(100, 200)
    center = pet.rect().center()
    QTest.mousePress(pet, Qt.MouseButton.LeftButton, pos=center)
    QTest.mouseMove(pet, center + QPoint(40, 25))
    QTest.mouseRelease(pet, Qt.MouseButton.LeftButton, pos=pet.rect().center())
    assert pet.pos() == QPoint(140, 225)
    controller.greet()
    assert pet.state == "HAPPY"
    assert pet.pos() == QPoint(140, 225)
    bubble = controller.bubble
    assert bubble.isVisible()
    assert pet.active_screen().availableGeometry().contains(bubble.geometry())
    bubble.copy()
    assert app.clipboard().text() == bubble.text.toPlainText()
    bubble.dismiss()
    assert not bubble.isVisible()
    controller.shutdown()
    assert not pet.isVisible()
    restored = Controller(app, tmp_path)
    assert restored.pet.pos() == QPoint(140, 225)
    assert restored.pet.state == "IDLE"
    restored.shutdown()


def test_bundled_sequences_play_preserving_window_position(tmp_path):
    app = QApplication.instance() or QApplication([])
    controller = Controller(app, tmp_path)
    pet = controller.pet
    assert set(pet.sequences) == {
        "IDLE", "SURPRISED", "LOVE", "NERVOUS", "POUTING", "HAPPY", "REST", "SPEAKING"
    }
    assert all(len(sequence) == 6 for sequence in pet.sequences.values())
    assert not pet.loader.isVisible()
    position = pet.pos()
    controller.change_expression("SURPRISED")
    QTest.qWait(320)
    assert pet.frame_index == 1
    assert pet.current is pet.sequences["SURPRISED"][1]
    assert pet.pos() == position
    pet.animated = False
    pet.set_state("SURPRISED")
    assert pet.current is pet.sequences["SURPRISED"][0]
    assert not pet.frame_timer.isActive()
    controller.shutdown()
