# SmartPOS Lentera

SmartPOS Lentera adalah pengembangan dari project awal **SmartPOS** (praktikum Flask dan SQLite) menjadi aplikasi kasir untuk toko kelontong fiktif **Toko Lentera**. Aplikasi mengelola produk, kategori, transaksi penjualan, laporan, ekspor Excel, dan backup database.

> Dikembangkan oleh: **[isi nama / kelompok]** | Mata kuliah: **[isi mata kuliah]**

## Teknologi

Python, Flask, Jinja2, SQLite lewat modul bawaan `sqlite3`, Bootstrap 5 dengan CSS buatan sendiri, JavaScript murni, dan OpenPyXL. Tidak ada ORM/SQLAlchemy, MySQL/PostgreSQL, React/Vue/Angular, Node.js, maupun npm.

## Pengembangan yang dikerjakan

Tugas meminta minimal 3 pengembangan (minimal 1 dari kategori fitur/database). Project ini mengerjakan **8 dari 12** pilihan:

| No. tugas | Pengembangan | Lokasi utama |
|---|---|---|
| 6 | **Field merek/supplier** pada tabel `produk`, tampil di daftar, form, pencarian, kasir, dan Excel. Database lama dimigrasi otomatis (`ALTER TABLE`) tanpa kehilangan data. | `schema.sql`, `init_db.py`, `produk*.html` |
| 4 | **Diskon transaksi** (persen atau nominal) dengan validasi backend. Disimpan di kolom `diskon_jenis`, `diskon_nilai`, `diskon`. | `helpers.hitung_diskon()`, route `checkout` |
| 2 | **Lima produk terlaris** memakai `SUM()`, `GROUP BY`, `ORDER BY`, `LIMIT`. Tampil di Dashboard dan Laporan. | `produk_terlaris()` di `app.py` |
| 3 | **Ringkasan dan grafik pendapatan per tanggal** (grafik batang HTML+CSS murni). Ada di Dashboard (7 hari) dan halaman Laporan (rentang bebas). | `pendapatan_per_tanggal()`, `laporan.html` |
| 5 | **Worksheet "Rekap per Produk"** pada ekspor Excel, selain worksheet ringkasan dan detail. | `excel_export.py`, route `export_excel` |
| 1 | **Filter produk berdasarkan rentang harga** (minimum dan/atau maksimum). | route `produk`, `produk.html` |
| 12 | **Validasi form lebih lengkap**: semua galat ditampilkan sekaligus, isian tidak hilang saat gagal, batas nilai, format kode, nama ganda tanpa membedakan huruf besar/kecil. | `helpers.py` |
| 10 | **Identitas visual sendiri** bertema "Buku Kas" (lihat di bawah). | `static/css/style.css`, `templates/` |

Tambahan di luar daftar: halaman **Laporan** yang rapi untuk dicetak (kop laporan, ringkasan, rincian harian), struk bergaya nota dengan stempel LUNAS, pencarian cepat di Kasir, tombol +/- jumlah di keranjang, tombol uang pas, halaman 404, dan data contoh opsional.

### Perbaikan pada project awal
- Isian form produk tidak hilang lagi saat validasi gagal.
- Nama kategori kosong sebelumnya bisa tersimpan saat edit; sekarang ditolak.
- Nama produk di keranjang Kasir dimasukkan sebagai teks (bukan `innerHTML`), sehingga aman dari XSS.
- Tanggal pada halaman Backup tampil terbaca, bukan angka mentah.
- Koneksi database selalu ditutup (`with buka_koneksi()`), dan pencarian `LIKE` memperlakukan `%` dan `_` apa adanya.
- Kode `app.py` dirapikan: satu statement per baris, fungsi dibagi ke `helpers.py` dan `excel_export.py`.

## Identitas visual: "Buku Kas"

Tampilan mengambil suasana buku kas dan nota di toko kelontong:

- **Latar kertas kotak-kotak** seperti buku kas.
- **Biru tinta bolpoin** (`#2038A6`) sebagai warna utama, **kuning stabilo** (`#FFE45C`) untuk penanda (menu aktif, angka penting, bar hari ini), dan **merah stempel** (`#D93A2F`) untuk bahaya, stok rendah, dan stempel LUNAS.
- **Tipografi**: Bricolage Grotesque untuk judul dan angka besar, Plus Jakarta Sans untuk teks dan tabel.
- **Nota bertepi bergerigi** pada keranjang Kasir dan struk, sebagai elemen paling khas.
- Tabel bergaya buku besar, empty state untuk setiap daftar, dan konfirmasi hapus lewat modal.

## Menjalankan aplikasi

Windows:

