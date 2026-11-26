/* Skrip umum SmartPOS: konfirmasi hapus dan tooltip. JavaScript murni, tanpa library tambahan. */
document.addEventListener('DOMContentLoaded', () => {
  'use strict';

  // Tooltip Bootstrap (dipakai mis. pada tombol Hapus kategori yang dinonaktifkan)
  if (window.bootstrap) {
    document.querySelectorAll('[data-bs-toggle="tooltip"]').forEach((el) => new bootstrap.Tooltip(el));
  }

  // Konfirmasi: setiap <form data-konfirmasi="pesan"> meminta persetujuan sebelum dikirim.
  const modalEl = document.getElementById('modal-konfirmasi');
  const teksEl = document.getElementById('teks-konfirmasi');
  const tombolYa = document.getElementById('tombol-ya');
  const modal = modalEl && window.bootstrap ? new bootstrap.Modal(modalEl) : null;
  let formMenunggu = null;

  function kirim(form) {
    form.dataset.sudahKonfirmasi = '1';
    form.submit(); // submit() tidak memicu event 'submit' lagi, jadi tidak terjadi perulangan
  }

  document.addEventListener('submit', (event) => {
    const form = event.target;
    const pesan = form.dataset ? form.dataset.konfirmasi : null;
    if (!pesan || form.dataset.sudahKonfirmasi === '1') return;

    event.preventDefault();
    if (!modal) {                 // cadangan bila Bootstrap gagal dimuat (mis. tanpa internet)
      if (window.confirm(pesan)) kirim(form);
      return;
    }
    formMenunggu = form;
    teksEl.textContent = pesan;
    modal.show();
  });

  if (tombolYa) {
    tombolYa.addEventListener('click', () => {
      if (formMenunggu) kirim(formMenunggu);
    });
  }
});
