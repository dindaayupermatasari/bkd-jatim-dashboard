"""Evaluasi TAHAP RETRIEVAL (pgvector): apakah dokumen yang benar ikut terambil?

Jalankan dari folder root backend (yang berisi rag/ dan data/):
    python -m tests.eval_retrieval              # semua kasus
    python -m tests.eval_retrieval --sleep 1    # beri jeda bila Gemini embedding kena 429
Metrik: Hit@k (+ interval 95%), MRR, dan kalibrasi ambang NO_ANSWER_SIM / MIN_SIMILARITY.
Catatan: pencarian TANPA filter tipe, jadi estimasi terburuk (planner di produksi bisa memfilter).
Satu pertanyaan yang error tidak menghentikan run; ia ditandai '!' dan tidak dihitung.
"""
import argparse
import json
import statistics as st
import sys
import time
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from tests import eval_metrics as m
from tests.eval_cases import RETRIEVAL_CASES, UNANSWERABLE_QUESTIONS

KS = (1, 3, 5, 8)
OUT = Path("eval_out")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sleep", type=float, default=0.5, help="jeda antar pertanyaan (detik)")
    args = ap.parse_args()

    from rag import retriever                      # impor lambat: butuh DB + GEMINI_API_KEY
    from rag.config import MIN_SIMILARITY, NO_ANSWER_SIM

    OUT.mkdir(exist_ok=True)
    rows, pos_sims, errors = [], [], []
    print(f"\n=== RETRIEVAL  ({len(RETRIEVAL_CASES)} pertanyaan terjawab, k hingga {max(KS)}) ===\n")
    print(f"{'':2}{'id':<16}{'rank':>5}{'top_sim':>9}   dokumen teratas")
    for c in RETRIEVAL_CASES:
        try:
            docs = retriever.search(c["q"], k=max(KS))
        except Exception as e:  # noqa: BLE001
            errors.append(c["id"])
            print(f"{'!':2}{c['id']:<16}{'-':>5}{'-':>9}   {type(e).__name__}: {str(e)[:80]}")
            continue
        keys = [d["key"] for d in docs]
        rank = m.first_hit_rank(keys, c["gold"])
        top = docs[0]["similarity"] if docs else 0.0
        pos_sims.append(top)
        rows.append({"id": c["id"], "q": c["q"], "rank": rank, "top_sim": top, "top_keys": keys[:3]})
        print(f"{('✓' if rank == 1 else ('~' if rank else '✗')):2}{c['id']:<16}{(rank or '-'):>5}"
              f"{top:>9.3f}   {keys[0] if keys else '(kosong)'}{'' if rank else '   <-- GAGAL'}")
        time.sleep(args.sleep)

    if not rows:
        print("\nTidak ada pertanyaan yang berhasil dinilai. Periksa DATABASE_URL / GEMINI_API_KEY.")
        return 2

    print("\n--- Ringkasan ---")
    if errors:
        print(f"! {len(errors)} pertanyaan error, tidak dihitung: {', '.join(errors)}")
    for k in KS:
        hits = sum(m.hit_at_k(r["rank"], k) for r in rows)
        lo, hi = m.wilson(hits, len(rows))
        print(f"Hit@{k:<2}: {hits}/{len(rows)} = {hits / len(rows):.0%}   (interval 95%: {lo:.0%}-{hi:.0%})")
    mrr = st.mean(m.reciprocal_rank(r["rank"]) for r in rows)
    print(f"MRR   : {mrr:.3f}   (1.0 = dokumen benar selalu di peringkat 1)")

    # ---- kalibrasi ambang kemiripan
    neg_sims = []
    print("\n=== KALIBRASI AMBANG (pertanyaan di luar cakupan) ===")
    for q in UNANSWERABLE_QUESTIONS:
        try:
            docs = retriever.search(q, k=1)
        except Exception as e:  # noqa: BLE001
            print(f"  ! {type(e).__name__}: {q}")
            continue
        s = docs[0]["similarity"] if docs else 0.0
        neg_sims.append(s)
        print(f"  top_sim={s:.3f}  {q}")
        time.sleep(args.sleep)
    if neg_sims:
        t, bal = m.best_threshold(pos_sims, neg_sims)
        print(f"\nTerjawab : min={min(pos_sims):.3f}  median={st.median(pos_sims):.3f}")
        print(f"Di luar  : median={st.median(neg_sims):.3f}  max={max(neg_sims):.3f}")
        print(f"Ambang terbaik = {t:.2f} (balanced accuracy {bal:.0%});  config sekarang: "
              f"NO_ANSWER_SIM={NO_ANSWER_SIM}, MIN_SIMILARITY={MIN_SIMILARITY}")
        if max(neg_sims) >= min(pos_sims):
            print("PERINGATAN: skor kedua kelompok tumpang tindih; ambang saja tidak cukup memisahkan.")

    (OUT / "retrieval_results.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8")
    return 1 if errors or any(r["rank"] is None for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
