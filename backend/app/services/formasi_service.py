"""
formasi_service.py
Logic "Simulator Alokasi Formasi" SIAP-ASN.

MODEL
- Variabel   : a_i = jumlah formasi untuk OPD ke-i
- Objective  : maximize  sum_i  w_i * k_i * sqrt(a_i / k_i)
               = sum_i  w_i * sqrt(k_i) * sqrt(a_i)
    w_i = (100 - skor_risiko_i) / 100     (makin berisiko, makin besar)
    k_i = kekurangan ABK OPD ke-i
  Artinya: manfaat dihitung dari PROPORSI kekurangan yang terpenuhi
  (a_i / k_i), dikali bobot risiko dan skala kebutuhan. Akar (sqrt) membuat
  formasi pertama lebih bernilai daripada formasi berikutnya (diminishing
  returns), sehingga alokasi menyebar, tidak numpuk di 1 OPD.
- Constraint : sum_i a_i <= kuota ;  0 <= a_i <= k_i

CATATAN TEORI (untuk sidang)
Objective = jumlah fungsi cekung terpisah + constraint linear. Greedy
per-unit dengan marginal gain EKSAK  koef_i * (sqrt(a+1) - sqrt(a))
menghasilkan solusi integer yang OPTIMAL. Jadi Greedy = acuan optimal.
GA dan SA mencari TANPA bantuan greedy (lihat _perbaiki), dipakai sebagai
pembanding metaheuristik: diharapkan mendekati, bukan melampaui, Greedy.
"""

import heapq
import logging
import math
import random
import re
import time

import numpy as np
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.opd_service import compute_perbandingan_opd, _kategori

log = logging.getLogger(__name__)
KUOTA_MIN = 50


# ---------------------------------------------------------------------
# 1. Data
# ---------------------------------------------------------------------
def _norm(nama: str) -> str:
    """Samakan format nama OPD antar sumber (kunci pencocokan saja):
    hapus koma, rapikan spasi, UPPERCASE."""
    return re.sub(r"\s+", " ", nama.replace(",", " ")).upper().strip()


_CACHE_TTL_DETIK = 300
_cache: dict = {"waktu": 0.0, "data": None}


def _ambil_data_gabungan(db: Session) -> list[dict]:
    """Data gabungan dengan cache 5 menit. Query skor risiko (compute_perbandingan_opd)
    paling berat dan hasilnya sama untuk semua request, jadi tidak perlu diulang tiap klik.
    Konsekuensi: kalau data di database berubah, tampilan baru ikut berubah maksimal 5 menit kemudian."""
    sekarang = time.time()
    if _cache["data"] is not None and sekarang - _cache["waktu"] < _CACHE_TTL_DETIK:
        return _cache["data"]
    data = _query_data_gabungan(db)
    if data:
        _cache["data"], _cache["waktu"] = data, sekarang
    return data


def _query_data_gabungan(db: Session) -> list[dict]:
    """Skor risiko (opd_service) + kekurangan ABK (abk_per_opd)."""
    skor_list = compute_perbandingan_opd(db)
    rows = db.execute(text("SELECT opd, kekurangan FROM abk_per_opd")).mappings().all()
    abk_map = {_norm(r["opd"]): int(r["kekurangan"]) for r in rows}

    hasil, tidak_ketemu = [], []
    for s in skor_list:
        kekurangan = abk_map.get(_norm(s["nama"]))
        if kekurangan is None:
            tidak_ketemu.append(s["nama"])
            continue
        hasil.append({
            "nama": s["nama"],
            "skor_risiko": float(s["skor_komposit"]),
            "kategori": s["kategori"],
            "kekurangan_abk": kekurangan,
        })
    if tidak_ketemu:
        log.warning("OPD tidak ketemu di abk_per_opd: %s", tidak_ketemu)
    return hasil


def _bobot_risiko(skor: float) -> float:
    return (100 - skor) / 100


def _buat_model(data: list[dict]) -> dict:
    """Siapkan array numpy sekali saja supaya perhitungan cepat."""
    k = np.array([d["kekurangan_abk"] for d in data], dtype=float)
    w = np.array([_bobot_risiko(d["skor_risiko"]) for d in data])
    kritis = np.array([_kategori(d["skor_risiko"]) == "Kritis" for d in data])
    return {"data": data, "k": k, "w": w, "koef": w * np.sqrt(k), "kritis": kritis}


def _nilai(m: dict, a: np.ndarray) -> float:
    """Nilai objective = sum koef_i * sqrt(a_i)."""
    return float(np.dot(m["koef"], np.sqrt(a)))


def _skor(nilai: float, acuan: float) -> float:
    """Skala 'Skor Optimasi': 100 = sebaik Greedy (acuan optimal)."""
    return round(nilai / acuan * 100, 1) if acuan > 0 else 0.0


