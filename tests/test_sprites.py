import json

from PIL import Image, ImageDraw
import pytest

from seven.sprites import BASELINE, DEFAULT, EXPRESSIONS, SpriteLibrary, normalize


def test_each_sprite_keeps_common_anchor_and_aspect():
    for width, height in ((110, 220), (220, 110), (140, 140)):
        sprite = Image.new("RGBA", (300, 300))
        ImageDraw.Draw(sprite).rectangle((20, 40, 19 + width, 39 + height), fill="#cc2936")
        left, top, right, bottom = normalize(sprite, DEFAULT).getbbox()
        assert bottom == BASELINE[1]
        assert (left + right) / 2 == BASELINE[0]
        assert (right - left) / (bottom - top) == pytest.approx(width / height)


def test_import_preserves_dark_pixels_and_original_bytes(tmp_path):
    source = tmp_path / "source.png"
    image = Image.new("RGB", (80, 100), "#eeeeee")
    ImageDraw.Draw(image).rectangle((15, 20, 65, 80), fill="black")
    image.save(source)
    library = SpriteLibrary(tmp_path / "sprites")
    for state in EXPRESSIONS:
        library.import_image(state, source, remove_background=True)
    assert set(library.frames()) == set(EXPRESSIONS)
    assert all(path.read_bytes() == source.read_bytes() for path in library.originals.iterdir())
    with Image.open(library.processed / "IDLE.png") as processed:
        assert processed.getpixel((0, 0))[3] == 0
        assert processed.getpixel((25, 25)) == (0, 0, 0, 255)


def test_manual_alignment_and_invalid_config(tmp_path):
    library = SpriteLibrary(tmp_path)
    source = tmp_path / "source.png"
    Image.new("RGB", (20, 40), "red").save(source)
    library.import_image("IDLE", source)
    library.config_path.write_text(json.dumps({"IDLE": {"scale": 0.5, "offset": [10, -20]}}))
    library.reload()
    assert library.frames()["IDLE"].getbbox() == (214, 250, 319, 460)
    library.config_path.write_text(json.dumps({"IDLE": {"scale": -1}}))
    with pytest.raises(ValueError, match="IDLE"):
        library.reload()
