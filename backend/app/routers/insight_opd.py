import hashlib
import json
import os
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from groq import Groq
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import get_db

router = APIRouter()

# API key khusus halaman Perbandingan Antar OPD, sengaja dipisah dari
# GROQ_API_KEY (dipakai Beranda dan Proyeksi Pensiun) supaya kuota dan
# error-nya tidak saling mengganggu. Modelnya ikut GROQ_MODEL.
GROQ_API_KEY_OPD = os.getenv("GROQ_API_KEY_OPD")
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
groq_client = Groq(api_key=GROQ_API_KEY_OPD) if GROQ_API_KEY_OPD else None

VALID_LEVELS = {"critical", "warning", "info"}

# ============================================================
# CACHE TABLE
# ============================================================
# Satu baris per OPD. "fingerprint" adalah hash dari data OPD itu saja
# (bukan seluruh OPD), jadi perubahan data di OPD lain tidak membuat
# cache OPD ini ikut dibuang. Tabel dibuat otomatis kalau belum ada.

_CACHE_TABLE_DDL = text(r"""
    CREATE TABLE IF NOT EXISTS ai_insights_opd_cache (
        opd_id INTEGER PRIMARY KEY,
        opd_nama TEXT,
        fingerprint TEXT NOT NULL,
        insights JSONB NOT NULL,
        generated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
""")


# Cache insight per OPD untuk tab "Semua OPD" (membahas KPI di tab itu, jadi isinya
# berbeda dari insight tab Prioritas Tindakan dan disimpan di tabel terpisah).
# Satu baris per OPD, terisi otomatis saat baris OPD itu pertama kali dibuka.
_KPI_TABLE_DDL = text(r"""
    CREATE TABLE IF NOT EXISTS ai_insights_opd_kpi_cache (
        opd_id INTEGER PRIMARY KEY,
        opd_nama TEXT,
        fingerprint TEXT NOT NULL,
        insights JSONB NOT NULL,
        generated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
""")


def _ensure_cache_table(db: Session) -> None:
    db.execute(_CACHE_TABLE_DDL)
    db.execute(_KPI_TABLE_DDL)
    db.commit()


TABEL_PRIORITAS = "ai_insights_opd_cache"
TABEL_KPI = "ai_insights_opd_kpi_cache"


def _get_cached_row(
    db: Session, opd_id: int, tabel: str = TABEL_PRIORITAS
) -> dict | None:
    # Nama tabel hanya berasal dari dua konstanta di atas, bukan dari input pengguna.
    return (
        db.execute(
            text(
                "SELECT fingerprint, insights, generated_at "
                f"FROM {tabel} WHERE opd_id = :opd_id"
            ),
            {"opd_id": opd_id},
        )
        .mappings()
        .first()
    )


# Naikkan nilai ini setiap prompt di _generate_insights diubah, supaya cache lama
# otomatis dianggap kedaluwarsa dan insight dibuat ulang dengan prompt baru.
PROMPT_VERSION = "v7"