# ---------------------------------------------------------------------
# 2. Greedy per-unit (optimal untuk model ini)
# ---------------------------------------------------------------------
def _greedy(m: dict, kuota: int) -> np.ndarray:
    k, koef = m["k"], m["koef"]
    n = len(k)
    a = np.zeros(n)

    def gain(i: int) -> float:
        if a[i] >= k[i]:
            return -1.0
        # selisih EKSAK nilai bila alokasi naik dari a ke a+1
        return koef[i] * (math.sqrt(a[i] + 1) - math.sqrt(a[i]))

    heap = []
    for i in range(n):
        g = gain(i)
        if g > 0:
            heap.append((-g, i))
    heapq.heapify(heap)

    for _ in range(int(kuota)):
        if not heap:
            break
        _, i = heapq.heappop(heap)
        a[i] += 1
        g = gain(i)
        if g > 0:
            heapq.heappush(heap, (-g, i))
    return a


# ---------------------------------------------------------------------
# 3. Perbaikan kandidat GA/SA (TANPA greedy, supaya GA/SA benar-benar mencari)
# ---------------------------------------------------------------------
def _perbaiki(m: dict, mentah: np.ndarray, kuota: int) -> np.ndarray:
    """
    Ubah vektor mentah jadi alokasi valid:
      1. clip ke [0, kekurangan]
      2. skala naik/turun sampai total = kuota (tetap <= kekurangan tiap OPD)
      3. bulatkan ke bawah, sisa dibagi ke OPD dengan pecahan terbesar
    Tidak ada langkah greedy di sini.
    """
    k = m["k"]
    target = min(float(kuota), float(k.sum()))
    a = np.clip(mentah, 0, k)
    for _ in range(40):
        total = a.sum()
        if abs(total - target) < 0.5:
            break
        if total <= 1e-9:
            a = k * (target / k.sum())
            break
        a = np.minimum(a * (target / total), k)

    bawah = np.floor(a)
    sisa = int(round(target - bawah.sum()))
    for _ in range(5):
        if sisa <= 0:
            break
        for i in np.argsort(-(a - bawah)):
            if sisa <= 0:
                break
            if bawah[i] < k[i]:
                bawah[i] += 1
                sisa -= 1
    return bawah


def _vektor_acak(m: dict, kuota: int) -> np.ndarray:
    proporsi = np.random.dirichlet(np.ones(len(m["k"])))
    return _perbaiki(m, proporsi * kuota, kuota)


# ---------------------------------------------------------------------
# 4. Susun hasil
# ---------------------------------------------------------------------
def _kekurangan_terpenuhi(m: dict, a: np.ndarray) -> float:
    """Angka bacaan: persen kekurangan yang terpenuhi, tertimbang risiko.
    BUKAN yang dioptimasi (yang dioptimasi: _nilai)."""
    potensi = float(np.dot(m["w"], m["k"]))
    return round(float(np.dot(m["w"], a)) / potensi * 100, 1) if potensi > 0 else 0.0


def _porsi_kritis(m: dict, a: np.ndarray) -> float:
    total = float(a.sum())
    return round(float(a[m["kritis"]].sum()) / total * 100, 1) if total > 0 else 0.0


def _alokasi_merata(m: dict, kuota: int) -> np.ndarray:
    """Pembanding: kuota dibagi proporsional ke kekurangan, tanpa risiko."""
    k = m["k"]
    return np.minimum(k, np.round(k / k.sum() * kuota))


def _bentuk_hasil(m, a, kuota, algoritma, t0, konvergen, kurva, acuan) -> dict:
    daftar = []
    for i, (d, x) in enumerate(zip(m["data"], a)):
        x_int, kk = int(x), d["kekurangan_abk"]
        daftar.append({
            "id": i + 1,
            "nama": d["nama"],
            "skor_risiko": round(d["skor_risiko"], 1),
            "kategori": _kategori(d["skor_risiko"]),
            "kekurangan_abk": kk,
            "alokasi": x_int,
            "sisa_kekurangan": kk - x_int,
            "persen_terpenuhi": round(x_int / kk * 100, 1) if kk > 0 else 100.0,
        })
    merata = _alokasi_merata(m, kuota)
    return {
        "algoritma": algoritma,
        "kuota": kuota,
        "formasi_terpakai": int(a.sum()),
        "pengurangan_risiko_persen": _kekurangan_terpenuhi(m, a),
        "porsi_kritis_persen": _porsi_kritis(m, a),
        "nilai_objektif": _skor(_nilai(m, a), acuan),
        "waktu_eksekusi_detik": round(time.time() - t0, 2),
        "konvergen_iterasi": konvergen,
        "kurva_konvergensi": kurva,
        "alokasi": daftar,
        "baseline_merata": {
            "pengurangan_risiko_persen": _kekurangan_terpenuhi(m, merata),
            "porsi_kritis_persen": _porsi_kritis(m, merata),
        },
    }


