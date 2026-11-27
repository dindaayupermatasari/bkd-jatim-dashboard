"""Tentukan ambang NO_ANSWER_SIM / MIN_SIMILARITY dari data sungguhan (butuh DATABASE_URL, GEMINI_API_KEY).

    python tests/calibrate_similarity.py

Skrip mencari 'dokumen terbaik' untuk pertanyaan yang ADA jawabannya dan yang TIDAK ADA, lalu
menampilkan kemiripan teratas tiap pertanyaan. Pilih NO_ANSWER_SIM di antara dua kelompok itu,
sedikit di bawah nilai terendah kelompok "ada" (lebih baik salah mengirim ke LLM daripada salah
menjawab "tidak ada data"). Tambahkan pertanyaan nyata dari log chat ke dua daftar di bawah.
"""
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))

from rag.retriever import search  # noqa: E402

ADA = [
    "apa saja tugas bidang pengembangan aparatur sipil negara",
    "apa dasar hukum pengangkatan PPPK paruh waktu",
    "apa itu BUP",
    "bagaimana skor komposit OPD dihitung",
    "susunan organisasi BKD Provinsi Jawa Timur",
    "pegawai dinas kesehatan",
    "batas usia pensiun jabatan fungsional",
]
TIDAK_ADA = [
    "siapa gubernur jawa timur",
    "resep nasi goreng",
    "cuaca surabaya hari ini",
    "berapa gaji pokok golongan IV",
    "bagaimana cara membuat KTP",
    "halo",
    "siapa presiden amerika",
]


def top(q: str) -> tuple[float, str]:
    r = search(q, k=3)
    return (r[0]["similarity"], r[0]["key"]) if r else (0.0, "-")


def run(title: str, qs: list[str]) -> list[float]:
    print(f"\n== {title}")
    sims = []
    for q in qs:
        s, k = top(q)
        sims.append(s)
        print(f"  {s:.3f}  {q[:60]:60s}  {k[:50]}")
    return sims


if __name__ == "__main__":
    a, b = run("ADA jawabannya", ADA), run("TIDAK ADA jawabannya", TIDAK_ADA)
    lo, hi = min(a), max(b)
    print(f"\nterendah (ada) = {lo:.3f} | tertinggi (tidak ada) = {hi:.3f}")
    if lo > hi:
        print(f"Pisah bersih. Saran: NO_ANSWER_SIM={(lo + hi) / 2:.2f}, MIN_SIMILARITY={max(hi - 0.03, 0):.2f}")
    else:
        print("Kedua kelompok tumpang tindih: naikkan kualitas pertanyaan uji atau pakai ambang rendah "
              f"(NO_ANSWER_SIM sekitar {max(hi, 0) - 0.02:.2f}) lalu andalkan LLM untuk sisanya.")
