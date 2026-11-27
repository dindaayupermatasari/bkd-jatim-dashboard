from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import get_db

# Tanggal acuan dipakai BERSAMA dengan fitur Perbandingan Antar OPD, supaya
# angka "pensiun 12 bulan" di dua halaman itu sama. Diimpor (bukan disalin),
# jadi kalau tanggal acuan diperbarui di opd_service.py, halaman ini ikut.
from app.services.opd_service import REFERENCE_DATE

router = APIRouter(tags=["Proyeksi Pensiun BUP"])


# ============================================================
# PROYEKSI PENSIUN BUP — DETAIL (halaman Proyeksi Pensiun)
# ============================================================
# Halaman ini sengaja TIDAK menghitung persentase pegawai pensiun per OPD
# (ranking Kritis/Waspada/Aman). Itu sudah ada di fitur Perbandingan
# Antar OPD. Alur halaman (satu bagian = satu pertanyaan):
#   Ringkasan  -> kpi
#   1. Seberapa besar & kapan?  -> chart_tren
#   2. Siapa yang pensiun?      -> chart_tren (jenis ASN) + klaster_heatmap (klaster jabatan)
#   3. Di mana?                 -> opd_beban (OPD x tahun + % pegawai); opd_top_volume &
#                                  cabang_breakdown tetap dikirim (dipakai insight.py)
#   4. Apa yang jatuh tempo?    -> agenda_bulanan (12 bulan ke depan)
#
# CATATAN soal kolom `opd`:
# - Di tabel `pns`, kolom opd hanya berisi nama OPD induk.
# - Di `pppk_full` dan `pppk_pw`, kolom opd berisi PATH HIERARKIS dipisah
#   " - " sampai level sekolah/UPT/cabang. Jadi selalu ekstrak:
#     opd_induk  = segmen pertama
#     opd_cabang = wilayah dari segmen kedua kalau berpola "CABANG DINAS ..."

PENSIUN_BUP_TAHUN_AWAL = 2026
PENSIUN_BUP_TAHUN_AKHIR = 2035
PENSIUN_BUP_TAHUN_KUMULATIF_AKHIR = 2030  # jendela "5 tahun ke depan"
PENSIUN_BUP_TOP_KLASTER = 8  # sisanya digabung jadi "Lainnya"
PENSIUN_BUP_TOP_CABANG = 10
PENSIUN_BUP_AGENDA_BULAN = 12

# UPPER(TRIM(...)) sama persis dengan opd_service.py, supaya nama OPD bisa dicocokkan
_OPD_INDUK_SQL = "UPPER(TRIM(split_part(opd, ' - ', 1)))"
_OPD_CABANG_SQL = r"""
    CASE
        WHEN split_part(opd, ' - ', 2) LIKE 'CABANG DINAS%' THEN
            COALESCE(
                NULLIF(TRIM(substring(split_part(opd, ' - ', 2) from 'WILAYAH\s+(.+)$')), ''),
                NULLIF(TRIM(substring(split_part(opd, ' - ', 2) from 'KABUPATEN\s+(.+)$')), '')
            )
        ELSE NULL
    END
"""

# CTE bersama: satu baris per ASN dengan tanggal BUP-nya.
_SEMUA_ASN_CTE = f"""
    semua_asn AS (
        SELECT {_OPD_INDUK_SQL} AS opd_induk, {_OPD_CABANG_SQL} AS opd_cabang,
               klaster, 'PNS' AS jenis, safe_to_date(tmt_bup) AS tanggal_bup
        FROM pns
        WHERE opd IS NOT NULL AND tmt_bup IS NOT NULL

        UNION ALL

        SELECT {_OPD_INDUK_SQL}, {_OPD_CABANG_SQL},
               klaster, 'PPPK', safe_to_date(bup)
        FROM pppk_full
        WHERE opd IS NOT NULL AND bup IS NOT NULL

        UNION ALL

        SELECT {_OPD_INDUK_SQL}, {_OPD_CABANG_SQL},
               klaster, 'PPPK PW', safe_to_date(tmt_bup)
        FROM pppk_pw
        WHERE opd IS NOT NULL AND tmt_bup IS NOT NULL
    )
"""

