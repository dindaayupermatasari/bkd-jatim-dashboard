"""Uji OFFLINE untuk golden set (tanpa API/DB): memastikan kunci jawaban tidak salah ketik dan
benar-benar ada di data. Dijalankan dengan:  python -m pytest tests/test_eval_cases.py"""
import json
import re
from pathlib import Path

from tests import eval_metrics as m
from tests.eval_cases import E2E_CASES, RETRIEVAL_CASES, load_df

PERATURAN = Path(__file__).resolve().parents[1] / "data" / "peraturan.jsonl"


def _docs():
    return [json.loads(l) for l in PERATURAN.read_text(encoding="utf-8").splitlines() if l.strip()]


def test_ids_unique():
    for cases in (RETRIEVAL_CASES, E2E_CASES):
        ids = [c["id"] for c in cases]
        assert len(ids) == len(set(ids))


def test_peraturan_gold_keys_exist():
    """Setiap gold retrieval bertema peraturan harus cocok dengan minimal satu key nyata."""
    keys = [d["key"] for d in _docs()]
    for c in RETRIEVAL_CASES:
        if any("peraturan:" in g for g in c["gold"]):
            assert any(re.search(g, k) for g in c["gold"] for k in keys), f"gold {c['id']} tak cocok key mana pun"


def test_peraturan_gold_chunks_contain_the_fact():
    """Potongan gold harus memang memuat jawabannya (kata kunci pertanyaan), agar kasus tidak
    menghukum retriever atas potongan yang keliru dipilih."""
    docs = {d["key"]: d["content"] for d in _docs()}
    must = {"r_bup_utama": "65 (enam puluh lima)", "r_pppk_masa": "paling singkat 1 (satu) tahun",
            "r_jenis_asn": "PNS; dan b. PPPK", "r_pw_def": "perjanjian kerja", "r_usia_lamar": "35 (tiga puluh lima)",
            "r_siasn_def": "SIASN", "r_talenta": "Kotak Manajemen Talenta"}
    for c in RETRIEVAL_CASES:
        if c["id"] in must:
            txt = " ".join(v for k, v in docs.items() if any(re.search(g, k) for g in c["gold"]))
            assert m.norm(must[c["id"]]) in m.norm(txt).replace("\n", " "), c["id"]


def test_e2e_peraturan_facts_exist_in_corpus():
    corpus = m.norm(" ".join(d["content"] for d in _docs()))
    for c in E2E_CASES:
        if c["cat"] != "peraturan":
            continue
        assert c.get("cite") or c.get("any"), f"{c['id']} perlu 'cite' atau 'any'"
        for w in c.get("all", []):
            assert m.norm(w) in corpus, f"{c['id']}: '{w}' tak ada di peraturan"
        if c.get("any"):
            assert any(m.norm(w) in corpus for w in c["any"]), f"{c['id']}: tak satu pun 'any' ada di korpus"
        for v in c["truth"](None) if "truth" in c else []:
            assert m.has_number(corpus, float(v)), f"{c['id']}: angka {v} tak ada di korpus"


def test_per_status_truth_matches_chatbot_split():
    df = load_df()
    c = next(c for c in E2E_CASES if c["id"] == "per_status")
    assert [int(v) for v in c["truth"](df)] == [35735, 23310, 21223]     # CPNS (9) dipisah dari PNS
