"""Koneksi database SQLite untuk SmartPOS (modul bawaan sqlite3, tanpa ORM)."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATABASE_DIR = BASE_DIR / "database"
DATABASE_PATH = DATABASE_DIR / "smartpos.db"


def get_db_connection():
    """Membuka koneksi dengan Row agar kolom dapat diakses memakai nama."""
    DATABASE_DIR.mkdir(exist_ok=True)
    # MATERI 1: Koneksi database SQLite
    koneksi = sqlite3.connect(DATABASE_PATH, timeout=10)
    koneksi.row_factory = sqlite3.Row
    # SQLite tidak mengaktifkan FOREIGN KEY secara otomatis, jadi harus dinyalakan.
    koneksi.execute("PRAGMA foreign_keys = ON")
    return koneksi


@contextmanager
def buka_koneksi():
    """Dipakai dengan `with buka_koneksi() as db:` agar koneksi pasti tertutup."""
    koneksi = get_db_connection()
    try:
        yield koneksi
    finally:
        koneksi.close()
