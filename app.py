"""SmartPOS Lentera: aplikasi kasir sederhana (Flask + SQLite + sqlite3).

Seluruh query memakai SQL langsung dengan parameterized query (placeholder `?`).
"""
import os
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

from flask import Flask, flash, redirect, render_template, request, send_from_directory, url_for

from database import BASE_DIR, DATABASE_PATH, buka_koneksi, get_db_connection
from excel_export import buat_laporan_excel
from helpers import (
    BATAS_BAYAR, BATAS_HARGA, BATAS_RENTANG_HARI, ErrorValidasi,
    baca_angka, baca_keranjang, baca_tanggal, hari_singkat, hitung_diskon,
    pola_like, rupiah, rupiah_ringkas, tanggal_indo, tanggal_panjang,
    tanggal_pendek, tanggal_waktu, validasi_nama_kategori, validasi_produk,
)
from init_db import siapkan_database

app = Flask(__name__)
app.secret_key = os.environ.get("SMARTPOS_SECRET_KEY", "smartpos-development-key")

EXPORT_DIR = BASE_DIR / "exports"
BACKUP_DIR = BASE_DIR / "backups"
EXPORT_DIR.mkdir(exist_ok=True)
BACKUP_DIR.mkdir(exist_ok=True)

# Identitas toko: ubah di sini, otomatis berubah di sidebar, struk, dan laporan cetak.
INFO_TOKO = {
    "nama": "Lentera",
    "lengkap": "Toko Lentera",
    "slogan": "Kasir rapi, catatan jelas",
    "alamat": "Jl. Melati No. 12",
}
BATAS_STOK_RENDAH = 5

# Jika database belum ada (misalnya baru di-clone), buat dan isi data awal.
# Jika sudah ada, hanya jalankan migrasi kolom baru supaya data lama tetap aman.
siapkan_database(isi_contoh=not DATABASE_PATH.exists())

app.jinja_env.filters.update(
    rupiah=rupiah,
    rupiah_ringkas=rupiah_ringkas,
    tanggal_pendek=tanggal_pendek,
    tanggal_indo=tanggal_indo,
    tanggal_waktu=tanggal_waktu,
    tanggal_panjang=tanggal_panjang,
    hari_singkat=hari_singkat,
)


@app.context_processor
def data_umum():
    """Variabel yang tersedia di semua template."""
    return {
        "toko": INFO_TOKO,
        "BATAS_STOK_RENDAH": BATAS_STOK_RENDAH,
        "hari_ini_teks": tanggal_panjang(date.today()),
    }


@app.errorhandler(404)
def halaman_tidak_ada(_error):
    return render_template("404.html"), 404


# ==========================================================================
# Fungsi query yang dipakai lebih dari satu halaman
# ==========================================================================
def pendapatan_per_tanggal(db, mulai, sampai):
    """Pendapatan harian pada rentang tanggal, termasuk hari tanpa transaksi (bernilai 0)."""
    # MATERI: GROUP BY + agregasi. date() memotong 'YYYY-MM-DD HH:MM:SS' menjadi tanggalnya saja,
    # sehingga semua transaksi pada hari yang sama dijumlahkan menjadi satu baris.
    baris = db.execute(
        """SELECT date(tanggal_transaksi) AS tanggal,
                  COUNT(*)         AS jumlah_transaksi,
                  SUM(total_harga) AS pendapatan,
                  SUM(diskon)      AS total_diskon
           FROM transaksi
           WHERE date(tanggal_transaksi) BETWEEN ? AND ?
           GROUP BY date(tanggal_transaksi)
           ORDER BY tanggal""",
        (mulai.isoformat(), sampai.isoformat()),
    ).fetchall()
    per_hari = {b["tanggal"]: b for b in baris}

    hasil = []
    hari = mulai
    while hari <= sampai:
        data = per_hari.get(hari.isoformat())
        hasil.append({
            "tanggal": hari,
            "jumlah": data["jumlah_transaksi"] if data else 0,
            "pendapatan": data["pendapatan"] if data else 0,
            "diskon": data["total_diskon"] if data else 0,
        })
        hari += timedelta(days=1)

    # Tinggi batang grafik dalam persen terhadap hari dengan pendapatan tertinggi.
    tertinggi = max((h["pendapatan"] for h in hasil), default=0)
    for h in hasil:
        h["tinggi"] = max(round(h["pendapatan"] / tertinggi * 100), 3) if tertinggi and h["pendapatan"] else 0
    return hasil


