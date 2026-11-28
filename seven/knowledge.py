"""Consulta local acotada y fuentes públicas oficiales de Riot."""
from contextlib import closing
from pathlib import Path
import re
import sqlite3

EXTENSIONS = {".txt", ".md", ".markdown", ".json", ".yaml", ".yml", ".npc", ".conf", ".ini", ".lua", ".cfg", ".inc"}
TOKEN = re.compile(r"[^\W_]{3,}", re.UNICODE)


class Knowledge:
    def __init__(self, path):
        self.path = Path(path)

    def import_file(self, source):
        source = Path(source)
        if source.suffix.lower() not in EXTENSIONS or source.stat().st_size > 2_000_000:
            raise ValueError("Formato no admitido o archivo de más de 2 MB.")
        raw = source.read_bytes()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252", errors="replace")
        if "\x00" in text or not text.strip():
            raise ValueError("El archivo debe contener texto.")
        with closing(sqlite3.connect(self.path, timeout=0.1)) as db, db:
            db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS docs USING fts5(source UNINDEXED, body)")
            db.execute("DELETE FROM docs WHERE source=?", (str(source),))
            db.executemany("INSERT INTO docs VALUES (?, ?)",
                           ((str(source), text[i:i+2200]) for i in range(0, len(text), 1900)))

    def search(self, query):
        words = tuple(dict.fromkeys(TOKEN.findall(query.casefold())))[:30]
        if not words or not self.path.exists():
            return ""
        with closing(sqlite3.connect(self.path, timeout=0.1)) as db, db:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name = 'docs'").fetchone():
                return ""
            rows = db.execute("SELECT source, body FROM docs WHERE docs MATCH ? ORDER BY rank LIMIT 4",
                              (" OR ".join(f'"{word}"' for word in words),)).fetchall()
        return "\n\n".join(f"[Servidor privado | {Path(source).name}]\n{body}" for source, body in rows)

    def clear(self):
        if self.path.exists():
            self.path.unlink()