# CTE untuk PENYEBUT persentase: seluruh pegawai per OPD, termasuk yang
# kolom BUP-nya kosong (beda dengan _SEMUA_ASN_CTE yang hanya ASN ber-BUP).
_SEMUA_PEGAWAI_CTE = f"""
    semua_pegawai AS (
        SELECT {_OPD_INDUK_SQL} AS opd_induk, 'PNS' AS jenis FROM pns WHERE opd IS NOT NULL
        UNION ALL
        SELECT {_OPD_INDUK_SQL}, 'PPPK' FROM pppk_full WHERE opd IS NOT NULL
        UNION ALL
        SELECT {_OPD_INDUK_SQL}, 'PPPK PW' FROM pppk_pw WHERE opd IS NOT NULL
    )
"""

_BULAN_SINGKAT = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun",
                  "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]

_JENIS_KEY = {"PNS": "pns", "PPPK": "pppk", "PPPK PW": "pppk_pw"}


def _tambah_bulan(d: date, n: int) -> date:
    """Geser tanggal (selalu tanggal 1) sebanyak n bulan."""
    idx = d.year * 12 + (d.month - 1) + n
    return date(idx // 12, idx % 12 + 1, 1)


@router.get("/api/dashboard/pensiun-bup")
def dashboard_pensiun_bup(
    status: str | None = None,  # None=semua, "PNS", "PPPK", "PPPK PW"
    db: Session = Depends(get_db),
):
    # --- Query utama: opd x cabang x klaster x jenis x tahun ---
    query = text(f"""
        WITH {_SEMUA_ASN_CTE}
        SELECT opd_induk, opd_cabang, klaster, jenis,
               EXTRACT(YEAR FROM tanggal_bup)::int AS year,
               COUNT(*) AS total
        FROM semua_asn
        WHERE opd_induk <> ''
          AND tanggal_bup IS NOT NULL
          AND EXTRACT(YEAR FROM tanggal_bup) BETWEEN :tahun_awal AND :tahun_akhir
          AND (:status IS NULL OR jenis = :status)
        GROUP BY opd_induk, opd_cabang, klaster, jenis, year
    """)
    rows = (
        db.execute(
            query,
            {
                "tahun_awal": PENSIUN_BUP_TAHUN_AWAL,
                "tahun_akhir": PENSIUN_BUP_TAHUN_AKHIR,
                "status": status,
            },
        )
        .mappings()
        .all()
    )

    if not rows:
        return {
            "kpi": None,
            "lonjakan": None,
            "filter_status": status,
            "chart_tren": [],
            "opd_top_volume": [],
            "opd_beban": [],
            "total_asn_provinsi": 0,
            "klaster_heatmap": None,
            "agenda_bulanan": None,
            "cabang_breakdown": None,
        }

    # --- Query agenda: 12 bulan setelah REFERENCE_DATE ---
    # Sama dengan jendela "pensiun 12 bulan" di Perbandingan Antar OPD
    # (REFERENCE_DATE s.d. REFERENCE_DATE + 12 bulan). Rentang pakai tanggal,
    # bukan tahun, jadi bisa melewati pergantian tahun.
    awal_agenda = _tambah_bulan(REFERENCE_DATE.replace(day=1), 1)
    akhir_agenda = _tambah_bulan(awal_agenda, PENSIUN_BUP_AGENDA_BULAN)
    agenda_rows = (
        db.execute(
            text(f"""
                WITH {_SEMUA_ASN_CTE}
                SELECT EXTRACT(YEAR FROM tanggal_bup)::int AS year,
                       EXTRACT(MONTH FROM tanggal_bup)::int AS month,
                       COUNT(*) AS total
                FROM semua_asn
                WHERE opd_induk <> ''
                  AND tanggal_bup >= :awal AND tanggal_bup < :akhir
                  AND (:status IS NULL OR jenis = :status)
                GROUP BY year, month
            """),
            {"awal": awal_agenda, "akhir": akhir_agenda, "status": status},
        )
        .mappings()
        .all()
    )

    # --- Agregasi ---
    tahun_range = list(range(PENSIUN_BUP_TAHUN_AWAL, PENSIUN_BUP_TAHUN_AKHIR + 1))
    tahun_kumulatif = [y for y in tahun_range if y <= PENSIUN_BUP_TAHUN_KUMULATIF_AKHIR]

    per_opd_year: dict[str, dict[int, int]] = {}
    per_opd_cabang: dict[str, dict[str, int]] = {}
    per_klaster_year: dict[str, dict[int, int]] = {}
    per_jenis_year: dict[str, dict[int, int]] = {}
    total_per_tahun = {y: 0 for y in tahun_range}

    for r in rows:
        opd, y, n = r["opd_induk"], r["year"], r["total"]
        per_opd_year.setdefault(opd, {})
        per_opd_year[opd][y] = per_opd_year[opd].get(y, 0) + n

        if r["opd_cabang"]:
            per_opd_cabang.setdefault(opd, {})
            per_opd_cabang[opd][r["opd_cabang"]] = (
                per_opd_cabang[opd].get(r["opd_cabang"], 0) + n
            )

        klaster = r["klaster"] or "Tidak Terklasifikasi"
        per_klaster_year.setdefault(klaster, {})
        per_klaster_year[klaster][y] = per_klaster_year[klaster].get(y, 0) + n

        per_jenis_year.setdefault(r["jenis"], {})
        per_jenis_year[r["jenis"]][y] = per_jenis_year[r["jenis"]].get(y, 0) + n

        total_per_tahun[y] += n

    def total_opd_tahun(opd: str, y: int) -> int:
        return per_opd_year.get(opd, {}).get(y, 0)

    total_kumulatif_per_opd = {
        opd: sum(total_opd_tahun(opd, y) for y in tahun_kumulatif)
        for opd in per_opd_year
    }
    opd_terurut_volume = sorted(
        total_kumulatif_per_opd.items(), key=lambda kv: kv[1], reverse=True
    )
    total_5_tahun = sum(total_per_tahun[y] for y in tahun_kumulatif)

    opd_top_volume = [
        {
            "opd": opd,
            "total": total,
            "persen_dari_total": round(total * 100.0 / total_5_tahun, 1)
            if total_5_tahun
            else 0,
            # pola per tahun (tahun_range) untuk sparkline
            "y": [total_opd_tahun(opd, y) for y in tahun_range],
        }
        for opd, total in opd_terurut_volume[:5]
    ]

    # --- Beban pensiun per OPD (semua OPD): jumlah per tahun pada jendela
    # 5 tahun + persentase terhadap seluruh pegawai OPD. Murni data BUP;
    # TIDAK memakai skor/kategori Perbandingan Antar OPD.
    pegawai_rows = (
        db.execute(
            text(f"""
                WITH {_SEMUA_PEGAWAI_CTE}
                SELECT opd_induk, COUNT(*) AS total
                FROM semua_pegawai
                WHERE opd_induk <> '' AND (:status IS NULL OR jenis = :status)
                GROUP BY opd_induk
            """),
            {"status": status},
        )
        .mappings()
        .all()
    )
    pegawai_per_opd = {r["opd_induk"]: r["total"] for r in pegawai_rows}
    # Penyebut persentase = SELURUH pegawai Jawa Timur (mengikuti filter jenis),
    # bukan pegawai per OPD. Dihitung dari semua OPD, termasuk yang tidak
    # punya pensiun pada rentang tahun, supaya angkanya utuh.
    total_asn_provinsi = sum(pegawai_per_opd.values())

    opd_beban = []
    for opd, total in opd_terurut_volume:
        y_jendela = [total_opd_tahun(opd, y) for y in tahun_kumulatif]
        total_pegawai = pegawai_per_opd.get(opd, 0)
        opd_beban.append(
            {
                "opd": opd,
                "total": total,
                "total_asn_opd": total_pegawai,
                # % terhadap seluruh pegawai Jawa Timur
                "persen_pegawai": round(total * 100.0 / total_asn_provinsi, 2)
                if total_asn_provinsi
                else 0,
                "puncak_tahun": tahun_kumulatif[max(range(len(y_jendela)), key=lambda i: y_jendela[i])]
                if total
                else None,
                "y": y_jendela,
            }
        )

    # --- 2. Tren per tahun: komposisi jenis ASN + kumulatif ---
    total_10_tahun = sum(total_per_tahun.values())
    chart_tren = []
    kumulatif = 0
    for y in tahun_range:
        kumulatif += total_per_tahun[y]
        entry = {
            "year": str(y),
            "total": total_per_tahun[y],
            "kumulatif": kumulatif,
            "kumulatif_persen": round(kumulatif * 100.0 / total_10_tahun, 1)
            if total_10_tahun
            else 0,
        }
        for jenis, key in _JENIS_KEY.items():
            entry[key] = per_jenis_year.get(jenis, {}).get(y, 0)
        chart_tren.append(entry)

    # --- 3. Heatmap klaster jabatan x tahun ---
    # Ranking untuk grafik memakai jendela 5 tahun (tahun_kumulatif), sedangkan
    # klaster_terurut (10 tahun) tetap dipakai KPI "Klaster Jabatan Terbanyak".
    klaster_terurut = sorted(
        per_klaster_year.items(), key=lambda kv: sum(kv[1].values()), reverse=True
    )
    klaster_terurut_5 = sorted(
        per_klaster_year.items(),
        key=lambda kv: sum(kv[1].get(y, 0) for y in tahun_kumulatif),
        reverse=True,
    )
    klaster_top = klaster_terurut_5[:PENSIUN_BUP_TOP_KLASTER]
    klaster_sisa = klaster_terurut_5[PENSIUN_BUP_TOP_KLASTER:]

    def _baris_klaster(nama: str, per_year: dict[int, int]) -> dict:
        y_list = [per_year.get(y, 0) for y in tahun_range]
        total = sum(y_list)
        idx_puncak = max(range(len(y_list)), key=lambda i: y_list[i])
        return {
            "klaster": nama,
            "y": y_list,
            "total": total,
            "total_5_tahun": sum(per_year.get(y, 0) for y in tahun_kumulatif),
            "persen_dari_total": round(total * 100.0 / total_10_tahun, 1)
            if total_10_tahun
            else 0,
            "puncak_tahun": tahun_range[idx_puncak],
            "puncak_total": y_list[idx_puncak],
        }

    heatmap_rows = [_baris_klaster(nama, py) for nama, py in klaster_top]
    if klaster_sisa:
        gabungan: dict[int, int] = {}
        for _, py in klaster_sisa:
            for y, n in py.items():
                gabungan[y] = gabungan.get(y, 0) + n
        heatmap_rows.append(_baris_klaster(f"Lainnya ({len(klaster_sisa)} klaster)", gabungan))

    klaster_heatmap = {"years": [str(y) for y in tahun_range], "rows": heatmap_rows}

    # --- 4. Agenda bulanan 12 bulan ke depan (zero-fill) ---
    per_bulan = {(r["year"], r["month"]): r["total"] for r in agenda_rows}
    agenda_list = []
    for i in range(PENSIUN_BUP_AGENDA_BULAN):
        d = _tambah_bulan(awal_agenda, i)
        agenda_list.append(
            {
                "label": f"{_BULAN_SINGKAT[d.month - 1]} {str(d.year)[2:]}",
                "year": d.year,
                "month": d.month,
                "total": per_bulan.get((d.year, d.month), 0),
            }
        )
    total_agenda = sum(a["total"] for a in agenda_list)
    puncak_agenda = max(agenda_list, key=lambda a: a["total"])
    agenda_bulanan = {
        "tanggal_acuan": REFERENCE_DATE.isoformat(),
        "dari": agenda_list[0]["label"],
        "sampai": agenda_list[-1]["label"],
        "total": total_agenda,
        "rata_rata_per_bulan": round(total_agenda / PENSIUN_BUP_AGENDA_BULAN),
        "bulan_puncak": {"label": puncak_agenda["label"], "total": puncak_agenda["total"]}
        if total_agenda
        else None,
        "bulan": agenda_list,
    }

    # --- 5. Sebaran cabang/wilayah: OPD volume terbesar yang punya data cabang ---
    cabang_breakdown = None
    for opd, _ in opd_terurut_volume:
        cabang_counts = per_opd_cabang.get(opd)
        if cabang_counts:
            top_cabang = sorted(cabang_counts.items(), key=lambda kv: kv[1], reverse=True)
            cabang_breakdown = {
                "opd": opd,
                "total_cabang_terdeteksi": sum(cabang_counts.values()),
                "cabang": [
                    {"nama": nama, "total": total}
                    for nama, total in top_cabang[:PENSIUN_BUP_TOP_CABANG]
                ],
            }
            break

    # --- 6. KPI ---
    puncak_idx = max(range(len(tahun_range)), key=lambda i: total_per_tahun[tahun_range[i]])
    # KPI tetap berbasis 10 tahun (sesuai label kartu), terpisah dari ranking grafik
    klaster_utama = _baris_klaster(*klaster_terurut[0]) if klaster_terurut else None
    kpi = {
        "pensiun_tahun_ini": {
            "tahun": PENSIUN_BUP_TAHUN_AWAL,
            "total": total_per_tahun[PENSIUN_BUP_TAHUN_AWAL],
        },
        "kumulatif_5_tahun": {
            "dari_tahun": PENSIUN_BUP_TAHUN_AWAL,
            "sampai_tahun": PENSIUN_BUP_TAHUN_KUMULATIF_AKHIR,
            "total": total_5_tahun,
        },
        "tahun_puncak": {
            "tahun": tahun_range[puncak_idx],
            "total": total_per_tahun[tahun_range[puncak_idx]],
        },
        "klaster_terbanyak": {
            "nama": klaster_utama["klaster"],
            "total": klaster_utama["total"],
            "persen": klaster_utama["persen_dari_total"],
        }
        if klaster_utama
        else None,
        "opd_tertinggi": {
            "nama": opd_terurut_volume[0][0],
            "total_5_tahun": opd_terurut_volume[0][1],
        },
        "top5_opd_persen_dari_total": round(
            sum(t for _, t in opd_terurut_volume[:5]) * 100.0 / total_5_tahun, 1
        )
        if total_5_tahun
        else 0,
    }

    # --- 7. Lonjakan YoY terbesar ---
    lonjakan = None
    pct_max = None
    for i in range(1, len(tahun_range)):
        sebelum, ini = total_per_tahun[tahun_range[i - 1]], total_per_tahun[tahun_range[i]]
        if sebelum <= 0:
            continue
        pct = round((ini - sebelum) / sebelum * 100, 1)
        if pct_max is None or pct > pct_max:
            pct_max = pct
            lonjakan = {
                "dari_tahun": tahun_range[i - 1],
                "ke_tahun": tahun_range[i],
                "pct": pct,
            }

    return {
        "kpi": kpi,
        "lonjakan": lonjakan,
        "filter_status": status,
        "chart_tren": chart_tren,
        "opd_top_volume": opd_top_volume,
        "opd_beban": opd_beban,
        "total_asn_provinsi": total_asn_provinsi,
        "klaster_heatmap": klaster_heatmap,
        "agenda_bulanan": agenda_bulanan,
        "cabang_breakdown": cabang_breakdown,
    }
