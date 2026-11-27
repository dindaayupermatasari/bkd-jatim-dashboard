---
fitur: kualitas_data
judul: Kualitas Data
---
## Fungsi halaman Kualitas Data
Halaman Kualitas Data memeriksa kelengkapan dan kewajaran data kepegawaian pada tiga tabel: data PNS, PPPK penuh waktu, dan PPPK paruh waktu. Tujuannya agar kekurangan data cepat ditemukan dan diperbaiki sebelum dipakai untuk analisis, karena kualitas data mempengaruhi akurasi proyeksi pensiun dan skor OPD.

## Field yang diperiksa
Empat field diperiksa: Tingkat Pendidikan, TMT BUP (prediksi pensiun), OPD atau unit kerja, dan Nama Jabatan. Untuk tiap field, halaman menampilkan jumlah data terisi, kosong, dan anomali. Data tanggal BUP dibedakan antara yang benar-benar kosong dan yang formatnya rusak (misalnya 00:00:00, #N/A, atau 0000-00-00 pada file mentah).

## Prioritas perbaikan data
Kartu Prioritas Perbaikan Data menyarankan tindakan per field, misalnya mengunggah ijazah digital untuk pendidikan yang kosong atau sinkronisasi dengan SAPK BKN untuk tanggal BUP yang kosong atau tidak valid.

## Dampak ke fitur lain
Pegawai yang tanggal BUP-nya kosong atau rusak tidak bisa dihitung pada Proyeksi Pensiun dan statistik pensiun lain, tetapi tetap dihitung sebagai pegawai pada total jumlah.
