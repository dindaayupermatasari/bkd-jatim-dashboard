"""Fungsi metrik murni (tanpa API/DB) untuk evaluasi RAG. Bisa diuji sendiri."""
import math
import re
import unicodedata

# Angka format Indonesia: 35.744 | 1.234,56 | 94,5 | 2536. Juga pemisah ribuan berupa spasi
# ("80 277"; NBSP/NNBSP sudah jadi spasi biasa lewat NFKC), yang sering dipakai model kecil.
# (?<!\d) mencegah "2026 123" terbaca sebagai 26123.
_NUM = re.compile(r"(?<!\d)\d{1,3}(?:[. ]\d{3})+(?!\d)(?:,\d+)?|\d+(?:,\d+)?")


def norm(text: str) -> str:
    """Samakan bentuk teks sebelum dicocokkan: NFKC, semua jenis tanda hubung/minus -> '-',
    huruf kecil. LLM sering menulis 'S‑1' dengan tanda hubung U+2011, yang tidak cocok dengan 'S-1'."""
    s = unicodedata.normalize("NFKC", text or "")
    s = re.sub("[\u2010\u2011\u2012\u2013\u2014\u2212]", "-", s)
    return s.lower()


def mentions_any(text: str, options: list[str]) -> bool:
    """True bila salah satu kata/frasa di `options` muncul di teks (huruf besar/kecil & tanda hubung
    disamakan). Dipakai untuk memeriksa apakah jawaban menyebut nama peraturan/pasalnya."""
    low = norm(text)
    return any(norm(o) in low for o in options)


def parse_numbers(text: str) -> list[float]:
    """Ambil semua angka dari teks, memahami titik ribuan dan koma desimal."""
    text = unicodedata.normalize("NFKC", text or "")
    return [float(m.replace(".", "").replace(" ", "").replace(",", "."))
            for m in _NUM.findall(text)]


def has_number(text: str, expected: float, tol: float = 0.0) -> bool:
    return any(abs(n - expected) <= tol for n in parse_numbers(text))


def ungrounded_numbers(answer: str, context: str, question: str = "") -> list[float]:
    """Angka di jawaban yang TIDAK ada di konteks/pertanyaan -> indikasi halusinasi atau
    angka turunan (mis. LLM menjumlah sendiri). Angka kecil (<=10) dan tahun diabaikan."""
    known = set(parse_numbers(context)) | set(parse_numbers(question))
    bad = []
    for n in parse_numbers(answer):
        if n <= 10 or 1990 <= n <= 2100:
            continue
        if not any(abs(n - k) <= 0.051 for k in known):
            bad.append(n)
    return sorted(set(bad))


_REFUSAL = re.compile(
    r"\bmaaf\b|tidak (?:dapat|bisa|tersedia|menemukan|ada|memiliki|menyediakan)|"
    r"tidak termasuk|hanya (?:dapat|bisa) menjawab|"
    r"di luar (?:cakupan|topik)|bersifat anonim", re.I)


def is_refusal(answer: str) -> bool:
    return bool(_REFUSAL.search(answer or ""))


# ---------- retrieval ----------
def first_hit_rank(keys: list[str], gold_patterns: list[str]) -> int | None:
    """Peringkat (mulai 1) dokumen pertama yang cocok salah satu regex gold; None bila tidak ada."""
    pats = [re.compile(p) for p in gold_patterns]
    for i, k in enumerate(keys, 1):
        if any(p.search(k) for p in pats):
            return i
    return None


def hit_at_k(rank: int | None, k: int) -> bool:
    return rank is not None and rank <= k


def reciprocal_rank(rank: int | None) -> float:
    return 1.0 / rank if rank else 0.0


def best_threshold(pos_sims: list[float], neg_sims: list[float]) -> tuple[float, float]:
    """Cari ambang kemiripan terbaik: pertanyaan terjawab (pos) harus >= ambang,
    pertanyaan di luar cakupan (neg) harus < ambang. Mengembalikan (ambang, balanced accuracy)."""
    best = (0.0, -1.0)
    for i in range(30, 91):
        t = i / 100
        tpr = sum(s >= t for s in pos_sims) / max(len(pos_sims), 1)
        tnr = sum(s < t for s in neg_sims) / max(len(neg_sims), 1)
        score = (tpr + tnr) / 2
        if score > best[1] + 1e-9:
            best = (t, score)
    return best


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    k = (len(s) - 1) * p / 100
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


# ---------- statistik ----------
def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Interval kepercayaan 95% (Wilson) untuk proporsi k/n. Dengan sampel kecil,
    '94%' bisa berarti 80%-98%; angka ini menunjukkan seberapa pasti hasilnya."""
    if n == 0:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


# ---------- penanganan error layanan ----------
def is_rate_limit(e: BaseException | None) -> bool:
    """True bila error berasal dari batas kuota (HTTP 429), baik Groq maupun Gemini."""
    if e is None:
        return False
    if getattr(e, "status_code", None) == 429 or getattr(e, "code", None) == 429:
        return True
    return "ratelimit" in type(e).__name__.lower() or bool(re.search(r"\b429\b", str(e)))


def _retry_after_seconds(e: BaseException) -> float:
    try:
        return float(e.response.headers.get("retry-after", 0) or 0)  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001
        return 0.0


def is_daily_quota(e: BaseException | None) -> bool:
    """Kuota HARIAN habis (bukan per menit): menunggu semenit tidak akan membantu."""
    if e is None:
        return False
    s = str(e).lower()
    return "per day" in s or "tpd" in s or "rpd" in s or _retry_after_seconds(e) > 600


def retry_after(e: BaseException, default: float = 65.0) -> float:
    """Lama menunggu sebelum mengulang: ikuti header retry-after bila ada, jika tidak pakai default."""
    v = _retry_after_seconds(e)
    return min(max(v + 2, 5.0), 180.0) if v else default


def is_db_error(e: BaseException | None) -> bool:
    """True bila error (atau penyebabnya) berupa koneksi database terputus: 'server closed the
    connection unexpectedly' / OperationalError. Sementara sifatnya, jadi layak diulang."""
    seen = 0
    while e is not None and seen < 6:
        if type(e).__name__ in ("OperationalError", "InterfaceError") or \
                "server closed the connection" in str(e).lower():
            return True
        e = e.__cause__ or e.__context__
        seen += 1
    return False