def produk_terlaris(db, batas=5, mulai=None, sampai=None):
    """Produk dengan jumlah terjual terbanyak, opsional dibatasi rentang tanggal."""
    klausa, parameter = [], []
    if mulai:
        klausa.append("date(t.tanggal_transaksi) >= ?")
        parameter.append(mulai.isoformat())
    if sampai:
        klausa.append("date(t.tanggal_transaksi) <= ?")
        parameter.append(sampai.isoformat())
    where = " WHERE " + " AND ".join(klausa) if klausa else ""

    # MATERI: JOIN tiga tabel + SUM() + GROUP BY + ORDER BY + LIMIT.
    # SUM(d.jumlah) menjumlahkan unit terjual tiap produk; ORDER BY ... DESC mengurutkan dari yang
    # terbanyak; LIMIT hanya mengambil sejumlah `batas` produk teratas.
    return db.execute(
        f"""SELECT p.id, p.kode_produk, p.nama_produk, p.merek,
                   SUM(d.jumlah)   AS total_terjual,
                   SUM(d.subtotal) AS total_penjualan
            FROM detail_transaksi d
            INNER JOIN produk p    ON p.id = d.produk_id
            INNER JOIN transaksi t ON t.id = d.transaksi_id
            {where}
            GROUP BY p.id, p.kode_produk, p.nama_produk, p.merek
            ORDER BY total_terjual DESC, total_penjualan DESC, p.nama_produk
            LIMIT ?""",
        parameter + [batas],
    ).fetchall()


def ambil_kategori(db):
    return db.execute("SELECT id, nama_kategori FROM kategori ORDER BY nama_kategori").fetchall()


# ==========================================================================
# Dashboard
# ==========================================================================
@app.route("/")
def dashboard():
    hari_ini = date.today()
    with buka_koneksi() as db:
        # MATERI 4: SELECT dengan fungsi agregat COUNT dan SUM.
        statistik = db.execute(
            "SELECT COUNT(*) AS total_produk, COALESCE(SUM(stok), 0) AS total_stok FROM produk"
        ).fetchone()
        statistik_hari_ini = db.execute(
            """SELECT COUNT(*) AS jumlah, COALESCE(SUM(total_harga), 0) AS pendapatan
               FROM transaksi WHERE date(tanggal_transaksi) = ?""",
            (hari_ini.isoformat(),),
        ).fetchone()
        # Stok rendah: INNER JOIN agar nama kategori ikut tampil.
        stok_rendah = db.execute(
            """SELECT p.*, k.nama_kategori
               FROM produk p INNER JOIN kategori k ON k.id = p.kategori_id
               WHERE p.stok <= ?
               ORDER BY p.stok, p.nama_produk""",
            (BATAS_STOK_RENDAH,),
        ).fetchall()
        # MATERI 8: ORDER BY dan LIMIT untuk lima transaksi terbaru.
        transaksi_terakhir = db.execute(
            "SELECT * FROM transaksi ORDER BY tanggal_transaksi DESC, id DESC LIMIT 5"
        ).fetchall()
        terlaris = produk_terlaris(db, batas=5)
        pendapatan_7_hari = pendapatan_per_tanggal(db, hari_ini - timedelta(days=6), hari_ini)

    return render_template(
        "dashboard.html",
        statistik=statistik,
        statistik_hari_ini=statistik_hari_ini,
        stok_rendah=stok_rendah,
        transaksi_terakhir=transaksi_terakhir,
        terlaris=terlaris,
        terjual_tertinggi=terlaris[0]["total_terjual"] if terlaris else 0,
        pendapatan_7_hari=pendapatan_7_hari,
        total_7_hari=sum(h["pendapatan"] for h in pendapatan_7_hari),
        hari_ini=hari_ini,
    )


# ==========================================================================
# Kategori
# ==========================================================================
@app.route("/kategori")
def kategori():
    with buka_koneksi() as db:
        # LEFT JOIN supaya kategori tanpa produk tetap tampil dengan jumlah 0.
        daftar = db.execute(
            """SELECT k.*, COUNT(p.id) AS jumlah_produk
               FROM kategori k LEFT JOIN produk p ON p.kategori_id = k.id
               GROUP BY k.id
               ORDER BY k.nama_kategori"""
        ).fetchall()
    return render_template("kategori.html", daftar_kategori=daftar)


