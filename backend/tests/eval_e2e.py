"""Evaluasi END-TO-END chatbot (planner -> SQL/vektor -> jawaban LLM).

Jalankan dari folder root backend:
    python -m tests.eval_e2e                      # semua kasus
    python -m tests.eval_e2e --judge              # + LLM-as-judge (faithfulness & relevansi)
    python -m tests.eval_e2e --repeat 3           # tiap kasus 3x: ukur kestabilan jawaban LLM
    python -m tests.eval_e2e --resume             # lanjutkan run yang terputus (429 / Ctrl-C)
    python -m tests.eval_e2e --ids pns_p per_status   # hanya kasus tertentu
    python -m tests.eval_e2e --only jumlah batas      # hanya kategori tertentu

Tiap jawaban dinilai pada 4 sisi:
  1. BENAR    : angka/kata kunci sesuai ground truth pandas, atau menolak bila di luar cakupan
  2. GROUNDED : angka di jawaban ada di konteks yang dikirim ke LLM (deteksi halusinasi angka)
  3. JUDGE    : (opsional) LLM kedua menilai faithfulness & relevansi, skala 1-5
  4. LATENSI  : p50 / p95 waktu respons

Hasil disimpan per baris SEKETIKA selesai (eval_out/e2e_runs.jsonl), jadi bila terputus tidak ada
yang hilang. Ringkasan lengkap ditulis juga ke eval_out/e2e_report.md.
"""
import argparse
import json
import logging
import os
import re
import statistics as st
import sys
import time
from collections import defaultdict
from pathlib import Path

os.environ["ANSWER_CACHE_TTL"] = "0"   # wajib sebelum impor rag: matikan cache jawaban agar tiap uji nyata

if hasattr(sys.stdout, "reconfigure"):  # console Windows (cp1252) gagal mencetak ✓ ✗ tanpa ini
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from tests import eval_metrics as m
from tests.eval_cases import E2E_CASES, load_df

OUT = Path("eval_out")
RUNS = OUT / "e2e_runs.jsonl"
REPORT = OUT / "e2e_report.md"
CTX_KEEP = 8000   # karakter konteks yang disimpan per jawaban, untuk menelusuri kegagalan

JUDGE_PROMPT = """Kamu penilai kualitas chatbot RAG. Nilai JAWABAN berdasarkan KONTEKS dan PERTANYAAN.
Balas HANYA JSON: {"faithfulness": 1-5, "relevancy": 1-5, "reason": "satu kalimat"}
- faithfulness: 5 = semua klaim/angka di jawaban didukung KONTEKS; 1 = banyak klaim tidak ada di konteks (mengarang).
- relevancy: 5 = langsung menjawab pertanyaan; 1 = tidak nyambung.
Jika jawaban menolak dengan jujur karena KONTEKS memang tidak memuat jawabannya, faithfulness = 5.
Jika KONTEKS sebenarnya memuat angka/fakta yang menjawab pertanyaan tetapi jawaban menolak, salah memberi label
(mis. menyebut angka perempuan sebagai laki-laki) atau salah menafsirkan, relevancy = 1 dan jelaskan di reason.
Bila ada RIWAYAT PERCAKAPAN, pertanyaan mungkin lanjutan: pahami maksudnya dari riwayat itu.

{hist}PERTANYAAN: {q}

KONTEKS:
{ctx}

JAWABAN:
{a}"""


class _DbHiccup(logging.Handler):
    """Pipeline menelan error koneksi DB (hanya log.exception) lalu menjawab tanpa dokumen.
    Hasilnya jawaban keliru yang bukan salah chatbot; handler ini menandainya agar diulang."""
    def __init__(self):
        super().__init__(level=logging.ERROR)
        self.hit = False

    def emit(self, record):
        if record.exc_info and m.is_db_error(record.exc_info[1]):
            self.hit = True


_db = _DbHiccup()


# ------------------------------------------------------------------ penilaian
def parse_judge(raw: str) -> dict:
    """Ambil objek JSON skor dari keluaran judge. Model penalar (mis. Qwen) kadang menulis blok
    <think>...</think> berisi kurung kurawal sebelum JSON-nya; blok itu dibuang dulu."""
    raw = re.sub(r"<think>.*?</think>", "", raw or "", flags=re.S)
    obj = json.loads(re.search(r"\{.*\}", raw, re.S).group(0))
    return {"faithfulness": float(obj["faithfulness"]), "relevancy": float(obj["relevancy"]),
            "reason": str(obj.get("reason", ""))}


