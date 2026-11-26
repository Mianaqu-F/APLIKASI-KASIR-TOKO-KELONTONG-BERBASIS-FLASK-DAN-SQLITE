"""Membuat schema, memigrasi database lama, dan mengisi data awal.

Aman dijalankan berulang kali: data yang sudah ada tidak dihapus atau digandakan.
    python init_db.py
"""
import sqlite3
from pathlib import Path

from database import DATABASE_DIR, DATABASE_PATH

KATEGORI_AWAL = ["Makanan", "Minuman", "Alat Tulis", "Elektronik", "Kebutuhan Harian"]

# (kode, nama, kategori, merek, harga, stok)
PRODUK_AWAL = [
    ("PRD001", "Kopi Susu", "Minuman", "Lentera Kopi", 15000, 30),
    ("PRD002", "Americano", "Minuman", "Lentera Kopi", 12000, 25),
    ("PRD003", "Air Mineral", "Minuman", "Tirta Murni", 5000, 50),
    ("PRD004", "Roti Cokelat", "Makanan", "Roti Sari", 8000, 20),
    ("PRD005", "Pulpen", "Alat Tulis", "Pena Jaya", 3000, 100),
    ("PRD006", "Buku Tulis", "Alat Tulis", "Kertas Nusa", 7000, 60),
    ("PRD007", "Pensil 2B", "Alat Tulis", "Pena Jaya", 2500, 80),
    ("PRD008", "Penghapus", "Alat Tulis", "Pena Jaya", 2000, 70),
    ("PRD009", "Keyboard USB", "Elektronik", "KeyTech", 85000, 12),
    ("PRD010", "Mouse Wireless", "Elektronik", "KeyTech", 120000, 8),
    ("PRD011", "Flashdisk 32GB", "Elektronik", "DataKu", 75000, 15),
    ("PRD012", "Mi Instan", "Kebutuhan Harian", "Mie Kita", 3500, 45),
    ("PRD013", "Tisu Wajah", "Kebutuhan Harian", "Softy Plus", 11000, 18),
    ("PRD014", "Sabun Mandi", "Kebutuhan Harian", "Bersih Segar", 6000, 35),
    ("PRD015", "Keripik Kentang", "Makanan", "Krispi Nusa", 10000, 5),
]

MEREK_BAWAAN = "Tanpa Merek"

# Kolom yang ditambahkan setelah versi awal SmartPOS.
# Format: (tabel, kolom, definisi kolom)
MIGRASI_KOLOM = [
    ("produk", "merek", f"TEXT NOT NULL DEFAULT '{MEREK_BAWAAN}'"),
    (
        "transaksi",
        "diskon_jenis",
        "TEXT NOT NULL DEFAULT 'tanpa' CHECK (diskon_jenis IN ('tanpa', 'persen', 'nominal'))",
    ),
    ("transaksi", "diskon_nilai", "INTEGER NOT NULL DEFAULT 0 CHECK (diskon_nilai >= 0)"),
    ("transaksi", "diskon", "INTEGER NOT NULL DEFAULT 0 CHECK (diskon >= 0)"),
]


def daftar_kolom(koneksi, tabel):
    """Mengembalikan himpunan nama kolom sebuah tabel.

    PRAGMA tidak mendukung placeholder `?`, sehingga nama tabel di sini hanya
    boleh berasal dari konstanta di atas, tidak pernah dari input pengguna.
    """
    return {baris[1] for baris in koneksi.execute(f"PRAGMA table_info({tabel})")}


def migrasi_database(koneksi):
    """Menambahkan kolom baru pada database lama tanpa menghapus datanya."""
    for tabel, kolom, definisi in MIGRASI_KOLOM:
        if kolom not in daftar_kolom(koneksi, tabel):
            # MATERI: ALTER TABLE ADD COLUMN menambah kolom pada tabel yang sudah berisi data.
            koneksi.execute(f"ALTER TABLE {tabel} ADD COLUMN {kolom} {definisi}")
            print(f"Migrasi: kolom {tabel}.{kolom} ditambahkan.")


def isi_data_awal(koneksi):
    """Mengisi kategori dan produk contoh bila belum ada."""
    for nama in KATEGORI_AWAL:
        # MATERI 3: INSERT data. OR IGNORE melewati baris yang sudah ada (kolom UNIQUE).
        koneksi.execute("INSERT OR IGNORE INTO kategori (nama_kategori) VALUES (?)", (nama,))

    for kode, nama, kategori, merek, harga, stok in PRODUK_AWAL:
        koneksi.execute(
            """INSERT OR IGNORE INTO produk
               (kode_produk, nama_produk, merek, kategori_id, harga, stok)
               VALUES (?, ?, ?, (SELECT id FROM kategori WHERE nama_kategori = ?), ?, ?)""",
            (kode, nama, merek, kategori, harga, stok),
        )
        # Produk lama (sebelum ada kolom merek) diberi merek awal, tanpa menimpa merek yang sudah diedit.
        koneksi.execute(
            "UPDATE produk SET merek = ? WHERE kode_produk = ? AND merek = ?",
            (merek, kode, MEREK_BAWAAN),
        )


def siapkan_database(isi_contoh=True):
    """Membuat schema, menjalankan migrasi, lalu (opsional) mengisi data awal."""
    DATABASE_DIR.mkdir(exist_ok=True)
    koneksi = sqlite3.connect(DATABASE_PATH)
    try:
        koneksi.execute("PRAGMA foreign_keys = ON")
        skema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
        koneksi.executescript(skema)
        migrasi_database(koneksi)
        if isi_contoh:
            isi_data_awal(koneksi)
        # commit() menyimpan seluruh perubahan secara permanen.
        koneksi.commit()
    finally:
        koneksi.close()
    return DATABASE_PATH


if __name__ == "__main__":
    lokasi = siapkan_database()
    print(f"Database siap: {lokasi}")