@app.post("/kategori/tambah")
def kategori_tambah():
    try:
        nama = validasi_nama_kategori(request.form.get("nama_kategori"))
        with buka_koneksi() as db:
            sudah_ada = db.execute(
                "SELECT 1 FROM kategori WHERE LOWER(nama_kategori) = LOWER(?)", (nama,)
            ).fetchone()
            if sudah_ada:
                raise ErrorValidasi(f"Kategori \"{nama}\" sudah ada.")
            db.execute("INSERT INTO kategori (nama_kategori) VALUES (?)", (nama,))
            db.commit()
        flash(f"Kategori \"{nama}\" berhasil ditambahkan.", "success")
    except ErrorValidasi as error:
        flash(str(error), "danger")
    return redirect(url_for("kategori"))


@app.post("/kategori/edit/<int:id_kategori>")
def kategori_edit(id_kategori):
    try:
        nama = validasi_nama_kategori(request.form.get("nama_kategori"))
        with buka_koneksi() as db:
            if not db.execute("SELECT 1 FROM kategori WHERE id = ?", (id_kategori,)).fetchone():
                raise ErrorValidasi("Kategori tidak ditemukan.")
            kembar = db.execute(
                "SELECT 1 FROM kategori WHERE LOWER(nama_kategori) = LOWER(?) AND id != ?",
                (nama, id_kategori),
            ).fetchone()
            if kembar:
                raise ErrorValidasi(f"Kategori \"{nama}\" sudah ada.")
            db.execute("UPDATE kategori SET nama_kategori = ? WHERE id = ?", (nama, id_kategori))
            db.commit()
        flash("Nama kategori berhasil diubah.", "success")
    except ErrorValidasi as error:
        flash(str(error), "danger")
    return redirect(url_for("kategori"))


@app.post("/kategori/hapus/<int:id_kategori>")
def kategori_hapus(id_kategori):
    with buka_koneksi() as db:
        dipakai = db.execute(
            "SELECT COUNT(*) AS jumlah FROM produk WHERE kategori_id = ?", (id_kategori,)
        ).fetchone()["jumlah"]
        if dipakai:
            flash(f"Kategori tidak dapat dihapus karena masih dipakai {dipakai} produk.", "danger")
        else:
            hasil = db.execute("DELETE FROM kategori WHERE id = ?", (id_kategori,))
            db.commit()
            if hasil.rowcount:
                flash("Kategori berhasil dihapus.", "success")
            else:
                flash("Kategori tidak ditemukan.", "danger")
    return redirect(url_for("kategori"))


# ==========================================================================
# Produk
# ==========================================================================
def tampilkan_form_produk(produk_lama, nilai, galat):
    """Menampilkan form tambah/edit. `nilai` berisi isian yang akan diisikan kembali."""
    with buka_koneksi() as db:
        daftar_kategori = ambil_kategori(db)
        daftar_merek = db.execute("SELECT DISTINCT merek FROM produk ORDER BY merek").fetchall()
    return render_template(
        "produk_form.html",
        produk=produk_lama,
        nilai=nilai,
        galat=galat,
        daftar_kategori=daftar_kategori,
        daftar_merek=daftar_merek,
    )


def baca_filter_harga():
    """Membaca filter rentang harga dari URL. Mengembalikan (harga_min, harga_max, daftar_galat)."""
    galat = []
    harga_min = harga_max = None
    teks_min = request.args.get("harga_min", "").strip()
    teks_max = request.args.get("harga_max", "").strip()
    try:
        if teks_min:
            harga_min = baca_angka(teks_min, "Harga minimum", maksimal=BATAS_HARGA)
        if teks_max:
            harga_max = baca_angka(teks_max, "Harga maksimum", maksimal=BATAS_HARGA)
    except ErrorValidasi as error:
        galat.append(str(error))
        harga_min = harga_max = None
    if harga_min is not None and harga_max is not None and harga_min > harga_max:
        galat.append("Harga minimum tidak boleh lebih besar dari harga maksimum.")
        harga_min = harga_max = None
    return harga_min, harga_max, galat


