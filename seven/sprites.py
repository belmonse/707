"""Importación y alineación de recursos, independiente de Qt."""
import hashlib
from io import BytesIO
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

EXPRESSIONS = {
    "SURPRISED": "Sorprendido",
    "LOVE": "Cariñoso",
    "NERVOUS": "Nervioso",
    "POUTING": "Pensativo",
    "IDLE": "Tranquilo",
    "HAPPY": "Feliz",
}
STATE_SPRITES = {"LISTENING": "IDLE", "THINKING": "POUTING", "SPEAKING": "HAPPY"}
CANVAS = 512
BASELINE = (256, 480)
DEFAULT = {"scale": 1.0, "anchor": [0.5, 1.0], "offset": [0, 0]}


def write_json(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


class SpriteLibrary:
    def __init__(self, root: Path):
        self.root = root
        self.originals = root / "originals"
        self.processed = root / "processed"
        self.config_path = root / "expressions.json"
        self.originals.mkdir(parents=True, exist_ok=True)
        self.processed.mkdir(exist_ok=True)
        self.reload()

    def reload(self):
        if not self.config_path.exists():
            write_json(self.config_path, {state: DEFAULT for state in EXPRESSIONS})
        config = json.loads(self.config_path.read_text(encoding="utf-8"))
        if not isinstance(config, dict):
            raise ValueError("expressions.json debe contener un objeto JSON.")
        loaded = {}
        for state in EXPRESSIONS:
            entry = config.get(state, {})
            if not isinstance(entry, dict):
                raise ValueError(f"{state}: se esperaba un objeto.")
            entry = DEFAULT | entry
            for key, count, low, high in (
                ("scale", 1, 0.1, 3), ("anchor", 2, 0, 1), ("offset", 2, -512, 512)
            ):
                value = entry[key]
                values = [value] if count == 1 else value
                if not isinstance(values, list) or len(values) != count or any(
                    type(v) not in (float, int) or not math.isfinite(v) or not low <= v <= high
                    for v in values
                ):
                    raise ValueError(f"{state}: valor inválido para {key}.")
            loaded[state] = entry
        self.config = loaded

    def import_image(self, state, source, remove_background=False):
        if state not in EXPRESSIONS:
            raise ValueError("Expresión desconocida.")
        if source.stat().st_size > 32 * 1024 * 1024:
            raise ValueError("Usa un archivo de hasta 32 MiB.")
        data = source.read_bytes()
        with Image.open(BytesIO(data)) as image:
            if image.width * image.height > 16_000_000:
                raise ValueError("Usa una imagen de hasta 16 megapíxeles.")
            image = ImageOps.exif_transpose(image).convert("RGBA")
        if remove_background and image.getchannel("A").getextrema() == (255, 255):
            image = clear_background(image)
        if not image.getbbox():
            raise ValueError("La imagen quedó vacía.")
        digest = hashlib.sha256(data).hexdigest()
        original = self.originals / f"{state}-{digest}{source.suffix.lower()}"
        if not original.exists():
            original.write_bytes(data)
        path = self.processed / f"{state}.png"
        temporary = path.with_suffix(".tmp")
        image.save(temporary, format="PNG")
        temporary.replace(path)

    def frames(self):
        frames = {}
        for state, tuning in self.config.items():
            path = self.processed / f"{state}.png"
            if path.is_file():
                with Image.open(path) as image:
                    frames[state] = normalize(image.convert("RGBA"), tuning)
        return frames


def clear_background(image):
    """Quita únicamente regiones de color uniforme conectadas a las esquinas."""
    result = ImageOps.expand(image, border=1, fill=(0, 0, 0, 0))
    pixels = result.load()
    for x, y in ((1, 1), (image.width, 1), (1, image.height), (image.width, image.height)):
        color = pixels[x, y]
        if color[3] and color[:3] == image.getpixel((0, 0))[:3]:
            ImageDraw.floodfill(result, (x, y), (0, 0, 0, 0))
    return result.crop((1, 1, image.width + 1, image.height + 1))


def normalize(image, tuning):
    canvas = Image.new("RGBA", (CANVAS, CANVAS))
    bounds = image.getchannel("A").getbbox()
    if not bounds:
        return canvas
    image = image.crop(bounds)
    ratio = 420 / max(image.size) * tuning["scale"]
    size = tuple(max(1, round(dimension * ratio)) for dimension in image.size)
    image = image.resize(size, Image.Resampling.LANCZOS)
    position = tuple(
        round(base + offset - fraction * extent)
        for base, offset, fraction, extent in zip(BASELINE, tuning["offset"], tuning["anchor"], size)
    )
    canvas.alpha_composite(image, position)
    return canvas
