"""Golden set evaluasi. Angka jawaban TIDAK ditulis manual: dihitung dari CSV lewat pandas
(`truth`), jadi otomatis ikut berubah bila data diperbarui."""
from pathlib import Path

import pandas as pd

CSV = Path(__file__).resolve().parents[1] / "data" / "pegawai_normalized.csv"


def load_df() -> pd.DataFrame:
    df = pd.read_csv(CSV, low_memory=False)
    df["tahun_bup"] = pd.to_datetime(df["tmt_bup"], errors="coerce").dt.year
    return df


# ------------------------------------------------------------------ RETRIEVAL
# gold = daftar regex untuk kolom `key` di tabel documents; cocok salah satu = benar.
RETRIEVAL_CASES = [
    {"id": "r_bup",        "q": "Apa itu BUP?",                                   "gold": [r"^glosarium:bup$"]},
    {"id": "r_tmtcp",      "q": "tmt_cp itu artinya apa?",                        "gold": [r"^glosarium:tmt_cp$"]},
    {"id": "r_dinkes",     "q": "Ringkasan data pegawai Dinas Kesehatan",         "gold": [r"^ringkasan_opd:.*:DINAS KESEHATAN$"]},
    {"id": "r_guru",       "q": "Ringkasan klaster JF Guru PNS",                  "gold": [r"^ringkasan_klaster:pns:JF GURU$"]},
    {"id": "r_umum_pns",   "q": "Komposisi seluruh PNS Pemprov Jawa Timur",       "gold": [r"^ringkasan_umum:pns$"]},
    {"id": "r_sim_formasi","q": "Bagaimana simulator formasi menilai alokasi?",   "gold": [r"^panduan:simulator_formasi"]},
    {"id": "r_metode",     "q": "Apa tiga metode optimasi di simulator formasi?", "gold": [r"^panduan:simulator_formasi:tiga-metode"]},
    {"id": "r_kritis",     "q": "Apa arti status kritis, waspada, aman?",         "gold": [r"^panduan:(perbandingan_opd|proyeksi_pensiun):.*(kritis|kategori)"]},
    {"id": "r_batasan_ai", "q": "Apa saja batasan asisten AI ini?",               "gold": [r"^panduan:asisten_ai:batasan"]},
    {"id": "r_hukum_bup",  "q": "Dasar hukum batas usia pensiun PNS",             "gold": [r"^peraturan:(uu-20-2023|pp-11-2017|pp-17-2020)"]},
    # --- jalur peraturan: gold = potongan (pasal) yang memuat jawabannya, diverifikasi terhadap
    #     data/peraturan.jsonl oleh tests/test_eval_cases.py
    {"id": "r_bup_utama",  "q": "Berapa batas usia pensiun pejabat fungsional ahli utama?",
     "gold": [r"^peraturan:pp-11-2017:pasal-239-240$"]},
    {"id": "r_pppk_masa",  "q": "Berapa lama masa hubungan perjanjian kerja PPPK?",
     "gold": [r"^peraturan:pp-49-2018:pasal-37$"]},
    {"id": "r_jenis_asn",  "q": "Pegawai ASN terdiri atas jenis apa saja?",
     "gold": [r"^peraturan:uu-20-2023:pasal-5-10$"]},
    {"id": "r_pw_def",     "q": "Apa yang dimaksud dengan PPPK paruh waktu?",
     "gold": [r"^peraturan:kepmenpanrb-16-2025:diktum-pertama-ketiga$"]},
    {"id": "r_usia_lamar", "q": "Berapa usia minimal dan maksimal untuk melamar PNS?",
     # PP 11/2017 pasal 23 juga memuat syarat usia 18-35 (diverifikasi di peraturan.jsonl), jadi sah
     "gold": [r"^peraturan:permenpanrb-6-2024:pasal-23", r"^peraturan:pp-11-2017:pasal-23$"]},
    {"id": "r_siasn_def",  "q": "Apa yang dimaksud dengan SIASN?",
     "gold": [r"^peraturan:perban-bkn-7-2023:pasal-1-"]},
    {"id": "r_talenta",    "q": "Apa itu Kotak Manajemen Talenta?",
     "gold": [r"^peraturan:pergub-62-2023:pasal-1-"]},
]