@app.route("/produk")
def produk():
    kata_kunci = request.args.get("q", "").strip()
    id_kategori = request.args.get("kategori", "")
    hanya_stok_rendah = request.args.get("stok_rendah", "")
    urutan = request.args.get("sort", "nama")
    harga_min, harga_max, galat_harga = baca_filter_harga()
    for pesan in galat_harga:
        flash(pesan, "danger")

    # Daftar urutan ditulis manual (whitelist) karena ORDER BY tidak mendukung placeholder `?`.
    pilihan_urutan = {
        "nama": "p.nama_produk ASC",
        "merek": "p.merek ASC, p.nama_produk ASC",
        "harga_asc": "p.harga ASC",
        "harga_desc": "p.harga DESC",
        "stok": "p.stok ASC",
    }
    klausa, parameter = [], []
    if kata_kunci:
        # LIKE dengan placeholder: pencarian di kode, nama, dan merek sekaligus.
        klausa.append(
            "(p.kode_produk LIKE ? ESCAPE '\\' OR p.nama_produk LIKE ? ESCAPE '\\' OR p.merek LIKE ? ESCAPE '\\')"
        )
        parameter += [pola_like(kata_kunci)] * 3
    if id_kategori.isdigit():
        klausa.append("p.kategori_id = ?")
        parameter.append(int(id_kategori))
    if hanya_stok_rendah:
        klausa.append("p.stok <= ?")
        parameter.append(BATAS_STOK_RENDAH)
    # Filter rentang harga: batas bawah dan atas boleh diisi sendiri-sendiri.
    if harga_min is not None:
        klausa.append("p.harga >= ?")
        parameter.append(harga_min)
    if harga_max is not None:
        klausa.append("p.harga <= ?")
        parameter.append(harga_max)

    sql = """SELECT p.*, k.nama_kategori
             FROM produk p INNER JOIN kategori k ON p.kategori_id = k.id"""
    if klausa:
        sql += " WHERE " + " AND ".join(klausa)
    sql += " ORDER BY " + pilihan_urutan.get(urutan, pilihan_urutan["nama"])

    with buka_koneksi() as db:
        daftar_produk = db.execute(sql, parameter).fetchall()
        daftar_kategori = ambil_kategori(db)

    ada_filter = bool(kata_kunci or id_kategori or hanya_stok_rendah or harga_min is not None or harga_max is not None)
    return render_template(
        "produk.html",
        daftar_produk=daftar_produk,
        daftar_kategori=daftar_kategori,
        kata_kunci=kata_kunci,
        kategori_terpilih=id_kategori,
        hanya_stok_rendah=hanya_stok_rendah,
        urutan=urutan,
        harga_min="" if harga_min is None else harga_min,
        harga_max="" if harga_max is None else harga_max,
        ada_filter=ada_filter,
    )


@app.route("/produk/tambah", methods=["GET", "POST"])
def produk_tambah():
    if request.method == "GET":
        return tampilkan_form_produk(None, {}, [])

    data, galat = validasi_produk(request.form, produk_baru=True)
    if not galat:
        with buka_koneksi() as db:
            if not db.execute("SELECT 1 FROM kategori WHERE id = ?", (data["kategori_id"],)).fetchone():
                galat.append("Kategori yang dipilih tidak ditemukan.")
            elif db.execute("SELECT 1 FROM produk WHERE kode_produk = ?", (data["kode_produk"],)).fetchone():
                galat.append(f"Kode produk {data['kode_produk']} sudah digunakan produk lain.")
            else:
                try:
                    # MATERI 3: INSERT dengan parameterized query.
                    db.execute(
                        """INSERT INTO produk (kode_produk, nama_produk, merek, kategori_id, harga, stok)
                           VALUES (?, ?, ?, ?, ?, ?)""",
                        (data["kode_produk"], data["nama_produk"], data["merek"],
                         data["kategori_id"], data["harga"], data["stok"]),
                    )
                    db.commit()
                except sqlite3.IntegrityError:
                    galat.append("Database menolak data produk. Periksa kode dan kategori.")
                else:
                    flash(f"Produk \"{data['nama_produk']}\" berhasil ditambahkan.", "success")
                    return redirect(url_for("produk"))
    return tampilkan_form_produk(None, request.form, galat), 400