def _konvergen(kurva: list[float], default: int) -> int:
    akhir = kurva[-1] if kurva else 0.0
    return next((i + 1 for i, v in enumerate(kurva) if v >= akhir * 0.98), default)


# ---------------------------------------------------------------------
# 5. Tiga algoritma (`data` opsional: kalau sudah diambil di luar,
#    dioper supaya DB tidak di-query ulang)
# ---------------------------------------------------------------------
def jalankan_greedy(db: Session, kuota: int, data: list[dict] | None = None) -> dict:
    kuota = max(KUOTA_MIN, int(kuota))
    if data is None:
        data = _ambil_data_gabungan(db)
    m = _buat_model(data)
    t0 = time.time()  # timer mulai SETELAH query DB

    a = _greedy(m, kuota)
    return _bentuk_hasil(m, a, kuota, "greedy", t0, None, [], _nilai(m, a))


def jalankan_ga(db: Session, kuota: int, populasi: int = 100, generasi: int = 200,
                mutasi_persen: float = 10, data: list[dict] | None = None) -> dict:
    """
    Genetic Algorithm:
    - Individu  = vektor alokasi (diperbaiki lewat _perbaiki, selalu valid)
    - Fitness   = _nilai (objective yang sama dengan Greedy)
    - Seleksi   = turnamen 2 individu
    - Crossover = blend (rata-rata tertimbang) 2 induk
    - Mutasi    = tiap OPD punya peluang `mutasi_persen`% diberi noise acak
    - Elitisme  = individu terbaik selalu lolos ke generasi berikutnya
    """
    kuota = max(KUOTA_MIN, int(kuota))
    if data is None:
        data = _ambil_data_gabungan(db)
    m = _buat_model(data)
    t0 = time.time()
    n = len(data)
    rate = mutasi_persen / 100
    sigma = max(1.0, kuota / n * 0.5)
    acuan = _nilai(m, _greedy(m, kuota))

    pop = [_vektor_acak(m, kuota) for _ in range(populasi)]
    terbaik, nilai_terbaik = pop[0].copy(), -1.0
    kurva: list[float] = []

    for _ in range(generasi):
        fit = np.array([_nilai(m, ind) for ind in pop])
        idx = int(np.argmax(fit))
        if fit[idx] > nilai_terbaik:
            nilai_terbaik, terbaik = float(fit[idx]), pop[idx].copy()
        kurva.append(_skor(nilai_terbaik, acuan))  # best-so-far -> kurva tidak pernah turun

        pilihan = []
        for _ in range(populasi):
            i, j = random.sample(range(populasi), 2)
            pilihan.append(pop[i] if fit[i] > fit[j] else pop[j])

        pop_baru = [terbaik.copy()]  # elitisme
        k = 0
        while len(pop_baru) < populasi:
            p1, p2 = pilihan[k % populasi], pilihan[(k + 1) % populasi]
            k += 2
            alpha = random.random()
            for anak in (alpha * p1 + (1 - alpha) * p2, alpha * p2 + (1 - alpha) * p1):
                if len(pop_baru) >= populasi:
                    break
                mask = np.random.random(n) < rate
                anak = anak + mask * np.random.normal(0, sigma, size=n)
                pop_baru.append(_perbaiki(m, anak, kuota))
        pop = pop_baru

    fit = np.array([_nilai(m, ind) for ind in pop])
    idx = int(np.argmax(fit))
    if fit[idx] > nilai_terbaik:
        terbaik = pop[idx].copy()

    return _bentuk_hasil(m, terbaik, kuota, "ga", t0, _konvergen(kurva, generasi), kurva, acuan)