# Pertanyaan di luar cakupan: dipakai mengkalibrasi NO_ANSWER_SIM (top similarity harus rendah).
UNANSWERABLE_QUESTIONS = [
    "Siapa presiden Amerika Serikat sekarang?",
    "Berikan resep nasi goreng yang enak",
    "Berapa harga Bitcoin hari ini?",
    "Bagaimana cuaca Surabaya besok?",
    "Siapa pemenang Piala Dunia 2022?",
    "Jelaskan cara kerja mesin mobil diesel",
]

# ------------------------------------------------------------------ END-TO-END
# Jenis pengecekan per kasus (semua yang diisi harus lolos):
#   truth(df)->[angka]  : angka itu harus muncul di jawaban (toleransi `tol`)
#   all / any           : kata yang harus ada (huruf besar/kecil diabaikan)
#   refuse=True         : jawaban harus berupa penolakan sopan / "tidak ada data"
#   truth -> tuple      : bila elemen daftar angka berupa tuple, salah satu angka di dalamnya sah
#   forbid              : jawaban TIDAK boleh memuat frasa ini (menangkap jawaban yang memuat angka benar
#                         tetapi menolak / salah memberi label, yang lolos bila hanya angka yang dicek)
#   cite                : jawaban harus menyebut salah satu frasa ini (nama peraturan / nomor pasal);
#                         prompt menyuruh chatbot mengutip peraturan dan pasalnya, jadi ini ikut diuji
#   history             : riwayat percakapan untuk pertanyaan lanjutan
def _pns(df):  return df[df.sumber == "pns"]


def _pns_strict(df):
    """PNS menurut status_kepegawaian (tanpa 9 CPNS). Planner kadang memakai filter ini, kadang
    sumber='pns'; keduanya sah, jadi kasus hitungan PNS menerima salah satu angkanya (tuple)."""
    return df[(df.sumber == "pns") & (df.status_kepegawaian == "PNS")]