@app.route("/produk/edit/<int:id_produk>", methods=["GET", "POST"])
def produk_edit(id_produk):
    with buka_koneksi() as db:
        produk_lama = db.execute("SELECT * FROM produk WHERE id = ?", (id_produk,)).fetchone()
    if produk_lama is None:
        flash("Produk tidak ditemukan.", "danger")
        return redirect(url_for("produk"))
    if request.method == "GET":
        return tampilkan_form_produk(produk_lama, dict(produk_lama), [])

    data, galat = validasi_produk(request.form, produk_baru=False)
    if not galat:
        with buka_koneksi() as db:
            if not db.execute("SELECT 1 FROM kategori WHERE id = ?", (data["kategori_id"],)).fetchone():
                galat.append("Kategori yang dipilih tidak ditemukan.")
            else:
                # MATERI 5: UPDATE dengan WHERE agar hanya satu produk yang berubah.
                db.execute(
                    """UPDATE produk
                       SET nama_produk = ?, merek = ?, kategori_id = ?, harga = ?, stok = ?
                       WHERE id = ?""",
                    (data["nama_produk"], data["merek"], data["kategori_id"],
                     data["harga"], data["stok"], id_produk),
                )
                db.commit()
                flash(f"Produk \"{data['nama_produk']}\" berhasil diperbarui.", "success")
                return redirect(url_for("produk"))
    return tampilkan_form_produk(produk_lama, request.form, galat), 400


@app.post("/produk/hapus/<int:id_produk>")
def produk_hapus(id_produk):
    with buka_koneksi() as db:
        try:
            # MATERI 6: DELETE. FOREIGN KEY ... ON DELETE RESTRICT menolak produk yang punya riwayat.
            hasil = db.execute("DELETE FROM produk WHERE id = ?", (id_produk,))
            db.commit()
            if hasil.rowcount:
                flash("Produk berhasil dihapus.", "success")
            else:
                flash("Produk tidak ditemukan.", "danger")
        except sqlite3.IntegrityError:
            flash("Produk tidak dapat dihapus karena sudah memiliki riwayat transaksi.", "danger")
    return redirect(url_for("produk"))


# ==========================================================================
# Kasir dan checkout
# ==========================================================================
@app.route("/kasir")
def kasir():
    with buka_koneksi() as db:
        daftar_produk = db.execute(
            "SELECT * FROM produk WHERE stok > 0 ORDER BY nama_produk"
        ).fetchall()
    return render_template("kasir.html", daftar_produk=daftar_produk)


