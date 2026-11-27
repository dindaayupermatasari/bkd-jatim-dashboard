/**
 * formasi.ts
 * Tipe + pemanggil API untuk halaman "Simulator Alokasi Formasi".
 * Semua perhitungan dilakukan backend (FastAPI, /api/formasi/*).
 */

// ── Tipe ─────────────────────────────────────────────────────────────────────
export type Kategori = "Kritis" | "Waspada" | "Aman";

export interface AlokasiOPD {
  id: number;
  nama: string;
  skor_risiko: number;
  kategori: Kategori;
  kekurangan_abk: number;
  alokasi: number;
  sisa_kekurangan: number;
  persen_terpenuhi: number;
}

export interface HasilFormasi {
  algoritma: "greedy" | "ga" | "sa";
  kuota: number;
  formasi_terpakai: number;
  /** Persen kekurangan yang terpenuhi, tertimbang risiko (angka bacaan, bukan yang dioptimasi). */
  pengurangan_risiko_persen: number;
  /** Persen formasi yang masuk ke OPD berkategori Kritis. */
  porsi_kritis_persen: number;
  /** 0-100, 100 = sebaik Greedy. */
  nilai_objektif: number;
  waktu_eksekusi_detik: number;
  konvergen_iterasi: number | null;
  kurva_konvergensi: number[];
  alokasi: AlokasiOPD[];
  baseline_merata: { pengurangan_risiko_persen: number; porsi_kritis_persen: number };
}

export interface HasilBandingkan {
  greedy: HasilFormasi;
  ga: HasilFormasi;
  sa: HasilFormasi;
  algoritma_terbaik: "greedy" | "ga" | "sa";
}

export interface TitikSensitivitas { kuota: number; pengurangan_risiko_persen: number; }
export interface HasilSensitivitas {
  titik: TitikSensitivitas[];
  perubahan_alokasi: { nama: string; dari: number; ke: number }[];
}

export interface GAParams { populasi: number; generasi: number; mutasi: number; }
export interface SAParams { suhuAwal: number; lajuPendinginan: number; iterasi: number; }

type Algo = "greedy" | "ga" | "sa";

// ── Konfigurasi ──────────────────────────────────────────────────────────────
const API_URL = (import.meta.env.VITE_API_URL as string | undefined) ?? "http://localhost:8000";

export const DEFAULT_GA: GAParams = { populasi: 100, generasi: 200, mutasi: 10 };
export const DEFAULT_SA: SAParams = { suhuAwal: 1000, lajuPendinginan: 0.95, iterasi: 250 };

// ── Pemanggil API ────────────────────────────────────────────────────────────
async function post<T>(
  path: string,
  query?: Record<string, string | number>,
  body?: unknown,
): Promise<T> {
  const qs = query
    ? "?" + new URLSearchParams(Object.entries(query).map(([k, v]) => [k, String(v)])).toString()
    : "";
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}${qs}`, {
      method: "POST",
      headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
      body: body !== undefined ? JSON.stringify(body) : undefined,
      cache: "no-store",
    });
  } catch {
    throw new Error("Tidak bisa terhubung ke server. Pastikan backend sudah jalan.");
  }
  if (!res.ok) {
    const detail = (await res.text()).slice(0, 200);
    throw new Error(`Server error ${res.status}: ${detail}`);
  }
  return res.json() as Promise<T>;
}

export const jalankanGreedy = (kuota: number) =>
  post<HasilFormasi>("/api/formasi/greedy", { kuota });

export const jalankanGA = (kuota: number, p: GAParams) =>
  post<HasilFormasi>("/api/formasi/ga", {
    kuota, populasi: p.populasi, generasi: p.generasi, mutasi: p.mutasi,
  });

export const jalankanSA = (kuota: number, p: SAParams) =>
  post<HasilFormasi>("/api/formasi/sa", {
    kuota, suhu_awal: p.suhuAwal, laju_pendinginan: p.lajuPendinginan, iterasi: p.iterasi,
  });

export const jalankanBandingkan = (kuota: number) =>
  post<HasilBandingkan>("/api/formasi/bandingkan", { kuota });

export const jalankanSensitivitas = (
  algo: Algo,
  kuotaList: number[],
  params?: Record<string, number>,
) =>
  post<HasilSensitivitas>("/api/formasi/sensitivitas", undefined, {
    algoritma: algo, kuota_list: kuotaList, ...(params ?? {}),
  });