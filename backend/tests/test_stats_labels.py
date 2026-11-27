"""Uji (pytest, SQLite lokal): kode jenis kelamin L/P tampil sebagai kata di hasil perhitungan,
supaya LLM tidak salah baca "P" sebagai laki-laki.  python -m pytest tests/test_stats_labels.py"""
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine

from rag import stats

CSV = Path(__file__).resolve().parents[1] / "data" / "pegawai_normalized.csv"
COLS = ["sumber", "status_kepegawaian", "jenis_kelamin", "usia", "tahun_bup", "agama", "pendidikan", "klaster",
        "pangkat", "gol", "jenis_jabatan", "eselon", "nama_jabatan", "opd_induk", "opd_unit", "masa_kerja"]


def _engine():
    df = pd.read_csv(CSV, low_memory=False)
    df["tahun_bup"] = pd.to_datetime(df["tmt_bup"], errors="coerce").dt.year
    eng = create_engine("sqlite://")
    df[COLS].to_sql(stats.VIEW, eng, index=False)
    stats.load_catalog(eng, force=True)
    return df, eng


def test_show_value():
    assert stats.show_value("jenis_kelamin", "P") == "perempuan"
    assert stats.show_value("jenis_kelamin", "L") == "laki-laki"
    assert stats.show_value("agama", "Islam") == "Islam"            # kolom lain tidak berubah


def test_gender_filter_description_and_count():
    df, eng = _engine()
    r = stats.run_query({"metric": "count", "filters": [
        {"column": "sumber", "op": "eq", "value": "pns"},
        {"column": "jenis_kelamin", "op": "eq", "value": "P"}]}, eng)
    assert "perempuan" in r["description"] and "= P" not in r["description"]
    want = int(((df.sumber == "pns") & (df.jenis_kelamin == "P")).sum())
    assert r["rows"][0]["nilai"] == want                            # angka tetap benar


def test_gender_group_by_rows_use_words():
    _, eng = _engine()
    r = stats.run_query({"metric": "count", "group_by": ["jenis_kelamin"]}, eng)
    labels = {row["jenis_kelamin"] for row in r["rows"]}
    assert {"laki-laki", "perempuan"} <= labels and not ({"L", "P"} & labels)