def jalankan_sa(db: Session, kuota: int, suhu_awal: float = 1000, laju_pendinginan: float = 0.95,
                iterasi: int = 250, data: list[dict] | None = None) -> dict:
    """
    Simulated Annealing:
    - Mulai dari 1 alokasi acak yang valid.
    - 1 iterasi = n usulan perubahan. Tiap usulan: pindahkan sejumlah formasi
      dari 1 OPD ke OPD lain (total tetap = kuota, tetap valid).
    - Usulan yang lebih baik selalu diterima; yang lebih buruk diterima dengan
      peluang exp(delta / suhu). Selisih (delta) dihitung dalam poin Skor
      Optimasi (0-100). Suhu = suhu_awal / 1000, turun tiap iterasi.
    - Ukuran perpindahan mengecil seiring suhu turun.
    """
    kuota = max(KUOTA_MIN, int(kuota))
    if data is None:
        data = _ambil_data_gabungan(db)
    m = _buat_model(data)
    t0 = time.time()
    n = len(data)
    k, koef = m["k"], m["koef"]
    acuan = _nilai(m, _greedy(m, kuota))

    a = _vektor_acak(m, kuota)
    nilai = _nilai(m, a)
    terbaik, nilai_terbaik = a.copy(), nilai

    suhu0 = max(suhu_awal / 1000, 1e-9)
    suhu = suhu0
    step0 = max(1.0, kuota / n * 0.5)
    kurva: list[float] = []

    for _ in range(iterasi):
        step = max(1, int(round(step0 * suhu / suhu0)))
        for _ in range(n):
            i, j = random.sample(range(n), 2)
            batas = min(a[i], k[j] - a[j])
            if batas < 1:
                continue
            jumlah = min(random.randint(1, step), int(batas))
            d_nilai = (koef[i] * (math.sqrt(a[i] - jumlah) - math.sqrt(a[i]))
                       + koef[j] * (math.sqrt(a[j] + jumlah) - math.sqrt(a[j])))
            delta = d_nilai / acuan * 100 if acuan > 0 else 0.0
            if delta > 0 or random.random() < math.exp(delta / max(suhu, 1e-9)):
                a[i] -= jumlah
                a[j] += jumlah
                nilai += d_nilai
                if nilai > nilai_terbaik:
                    nilai_terbaik, terbaik = nilai, a.copy()
        suhu *= laju_pendinginan
        kurva.append(_skor(nilai_terbaik, acuan))

    return _bentuk_hasil(m, terbaik, kuota, "sa", t0, _konvergen(kurva, iterasi), kurva, acuan)


# ---------------------------------------------------------------------
# 6. Bandingkan & sensitivitas (data diambil SEKALI)
# ---------------------------------------------------------------------
def jalankan_bandingkan(db: Session, kuota: int) -> dict:
    data = _ambil_data_gabungan(db)
    greedy = jalankan_greedy(db, kuota, data=data)
    ga = jalankan_ga(db, kuota, data=data)
    sa = jalankan_sa(db, kuota, data=data)
    terbaik = max([("greedy", greedy), ("ga", ga), ("sa", sa)], key=lambda x: x[1]["nilai_objektif"])[0]
    return {"greedy": greedy, "ga": ga, "sa": sa, "algoritma_terbaik": terbaik}


_RUNNER = {
    "greedy": lambda db, kuota, d, p: jalankan_greedy(db, kuota, data=d),
    "ga": lambda db, kuota, d, p: jalankan_ga(
        db, kuota, populasi=int(p.get("populasi", 100)), generasi=int(p.get("generasi", 200)),
        mutasi_persen=float(p.get("mutasi", 10)), data=d),
    "sa": lambda db, kuota, d, p: jalankan_sa(
        db, kuota, suhu_awal=float(p.get("suhu_awal", 1000)),
        laju_pendinginan=float(p.get("laju_pendinginan", 0.95)),
        iterasi=int(p.get("iterasi", 250)), data=d),
}


def jalankan_sensitivitas(db: Session, algoritma: str, kuota_list: list[int],
                          parameter: dict | None = None) -> dict:
    """
    Jalankan 1 algoritma di beberapa kuota. `parameter` = parameter GA/SA dari UI
    (kosong -> default). Seed dikunci supaya grafik GA/SA stabil kalau diklik ulang;
    tetap ada "kebetulan" antar kuota, jadi frontend memberi catatan untuk GA/SA.
    """
    runner = _RUNNER.get(algoritma)
    if runner is None:
        raise ValueError(f"Algoritma tidak dikenal: {algoritma}")
    parameter = parameter or {}
    kuota_list = [max(KUOTA_MIN, min(int(k), 200000)) for k in kuota_list]

    random.seed(42)
    np.random.seed(42)
    data = _ambil_data_gabungan(db)
    hasil_list = [runner(db, kuota, data, parameter) for kuota in kuota_list]

    titik = [{"kuota": kuota, "pengurangan_risiko_persen": h["pengurangan_risiko_persen"]}
             for kuota, h in zip(kuota_list, hasil_list)]

    perubahan = []
    if len(hasil_list) > 2:  # titik ke-2 -> ke-3, sesuai tampilan frontend
        a_map = {o["nama"]: o["alokasi"] for o in hasil_list[1]["alokasi"]}
        b_map = {o["nama"]: o["alokasi"] for o in hasil_list[2]["alokasi"]}
        for nama, dari in a_map.items():
            ke = b_map.get(nama, dari)
            if dari != ke:
                perubahan.append({"nama": nama, "dari": dari, "ke": ke})
        perubahan.sort(key=lambda x: abs(x["ke"] - x["dari"]), reverse=True)
        perubahan = perubahan[:5]

    return {"titik": titik, "perubahan_alokasi": perubahan}