# Laporan evaluasi end-to-end (judge-only)

Lulus: 24/26 = 92%   (interval 95%: 76%-98%)
Catatan: n=26 masih kecil; rentang di atas lebih jujur daripada angka tunggal.

| kategori | lulus | total |
|---|---:|---:|
| jumlah | 3 | 4 |
| sebaran | 2 | 2 |
| statistik | 2 | 2 |
| hitungan | 1 | 1 |
| pensiun | 1 | 1 |
| percakapan | 1 | 1 |
| dokumen | 2 | 2 |
| batas | 6 | 6 |
| peraturan | 6 | 7 |

Grounded (semua angka ada di konteks): 16/20
Penolakan benar pada pertanyaan di luar cakupan: 6/6

Diagnosis kegagalan (dari mana asalnya):
  GENERASI          1x  bukti ADA di konteks tetapi jawaban tidak memakainya -> periksa prompt jawaban / model
  GENERASI_MENOLAK  1x  bukti ADA di konteks, tetapi chatbot menjawab 'tidak ada data' -> periksa prompt / dokumen pengganggu
Latensi: rata-rata 13.9s | p50 12.9s | p95 27.9s | maks 29.1s
Judge: faithfulness 4.85/5 | relevansi 4.85/5 (n=26)

--- GAGAL: pns_p (jumlah), lulus 0/1 ---
Q: Berapa PNS perempuan?
A: Data yang tersedia hanya menyebutkan jumlah PNS per klaster (misalnya ADMINISTRATOR 460 orang, PENGAWAS 827 orang, JF GURU 18.429 orang, PELAKSANA 7.581 orang, JF PARAMEDIS 4.072 orang, JF TEKNIS 3.408 orang) dan jumlah perempuan pada satu OPD (DINAS PEMBERDAYAAN PEREMPUAN … 36 perempuan). Tidak ada data total jumlah PNS perempuan secara keseluruhan. Jadi jumlah PNS perempuan tidak dapat dihitung 
Alasan: angka 19180 atau 19179 tidak ada di jawaban; memuat frasa terlarang ['tidak dapat', 'tidak ada data'] (angka mungkin ada, tetapi jawabannya menolak/salah label)
Diagnosis: GENERASI_MENOLAK
Rencana: {"queries": [{"metric": "count", "filters": [{"column": "sumber", "op": "eq", "value": "pns"}, {"column": "jenis_kelamin", "op": "eq", "value": "P"}]}], "search": "Berapa PNS perempuan?", "search_filter": null}

--- GAGAL: talenta_kotak (peraturan), lulus 0/1 ---
Q: Berapa kategori dalam Kotak Manajemen Talenta?
A: Ada 9 kategori dalam Kotak Manajemen Talenta.
Alasan: tidak menyebut peraturan/pasal acuan (62 tahun 2023 dsb.)
Diagnosis: GENERASI
Rencana: {"queries": [], "search": "jumlah kategori dalam Kotak Manajemen Talenta", "search_filter": {"type": "panduan_fitur"}}
