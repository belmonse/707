"""Genera los fotogramas de las ocho hojas originales proporcionadas."""
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1] / "assets"
SHEETS = {
    "IDLE": "bfa5573a",
    "SURPRISED": "6bff2f32",
    "LOVE": "29879428",
    "NERVOUS": "fb711497",
    "POUTING": "6059b291",
    "HAPPY": "deed6fdb",
    "REST": "5b4f23db",
    "SPEAKING": "0c967bda",
}
SCALE = 0.84


def prepare_frame(cell):
    alpha = cell.getchannel("A").point(lambda value: 255 if value > 30 else 0)
    _, _, _, bottom = alpha.getbbox()
    left, _, right, _ = alpha.crop((0, bottom - 12, cell.width, bottom)).getbbox()
    # El torso mantiene la referencia aunque se muevan el cabello o los adornos.
    anchor_x = (left + right) / 2
    frame = Image.new("RGBA", (512, 512))
    resized = cell.resize((round(cell.width * SCALE), round(cell.height * SCALE)),
                          Image.Resampling.LANCZOS)
    frame.alpha_composite(resized, (round(256 - anchor_x * SCALE), round(480 - bottom * SCALE)))
    return frame


def main():
    for state, prefix in SHEETS.items():
        source, = (ROOT / "originals").glob(f"{prefix}*.png")
        target = ROOT / "animations" / state
        target.mkdir(parents=True, exist_ok=True)
        with Image.open(source) as original:
            sheet = original.convert("RGBA")
        for row in range(2):
            cuts = (0, 512, 970, 1536) if (state, row) == ("SURPRISED", 0) else (0, 512, 1024, 1536)
            for col in range(3):
                cell = sheet.crop((cuts[col], row * 512, cuts[col + 1], (row + 1) * 512))
                prepare_frame(cell).save(target / f"{row * 3 + col + 1:02}.png")


if __name__ == "__main__":
    main()