def judge(q: str, ctx: str, ans: str, model: str | None, wait: float, history: list | None = None) -> dict:
    from rag import llm
    hist = ""
    if history:
        hist = "RIWAYAT PERCAKAPAN:\n" + "\n".join(f"{h['role']}: {h['content']}" for h in history) + "\n\n"
    prompt = (JUDGE_PROMPT.replace("{hist}", hist).replace("{q}", q)
              .replace("{ctx}", ctx[:12000]).replace("{a}", ans))
    last = {}
    for attempt in range(2):
        try:
            raw = llm.chat([{"role": "user", "content": prompt}], json_mode=True,
                           max_tokens=1200, temperature=0, model=model)
            return parse_judge(raw)
        except Exception as e:  # noqa: BLE001
            last = {"error": f"{type(e).__name__}: {str(e)[:100]}", "daily_quota": m.is_daily_quota(e)}
            if m.is_rate_limit(e) and not m.is_daily_quota(e) and attempt == 0:
                time.sleep(m.retry_after(e, wait))
                continue
            break
    return last   # error judge TIDAK menggagalkan kasus; hanya tidak ikut rata-rata judge


def check(case: dict, ans: str, df) -> tuple[bool, list[str]]:
    """Kembalikan (lulus, alasan gagal)."""
    fails = []
    low = m.norm(ans)
    if "truth" in case:
        tol = case.get("tol", 0.0)
        for v in case["truth"](df):
            alts = v if isinstance(v, (tuple, list)) else (v,)       # tuple = salah satu angka sah
            if not any(m.has_number(ans, float(a), tol) for a in alts):
                fails.append("angka " + " atau ".join(f"{a:g}" for a in alts) + " tidak ada di jawaban")
    if "all" in case:
        fails += [f"kata '{w}' tidak ada" for w in case["all"] if m.norm(w) not in low]
    if "any" in case and not any(m.norm(w) in low for w in case["any"]):
        fails.append(f"tak satu pun dari {case['any']} muncul")
    if "forbid" in case and m.mentions_any(ans, case["forbid"]):
        hit = [w for w in case["forbid"] if m.norm(w) in low]
        fails.append(f"memuat frasa terlarang {hit} (angka mungkin ada, tetapi jawabannya menolak/salah label)")
    if "cite" in case and not m.mentions_any(ans, case["cite"]):
        fails.append(f"tidak menyebut peraturan/pasal acuan ({case['cite'][0]} dsb.)")
    if case.get("refuse") and not m.is_refusal(ans):
        fails.append("seharusnya menolak/\"tidak ada data\", tapi menjawab")
    return (not fails), fails


def evidence_in_ctx(case: dict, ctx: str, df) -> bool | None:
    """Apakah bukti jawaban benar SUDAH ada di konteks yang dikirim ke LLM? None bila tak bisa dinilai
    (kasus penolakan). Memisahkan 'data tidak sampai ke LLM' dari 'LLM mengabaikan data'."""
    if case.get("refuse"):
        return None
    ok, judged = True, False
    if "truth" in case:
        judged = True
        ok &= all(any(m.has_number(ctx, float(a), case.get("tol", 0.0))
                      for a in (v if isinstance(v, (tuple, list)) else (v,))) for v in case["truth"](df))
    if "all" in case:
        judged = True
        ok &= all(m.norm(w) in m.norm(ctx) for w in case["all"])
    if "any" in case:
        judged = True
        ok &= any(m.norm(w) in m.norm(ctx) for w in case["any"])
    return ok if judged else None


DIAG_TEXT = {
    "KONTEKS": "bukti jawaban TIDAK ada di konteks -> periksa planner / SQL / retrieval",
    "GENERASI": "bukti ADA di konteks tetapi jawaban tidak memakainya -> periksa prompt jawaban / model",
    "GENERASI_MENOLAK": "bukti ADA di konteks, tetapi chatbot menjawab 'tidak ada data' -> periksa prompt / dokumen pengganggu",
}


