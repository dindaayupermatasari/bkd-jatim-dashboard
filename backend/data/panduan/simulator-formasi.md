---
fitur: simulator_formasi
judul: Simulator Alokasi Formasi
---
## Fungsi Simulator Alokasi Formasi
Simulator ini membantu membagi sejumlah kuota formasi (jumlah pegawai baru yang akan diangkat) ke OPD-OPD agar alokasinya paling bermanfaat. Pengguna mengisi kuota (default 1.000, rentang 50 sampai 100.000), memilih metode, lalu simulator menampilkan jumlah formasi per OPD. Alokasi tidak pernah melebihi kekurangan pegawai (kekurangan ABK) OPD tersebut dan total alokasi tidak melebihi kuota.

## Cara simulator menilai alokasi
Setiap OPD diberi bobot berdasarkan skor risikonya: makin berisiko (skor rendah), makin besar bobotnya. Manfaat sebuah alokasi dihitung dari proporsi kekurangan yang terpenuhi, dikalikan bobot risiko dan skala kebutuhan, dengan akar kuadrat sehingga formasi pertama bernilai lebih tinggi daripada formasi berikutnya. Akibatnya alokasi menyebar dan tidak menumpuk di satu OPD.

## Tiga metode: Greedy, Genetic Algorithm, Simulated Annealing
Greedy menambah formasi satu per satu ke OPD dengan tambahan manfaat terbesar dan untuk model ini menghasilkan solusi optimal sehingga dipakai sebagai acuan. Genetic Algorithm (parameter populasi, generasi, laju mutasi) dan Simulated Annealing (parameter suhu awal, laju pendinginan, iterasi) adalah metaheuristik pembanding yang diharapkan mendekati hasil Greedy, bukan melampauinya.

## Dasar hukum terkait formasi
Penetapan kebutuhan dan pengadaan ASN mengacu pada peraturan seperti PP 11 Tahun 2017 jo. PP 17 Tahun 2020 untuk PNS, PP 49 Tahun 2018 untuk PPPK, dan Permenpan RB 6 Tahun 2024 tentang Pengadaan Pegawai ASN. Perhitungan kebutuhan pegawai bertumpu pada analisis beban kerja (Permenpan RB 1 Tahun 2020).