@app.post("/kasir/checkout")
def checkout():
    # Tahap 1: validasi bentuk input (belum menyentuh database).
    try:
        keranjang = baca_keranjang(request.form.get("items"))
        jenis_diskon = request.form.get("diskon_jenis", "tanpa")
        nilai_diskon = 0
        if jenis_diskon != "tanpa":
            nilai_diskon = baca_angka(request.form.get("diskon_nilai"), "Nilai diskon", minimal=1, maksimal=BATAS_BAYAR)
        jumlah_bayar = baca_angka(request.form.get("jumlah_bayar"), "Jumlah bayar", maksimal=BATAS_BAYAR)
    except ErrorValidasi as error:
        flash(f"Transaksi gagal. {error}", "danger")
        return redirect(url_for("kasir"))

    # Tahap 2: semua perubahan database berlangsung dalam satu transaksi (atomik).
    db = get_db_connection()
    id_transaksi = None
    try:
        # BEGIN IMMEDIATE mengunci penulisan sejak awal supaya stok tidak bisa
        # diubah kasir lain di antara pengecekan stok dan pengurangan stok.
        db.execute("BEGIN IMMEDIATE")

        produk_valid = []
        for id_produk, jumlah in keranjang.items():
            baris = db.execute(
                "SELECT id, nama_produk, harga, stok FROM produk WHERE id = ?", (id_produk,)
            ).fetchone()
            if baris is None:
                raise ErrorValidasi("Ada produk di keranjang yang sudah tidak tersedia.")
            if baris["stok"] < jumlah:
                raise ErrorValidasi(f"Stok {baris['nama_produk']} tidak mencukupi (tersisa {baris['stok']}).")
            produk_valid.append((baris, jumlah))

        # Harga dihitung ulang dari database; harga dari browser tidak dipercaya.
        subtotal = sum(baris["harga"] * jumlah for baris, jumlah in produk_valid)
        diskon = hitung_diskon(subtotal, jenis_diskon, nilai_diskon)
        total = subtotal - diskon
        if jumlah_bayar < total:
            raise ErrorValidasi(f"Uang pembayaran kurang {rupiah(total - jumlah_bayar)} dari total {rupiah(total)}.")

        sekarang = datetime.now()
        kode_transaksi = "TRX-" + sekarang.strftime("%Y%m%d%H%M%S%f")
        kursor = db.execute(
            """INSERT INTO transaksi
               (kode_transaksi, tanggal_transaksi, total_harga, jumlah_bayar, kembalian,
                diskon_jenis, diskon_nilai, diskon)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (kode_transaksi, sekarang.strftime("%Y-%m-%d %H:%M:%S"), total, jumlah_bayar,
             jumlah_bayar - total, jenis_diskon, nilai_diskon, diskon),
        )
        id_transaksi = kursor.lastrowid

        for baris, jumlah in produk_valid:
            # Detail menyimpan snapshot nama dan harga agar riwayat tidak berubah jika produk diedit.
            db.execute(
                """INSERT INTO detail_transaksi
                   (transaksi_id, produk_id, nama_produk, harga_satuan, jumlah, subtotal)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (id_transaksi, baris["id"], baris["nama_produk"], baris["harga"], jumlah, baris["harga"] * jumlah),
            )
            # Syarat `stok >= ?` adalah pengaman terakhir agar stok tidak pernah negatif.
            hasil = db.execute(
                "UPDATE produk SET stok = stok - ? WHERE id = ? AND stok >= ?",
                (jumlah, baris["id"], jumlah),
            )
            if hasil.rowcount != 1:
                raise ErrorValidasi("Stok berubah saat diproses dan tidak mencukupi.")

        # MATERI 11: COMMIT menyimpan semuanya; ROLLBACK (di bawah) membatalkan semuanya.
        db.commit()
        flash(f"Transaksi {kode_transaksi} berhasil disimpan.", "success")
    except ErrorValidasi as error:
        db.rollback()
        id_transaksi = None
        flash(f"Transaksi gagal. {error}", "danger")
    except sqlite3.Error:
        db.rollback()
        id_transaksi = None
        flash("Transaksi gagal. Terjadi kesalahan database, tidak ada stok yang berubah.", "danger")
    finally:
        db.close()

    if id_transaksi:
        return redirect(url_for("transaksi_detail", id_transaksi=id_transaksi))
    return redirect(url_for("kasir"))


# ==========================================================================
# Riwayat transaksi dan ekspor Excel
# ==========================================================================
def baca_filter_transaksi():
    """Membaca filter kode dan rentang tanggal dari URL."""
    kode = request.args.get("kode", "").strip()
    galat = []
    mulai = sampai = None
    try:
        mulai = baca_tanggal(request.args.get("mulai"), "Tanggal mulai")
    except ErrorValidasi as error:
        galat.append(str(error))
    try:
        sampai = baca_tanggal(request.args.get("sampai"), "Tanggal sampai")
    except ErrorValidasi as error:
        galat.append(str(error))
    if mulai and sampai and mulai > sampai:
        galat.append("Tanggal mulai tidak boleh setelah tanggal sampai.")
        mulai = sampai = None

    klausa, parameter = [], []
    if kode:
        klausa.append("kode_transaksi LIKE ? ESCAPE '\\'")
        parameter.append(pola_like(kode))
    if mulai:
        klausa.append("date(tanggal_transaksi) >= ?")
        parameter.append(mulai.isoformat())
    if sampai:
        klausa.append("date(tanggal_transaksi) <= ?")
        parameter.append(sampai.isoformat())
    return {
        "kode": kode,
        "mulai": mulai.isoformat() if mulai else "",
        "sampai": sampai.isoformat() if sampai else "",
        "where": (" WHERE " + " AND ".join(klausa)) if klausa else "",
        "parameter": parameter,
        "galat": galat,
    }