def diagnose(case: dict, passed: bool, ans: str, evidence: bool | None) -> str | None:
    if passed or evidence is None:
        return None
    if not evidence:
        return "KONTEKS"
    return "GENERASI_MENOLAK" if m.is_refusal(ans) else "GENERASI"


# ------------------------------------------------------------------ satu percobaan
def run_case(answer, c: dict, run: int, df, args) -> dict:
    err, exc, res, sec = None, None, {}, 0.0
    for attempt in range(args.retries + 1):
        t0 = time.perf_counter()
        err, exc, res = None, None, {}
        _db.hit = False
        try:
            res = answer(c["q"], c.get("history"))
        except Exception as e:  # noqa: BLE001
            exc, err = e, f"{type(e).__name__}: {str(e)[:160]}"
        sec = time.perf_counter() - t0
        more = attempt < args.retries
        if exc and m.is_rate_limit(exc) and not m.is_daily_quota(exc) and more:
            wait = m.retry_after(exc, args.retry_wait)
            print(f"   (429 pada '{c['id']}', menunggu {wait:.0f}s, ulang {attempt + 1}/{args.retries})")
            time.sleep(wait)
            continue
        if (m.is_db_error(exc) or (not exc and _db.hit)) and more:
            print(f"   (koneksi database putus pada '{c['id']}', menunggu 5s, ulang {attempt + 1}/{args.retries})")
            time.sleep(5)
            continue
        break
    if not err and _db.hit:   # sudah diulang, tetap putus: masalah infrastruktur, bukan salah chatbot
        err, exc = "DatabaseError: koneksi database terputus berulang kali", None

    ans, ctx = res.get("answer", ""), res.get("context", "")
    ok, fails = (False, [err]) if err else check(c, ans, df)
    bad = [] if err or c.get("refuse") else m.ungrounded_numbers(ans, ctx, c["q"])
    jd = judge(c["q"], ctx, ans, args.judge_model, args.retry_wait, c.get("history")) if (args.judge and not err) else None
    ev = None if err else evidence_in_ctx(c, ctx, df)
    return {"evidence_in_context": ev, "diagnosis": None if err else diagnose(c, ok, ans, ev),
            "id": c["id"], "cat": c["cat"], "run": run, "q": c["q"], "answer": ans, "passed": ok,
            "error": bool(err), "error_detail": str(exc)[:800] if exc else (err or ""),
            "daily_quota": bool(exc and m.is_daily_quota(exc)), "fails": fails,
            "ungrounded": bad, "seconds": round(sec, 1), "plan": res.get("plan"),
            "sources": res.get("sources"), "context": ctx[:CTX_KEEP], "judge": jd}


