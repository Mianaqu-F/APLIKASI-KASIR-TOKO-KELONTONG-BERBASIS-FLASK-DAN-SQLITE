"""Mengisi database dengan transaksi contoh 14 hari terakhir (opsional).

Berguna agar grafik pendapatan, produk terlaris, dan laporan langsung terlihat saat demo.
    python data_contoh.py          # tambah transaksi contoh
Stok produk ikut berkurang seperti transaksi sungguhan. Untuk mulai bersih lagi,
hapus file database/smartpos.db lalu jalankan: python init_db.py
"""
import random
from datetime import datetime, timedelta

from database import buka_koneksi
from init_db import siapkan_database

JUMLAH_TRANSAKSI = 40
random.seed(2026)  # hasil sama setiap dijalankan


def buat_transaksi_contoh(db, waktu):
    """Satu transaksi acak; mengembalikan True bila berhasil dibuat."""
    produk = db.execute("SELECT id, nama_produk, harga, stok FROM produk WHERE stok > 0").fetchall()
    if not produk:
        return False
    # Pilih 1-4 produk berbeda dengan jumlah 1-3, tetapi tidak melebihi stok.
    item = []
    for baris in random.sample(produk, k=min(len(produk), random.randint(1, 4))):
        jumlah = min(random.randint(1, 3), baris["stok"])
        item.append((baris, jumlah))

    subtotal = sum(baris["harga"] * jumlah for baris, jumlah in item)
    jenis, nilai, diskon = "tanpa", 0, 0
    pilihan = random.random()
    if pilihan < 0.2:
        jenis, nilai = "persen", random.choice([5, 10, 15])
        diskon = subtotal * nilai // 100
    elif pilihan < 0.3:
        jenis, nilai = "nominal", min(random.choice([1000, 2000, 5000]), subtotal)
        diskon = nilai
    total = subtotal - diskon
    bayar = -(-total // 5000) * 5000  # dibulatkan ke atas kelipatan Rp5.000

    kode = "TRX-" + waktu.strftime("%Y%m%d%H%M%S") + f"{random.randint(0, 999999):06d}"
    kursor = db.execute(
        """INSERT INTO transaksi (kode_transaksi, tanggal_transaksi, total_harga, jumlah_bayar,
                                  kembalian, diskon_jenis, diskon_nilai, diskon)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (kode, waktu.strftime("%Y-%m-%d %H:%M:%S"), total, bayar, bayar - total, jenis, nilai, diskon),
    )
    for baris, jumlah in item:
        db.execute(
            """INSERT INTO detail_transaksi (transaksi_id, produk_id, nama_produk, harga_satuan, jumlah, subtotal)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (kursor.lastrowid, baris["id"], baris["nama_produk"], baris["harga"], jumlah, baris["harga"] * jumlah),
        )
        db.execute("UPDATE produk SET stok = stok - ? WHERE id = ?", (jumlah, baris["id"]))
    return True


if __name__ == "__main__":
    siapkan_database()
    sekarang = datetime.now()
    dibuat = 0
    with buka_koneksi() as db:
        for _ in range(JUMLAH_TRANSAKSI):
            waktu = sekarang - timedelta(days=random.randint(0, 13), hours=random.randint(0, 9), minutes=random.randint(0, 59))
            waktu = min(waktu, sekarang)
            if buat_transaksi_contoh(db, waktu):
                dibuat += 1
        db.commit()
    print(f"{dibuat} transaksi contoh ditambahkan.")