@app.route("/transaksi")
def transaksi():
    filter_ = baca_filter_transaksi()
    for pesan in filter_["galat"]:
        flash(pesan, "danger")
    with buka_koneksi() as db:
        # Subtotal sebelum diskon = total_harga + diskon.
        daftar = db.execute(
            "SELECT *, total_harga + diskon AS subtotal FROM transaksi"
            + filter_["where"]
            + " ORDER BY tanggal_transaksi DESC, id DESC",
            filter_["parameter"],
        ).fetchall()
    return render_template(
        "transaksi.html",
        daftar_transaksi=daftar,
        total_pendapatan=sum(t["total_harga"] for t in daftar),
        saring=filter_,
        ada_filter=bool(filter_["kode"] or filter_["mulai"] or filter_["sampai"]),
    )


@app.route("/transaksi/<int:id_transaksi>")
def transaksi_detail(id_transaksi):
    with buka_koneksi() as db:
        data = db.execute(
            "SELECT *, total_harga + diskon AS subtotal FROM transaksi WHERE id = ?", (id_transaksi,)
        ).fetchone()
        rincian = db.execute(
            """SELECT d.*, p.kode_produk
               FROM detail_transaksi d INNER JOIN produk p ON p.id = d.produk_id
               WHERE d.transaksi_id = ?
               ORDER BY d.id""",
            (id_transaksi,),
        ).fetchall()
    if data is None:
        flash("Transaksi tidak ditemukan.", "danger")
        return redirect(url_for("transaksi"))
    return render_template("transaksi_detail.html", transaksi=data, rincian=rincian)


@app.route("/transaksi/export")
def export_excel():
    filter_ = baca_filter_transaksi()
    for pesan in filter_["galat"]:
        flash(pesan, "danger")
    with buka_koneksi() as db:
        daftar = db.execute(
            "SELECT * FROM transaksi" + filter_["where"] + " ORDER BY tanggal_transaksi DESC, id DESC",
            filter_["parameter"],
        ).fetchall()
        if not daftar:
            flash("Tidak ada transaksi yang bisa diekspor. Ubah filter atau buat transaksi terlebih dahulu.", "warning")
            return redirect(url_for("transaksi"))

        id_transaksi = [t["id"] for t in daftar]
        # Satu tanda tanya untuk setiap id; nilainya tetap dikirim terpisah (aman dari SQL injection).
        tanda_tanya = ",".join("?" * len(id_transaksi))
        detail = db.execute(
            f"""SELECT t.kode_transaksi, t.tanggal_transaksi, p.kode_produk, d.nama_produk, p.merek,
                       d.harga_satuan, d.jumlah, d.subtotal
                FROM detail_transaksi d
                INNER JOIN transaksi t ON t.id = d.transaksi_id
                INNER JOIN produk p    ON p.id = d.produk_id
                WHERE t.id IN ({tanda_tanya})
                ORDER BY t.tanggal_transaksi DESC, t.id DESC, d.id""",
            id_transaksi,
        ).fetchall()
        # Worksheet "Rekap per Produk": total terjual dan nilai penjualan setiap produk.
        # GROUP BY p.id menggabungkan semua baris detail milik produk yang sama.
        rekap = db.execute(
            f"""SELECT p.kode_produk, p.nama_produk, p.merek, k.nama_kategori,
                       COUNT(DISTINCT d.transaksi_id) AS jumlah_transaksi,
                       SUM(d.jumlah)                  AS total_terjual,
                       SUM(d.subtotal)                AS total_penjualan
                FROM detail_transaksi d
                INNER JOIN produk p   ON p.id = d.produk_id
                INNER JOIN kategori k ON k.id = p.kategori_id
                WHERE d.transaksi_id IN ({tanda_tanya})
                GROUP BY p.id, p.kode_produk, p.nama_produk, p.merek, k.nama_kategori
                ORDER BY total_terjual DESC, total_penjualan DESC, p.nama_produk""",
            id_transaksi,
        ).fetchall()

    nama_file = buat_laporan_excel(EXPORT_DIR, INFO_TOKO["lengkap"], daftar, detail, rekap)
    return send_from_directory(EXPORT_DIR, nama_file, as_attachment=True)


