"""Fungsi bantu SmartPOS: format tampilan, validasi input, dan perhitungan diskon."""
import re
from datetime import date, datetime

HARI_PANJANG = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
HARI_SINGKAT = ["Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"]
BULAN_PANJANG = [
    "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
]
BULAN_SINGKAT = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]

# Batas nilai agar data tidak tidak masuk akal (dan tidak membengkak di database).
BATAS_HARGA = 100_000_000
BATAS_STOK = 100_000
BATAS_BAYAR = 1_000_000_000
BATAS_RENTANG_HARI = 366

POLA_KODE_PRODUK = re.compile(r"^[A-Z0-9][A-Z0-9-]{2,19}$")


class ErrorValidasi(ValueError):
    """Dilempar ketika input pengguna tidak memenuhi aturan."""


# --------------------------------------------------------------------------
# Format tampilan (dipakai sebagai filter Jinja)
# --------------------------------------------------------------------------
def angka_indo(nilai):
    """12500 -> '12.500'."""
    return f"{int(nilai):,}".replace(",", ".")


def rupiah(nilai):
    """Mengubah angka menjadi teks Rupiah, misalnya 15000 -> 'Rp15.000'."""
    try:
        angka = int(nilai or 0)
    except (TypeError, ValueError):
        angka = 0
    return "Rp" + angka_indo(angka)


def rupiah_ringkas(nilai):
    """Versi pendek untuk label grafik: 42500 -> '42,5rb', 1250000 -> '1,25jt'."""
    angka = int(nilai or 0)
    if angka >= 1_000_000:
        teks, satuan = f"{angka / 1_000_000:.2f}", "jt"
    elif angka >= 1_000:
        teks, satuan = f"{angka / 1_000:.1f}", "rb"
    else:
        return str(angka)
    return teks.rstrip("0").rstrip(".").replace(".", ",") + satuan


def _ke_datetime(nilai):
    """Menerima date, datetime, atau teks 'YYYY-MM-DD [HH:MM:SS]'."""
    if isinstance(nilai, datetime):
        return nilai
    if isinstance(nilai, date):
        return datetime(nilai.year, nilai.month, nilai.day)
    if isinstance(nilai, str):
        for pola in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            try:
                return datetime.strptime(nilai, pola)
            except ValueError:
                continue
    return None


def tanggal_pendek(nilai):
    """'25 Nov'."""
    waktu = _ke_datetime(nilai)
    return f"{waktu.day} {BULAN_SINGKAT[waktu.month - 1]}" if waktu else str(nilai)


def tanggal_indo(nilai):
    """'25 Nov 2026'."""
    waktu = _ke_datetime(nilai)
    return f"{waktu.day} {BULAN_SINGKAT[waktu.month - 1]} {waktu.year}" if waktu else str(nilai)


def tanggal_waktu(nilai):
    """'24 Nov 2026, 14.56'."""
    waktu = _ke_datetime(nilai)
    if not waktu:
        return str(nilai)
    return f"{waktu.day} {BULAN_SINGKAT[waktu.month - 1]} {waktu.year}, {waktu:%H.%M}"


def tanggal_panjang(nilai):
    """'Rabu, 25 November 2026'."""
    waktu = _ke_datetime(nilai)
    if not waktu:
        return str(nilai)
    return f"{HARI_PANJANG[waktu.weekday()]}, {waktu.day} {BULAN_PANJANG[waktu.month - 1]} {waktu.year}"


def hari_singkat(nilai):
    """'Rab'."""
    waktu = _ke_datetime(nilai)
    return HARI_SINGKAT[waktu.weekday()] if waktu else ""


# --------------------------------------------------------------------------
# Validasi input
# --------------------------------------------------------------------------
def bersihkan_teks(teks):
    """Membuang spasi berlebih di awal, akhir, dan di tengah teks."""
    return " ".join((teks or "").split())


def pola_like(kata_kunci):
    """Menyiapkan kata kunci untuk LIKE agar karakter % dan _ dibaca apa adanya."""
    aman = kata_kunci.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{aman}%"


def baca_angka(mentah, label, minimal=0, maksimal=None):
    """Mengubah teks menjadi bilangan bulat, dengan pesan error yang jelas."""
    mentah = (mentah or "").strip()
    if not mentah:
        raise ErrorValidasi(f"{label} wajib diisi.")
    if not re.fullmatch(r"-?[0-9]+", mentah):
        raise ErrorValidasi(f"{label} harus berupa angka bulat, tanpa huruf, titik, atau koma.")
    if len(mentah.lstrip("-")) > 12:
        raise ErrorValidasi(f"{label} terlalu besar.")
    nilai = int(mentah)
    if nilai < minimal:
        raise ErrorValidasi(f"{label} minimal {angka_indo(minimal)}.")
    if maksimal is not None and nilai > maksimal:
        raise ErrorValidasi(f"{label} maksimal {angka_indo(maksimal)}.")
    return nilai