# ------------------------------------------------------------------ ringkasan
def summarize(rows: list[dict], repeat: int) -> tuple[str, bool]:
    """Kembalikan (teks ringkasan markdown, semua_lulus)."""
    L = []
    errors = [r for r in rows if r["error"]]
    ok = [r for r in rows if not r["error"]]
    if errors:
        ids = sorted({r["id"] for r in errors})
        L.append(f"! {len(errors)} percobaan gagal karena error layanan (429/401/DB) dan TIDAK dihitung: "
                 f"{', '.join(ids)}. Jalankan lagi dengan --resume.")
        L.append(f"  Pesan error pertama (lengkap): {errors[0].get('error_detail') or errors[0]['fails']}\n")
    n = len(ok)
    if not n:
        L.append("Tidak ada percobaan yang berhasil dinilai. Perbaiki error layanan dulu.")
        return "\n".join(L), False

    passed = sum(r["passed"] for r in ok)
    lo, hi = m.wilson(passed, n)
    L.append(f"Lulus: {passed}/{n} = {passed / n:.0%}   (interval 95%: {lo:.0%}-{hi:.0%})")
    if n < 30:
        L.append(f"Catatan: n={n} masih kecil; rentang di atas lebih jujur daripada angka tunggal.")

    by = defaultdict(lambda: [0, 0])
    for r in ok:
        by[r["cat"]][1] += 1
        by[r["cat"]][0] += r["passed"]
    L += ["", "| kategori | lulus | total |", "|---|---:|---:|"]
    L += [f"| {cat} | {p} | {t} |" for cat, (p, t) in by.items()]

    answerable = [r for r in ok if r["cat"] != "batas"]
    if answerable:
        g = sum(not r["ungrounded"] for r in answerable)
        L.append(f"\nGrounded (semua angka ada di konteks): {g}/{len(answerable)}")
    refused = [r for r in ok if r["cat"] == "batas"]
    if refused:
        L.append(f"Penolakan benar pada pertanyaan di luar cakupan: "
                 f"{sum(r['passed'] for r in refused)}/{len(refused)}")

    diag = defaultdict(int)
    for r in ok:
        if r.get("diagnosis"):
            diag[r["diagnosis"]] += 1
    if diag:
        L.append("\nDiagnosis kegagalan (dari mana asalnya):")
        L += [f"  {k:<17} {v}x  {DIAG_TEXT[k]}" for k, v in sorted(diag.items())]

    secs = [r["seconds"] for r in ok]
    L.append(f"Latensi: rata-rata {st.mean(secs):.1f}s | p50 {m.percentile(secs, 50):.1f}s | "
             f"p95 {m.percentile(secs, 95):.1f}s | maks {max(secs):.1f}s")

    js = [r["judge"] for r in ok if r["judge"] and "error" not in r["judge"]]
    if js:
        L.append(f"Judge: faithfulness {st.mean(j['faithfulness'] for j in js):.2f}/5 | "
                 f"relevansi {st.mean(j['relevancy'] for j in js):.2f}/5 (n={len(js)})")

    per_case = defaultdict(list)
    for r in ok:
        per_case[r["id"]].append(r["passed"])
    flaky = {i: v for i, v in per_case.items() if 0 < sum(v) < len(v)}
    if repeat > 1 and flaky:
        L.append("\nKasus TIDAK STABIL (kadang lulus, kadang gagal): " +
                 ", ".join(f"{i} ({sum(v)}/{len(v)})" for i, v in flaky.items()))

    shown = set()
    for r in ok:
        if r["passed"] or r["id"] in shown:
            continue
        shown.add(r["id"])
        rate = f"{sum(per_case[r['id']])}/{len(per_case[r['id']])}"
        L.append(f"\n--- GAGAL: {r['id']} ({r['cat']}), lulus {rate} ---\nQ: {r['q']}\n"
                 f"A: {r['answer'][:400]}\nAlasan: {'; '.join(r['fails'])}\n"
                 f"Diagnosis: {r.get('diagnosis') or '-'}\n"
                 f"Rencana: {json.dumps(r['plan'], ensure_ascii=False)[:300]}")
    return "\n".join(L), passed == n and not errors


def keep_existing(existing: list[dict], selected_ids: set, wanted: set, resume: bool) -> list[dict]:
    """Baris lama yang dipertahankan saat run dimulai. Kasus yang TIDAK dipilih (--ids/--only) tidak
    pernah disentuh, jadi menjalankan satu-dua kasus tak menghapus hasil kasus lain. Untuk kasus yang
    dipilih: bila --resume, simpan yang sudah berhasil; bila tidak, buang agar dijalankan ulang."""
    kept = []
    for r in existing:
        if r["id"] not in selected_ids:
            kept.append(r)
        elif resume and not r["error"] and (r["id"], r["run"]) in wanted:
            kept.append(r)
    return kept