# ==========================================================================
# Laporan penjualan per tanggal (juga bisa dicetak)
# ==========================================================================
@app.route("/laporan")
def laporan():
    hari_ini = date.today()
    mulai, sampai = hari_ini - timedelta(days=29), hari_ini
    galat = []
    try:
        mulai_input = baca_tanggal(request.args.get("mulai"), "Tanggal mulai")
        sampai_input = baca_tanggal(request.args.get("sampai"), "Tanggal sampai")
        mulai_baru = mulai_input or (sampai_input - timedelta(days=29) if sampai_input else mulai)
        sampai_baru = sampai_input or hari_ini
        if mulai_baru > sampai_baru:
            raise ErrorValidasi("Tanggal mulai tidak boleh setelah tanggal sampai.")
        if (sampai_baru - mulai_baru).days + 1 > BATAS_RENTANG_HARI:
            raise ErrorValidasi(f"Rentang laporan maksimal {BATAS_RENTANG_HARI} hari.")
        mulai, sampai = mulai_baru, sampai_baru
    except ErrorValidasi as error:
        galat.append(str(error))
    for pesan in galat:
        flash(pesan + " Laporan ditampilkan untuk 30 hari terakhir.", "danger")

    with buka_koneksi() as db:
        per_tanggal = pendapatan_per_tanggal(db, mulai, sampai)
        terlaris = produk_terlaris(db, batas=5, mulai=mulai, sampai=sampai)

    total_pendapatan = sum(h["pendapatan"] for h in per_tanggal)
    total_transaksi = sum(h["jumlah"] for h in per_tanggal)
    hari_terbaik = max(per_tanggal, key=lambda h: h["pendapatan"]) if total_transaksi else None
    awal_bulan = hari_ini.replace(day=1)
    pintasan = [
        ("7 hari terakhir", hari_ini - timedelta(days=6), hari_ini),
        ("30 hari terakhir", hari_ini - timedelta(days=29), hari_ini),
        ("Bulan ini", awal_bulan, hari_ini),
        ("Bulan lalu", (awal_bulan - timedelta(days=1)).replace(day=1), awal_bulan - timedelta(days=1)),
    ]
    return render_template(
        "laporan.html",
        mulai=mulai,
        sampai=sampai,
        jumlah_hari=len(per_tanggal),
        per_tanggal=per_tanggal,
        hari_ada_transaksi=[h for h in reversed(per_tanggal) if h["jumlah"]],
        terlaris=terlaris,
        terjual_tertinggi=terlaris[0]["total_terjual"] if terlaris else 0,
        total_pendapatan=total_pendapatan,
        total_transaksi=total_transaksi,
        total_diskon=sum(h["diskon"] for h in per_tanggal),
        rata_rata=total_pendapatan // total_transaksi if total_transaksi else 0,
        hari_terbaik=hari_terbaik,
        pintasan=pintasan,
        hari_ini=hari_ini,
    )


# ==========================================================================
# Backup database
# ==========================================================================
@app.route("/backup")
def backup():
    berkas = []
    for jalur in BACKUP_DIR.iterdir():
        if jalur.is_file() and jalur.suffix == ".db":
            info = jalur.stat()
            berkas.append({
                "nama": jalur.name,
                "waktu": datetime.fromtimestamp(info.st_mtime),
                "ukuran_kb": round(info.st_size / 1024, 1),
            })
    berkas.sort(key=lambda b: b["waktu"], reverse=True)
    return render_template("backup.html", berkas=berkas)


@app.post("/backup/create")
def backup_create():
    nama_file = "smartpos_backup_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f") + ".db"
    sumber = get_db_connection()
    tujuan = sqlite3.connect(BACKUP_DIR / nama_file)
    try:
        # Connection.backup() menyalin database secara konsisten walau sedang dipakai.
        sumber.backup(tujuan)
        flash("Backup berhasil dibuat.", "success")
    finally:
        tujuan.close()
        sumber.close()
    return redirect(url_for("backup"))


@app.get("/backup/download/<path:nama_file>")
def backup_download(nama_file):
    # Tolak nama yang mengandung folder (mencegah path traversal) dan selain .db.
    if Path(nama_file).name != nama_file or not nama_file.endswith(".db"):
        return "Nama file tidak valid", 400
    return send_from_directory(BACKUP_DIR, nama_file, as_attachment=True)


if __name__ == "__main__":
    # Dijalankan lokal saja (127.0.0.1) sesuai ketentuan tugas.
    app.run(debug=True, host="127.0.0.1", port=5000)
