/* Logika halaman Kasir: keranjang, diskon, dan pembayaran.
   Ini hanya membantu tampilan. Server tetap menghitung ulang harga, stok, dan diskon. */
document.addEventListener('DOMContentLoaded', () => {
  'use strict';

  const form = document.getElementById('form-kasir');
  if (!form) return;

  const $ = (id) => document.getElementById(id);
  const rupiah = (n) => 'Rp' + Math.trunc(n).toLocaleString('id-ID');
  const keranjang = new Map(); // id produk -> {id, nama, harga, stok, jumlah}
  let peringatan = '';

  const el = {
    data: $('data-keranjang'), daftar: $('daftar-keranjang'), kosong: $('keranjang-kosong'),
    subtotal: $('angka-subtotal'), barisDiskon: $('baris-diskon'), angkaDiskon: $('angka-diskon'),
    total: $('angka-total'), kembalian: $('angka-kembalian'), pesan: $('pesan-bayar'),
    jenisDiskon: $('diskon-jenis'), nilaiDiskon: $('diskon-nilai'), labelDiskon: $('label-diskon'),
    bayar: $('jumlah-bayar'), tombol: $('tombol-simpan'),
    cari: $('cari-produk'), grid: $('grid-produk'), tidakKetemu: $('tidak-ketemu'),
  };
  const labelTombol = el.tombol.innerHTML;

  // ---------- Diskon (cermin dari aturan di server) ----------
  function periksaDiskon(subtotal) {
    const jenis = el.jenisDiskon.value;
    if (jenis === 'tanpa') return { diskon: 0, galat: '' };
    const teks = el.nilaiDiskon.value.trim();
    if (teks === '') return { diskon: 0, galat: 'Isi nilai diskon, atau pilih "Tanpa diskon".' };
    const nilai = Number(teks);
    if (!Number.isInteger(nilai) || nilai < 1) return { diskon: 0, galat: 'Nilai diskon harus angka bulat minimal 1.' };
    if (jenis === 'persen') {
      if (nilai > 100) return { diskon: 0, galat: 'Diskon persen maksimal 100.' };
      return { diskon: Math.floor((subtotal * nilai) / 100), galat: '' };
    }
    if (nilai > subtotal) return { diskon: 0, galat: 'Diskon nominal melebihi subtotal.' };
    return { diskon: nilai, galat: '' };
  }

  function aturInputDiskon() {
    const jenis = el.jenisDiskon.value;
    el.nilaiDiskon.disabled = jenis === 'tanpa';
    if (jenis === 'tanpa') {
      el.nilaiDiskon.value = '';
      el.nilaiDiskon.placeholder = 'Pilih jenis diskon dulu';
      el.labelDiskon.textContent = 'Nilai diskon';
    } else if (jenis === 'persen') {
      el.nilaiDiskon.max = 100;
      el.nilaiDiskon.placeholder = '1 sampai 100';
      el.labelDiskon.textContent = 'Diskon (persen)';
    } else {
      el.nilaiDiskon.removeAttribute('max');
      el.nilaiDiskon.placeholder = 'Potongan dalam Rupiah';
      el.labelDiskon.textContent = 'Diskon (Rupiah)';
    }
  }

  // ---------- Tampilan keranjang ----------
  function buat(tag, kelas, teks) {
    const node = document.createElement(tag);
    if (kelas) node.className = kelas;
    if (teks !== undefined) node.textContent = teks; // textContent: nama produk tidak pernah dibaca sebagai HTML
    return node;
  }

  function tombolStepper(aksi, id, ikon, label, nonaktif) {
    const tombol = buat('button', aksi === 'hapus' ? 'hapus' : '');
    tombol.type = 'button';
    tombol.dataset.aksi = aksi;
    tombol.dataset.id = id;
    tombol.setAttribute('aria-label', label);
    tombol.disabled = Boolean(nonaktif);
    tombol.append(buat('i', 'bi ' + ikon));
    return tombol;
  }

  function barisKeranjang(item) {
    const baris = buat('div', 'baris-keranjang');
    const kiri = buat('div');
    const stepper = buat('div', 'stepper');
    stepper.append(
      tombolStepper('kurang', item.id, 'bi-dash', 'Kurangi jumlah ' + item.nama),
      buat('span', 'qty', String(item.jumlah)),
      tombolStepper('tambah', item.id, 'bi-plus', 'Tambah jumlah ' + item.nama, item.jumlah >= item.stok),
      tombolStepper('hapus', item.id, 'bi-x-lg', 'Hapus ' + item.nama + ' dari nota')
    );
    kiri.append(buat('div', 'nama', item.nama), buat('div', 'rincian', rupiah(item.harga) + ' x ' + item.jumlah), stepper);
    baris.append(kiri, buat('div', 'subtotal', rupiah(item.harga * item.jumlah)));
    return baris;
  }

  function perbarui() {
    el.daftar.replaceChildren(...[...keranjang.values()].map(barisKeranjang));
    el.kosong.hidden = keranjang.size > 0;

    const subtotal = [...keranjang.values()].reduce((jumlah, i) => jumlah + i.harga * i.jumlah, 0);
    const { diskon, galat } = periksaDiskon(subtotal);
    const total = subtotal - diskon;
    const adaBayar = el.bayar.value.trim() !== '';
    const bayar = adaBayar ? Math.max(parseInt(el.bayar.value, 10) || 0, 0) : 0;

    el.subtotal.textContent = rupiah(subtotal);
    el.barisDiskon.hidden = diskon === 0;
    el.angkaDiskon.textContent = '-' + rupiah(diskon);
    el.total.textContent = rupiah(total);
    el.kembalian.textContent = rupiah(Math.max(bayar - total, 0));
    el.data.value = [...keranjang.values()].map((i) => i.id + ':' + i.jumlah).join(',');

    // Pesan status: satu pesan paling penting dalam satu waktu
    let pesan = '';
    let siap = false;
    if (keranjang.size === 0) {
      pesan = '';
    } else if (galat) {
      pesan = galat;
    } else if (!adaBayar) {
      pesan = 'Masukkan jumlah uang yang dibayar.';
    } else if (bayar < total) {
      pesan = 'Uang kurang ' + rupiah(total - bayar) + ' dari total.';
    } else {
      pesan = 'Siap disimpan.';
      siap = true;
    }
    if (peringatan) pesan = peringatan;
    el.pesan.textContent = pesan;
    el.pesan.className = 'small mt-1 ' + (siap && !peringatan ? 'text-success fw-semibold' : 'text-danger');
    el.tombol.disabled = !siap;
  }

  // ---------- Aksi pengguna ----------
  function tambah(id, nama, harga, stok) {
    const item = keranjang.get(id) || { id, nama, harga, stok, jumlah: 0 };
    if (item.jumlah >= item.stok) {
      peringatan = 'Stok ' + item.nama + ' hanya ' + item.stok + '.';
    } else {
      item.jumlah += 1;
      peringatan = '';
    }
    keranjang.set(id, item);
    perbarui();
  }

  if (el.grid) {
    el.grid.addEventListener('click', (event) => {
      const tile = event.target.closest('.produk-tile');
      if (!tile) return;
      tambah(tile.dataset.id, tile.dataset.nama, Number(tile.dataset.harga), Number(tile.dataset.stok));
    });
  }

  el.daftar.addEventListener('click', (event) => {
    const tombol = event.target.closest('button[data-aksi]');
    if (!tombol) return;
    const item = keranjang.get(tombol.dataset.id);
    if (!item) return;
    peringatan = '';
    if (tombol.dataset.aksi === 'hapus') keranjang.delete(item.id);
    if (tombol.dataset.aksi === 'kurang') {
      item.jumlah -= 1;
      if (item.jumlah <= 0) keranjang.delete(item.id);
    }
    if (tombol.dataset.aksi === 'tambah' && item.jumlah < item.stok) item.jumlah += 1;
    perbarui();
  });

  if (el.cari) {
    el.cari.addEventListener('input', () => {
      const kata = el.cari.value.trim().toLowerCase();
      let tampil = 0;
      el.grid.querySelectorAll('.produk-tile').forEach((tile) => {
        const cocok = !kata || tile.dataset.cari.includes(kata);
        tile.hidden = !cocok;
        if (cocok) tampil += 1;
      });
      el.tidakKetemu.classList.toggle('d-none', tampil > 0);
    });
  }

  document.getElementById('pas-bayar').addEventListener('click', (event) => {
    const tombol = event.target.closest('button[data-bayar]');
    if (!tombol) return;
    const subtotal = [...keranjang.values()].reduce((jumlah, i) => jumlah + i.harga * i.jumlah, 0);
    const { diskon } = periksaDiskon(subtotal);
    el.bayar.value = tombol.dataset.bayar === 'pas' ? subtotal - diskon : tombol.dataset.bayar;
    perbarui();
  });

  el.jenisDiskon.addEventListener('change', () => { aturInputDiskon(); perbarui(); });
  el.nilaiDiskon.addEventListener('input', perbarui);
  el.bayar.addEventListener('input', perbarui);

  form.addEventListener('submit', (event) => {
    if (keranjang.size === 0 || el.tombol.disabled) {
      event.preventDefault();
      return;
    }
    // Cegah klik ganda yang bisa membuat transaksi dobel
    el.tombol.disabled = true;
    el.tombol.textContent = 'Menyimpan...';
  });

  // Saat pengguna menekan "kembali" di browser, kembalikan tombol ke keadaan normal
  window.addEventListener('pageshow', (event) => {
    if (event.persisted) {
      el.tombol.innerHTML = labelTombol;
      perbarui();
    }
  });

  aturInputDiskon();
  perbarui();
});