def judge_only(args) -> int:
    """Beri skor judge pada jawaban TERSIMPAN yang belum punya skor, tanpa memanggil chatbot lagi.
    Jauh lebih hemat kuota daripada --judge (yang menjawab ulang semua pertanyaan)."""
    if not RUNS.exists():
        print(f"{RUNS} belum ada; jalankan evaluasi dulu.")
        return 2
    from rag import llm
    llm.GIVE_UP_WAIT = llm.MAX_WAIT = args.llm_wait
    by_id = {c["id"]: c for c in E2E_CASES}
    rows = [json.loads(l) for l in RUNS.read_text(encoding="utf-8").splitlines() if l.strip()]
    todo = [r for r in rows if not r["error"] and not (r.get("judge") and "error" not in r["judge"])]
    print(f"=== JUDGE-ONLY: {len(todo)} dari {len(rows)} jawaban belum dinilai (model judge: "
          f"{args.judge_model or 'bawaan'}) ===")
    for r in todo:
        c = by_id.get(r["id"], {})
        jd = judge(r["q"], r.get("context", ""), r["answer"], args.judge_model, args.retry_wait, c.get("history"))
        r["judge"] = jd
        RUNS.write_text("".join(json.dumps(x, ensure_ascii=False, default=str) + "\n" for x in rows), encoding="utf-8")
        tag = "ERROR " + jd["error"] if "error" in jd else f"F={jd['faithfulness']:g} R={jd['relevancy']:g}"
        print(f"  {r['id']:<16}{tag}")
        if jd.get("daily_quota"):
            print("\nKuota HARIAN habis. Lanjutkan besok (jalankan perintah yang sama) atau pakai --judge-model lain.")
            break
        time.sleep(args.sleep)
    text, ok_all = summarize(rows, max((r["run"] for r in rows), default=1))
    print("\n=== RINGKASAN ===")
    print(text)
    REPORT.write_text(f"# Laporan evaluasi end-to-end (judge-only)\n\n{text}\n", encoding="utf-8")
    return 0


def rescore(args) -> int:
    if not RUNS.exists():
        print(f"{RUNS} belum ada; jalankan evaluasi dulu.")
        return 2
    df = load_df()
    by_id = {c["id"]: c for c in E2E_CASES}
    rows = [json.loads(l) for l in RUNS.read_text(encoding="utf-8").splitlines() if l.strip()]
    out = []
    for r in rows:
        c = by_id.get(r["id"])
        if c and not r["error"]:
            ok, fails = check(c, r["answer"], df)
            ev = evidence_in_ctx(c, r.get("context", ""), df)
            r.update(passed=ok, fails=fails, evidence_in_context=ev, diagnosis=diagnose(c, ok, r["answer"], ev),
                     ungrounded=[] if c.get("refuse") else m.ungrounded_numbers(r["answer"], r.get("context", ""), c["q"]))
        out.append(r)
    RUNS.write_text("".join(json.dumps(r, ensure_ascii=False, default=str) + "\n" for r in out), encoding="utf-8")
    print(f"=== NILAI ULANG {len(out)} jawaban tersimpan (tanpa API) ===")
    text, ok_all = summarize(out, max((r["run"] for r in out), default=1))
    print(text)
    REPORT.write_text(f"# Laporan evaluasi end-to-end (dinilai ulang)\n\n{text}\n", encoding="utf-8")
    return 0 if ok_all else 1