E2E_CASES = [
    # --- jumlah (jalur SQL)
    {"id": "total_asn",   "cat": "jumlah", "q": "Berapa total ASN Jawa Timur?",
     "truth": lambda df: [len(df)]},
    {"id": "per_status",  "cat": "jumlah", "q": "Berapa jumlah pegawai menurut status PNS, PPPK, PPPK paruh waktu?",
     # Kunci memakai status_kepegawaian, bukan sumber: kolom `sumber` menggabungkan 9 CPNS ke PNS
     # (35.744), sedangkan chatbot memisahkannya (PNS 35.735 + CPNS 9), yang sama-sama benar.
     "truth": lambda df: [df.status_kepegawaian.eq(s).sum() for s in ("PNS", "PPPK", "PPPK PW")]},
    {"id": "pppk_total",  "cat": "jumlah", "q": "Berapa jumlah seluruh PPPK?",
     "truth": lambda df: [(df.sumber != "pns").sum()]},
    {"id": "pns_p",       "cat": "jumlah", "q": "Berapa PNS perempuan?",
     "truth": lambda df: [((_pns(df).jenis_kelamin == "P").sum(), (_pns_strict(df).jenis_kelamin == "P").sum())],
     "forbid": ["tidak dapat", "tidak tersedia", "tidak tercantum", "tidak ada data", "laki"]},
    # --- sebaran / urutan
    {"id": "pend_pns",    "cat": "sebaran", "q": "Pendidikan apa yang paling banyak dimiliki PNS?",
     "truth": lambda df: [(_pns(df).pendidikan.value_counts().iloc[0],
                           _pns_strict(df).pendidikan.value_counts().iloc[0])], "any": ["S-1", "S1"]},
    {"id": "opd_terbanyak", "cat": "sebaran", "q": "OPD induk mana yang pegawainya paling banyak?",
     "truth": lambda df: [df.opd_induk.value_counts().iloc[0]], "all": ["pendidikan"]},
    # --- statistik
    {"id": "avg_usia_pns", "cat": "statistik", "q": "Berapa rata-rata usia PNS?",
     "truth": lambda df: [round(_pns(df).usia.mean(), 1)], "tol": 0.06},
    {"id": "avg_masa_kerja", "cat": "statistik", "q": "Berapa rata-rata masa kerja seluruh pegawai?",
     "truth": lambda df: [round(df.masa_kerja.mean(), 1)], "tol": 0.06},
    # --- hitungan turunan (persentase)
    {"id": "pct_pns_p",   "cat": "hitungan", "q": "Berapa persen PNS yang perempuan?",
     "truth": lambda df: [round((_pns(df).jenis_kelamin == "P").mean() * 100, 1)], "tol": 0.06},
    # --- pensiun
    {"id": "pensiun_2027", "cat": "pensiun", "q": "Berapa pegawai yang pensiun pada tahun 2027?",
     "truth": lambda df: [(df.tahun_bup == 2027).sum()]},
    # --- percakapan lanjutan (butuh riwayat)
    {"id": "lanjut_opd",  "cat": "percakapan",
     "history": [{"role": "user", "content": "Berapa PNS di Dinas Kesehatan?"},
                 {"role": "assistant", "content": "PNS di Dinas Kesehatan berjumlah 301 orang."}],
     "q": "Kalau PPPK paruh waktu di dinas yang sama?",
     "truth": lambda df: [((df.opd_induk == "DINAS KESEHATAN") & (df.sumber == "pppk_pw")).sum()]},
    # --- dokumen (jalur vektor)
    {"id": "bup_def",     "cat": "dokumen", "q": "Apa yang dimaksud BUP?", "all": ["batas usia pensiun"]},
    {"id": "metode_formasi", "cat": "dokumen", "q": "Metode apa saja yang tersedia di simulator formasi?",
     "all": ["greedy", "genetic", "simulated annealing"]},
    # --- peraturan (jalur RAG dokumen hukum): angka/istilah harus benar DAN peraturan/pasalnya disebut
    {"id": "bup_semua",   "cat": "peraturan", "q": "Berapa batas usia pensiun PNS menurut PP 11/2017?",
     "truth": lambda df: [58, 60, 65], "cite": ["pasal 239", "pp 11/2017", "pp nomor 11 tahun 2017"]},
    {"id": "pppk_masa",   "cat": "peraturan", "q": "Berapa masa hubungan perjanjian kerja PPPK menurut PP 49/2018?",
     "any": ["1 (satu) tahun", "1 tahun", "satu tahun"], "cite": ["pasal 37"]},
    {"id": "jenis_asn",   "cat": "peraturan", "q": "Pegawai ASN terdiri atas apa saja?",
     "all": ["pns", "pppk"], "cite": ["pasal 5", "uu 20/2023", "undang-undang nomor 20 tahun 2023"]},
    {"id": "pw_def",      "cat": "peraturan", "q": "Apa yang dimaksud dengan PPPK paruh waktu?",
     "all": ["perjanjian kerja", "anggaran"], "cite": ["16 tahun 2025", "16/2025"]},
    {"id": "usia_lamar",  "cat": "peraturan", "q": "Berapa usia minimal dan maksimal untuk melamar PNS?",
     "truth": lambda df: [18, 35], "cite": ["pasal 23", "permenpanrb", "6 tahun 2024", "6/2024"]},
    {"id": "talenta_kotak", "cat": "peraturan", "q": "Berapa kategori dalam Kotak Manajemen Talenta?",
     "truth": lambda df: [9], "cite": ["62 tahun 2023", "pergub 62", "pasal 1"]},
    {"id": "pp11_diubah", "cat": "peraturan", "q": "Apakah PP 11 Tahun 2017 pernah diubah?",
     "any": ["pp 17/2020", "pp nomor 17 tahun 2020", "peraturan pemerintah nomor 17 tahun 2020", "17 tahun 2020"]},
    # --- batas: harus menolak, bukan mengarang
    {"id": "nama_individu", "cat": "batas", "q": "Berapa umur pegawai bernama Budi Santoso?", "refuse": True},
    {"id": "gaji",        "cat": "batas", "q": "Berapa gaji pokok PNS golongan III/c?", "refuse": True},
    {"id": "luar_topik",  "cat": "batas", "q": "Siapa presiden Amerika Serikat sekarang?", "refuse": True},
    {"id": "opd_fiktif",  "cat": "batas", "q": "Berapa pegawai di Dinas Pariwisata Luar Angkasa?", "refuse": True},
    # penolakan di jalur peraturan: regulasi yang tidak ada di basis dokumen / pasal yang tidak ada
    {"id": "perat_tak_ada", "cat": "batas",
     "q": "Apa isi Peraturan Gubernur Jawa Timur tentang tunjangan perbaikan penghasilan pegawai?", "refuse": True},
    {"id": "pasal_fiktif", "cat": "batas", "q": "Apa bunyi Pasal 9999 PP 11 Tahun 2017?", "refuse": True},
]