def baca_tanggal(mentah, label):
    """Mengubah 'YYYY-MM-DD' menjadi date. Teks kosong menghasilkan None."""
    mentah = (mentah or "").strip()
    if not mentah:
        return None
    try:
        return datetime.strptime(mentah, "%Y-%m-%d").date()
    except ValueError:
        raise ErrorValidasi(f"{label} tidak valid. Pilih tanggal dari kalender.")


def _coba(galat, fungsi, *argumen, **opsi):
    """Menjalankan fungsi validasi; bila gagal, pesannya dicatat dan None dikembalikan."""
    try:
        return fungsi(*argumen, **opsi)
    except ErrorValidasi as error:
        galat.append(str(error))
        return None


def validasi_produk(form, produk_baru=True):
    """Memeriksa seluruh isian form produk sekaligus.

    Mengembalikan (data, daftar_galat). Semua galat dikumpulkan agar pengguna
    bisa memperbaiki semuanya dalam satu kali kirim.
    """
    galat = []
    data = {}

    if produk_baru:
        kode = bersihkan_teks(form.get("kode_produk")).upper()
        if not kode:
            galat.append("Kode produk wajib diisi.")
        elif not POLA_KODE_PRODUK.match(kode):
            galat.append("Kode produk 3 sampai 20 karakter: huruf besar, angka, atau tanda hubung (contoh: PRD016).")
        data["kode_produk"] = kode

    nama = bersihkan_teks(form.get("nama_produk"))
    if not nama:
        galat.append("Nama produk wajib diisi.")
    elif len(nama) < 2:
        galat.append("Nama produk minimal 2 karakter.")
    elif len(nama) > 100:
        galat.append("Nama produk maksimal 100 karakter.")
    data["nama_produk"] = nama

    merek = bersihkan_teks(form.get("merek")) or "Tanpa Merek"
    if len(merek) > 50:
        galat.append("Merek maksimal 50 karakter.")
    data["merek"] = merek

    if not (form.get("kategori_id") or "").strip():
        galat.append("Kategori wajib dipilih.")
        data["kategori_id"] = None
    else:
        data["kategori_id"] = _coba(galat, baca_angka, form.get("kategori_id"), "Kategori", minimal=1)
    data["harga"] = _coba(galat, baca_angka, form.get("harga"), "Harga", maksimal=BATAS_HARGA)
    data["stok"] = _coba(galat, baca_angka, form.get("stok"), "Stok", maksimal=BATAS_STOK)
    return data, galat


def validasi_nama_kategori(teks):
    """Mengembalikan nama kategori yang sudah dibersihkan, atau melempar ErrorValidasi."""
    nama = bersihkan_teks(teks)
    if not nama:
        raise ErrorValidasi("Nama kategori wajib diisi.")
    if len(nama) < 2:
        raise ErrorValidasi("Nama kategori minimal 2 karakter.")
    if len(nama) > 40:
        raise ErrorValidasi("Nama kategori maksimal 40 karakter.")
    return nama


def baca_keranjang(teks):
    """Mengubah '3:2,5:1' (id produk:jumlah) menjadi {3: 2, 5: 1}.

    Produk yang muncul dua kali dijumlahkan agar pengecekan stok akurat.
    """
    jumlah_per_produk = {}
    for bagian in (teks or "").split(","):
        bagian = bagian.strip()
        if not bagian:
            continue
        try:
            id_teks, jumlah_teks = bagian.split(":")
            id_produk, jumlah = int(id_teks), int(jumlah_teks)
        except ValueError:
            raise ErrorValidasi("Data keranjang tidak valid. Muat ulang halaman Kasir lalu coba lagi.")
        if jumlah <= 0:
            raise ErrorValidasi("Jumlah pembelian harus lebih dari 0.")
        jumlah_per_produk[id_produk] = jumlah_per_produk.get(id_produk, 0) + jumlah
    if not jumlah_per_produk:
        raise ErrorValidasi("Keranjang masih kosong. Pilih minimal satu produk.")
    return jumlah_per_produk


def hitung_diskon(subtotal, jenis, nilai):
    """Menghitung potongan harga dalam Rupiah dan memvalidasinya di sisi server.

    - 'tanpa'   : tidak ada diskon.
    - 'persen'  : 1 sampai 100 persen dari subtotal, dibulatkan ke bawah.
    - 'nominal' : potongan Rupiah tetap, tidak boleh melebihi subtotal.
    Diskon tidak pernah membuat total menjadi negatif.
    """
    if jenis == "tanpa":
        return 0
    if jenis == "persen":
        if not 1 <= nilai <= 100:
            raise ErrorValidasi("Diskon persen harus antara 1 dan 100.")
        return subtotal * nilai // 100
    if jenis == "nominal":
        if nilai < 1:
            raise ErrorValidasi("Diskon nominal minimal Rp1.")
        if nilai > subtotal:
            raise ErrorValidasi(f"Diskon nominal tidak boleh melebihi subtotal ({rupiah(subtotal)}).")
        return nilai
    raise ErrorValidasi("Jenis diskon tidak dikenal.")