```bash
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python init_db.py
python app.py
```

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python init_db.py
python app.py
```

Buka **http://127.0.0.1:5000**. Aplikasi hanya berjalan lokal. Secret key development dapat diganti lewat variabel lingkungan `SMARTPOS_SECRET_KEY`.

`init_db.py` aman dijalankan berulang kali: membuat tabel bila belum ada, menambah kolom baru pada database lama, dan mengisi data awal tanpa menggandakan data. Jika `app.py` dijalankan tanpa database, database dibuat otomatis.

**Data contoh (opsional)** agar grafik dan laporan langsung terisi saat demo:

```bash
python data_contoh.py
```

Untuk memulai dari awal lagi: hapus `database/smartpos.db`, lalu jalankan `python init_db.py`.

> Halaman memuat Bootstrap, ikon, dan font dari CDN, jadi perlu koneksi internet. Tanpa internet aplikasi tetap berfungsi, tetapi tampilan memakai font dan gaya cadangan.

## Struktur project

```
smartpos/
├── app.py            # route Flask dan query SQL (berkomentar)
├── helpers.py        # format Rupiah/tanggal, validasi input, hitung diskon
├── excel_export.py   # pembuat laporan Excel (3 worksheet)
├── database.py       # koneksi SQLite
├── schema.sql        # struktur tabel
├── init_db.py        # schema + migrasi database lama + data awal
├── data_contoh.py    # transaksi contoh (opsional)
├── templates/        # tampilan Jinja2 (+ _macros.html)
├── static/           # css/style.css, js/script.js, js/kasir.js
├── database/         # smartpos.db
├── exports/          # hasil ekspor Excel
└── backups/          # salinan database
```

## Database

Relasi: `kategori 1-N produk`, `transaksi 1-N detail_transaksi`, `produk 1-N detail_transaksi`. Harga selalu **INTEGER Rupiah**. Detail transaksi menyimpan snapshot nama dan harga agar riwayat tidak berubah saat produk diedit.

| Tabel | Kolom baru | Keterangan |
|---|---|---|
| `produk` | `merek` | Teks, bawaan `'Tanpa Merek'`. |
| `transaksi` | `diskon_jenis` | `'tanpa'`, `'persen'`, atau `'nominal'` (dibatasi `CHECK`). |
| `transaksi` | `diskon_nilai` | Angka yang diinput kasir (persen atau Rupiah). |
| `transaksi` | `diskon` | Potongan akhir dalam Rupiah. Subtotal sebelum diskon = `total_harga + diskon`. |

## Aturan diskon (divalidasi di server)

- **Persen**: bilangan bulat 1-100, potongan dibulatkan ke bawah.
- **Nominal**: minimal Rp1 dan tidak boleh melebihi subtotal.
- Total tidak pernah negatif. Harga selalu dihitung ulang dari database, bukan dari data yang dikirim browser.
- Validasi di JavaScript hanya membantu tampilan; keputusan akhir ada di `helpers.hitung_diskon()`.

## Query utama

| Fitur | Teknik SQL |
|---|---|
| Daftar produk | `INNER JOIN` produk-kategori, `LIKE ? ESCAPE`, filter harga `>= ?` dan `<= ?` |
| Kategori | `LEFT JOIN` + `COUNT` + `GROUP BY` |
| Dashboard | `COUNT`, `SUM`, `ORDER BY`, `LIMIT` |
| Produk terlaris | `JOIN` 3 tabel, `SUM(jumlah)`, `GROUP BY`, `ORDER BY ... DESC`, `LIMIT 5` |
| Pendapatan per tanggal | `GROUP BY date(tanggal_transaksi)`, `SUM`, `COUNT`, `BETWEEN ? AND ?` |
| Rekap Excel per produk | `GROUP BY` produk, `COUNT(DISTINCT ...)`, `SUM`, `IN (?,?,...)` |
| Checkout | `BEGIN IMMEDIATE`, cek stok, `INSERT`, `UPDATE ... AND stok >= ?`, `commit()` / `rollback()` |

Semua query memakai parameterized query (`?`). Potongan SQL yang disusun dinamis (klausa `WHERE` filter, urutan `ORDER BY`, dan jumlah tanda tanya pada `IN (...)`) hanya berasal dari teks tetap di dalam kode; urutan `ORDER BY` dibatasi daftar putih, dan semua nilai dari pengguna selalu dikirim sebagai parameter.

## Kesesuaian dengan ketentuan tugas

Teknis: Python + Flask, `sqlite3` bawaan, tanpa ORM atau database server, tanpa framework JS/Node/npm, query langsung dengan parameter, Bootstrap 5 + CSS sendiri, antarmuka berbahasa Indonesia, harga INTEGER Rupiah, berjalan di `127.0.0.1`, komentar pada query penting, dan seluruh fitur utama awal (CRUD, kasir, riwayat, struk, ekspor, backup) tetap ada.

Desain: navigasi dikelompokkan dengan penanda halaman aktif, label form jelas (`<label for>` dan teks bantuan), pesan sukses/gagal berikon dan berwarna, tabel dibungkus `table-responsive`, tombol hapus selalu meminta konfirmasi (dinonaktifkan bila kategori masih dipakai), empty state di semua daftar, warna dan tipografi konsisten lewat token CSS, dan identitas visual sendiri.

## Troubleshooting dan batasan

- Database belum ada: jalankan `python init_db.py`.
- Modul belum ada: aktifkan virtual environment, lalu `python -m pip install -r requirements.txt`.
- Port 5000 terpakai: ubah `port=5000` di bagian bawah `app.py`.
- Batasan: aplikasi untuk pembelajaran lokal; belum ada login, restore backup otomatis, pembatalan transaksi, pembayaran online, printer fisik, atau pengamanan multi-user untuk produksi.

Referensi: *Automate the Boring Stuff with Python, 3rd Edition*, Chapter 16, SQLite Databases: https://automatetheboringstuff.com/3e/chapter16.html