def _fingerprint(context: dict, version: str | None = None) -> str:
    raw = (version or PROMPT_VERSION) + json.dumps(context, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


# ============================================================
# DATA OPD
# ============================================================


def _build_context(db: Session, opd_id: int) -> dict | None:
    # Import di dalam fungsi supaya modul ini ringan saat di-load.
    # Sumbernya sama persis dengan endpoint /api/perbandingan-opd,
    # jadi insight selalu sejalan dengan angka yang tampil di layar.
    from app.services.opd_service import compute_perbandingan_opd

    for row in compute_perbandingan_opd(db):
        if row["id"] == opd_id:
            return row
    return None


# ============================================================
# GENERATE
# ============================================================


def _call_llm(prompt: str) -> str:
    """Panggil Groq dan kembalikan teks mentah balasan model."""
    try:
        response = groq_client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
            temperature=0.3,
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Gagal menghubungi Groq: {str(e)}")
    return (response.choices[0].message.content or "").strip()


KRITERIA_LABEL = {
    "usia": "Usia Pegawai",
    "bup": "Kepadatan Pensiun (12 Bulan)",
    "jenis_jabatan": "Ketergantungan Jabatan Struktural",
    "klaster": "Keragaman Klaster SDM",
    "generasi": "Komposisi Generasi Ideal",
}


def _rapikan_jabatan(jabatan_mentah: dict) -> dict:
    # Nama jabatan struktural di data tertulis kapital semua (KEPALA BIDANG).
    def rapikan(nama: str) -> str:
        return nama.title() if nama.isupper() else nama

    return {
        rentang: [{**j, "nama": rapikan(j["nama"])} for j in daftar]
        for rentang, daftar in jabatan_mentah.items()
    }


def _struktural_dan_frasa(jabatan: dict) -> tuple[list, str | None]:
    """Daftar jabatan struktural yang pemangkunya akan pensiun, plus frasa siap pakai."""
    struktural = [
        {"nama": j["nama"], "jumlah": j["jumlah"], "rentang_bulan": rentang}
        for rentang, daftar in jabatan.items()
        for j in daftar
        if j.get("badge") == "Str"
    ]
    # Satu jenis jabatan: "Sekretaris". Lebih dari satu jenis: semuanya pakai angka,
    # misalnya "2 Kepala Bidang dan 1 Kepala Dinas".
    potongan = [
        (
            f"{j['jumlah']} {j['nama']}"
            if (len(struktural) > 1 or j["jumlah"] > 1)
            else j["nama"]
        )
        for j in struktural
    ]
    if len(potongan) > 1:
        frasa = ", ".join(potongan[:-1]) + " dan " + potongan[-1]
    else:
        frasa = potongan[0] if potongan else None
    return struktural, frasa


def _prompt_context(row: dict) -> dict:
    """Susun data untuk prompt: label yang sama dengan di layar, plus hal-hal yang
    sebelumnya harus ditebak model (kriteria terendah/tertinggi, arti skor struktural).
    """
    skor = {KRITERIA_LABEL.get(k, k): v for k, v in row["kontribusi_skor"].items()}
    terendah = min(skor.items(), key=lambda kv: kv[1])
    tertinggi = max(skor.items(), key=lambda kv: kv[1])
    gen = row["komposisi_generasi"]
    ideal = {"Baby Boom": 5, "Gen X": 10, "Milenial": 50, "Gen Z": 35}
    riil = {
        "Baby Boom": gen["baby_boom"],
        "Gen X": gen["gen_x"],
        "Milenial": gen["milenial"],
        "Gen Z": gen["gen_z"],
    }

    jabatan = _rapikan_jabatan(row["jabatan_berisiko"])
    struktural, ringkasan_struktural = _struktural_dan_frasa(jabatan)

    def angka(x) -> str:
        return f"{x:g}".replace(".", ",")

    skor_s, kat_s = row.get("skor_struktural"), row.get("kategori_struktural")
    skor_f, kat_f = row.get("skor_fungsional"), row.get("kategori_fungsional")
    kontras = None
    if None not in (skor_s, kat_s, skor_f, kat_f) and kat_s != kat_f:
        kontras = (
            f"Risiko struktural {kat_s} ({angka(skor_s)}), "
            f"risiko fungsional {kat_f} ({angka(skor_f)})"
        )
    selisih = {k: round(riil[k] - ideal[k], 1) for k in ideal}
    berlebih = max(selisih.items(), key=lambda kv: kv[1])
    kurang = min(selisih.items(), key=lambda kv: kv[1])

    return {
        "nama_opd": row["nama"],
        "total_pegawai": row["total_asn"],
        "rata_rata_usia": row["rata_usia"],
        "skor_ketahanan_regenerasi": row["skor_komposit"],
        "kategori": row["kategori"],
        "pensiun_0_6_bulan": row["pensiun_0_6"],
        "pensiun_6_12_bulan": row["pensiun_6_12"],
        "pensiun_12_bulan_jumlah": row["pensiun_12_bulan"],
        "pensiun_12_bulan_persen": row["pensiun_12_bulan_pct"],
        "pemangku_jabatan_struktural_akan_pensiun_12_bulan": row[
            "jumlah_struktural_kosong_12bln"
        ],
        "skor_risiko_struktural": {"skor": skor_s, "kategori": kat_s},
        "skor_risiko_fungsional": {"skor": skor_f, "kategori": kat_f},
        "kontras_risiko": kontras,
        "skor_per_kriteria": skor,
        "kriteria_terendah": {"nama": terendah[0], "skor": terendah[1]},
        "kriteria_tertinggi": {"nama": tertinggi[0], "skor": tertinggi[1]},
        "komposisi_generasi_persen": riil,
        "komposisi_generasi_ideal_persen": ideal,
        # positif = kelebihan dari ideal, negatif = kekurangan (dalam poin persen)
        "selisih_dari_ideal_poin": selisih,
        "generasi_paling_berlebih": {"nama": berlebih[0], "selisih_poin": berlebih[1]},
        "generasi_paling_kurang": {"nama": kurang[0], "selisih_poin": kurang[1]},
        "jabatan_struktural_akan_pensiun": struktural,
        "ringkasan_struktural": ringkasan_struktural,
        "jabatan_berisiko": jabatan,
    }


def _generate_insights(context: dict) -> dict:
    data = json.dumps(_prompt_context(context), ensure_ascii=False, default=str)

    prompt = f"""Kamu adalah analis kepegawaian untuk BKD Provinsi Jawa Timur. Tulis konten
untuk bagian "Insight AI" pada detail satu OPD di halaman "Perbandingan Antar OPD"
dashboard ASN. Berikut data OPD tersebut per Agustus 2026 dalam format JSON:

{data}

Cara membaca data:
- "skor_ketahanan_regenerasi" dan semua nilai di "skor_per_kriteria" berskala 0-100,
  makin tinggi makin aman. Kategori skor: Kritis < 60, Waspada 60-74, Aman >= 75.
  "kriteria_terendah" dan "kriteria_tertinggi" sudah dihitung untukmu.
- Skor "Ketergantungan Jabatan Struktural" yang rendah berarti ada pemangku jabatan
  struktural yang akan pensiun dalam 12 bulan (jumlahnya di
  "pemangku_jabatan_struktural_akan_pensiun_12_bulan", namanya di
  "jabatan_struktural_akan_pensiun", frasa siap pakainya di "ringkasan_struktural").
  Jabatan itu belum kosong, hanya berisiko kosong.
  Tulis "pemangkunya akan pensiun" atau "berisiko kosong", jangan "kosong" tanpa
  "berisiko" dan jangan menulis bahwa OPD bergantung penuh pada jabatan struktural.
- "skor_risiko_struktural" dan "skor_risiko_fungsional" adalah skor terpisah (0-100, makin
  tinggi makin aman) untuk jabatan struktural (JPT/Administrator/Pengawas) dan jabatan
  fungsional/pelaksana. Keduanya dihitung dari kriteria yang berbeda, jadi kategorinya boleh
  berbeda dari skor ketahanan regenerasi. Kalau "kontras_risiko" terisi, sebut kontras itu
  dalam headline sebagai satu klausa tambahan, bukan kalimat baru.
- "selisih_dari_ideal_poin" adalah selisih komposisi generasi riil terhadap ideal, positif
  berarti kelebihan dan negatif berarti kekurangan. "generasi_paling_berlebih" dan
  "generasi_paling_kurang" sudah dihitung untukmu.
- "jabatan_berisiko" berisi jabatan yang pemangkunya pensiun dalam 0-6 dan 6-12 bulan.
  Badge "Str" struktural (hanya bisa diisi PNS), "Fun" fungsional, "Pel" pelaksana.

Tulis dua bagian:

1. "headline": satu paragraf pendek (2-3 kalimat) berisi tindak lanjut prioritas untuk
   OPD ini. Sebut semua jabatan yang pensiun dalam 0-6 bulan, dan kalau ada jabatan
   struktural yang pemangkunya akan pensiun, sebut dengan frasa di "ringkasan_struktural"
   apa adanya (misalnya "2 Kepala Bidang dan 1 Kepala Dinas"). Pisahkan dengan jelas
   langkah untuk jabatan fungsional/pelaksana dan langkah untuk jabatan struktural.
2. "insights": tepat 3 insight, masing-masing fokus pada satu temuan berbeda:
   a. kriteria terendah, apa artinya bagi OPD ini, dan satu langkah yang masuk akal. Kalau
      kriteria terendahnya Ketergantungan Jabatan Struktural, sebut jabatannya lewat
      "ringkasan_struktural";
   b. kriteria tertinggi sebagai kekuatan OPD. Sebut apa yang ditunjukkan angkanya (misalnya
      porsi pegawai yang pensiun dalam 12 bulan relatif kecil) dan satu cara
      memanfaatkannya untuk menyiapkan suksesi. Jangan menyebut beban atau waktu sebagai
      "cukup", "ringan", "stabil", atau "aman";
   c. komposisi generasi dibanding ideal: sebut generasi yang paling berlebih dan generasi
      yang paling kurang beserta selisihnya (kalau selisih berlebih tidak positif, cukup
      yang kurang), lalu satu langkah.
   Gunakan level "critical" untuk temuan paling genting, "warning" untuk yang perlu
   diwaspadai, dan "info" untuk kekuatan atau catatan.

Aturan penulisan:
- Bahasa Indonesia formal tapi mengalir natural, kalimat utuh. Jelaskan makna angka bagi
  OPD ini, jangan sekadar mengulangnya.
- Hanya pakai angka dan nama jabatan yang ada di data. Jangan mengarang data dan jangan
  membandingkan dengan OPD lain, karena data OPD lain tidak diberikan.
- Jangan menulis nama kunci JSON (seperti skor_per_kriteria atau komposisi_generasi_persen).
  Pakai istilah biasa dan nama kriteria apa adanya.
- Angka desimal ditulis dengan koma dan persen tanpa spasi, misalnya 51,4 dan 17,2%.
- Jangan menyebut tenggat, jumlah, atau persentase yang tidak ada di data, misalnya
  "dalam tiga bulan".
- Kalau menyebut jabatan struktural yang akan pensiun, pakai "ringkasan_struktural".
  Jangan menulis "beberapa jabatan struktural" atau "jabatan struktural" saja.
- Jabatan struktural diisi lewat promosi PNS. Jabatan fungsional jenjang Madya dan Utama
  diisi lewat kenaikan jenjang atau pengembangan pegawai yang sudah ada, bukan rekrutmen
  dari luar. Rekrutmen hanya relevan untuk jenjang awal dan pelaksana, misalnya untuk
  memperbaiki komposisi generasi.
- Kalau "pemangku_jabatan_struktural_akan_pensiun_12_bulan" bernilai 0, jangan menyebut
  risiko jabatan struktural.
- Skor tinggi hanya menggambarkan kondisi data, bukan kualitas kebijakan. Jangan menulis
  bahwa OPD sudah mengelola pensiun, suksesi, atau regenerasi dengan baik, dan jangan
  menyebut kebijakan atau program yang sudah ada, karena datanya tidak tersedia.
- Kalau OPD berkategori Aman dan tidak ada risiko berarti, katakan apa adanya dengan
  singkat, jangan didramatisasi.
- Jangan menyimpulkan hal yang tidak ada di data, misalnya OPD akan kehilangan kemampuan
  operasional.
- Jangan menyebut "algoritma genetika". Sebut saja "skor ketahanan regenerasi".
- Hindari pembuka klise seperti "Penting untuk diperhatikan", "Perlu dicatat", atau
  "Dapat disimpulkan bahwa".
- Setiap insight terdiri dari dua kalimat pendek: kalimat pertama berisi temuan beserta
  angkanya, kalimat kedua berisi satu langkah untuk BKD. Jangan pakai titik koma. Variasikan
  kata kerja dan awal kalimat langkah (jangan selalu "BKD perlu/dapat/sebaiknya") dan
  jangan memakai pola "menunjukkan ..., sehingga ..." di setiap insight. Jangan mengulang
  jabatan atau angka yang sudah disebut di headline.
- Jangan pakai tanda pisah "–" atau "—" untuk menyambung anak kalimat. Gunakan kata
  sambung seperlunya (yang, namun, karena) atau pisahkan dengan titik.
Balas HANYA dalam format JSON object seperti ini, tanpa teks lain, tanpa markdown:
{{"headline": "...", "insights": [{{"level": "critical", "text": "..."}}, {{"level": "info", "text": "..."}}]}}
Level yang valid hanya: "critical", "warning", "info"."""

    raw_text = _call_llm(prompt)
    return _parse_result(raw_text)


def _parse_result(raw_text: str) -> dict:
    """Bersihkan balasan model menjadi {"headline": str, "insights": [{level, text}]}."""
    raw_text = raw_text.replace("```json", "").replace("```", "").strip()

    try:
        result = json.loads(raw_text)
    except json.JSONDecodeError:
        result = {"headline": raw_text, "insights": []}

    # Jaga-jaga kalau model tidak taat skema.
    if not isinstance(result, dict):
        result = {"headline": "", "insights": []}
    result.setdefault("headline", "")

    cleaned = []
    for item in result.get("insights") or []:
        if isinstance(item, dict) and item.get("text"):
            level = item.get("level")
            cleaned.append(
                {
                    "level": level if level in VALID_LEVELS else "info",
                    "text": str(item["text"]),
                }
            )
    result["insights"] = cleaned

    return result


def _flatten(
    payload: dict,
    generated_at,
    *,
    cached: bool,
    stale: bool = False,
    stale_reason: str | None = None,
) -> dict:
    result = {
        "headline": payload.get("headline", ""),
        "insights": payload.get("insights", []),
        "generated_at": generated_at,
        "cached": cached,
        "stale": stale,
    }
    if stale_reason is not None:
        result["stale_reason"] = stale_reason
    return result


# ============================================================
# ENDPOINT
# ============================================================


def _serve_opd_insight(
    db: Session,
    opd_id: int,
    force_refresh: bool,
    *,
    tabel: str,
    version: str,
    build_context,
    generate,
) -> dict:
    """Alur cache yang sama untuk semua insight per OPD: baca cache, cocokkan fingerprint,
    generate hanya kalau perlu, dan jatuh ke cache lama (stale) kalau Groq gagal."""
    if not groq_client:
        raise HTTPException(
            status_code=503,
            detail="GROQ_API_KEY_OPD belum diisi di .env",
        )

    _ensure_cache_table(db)

    context = build_context(db, opd_id)
    if context is None:
        raise HTTPException(
            status_code=404, detail=f"OPD dengan id {opd_id} tidak ditemukan"
        )

    # Fingerprint dihitung dari data yang sama yang dikirim ke model, jadi
    # begitu angka berubah, hash-nya otomatis ikut berubah.
    fingerprint = _fingerprint(context, version)

    cached = None
    if not force_refresh:
        cached = _get_cached_row(db, opd_id, tabel)
        if cached and cached["fingerprint"] == fingerprint:
            return _flatten(cached["insights"], cached["generated_at"], cached=True)

    # Perlu generate baru (klik pertama, data berubah, atau force_refresh).
    # Kalau Groq gagal dan ada cache lama, tampilkan cache lama itu
    # (ditandai stale=True) daripada gagal total.
    try:
        insights = generate(context)
    except HTTPException as exc:
        stale_row = cached if cached is not None else _get_cached_row(db, opd_id, tabel)
        if stale_row:
            return _flatten(
                stale_row["insights"],
                stale_row["generated_at"],
                cached=True,
                stale=True,
                stale_reason=exc.detail,
            )
        raise

    generated_at = datetime.now(timezone.utc)

    db.execute(
        text(f"""
            INSERT INTO {tabel} (opd_id, opd_nama, fingerprint, insights, generated_at)
            VALUES (:opd_id, :opd_nama, :fingerprint, CAST(:insights AS JSONB), :generated_at)
            ON CONFLICT (opd_id) DO UPDATE SET
                opd_nama = EXCLUDED.opd_nama,
                fingerprint = EXCLUDED.fingerprint,
                insights = EXCLUDED.insights,
                generated_at = EXCLUDED.generated_at
            """),
        {
            "opd_id": opd_id,
            "opd_nama": context.get("nama") or context.get("nama_opd"),
            "fingerprint": fingerprint,
            "insights": json.dumps(insights, ensure_ascii=False),
            "generated_at": generated_at,
        },
    )
    db.commit()

    return _flatten(insights, generated_at, cached=False)


@router.get("/api/insights/opd/{opd_id}")
def opd_ai_insights(
    opd_id: int,
    force_refresh: bool = Query(
        False, description="Lewati cache dan generate ulang meski data belum berubah"
    ),
    db: Session = Depends(get_db),
):
    """Insight tab Prioritas Tindakan: jabatan berisiko, kriteria skor, komposisi generasi."""
    return _serve_opd_insight(
        db,
        opd_id,
        force_refresh,
        tabel=TABEL_PRIORITAS,
        version=PROMPT_VERSION,
        build_context=_build_context,
        generate=_generate_insights,
    )


@router.get("/api/insights/opd/{opd_id}/kpi")
def opd_kpi_ai_insights(
    opd_id: int,
    force_refresh: bool = Query(
        False, description="Lewati cache dan generate ulang meski data belum berubah"
    ),
    db: Session = Depends(get_db),
):
    """Insight tab Semua OPD: membahas KPI yang tampil di baris itu, dibandingkan provinsi."""
    return _serve_opd_insight(
        db,
        opd_id,
        force_refresh,
        tabel=TABEL_KPI,
        version=KPI_PROMPT_VERSION,
        build_context=_build_kpi_context,
        generate=_generate_kpi_insights,
    )


# ============================================================
# INSIGHT TAB "SEMUA OPD" (membahas KPI di baris OPD itu)
# ============================================================

KPI_PROMPT_VERSION = "v1"  # naikkan tiap prompt KPI diubah


def _frasa_posisi(rank_dari_terendah: int, n: int) -> str:
    if rank_dari_terendah <= n - rank_dari_terendah + 1:
        return f"terendah ke-{rank_dari_terendah} dari {n} OPD"
    return f"tertinggi ke-{n - rank_dari_terendah + 1} dari {n} OPD"


def _build_kpi_context(db: Session, opd_id: int) -> dict | None:
    from app.services.opd_service import compute_perbandingan_opd

    rows = compute_perbandingan_opd(db)
    row = next((r for r in rows if r["id"] == opd_id), None)
    if row is None:
        return None
    n = len(rows)

    # Skor struktural/fungsional bisa None kalau OPD tidak punya jabatan di kelompok
    # itu. Perbandingan hanya memakai OPD yang punya nilai, supaya satu nilai kosong
    # tidak membuat seluruh endpoint error.
    def terisi(key: str) -> list:
        return [r for r in rows if r.get(key) is not None]

    def blok(key: str, **tambahan) -> dict:
        if row.get(key) is None:
            return {**tambahan, "catatan": "tidak ada data untuk OPD ini"}
        pembanding = terisi(key)
        avg = round(sum(r[key] for r in pembanding) / len(pembanding), 1)
        urut = sorted(pembanding, key=lambda r: (r[key], r["nama"]))
        rank = next(i for i, r in enumerate(urut, 1) if r["id"] == opd_id)
        return {
            **tambahan,
            "rata_rata_provinsi": avg,
            "selisih_dari_rata_rata_provinsi": round(row[key] - avg, 1),
            "posisi": _frasa_posisi(rank, len(pembanding)),
        }

    jabatan = _rapikan_jabatan(row["jabatan_berisiko"])
    _, ringkasan_struktural = _struktural_dan_frasa(jabatan)

    return {
        "nama_opd": row["nama"],
        "jumlah_opd": n,
        "total_pegawai": blok("total_asn", nilai=row["total_asn"]),
        "rata_rata_usia_tahun": blok("rata_usia", nilai=row["rata_usia"]),
        "pensiun_12_bulan_persen": blok(
            "pensiun_12_bulan_pct",
            nilai=row["pensiun_12_bulan_pct"],
            jumlah_pegawai=row["pensiun_12_bulan"],
        ),
        "skor_ketahanan_regenerasi_komposit": blok(
            "skor_komposit", nilai=row["skor_komposit"], kategori=row["kategori"]
        ),
        "risiko_struktural": blok(
            "skor_struktural",
            nilai=row["skor_struktural"],
            kategori=row["kategori_struktural"],
        ),
        "risiko_fungsional": blok(
            "skor_fungsional",
            nilai=row["skor_fungsional"],
            kategori=row["kategori_fungsional"],
        ),
        "pemangku_struktural_akan_pensiun_12_bulan": row[
            "jumlah_struktural_kosong_12bln"
        ],
        "ringkasan_struktural": ringkasan_struktural,
    }


def _generate_kpi_insights(context: dict) -> dict:
    data = json.dumps(context, ensure_ascii=False, default=str)

    prompt = f"""Kamu adalah analis kepegawaian untuk BKD Provinsi Jawa Timur. Tulis konten
"Insight AI" yang muncul saat satu baris OPD dibuka di tab "Semua OPD" pada halaman
"Perbandingan Antar OPD". Di atas insight ini pembaca sudah melihat enam kartu angka:
Total ASN, Rata-rata Usia, Pensiun 12 Bulan (persen), Skor Ketahanan (Komposit), Risiko
Struktural, dan Risiko Fungsional. Insight harus menjelaskan makna angka-angka itu dan
membandingkannya dengan OPD lain di provinsi. Berikut datanya per Agustus 2026 dalam
format JSON:

{data}

Cara membaca data:
- Semua skor berskala 0-100, makin tinggi makin aman. Kategori: Kritis < 60, Waspada 60-74,
  Aman >= 75.
- Skor ketahanan regenerasi (komposit) menilai OPD secara keseluruhan. Risiko struktural
  menilai jabatan JPT/Administrator/Pengawas yang hanya bisa diisi PNS. Risiko fungsional
  menilai jabatan fungsional/pelaksana yang bisa diisi PPPK sesuai klaster. Ketiganya
  dihitung dari kriteria berbeda, jadi kategorinya boleh berbeda.
- "posisi" adalah frasa siap pakai untuk kedudukan OPD terhadap OPD lain. Pakai apa adanya.
- "selisih_dari_rata_rata_provinsi" positif berarti di atas rata-rata provinsi.
- Skor struktural yang rendah berarti ada pemangku jabatan struktural yang akan pensiun
  dalam 12 bulan (jumlahnya di "pemangku_struktural_akan_pensiun_12_bulan", namanya di
  "ringkasan_struktural"). Jabatan itu belum kosong, hanya berisiko kosong.

Tulis dua bagian:

1. "headline": 2 kalimat. Jelaskan hubungan ketiga skor, misalnya skor komposit rendah
   terutama karena sisi struktural sementara sisi fungsional aman, dan sebut posisi skor
   komposit OPD ini dibanding OPD lain.
2. "insights": tepat 3 insight dengan urutan:
   a. Risiko Struktural: skor, kategori, dan posisinya. Kalau ada pemangku jabatan
      struktural yang akan pensiun, sebut lewat "ringkasan_struktural". Tutup dengan satu
      langkah.
   b. Risiko Fungsional: skor, kategori, dan posisinya. Kalau kategorinya Aman, katakan
      singkat bahwa tidak ada tekanan besar, lalu satu langkah pemantauan. Jangan
      didramatisasi.
   c. Profil pegawai: total pegawai, rata-rata usia, dan persen pensiun 12 bulan
      dibanding rata-rata provinsi, lalu apa artinya bagi OPD ini.
   Untuk insight a dan b, level mengikuti kategori: Kritis "critical", Waspada "warning",
   Aman "info". Untuk insight c pilih level yang paling sesuai.

Aturan penulisan:
- Bahasa Indonesia formal tapi mengalir natural, kalimat utuh. Jelaskan makna angka, jangan
  sekadar mengulangnya.
- Hanya pakai angka dan nama jabatan yang ada di data. Jangan mengarang data. Data jabatan
  fungsional per nama tidak diberikan, jadi jangan menyebut nama jabatan fungsional.
- Jangan menulis nama kunci JSON. Pakai istilah biasa dan nama kartu seperti di layar.
- Angka desimal ditulis dengan koma dan persen tanpa spasi, misalnya 51,4 dan 5,7%.
- Jabatan struktural diisi lewat promosi PNS. Jangan menyarankan rekrutmen untuk jabatan
  struktural.
- Skor tinggi hanya menggambarkan kondisi data, bukan kualitas kebijakan. Jangan menulis
  bahwa OPD sudah mengelola pensiun atau regenerasi dengan baik, dan jangan menyebut
  kebijakan atau program yang sudah ada.
- Jangan menyebut tenggat atau angka yang tidak ada di data.
- Jangan menyebut "algoritma genetika". Sebut saja "skor ketahanan regenerasi".
- Hindari pembuka klise seperti "Penting untuk diperhatikan", "Perlu dicatat", atau
  "Dapat disimpulkan bahwa".
- Setiap insight terdiri dari dua kalimat pendek: kalimat pertama temuan beserta angkanya,
  kalimat kedua satu langkah untuk BKD. Jangan pakai titik koma. Variasikan awal kalimat
  langkah (jangan selalu "BKD perlu/dapat/sebaiknya") dan jangan memakai pola
  "menunjukkan ..., sehingga ..." di setiap insight. Jangan mengulang angka yang sudah
  disebut di headline.
- Jangan pakai tanda pisah "–" atau "—" untuk menyambung anak kalimat. Pakai kata sambung
  seperlunya (yang, namun, karena) atau pisahkan dengan titik.
Balas HANYA dalam format JSON object seperti ini, tanpa teks lain, tanpa markdown:
{{"headline": "...", "insights": [{{"level": "critical", "text": "..."}}, {{"level": "info", "text": "..."}}]}}
Level yang valid hanya: "critical", "warning", "info"."""

    raw_text = _call_llm(prompt)
    return _parse_result(raw_text)
