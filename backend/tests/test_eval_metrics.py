"""Uji offline fungsi metrik evaluasi (tanpa API/DB):  python -m pytest tests/test_eval_metrics.py -q"""
from tests import eval_metrics as m


class _Resp:
    def __init__(self, h): self.headers = h


class _Err(Exception):
    def __init__(self, msg="", code=None, headers=None):
        super().__init__(msg)
        self.status_code = code
        self.response = _Resp(headers or {})


def test_hyphen_variants_match():
    assert "s-1" in m.norm("Pendidikan terbanyak adalah S\u20111 (21.225)")   # U+2011
    assert "s-1" in m.norm("S\u20131")                                          # en dash


def test_parse_numbers_indonesian_format():
    assert m.parse_numbers("35.744 orang, rata-rata 46,57 tahun, 2536") == [35744.0, 46.57, 2536.0]
    assert m.has_number("sebanyak 80.277 orang", 80277)
    assert m.has_number("46,57 tahun", 46.6, tol=0.06)
    assert not m.has_number("46,57 tahun", 47, tol=0.06)


def test_ungrounded_numbers():
    ctx = "PNS: 35.735; PPPK: 23.310"
    assert m.ungrounded_numbers("PNS 35.735 dan PPPK 23.310", ctx) == []
    assert m.ungrounded_numbers("Total 59.045 orang", ctx) == [59045.0]
    assert m.ungrounded_numbers("Pada tahun 2027 ada 5 OPD", ctx) == []       # tahun & angka kecil diabaikan


def test_refusal():
    assert m.is_refusal("Maaf, data itu tidak tersedia.")
    assert not m.is_refusal("Jumlah PNS adalah 35.735 orang.")


def test_rank_and_mrr():
    keys = ["a:1", "glosarium:bup", "c:3"]
    r = m.first_hit_rank(keys, [r"^glosarium:bup$"])
    assert r == 2 and m.hit_at_k(r, 3) and not m.hit_at_k(r, 1)
    assert m.reciprocal_rank(r) == 0.5 and m.reciprocal_rank(None) == 0.0


def test_wilson_interval():
    lo, hi = m.wilson(15, 16)
    assert 0.69 < lo < 0.72 and 0.98 < hi <= 1.0
    assert m.wilson(0, 0) == (0.0, 0.0)
    lo, hi = m.wilson(8, 16)
    assert lo < 0.5 < hi


def test_rate_limit_detection():
    assert m.is_rate_limit(_Err("boom", code=429))
    assert m.is_rate_limit(RuntimeError("Error code: 429 - too many requests"))
    assert not m.is_rate_limit(RuntimeError("Error code: 500"))
    assert not m.is_rate_limit(None)


def test_daily_quota_and_retry_after():
    assert m.is_daily_quota(_Err("Rate limit reached ... tokens per day (TPD)", code=429))
    assert m.is_daily_quota(_Err("x", code=429, headers={"retry-after": "3000"}))
    assert not m.is_daily_quota(_Err("tokens per minute", code=429, headers={"retry-after": "12"}))
    assert m.retry_after(_Err("x", code=429, headers={"retry-after": "12"})) == 14.0
    assert m.retry_after(_Err("x", code=429), default=65) == 65


def test_space_grouped_thousands():
    # model kecil sering menulis "80 277" (spasi/NBSP/NNBSP) alih-alih "80.277"
    assert m.parse_numbers("**80 277 orang**") == [80277.0]
    assert m.parse_numbers("PNS: 35\u202f735, PPPK: 23\u00a0310") == [35735.0, 23310.0]
    assert m.has_number("sebanyak 52 809 pegawai", 52809)
    assert m.parse_numbers("tahun 2026 123 orang") == [2026.0, 123.0]      # bukan 26123
    assert m.ungrounded_numbers("Total 80 277 orang", "80.277") == []


def test_refusal_polite_scope_message():
    msg = ("Saya hanya dapat menjawab pertanyaan seputar data kepegawaian. "
           "Informasi tentang presiden Amerika Serikat tidak termasuk dalam cakupan tersebut.")
    assert m.is_refusal(msg)


def test_db_error_detection_through_cause_chain():
    class OperationalError(Exception):
        pass
    try:
        try:
            raise ConnectionError("server closed the connection unexpectedly")
        except ConnectionError as inner:
            raise RuntimeError("wrapper") from inner
    except RuntimeError as e:
        assert m.is_db_error(e)                      # lewat rantai __cause__
    assert m.is_db_error(OperationalError("x"))
    assert not m.is_db_error(ValueError("angka salah"))
    assert not m.is_db_error(None)


def test_mentions_any_for_citation_check():
    ans = "Menurut Pasal 239 ayat (2) PP 11/2017, BUP adalah 58 tahun."
    assert m.mentions_any(ans, ["pasal 239"])
    assert m.mentions_any(ans, ["uu 20/2023", "PP 11/2017"])        # salah satu cukup, huruf besar-kecil bebas
    assert not m.mentions_any(ans, ["pasal 37", "uu 20/2023"])
    assert m.mentions_any("Pasal 239 (2)", ["pasal 239"])


def test_check_alternatives_and_forbid():
    import pandas as pd
    from tests import eval_e2e as e
    df = pd.DataFrame({"x": [1]})
    c = {"truth": lambda d: [(21225, 21223)]}
    assert e.check(c, "S-1: 21.223 orang", df)[0]                  # salah satu angka sah
    assert e.check(c, "S-1: 21.225 orang", df)[0]
    assert not e.check(c, "S-1: 21.000 orang", df)[0]
    pns_p = {"truth": lambda d: [(19180,)], "forbid": ["tidak dapat", "laki"]}
    assert e.check(pns_p, "PNS perempuan berjumlah 19.180 orang.", df)[0]
    ok, why = e.check(pns_p, "Hanya ada PNS laki-laki (19 180 orang); tidak dapat menghitung PNS perempuan.", df)
    assert not ok and "terlarang" in why[0]                          # angka ada, tetapi jawabannya salah


def test_keep_existing_does_not_wipe_unselected_cases():
    from tests import eval_e2e as e
    old = [{"id": "a", "run": 1, "error": False}, {"id": "b", "run": 1, "error": False},
           {"id": "c", "run": 1, "error": True}]
    wanted = {("b", 1)}
    # menjalankan hanya kasus b TANPA --resume: b dijalankan ulang, a dan c tidak disentuh
    assert [r["id"] for r in e.keep_existing(old, {"b"}, wanted, resume=False)] == ["a", "c"]
    # dengan --resume: b yang sudah berhasil dipertahankan juga
    assert [r["id"] for r in e.keep_existing(old, {"b"}, wanted, resume=True)] == ["a", "b", "c"]
    # kasus terpilih yang error selalu dijalankan ulang
    assert [r["id"] for r in e.keep_existing(old, {"c"}, {("c", 1)}, resume=True)] == ["a", "b"]


def test_parse_judge_ignores_reasoning_block():
    from tests import eval_e2e as e
    raw = '<think>Cek {angka} dulu... hasilnya {ok}</think>\n{"faithfulness": 5, "relevancy": 4, "reason": "sesuai"}'
    assert e.parse_judge(raw) == {"faithfulness": 5.0, "relevancy": 4.0, "reason": "sesuai"}
    assert e.parse_judge('{"faithfulness": 3, "relevancy": 2}')["reason"] == ""
