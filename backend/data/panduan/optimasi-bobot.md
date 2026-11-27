---
fitur: optimasi_bobot
judul: Simulator Optimasi Bobot Kriteria
---
## Fungsi Simulator Optimasi Bobot Kriteria
Simulator ini mencari bobot lima kriteria skor OPD (usia, BUP, jenis jabatan, klaster, generasi) yang paling membedakan satu OPD dari OPD lain. Bobot yang baik membuat skor OPD tersebar sehingga OPD kritis dan OPD aman terlihat jelas bedanya; bobot yang membuat semua skor mepet tidak berguna untuk menentukan prioritas.

## Tujuan dan batasan optimasi
Tujuan optimasi adalah memaksimalkan variansi skor komposit antar OPD. Batasannya: total bobot harus 100 dan tiap bobot berada antara 5 dan 60. Sub-skor tiap OPD dihitung sekali dari database, lalu algoritma hanya mengubah bobot di memori sehingga prosesnya cepat. Algoritma yang tersedia antara lain Genetic Algorithm dengan parameter ukuran populasi, jumlah generasi, dan laju mutasi.

## Hubungan dengan Perbandingan Antar OPD
Bobot bawaan di halaman Perbandingan Antar OPD (usia 30, BUP 25, jenis jabatan 20, generasi 15, klaster 10) adalah angka sementara yang belum divalidasi formal. Hasil simulator ini dapat menjadi masukan untuk menetapkan bobot yang lebih tepat.