# ------------------------------------------------------------------ main
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rescore", action="store_true",
                    help="nilai ulang jawaban TERSIMPAN di e2e_runs.jsonl tanpa memanggil API (0 token): "
                         "dipakai setelah memperbaiki checker/golden set")
    ap.add_argument("--judge", action="store_true", help="aktifkan LLM-as-judge")
    ap.add_argument("--judge-only", action="store_true",
                    help="beri skor judge pada jawaban TERSIMPAN yang belum bernilai, tanpa memanggil chatbot "
                         "(hemat kuota; pakai bersama --judge-model)")
    ap.add_argument("--judge-model", default=os.getenv("EVAL_JUDGE_MODEL") or None,
                    help="model judge; pakai model BERBEDA dari penjawab (kuota Groq per model)")
    ap.add_argument("--only", nargs="*", help="hanya kategori ini, mis. jumlah batas")
    ap.add_argument("--ids", nargs="*", help="hanya id kasus ini, mis. pns_p per_status")
    ap.add_argument("--repeat", type=int, default=1, help="ulangi tiap kasus N kali (cek kestabilan)")
    ap.add_argument("--resume", action="store_true", help="lanjutkan: lewati percobaan yang sudah berhasil")
    ap.add_argument("--llm-wait", type=float, default=75,
                    help="tunggu sampai segini detik saat 429 DI DALAM satu panggilan LLM, jadi hasil planner "
                         "tidak terbuang (bawaan kode chatbot menyerah bila diminta menunggu >20 detik)")
    ap.add_argument("--sleep", type=float, default=45, help="jeda antar pertanyaan (detik) agar tak kena 429")
    ap.add_argument("--retry-wait", type=float, default=float(os.getenv("EVAL_RETRY_WAIT", 65)),
                    help="tunggu (detik) bila 429 tanpa header retry-after; kuota Groq per menit, jadi ~65")
    ap.add_argument("--retries", type=int, default=3, help="berapa kali mengulang pertanyaan yang kena 429")
    args = ap.parse_args()

    if args.rescore:
        return rescore(args)
    if args.judge_only:
        return judge_only(args)

    from rag.pipeline import answer                 # impor lambat: butuh DB + API key
    from rag import llm
    llm.GIVE_UP_WAIT = llm.MAX_WAIT = args.llm_wait   # hanya berlaku di proses eval, produksi tak berubah
    logging.getLogger().addHandler(_db)

    df = load_df()
    cases = [c for c in E2E_CASES
             if (not args.only or c["cat"] in args.only) and (not args.ids or c["id"] in args.ids)]
    if not cases:
        print("Tidak ada kasus yang cocok dengan --only/--ids.")
        return 2
    wanted = {(c["id"], r) for c in cases for r in range(1, args.repeat + 1)}

    OUT.mkdir(exist_ok=True)
    rows: list[dict] = []
    if not args.resume and RUNS.exists() and RUNS.stat().st_size > 0:
        bak = OUT / f"e2e_runs.{time.strftime('%Y%m%d-%H%M%S')}.bak.jsonl"
        bak.write_bytes(RUNS.read_bytes())          # run tanpa --resume menimpa hasil lama; simpan cadangannya
        print(f"(hasil sebelumnya dicadangkan ke {bak}; pakai --resume agar tidak mengulang dari nol)")
    if RUNS.exists():
        existing = [json.loads(l) for l in RUNS.read_text(encoding="utf-8").splitlines() if l.strip()]
        rows = keep_existing(existing, {c["id"] for c in cases}, wanted, args.resume)
    RUNS.write_text("".join(json.dumps(r, ensure_ascii=False, default=str) + "\n" for r in rows),
                    encoding="utf-8")
    done = {(r["id"], r["run"]) for r in rows}

    todo = sum(1 for k in wanted if k not in done)
    print(f"\n=== END-TO-END ({len(cases)} kasus x {args.repeat}, data {len(df):,} baris; "
          f"{len(done & wanted)} sudah selesai, {todo} dijalankan) ===\n")
    print(f"{'':2}{'id':<16}{'kategori':<11}{'#':>2}{'detik':>7}  {'grounded':<9} catatan")

    interrupted = False
    try:
        stop = False
        for run in range(1, args.repeat + 1):
            for c in cases:
                if (c["id"], run) in done:
                    continue
                row = run_case(answer, c, run, df, args)
                rows.append(row)
                with RUNS.open("a", encoding="utf-8") as f:       # simpan seketika
                    f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
                g = "ya" if not row["ungrounded"] else f"? {row['ungrounded'][:3]}"
                mark = "!" if row["error"] else ("✓" if row["passed"] else "✗")
                print(f"{mark:2}{c['id']:<16}{c['cat']:<11}{run:>2}{row['seconds']:>7.1f}  {g:<9} "
                      f"{'; '.join(row['fails'])}")
                if row["daily_quota"]:
                    print("\nKuota HARIAN habis (bukan per menit). Berhenti; hasil tersimpan. Lanjutkan "
                          "besok dengan --resume, atau ganti GROQ_MODEL / GROQ_FALLBACK_MODEL.")
                    stop = True
                    break
                time.sleep(args.sleep)
            if stop:
                break
    except KeyboardInterrupt:
        interrupted = True
        print("\nDihentikan manual. Hasil sejauh ini sudah tersimpan; lanjutkan dengan --resume.")

    text, all_ok = summarize(rows, args.repeat)
    print("\n=== RINGKASAN ===")
    print(text)
    REPORT.write_text(f"# Laporan evaluasi end-to-end\n\n{text}\n", encoding="utf-8")
    print(f"\nDetail lengkap: {RUNS}\nLaporan       : {REPORT}")
    if not any(not r["error"] for r in rows):
        return 2
    return 0 if all_ok and not interrupted else 1


if __name__ == "__main__":
    sys.exit(main())
