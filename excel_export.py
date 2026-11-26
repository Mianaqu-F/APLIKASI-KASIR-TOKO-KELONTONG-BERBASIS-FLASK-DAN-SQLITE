"""Membuat laporan penjualan Excel (OpenPyXL) dengan tiga worksheet."""
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

FORMAT_RUPIAH = '"Rp"#,##0'
WARNA_HEADER = "2038A6"   # biru tinta, sama dengan warna utama aplikasi
WARNA_TOTAL = "FFF3B0"    # kuning stabilo
GARIS = Side(style="thin", color="D9DEEF")


def _rapikan_sheet(sheet, jumlah_data, kolom_rupiah, baris_total=False):
    """Memberi gaya header, garis, format Rupiah, lebar kolom, filter, dan freeze pane."""
    jumlah_kolom = sheet.max_column
    huruf_akhir = get_column_letter(jumlah_kolom)

    for sel in sheet[1]:
        sel.font = Font(bold=True, color="FFFFFF")
        sel.fill = PatternFill("solid", fgColor=WARNA_HEADER)
        sel.alignment = Alignment(vertical="center", wrap_text=True)
    sheet.row_dimensions[1].height = 24
    sheet.freeze_panes = "A2"

    for baris in sheet.iter_rows(min_row=2):
        for sel in baris:
            sel.border = Border(bottom=GARIS)
            if sel.column in kolom_rupiah:
                sel.number_format = FORMAT_RUPIAH

    if baris_total:
        for sel in sheet[sheet.max_row]:
            sel.font = Font(bold=True)
            sel.fill = PatternFill("solid", fgColor=WARNA_TOTAL)

    # Filter hanya mencakup baris data, bukan baris total.
    if jumlah_data:
        sheet.auto_filter.ref = f"A1:{huruf_akhir}{jumlah_data + 1}"

    for kolom in sheet.columns:
        panjang = max(
            len(str(sel.value)) for sel in kolom
            if sel.value is not None and not str(sel.value).startswith("=")
        ) if any(sel.value is not None for sel in kolom) else 10
        sheet.column_dimensions[get_column_letter(kolom[0].column)].width = min(max(panjang + 3, 12), 34)


def buat_laporan_excel(folder, nama_toko, transaksi, detail, rekap_produk):
    """Menyimpan laporan ke `folder` dan mengembalikan nama file.

    transaksi    : baris dari tabel transaksi (sudah terfilter).
    detail       : baris detail penjualan untuk transaksi tersebut.
    rekap_produk : hasil SUM per produk (worksheet rekap).
    """
    buku = Workbook()
    buku.properties.title = f"Laporan Penjualan {nama_toko}"
    buku.properties.creator = f"SmartPOS {nama_toko}"

    # ---- Worksheet 1: ringkasan transaksi ----
    ringkasan = buku.active
    ringkasan.title = "Ringkasan Transaksi"
    ringkasan.append(["Nomor", "Kode transaksi", "Tanggal", "Subtotal", "Diskon", "Total harga", "Jumlah bayar", "Kembalian"])
    for nomor, baris in enumerate(transaksi, 1):
        ringkasan.append([
            nomor, baris["kode_transaksi"], baris["tanggal_transaksi"],
            baris["total_harga"] + baris["diskon"], baris["diskon"],
            baris["total_harga"], baris["jumlah_bayar"], baris["kembalian"],
        ])
    jumlah = len(transaksi)
    if jumlah:
        ringkasan.append([None, None, "Total pendapatan"] + [f"=SUM({huruf}2:{huruf}{jumlah + 1})" for huruf in "DEF"])
    _rapikan_sheet(ringkasan, jumlah, kolom_rupiah={4, 5, 6, 7, 8}, baris_total=bool(jumlah))

    # ---- Worksheet 2: detail penjualan ----
    sheet_detail = buku.create_sheet("Detail Penjualan")
    sheet_detail.append(["Kode transaksi", "Tanggal", "Kode produk", "Nama produk", "Merek", "Harga satuan", "Jumlah", "Subtotal"])
    for baris in detail:
        sheet_detail.append(list(baris))
    _rapikan_sheet(sheet_detail, len(detail), kolom_rupiah={6, 8})

    # ---- Worksheet 3: rekap penjualan per produk ----
    sheet_rekap = buku.create_sheet("Rekap per Produk")
    sheet_rekap.append(["Peringkat", "Kode produk", "Nama produk", "Merek", "Kategori", "Jumlah transaksi", "Total terjual", "Nilai penjualan"])
    for peringkat, baris in enumerate(rekap_produk, 1):
        sheet_rekap.append([
            peringkat, baris["kode_produk"], baris["nama_produk"], baris["merek"],
            baris["nama_kategori"], baris["jumlah_transaksi"], baris["total_terjual"], baris["total_penjualan"],
        ])
    jumlah_rekap = len(rekap_produk)
    if jumlah_rekap:
        sheet_rekap.append([None, None, "Total", None, None] + [f"=SUM({huruf}2:{huruf}{jumlah_rekap + 1})" for huruf in "FGH"])
    _rapikan_sheet(sheet_rekap, jumlah_rekap, kolom_rupiah={8}, baris_total=bool(jumlah_rekap))

    nama_file = "laporan_penjualan_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".xlsx"
    buku.save(folder / nama_file)
    return nama_file
